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


def _memory_bytes(available=False):
    if available and platform.system() == "Linux":
        try:
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
        except (OSError, ValueError, IndexError):
            pass
        return None
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if not available:
            return pages * page_size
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

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullAvailPhys if available else status.ullTotalPhys
    except (AttributeError, OSError):
        pass
    return None


def _gpu_nvidia():
    command = shutil.which("nvidia-smi")
    if not command:
        return []
    try:
        result = subprocess.run(
            [command, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return []
    if result.returncode:
        return []
    gpus = []
    for line in result.stdout.splitlines():
        parts = [part.strip() for part in line.rsplit(",", 2)]
        if len(parts) == 3:
            gpu_info = {"nome": parts[0]}
            for key, value in zip(("vram_bytes", "vram_disponivel_bytes"), parts[1:]):
                try:
                    gpu_info[key] = max(0, int(value)) * 1024 * 1024
                except ValueError:
                    gpu_info[key] = None
            gpus.append(gpu_info)
    return gpus


def _system_gpus():
    if platform.system() == "Linux":
        gpus = []
        for device in Path("/sys/class/drm").glob("card[0-9]*/device"):
            try:
                vendor = (device / "vendor").read_text(encoding="ascii").strip()
                product = (device / "device").read_text(encoding="ascii").strip()
            except OSError:
                continue
            try:
                vram = int((device / "mem_info_vram_total").read_text().strip())
            except (OSError, ValueError):
                vram = None
            try:
                used = int((device / "mem_info_vram_used").read_text().strip())
                free = max(0, vram - used) if vram is not None else None
            except (OSError, ValueError):
                free = None
            gpus.append({"nome": f"GPU PCI {vendor}:{product}", "vram_bytes": vram,
                           "vram_disponivel_bytes": free})
        return gpus
    if platform.system() == "Windows" and shutil.which("powershell"):
        command = (
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name,AdapterRAM | ConvertTo-Json -Compress"
        )
        try:
            result = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True, timeout=8, check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                entries = json.loads(result.stdout)
                if isinstance(entries, dict):
                    entries = [entries]
                return [
                    {"nome": item.get("Name"), "vram_bytes": item.get("AdapterRAM")}
                    for item in entries if isinstance(item, dict)
                ]
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, UnicodeError):
            pass
    return []


def _dependency_versions():
    distributions = {
        "llama_cpp_python": "llama-cpp-python",
        "colorama": "colorama",
        "prompt_toolkit": "prompt_toolkit",
        "jinja2": "Jinja2",
        "numpy": "numpy",
        "diskcache": "diskcache",
    }
    versions = {}
    for key, package in distributions.items():
        try:
            versions[key] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[key] = None
    return versions


def windows_native_runtime():
    """Probe the system MSVC/OpenMP runtime; app-local DLLs may also work."""
    if platform.system() != "Windows":
        return {}
    import ctypes
    result = {}
    for name in ("MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "VCOMP140.dll"):
        try:
            # LOAD_LIBRARY_SEARCH_SYSTEM32: do not probe arbitrary DLLs in CWD.
            ctypes.WinDLL(name, winmode=0x800)
        except OSError as error:
            result[name] = f"not loadable from System32: {error}"
        else:
            result[name] = "available"
    return result


def _processor_name():
    if platform.system() == "Linux":
        try:
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                if line.startswith(("model name", "Hardware")) and ":" in line:
                    name = line.split(":", 1)[1].strip()
                    if name:
                        return name
        except OSError:
            pass
    return platform.processor() or platform.machine() or "unknown"


def generate_report():
    gpu = _gpu_nvidia()
    gpu_source = "nvidia-smi"
    if not gpu:
        gpu = _system_gpus()
        gpu_source = "operating system detection" if gpu else "not detected"
    backend = "CPU"
    llama_version = _dependency_versions()["llama_cpp_python"]
    if llama_version:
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
        "cpu": {"processador": _processor_name(), "nucleos_logicos": os.cpu_count()},
        "ram_total_bytes": _memory_bytes(),
        "ram_disponivel_bytes": _memory_bytes(available=True),
        "gpu": gpu,
        "vram_total_bytes": sum(item["vram_bytes"] for item in gpu if isinstance(item.get("vram_bytes"), int)),
        "gpu_fonte_deteccao": gpu_source,
        "backend_inferencia": backend,
        "dependencias": _dependency_versions(),
        "windows_native_runtime": windows_native_runtime(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", "-o", type=Path, help="Write the JSON report to the specified file.")
    args = parser.parse_args(argv)
    content = json.dumps(generate_report(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8")
        print(f"Diagnostic report saved to: {args.output}")
    else:
        sys.stdout.write(content)


if __name__ == "__main__":
    main()
