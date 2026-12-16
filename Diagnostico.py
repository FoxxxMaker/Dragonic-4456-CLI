"""Generate an exportable local diagnostic report without conversation data or telemetry."""

import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path


def _memoria_total_bytes(disponivel=False):
    if disponivel and platform.system() == "Linux":
        try:
            for linha in Path("/proc/meminfo").read_text().splitlines():
                if linha.startswith("MemAvailable:"):
                    return int(linha.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            pass
        return None
    try:
        paginas = os.sysconf("SC_PHYS_PAGES")
        tamanho_pagina = os.sysconf("SC_PAGE_SIZE")
        if not disponivel:
            return paginas * tamanho_pagina
    except (AttributeError, OSError, ValueError):
        pass
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

        estado = MEMORYSTATUSEX()
        estado.dwLength = ctypes.sizeof(estado)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)):
            return estado.ullAvailPhys if disponivel else estado.ullTotalPhys
    except (AttributeError, OSError):
        pass
    return None


def _gpu_nvidia():
    comando = shutil.which("nvidia-smi")
    if not comando:
        return []
    try:
        resultado = subprocess.run(
            [comando, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if resultado.returncode:
        return []
    placas = []
    for linha in resultado.stdout.splitlines():
        partes = [parte.strip() for parte in linha.rsplit(",", 2)]
        if len(partes) == 3:
            placa = {"nome": partes[0]}
            for chave, valor in zip(("vram_bytes", "vram_disponivel_bytes"), partes[1:]):
                try:
                    placa[chave] = max(0, int(valor)) * 1024 * 1024
                except ValueError:
                    placa[chave] = None
            placas.append(placa)
    return placas


def _gpu_sistema():
    if platform.system() == "Linux":
        placas = []
        for dispositivo in Path("/sys/class/drm").glob("card[0-9]*/device"):
            try:
                vendor = (dispositivo / "vendor").read_text(encoding="ascii").strip()
                produto = (dispositivo / "device").read_text(encoding="ascii").strip()
            except OSError:
                continue
            try:
                vram = int((dispositivo / "mem_info_vram_total").read_text().strip())
            except (OSError, ValueError):
                vram = None
            try:
                usada = int((dispositivo / "mem_info_vram_used").read_text().strip())
                livre = max(0, vram - usada) if vram is not None else None
            except (OSError, ValueError):
                livre = None
            placas.append({"nome": f"GPU PCI {vendor}:{produto}", "vram_bytes": vram,
                           "vram_disponivel_bytes": livre})
        return placas
    if platform.system() == "Windows" and shutil.which("powershell"):
        comando = (
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name,AdapterRAM | ConvertTo-Json -Compress"
        )
        try:
            resultado = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
                capture_output=True, text=True, timeout=8, check=False,
            )
            if resultado.returncode == 0 and resultado.stdout.strip():
                itens = json.loads(resultado.stdout)
                if isinstance(itens, dict):
                    itens = [itens]
                return [
                    {"nome": item.get("Name"), "vram_bytes": item.get("AdapterRAM")}
                    for item in itens if isinstance(item, dict)
                ]
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            pass
    return []


def _versoes_dependencias():
    distribuicoes = {
        "llama_cpp_python": "llama-cpp-python",
        "colorama": "colorama",
        "prompt_toolkit": "prompt_toolkit",
        "jinja2": "Jinja2",
        "numpy": "numpy",
        "diskcache": "diskcache",
    }
    versoes = {}
    for chave, pacote in distribuicoes.items():
        try:
            versoes[chave] = importlib.metadata.version(pacote)
        except importlib.metadata.PackageNotFoundError:
            versoes[chave] = None
    return versoes


def _nome_processador():
    if platform.system() == "Linux":
        try:
            for linha in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if linha.startswith(("model name", "Hardware")) and ":" in linha:
                    nome = linha.split(":", 1)[1].strip()
                    if nome:
                        return nome
        except OSError:
            pass
    return platform.processor() or platform.machine() or "unknown"


def gerar_relatorio():
    gpu = _gpu_nvidia()
    fonte_gpu = "nvidia-smi"
    if not gpu:
        gpu = _gpu_sistema()
        fonte_gpu = "operating system detection" if gpu else "not detected"
    backend = "CPU"
    versao_llama = _versoes_dependencias()["llama_cpp_python"]
    if versao_llama:
        try:
            from llama_cpp import llama_supports_gpu_offload

            backend = "GPU enabled" if llama_supports_gpu_offload() else "CPU"
        except (ImportError, OSError, RuntimeError):
            backend = "llama-cpp-python unavailable"
    return {
        "sistema_operacional": {
            "sistema": platform.system(),
            "versao": platform.release(),
            "arquitetura": platform.machine(),
        },
        "python": platform.python_version(),
        "cpu": {"processador": _nome_processador(), "nucleos_logicos": os.cpu_count()},
        "ram_total_bytes": _memoria_total_bytes(),
        "ram_disponivel_bytes": _memoria_total_bytes(disponivel=True),
        "gpu": gpu,
        "vram_total_bytes": sum(item["vram_bytes"] for item in gpu if isinstance(item.get("vram_bytes"), int)),
        "gpu_fonte_deteccao": fonte_gpu,
        "backend_inferencia": backend,
        "dependencias": _versoes_dependencias(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", "-o", type=Path, help="Write the JSON report to the specified file.")
    args = parser.parse_args(argv)
    conteudo = json.dumps(gerar_relatorio(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(conteudo, encoding="utf-8")
        print(f"Diagnostic report saved to: {args.output}")
    else:
        sys.stdout.write(conteudo)


if __name__ == "__main__":
    main()
