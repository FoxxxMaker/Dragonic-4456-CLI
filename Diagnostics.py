"""Generate an exportable local diagnostic report without conversation data or telemetry."""

import argparse
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import struct
import sys
from pathlib import Path

from MSVC_Download import OFFICIAL_URL as MSVC_OFFICIAL_URL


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


MSVC_X64_KEY = r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64"
# The 0.3.36 CPU wheel's imports establish the v14 family, not its exact
# minimum runtime. Do not invent a build-number threshold.


def windows_msvc_registry():
    """Read only the x64 runtime registration from the 64-bit registry view."""
    result = {"status": "not_applicable", "installed": None, "version": None,
              "minimum_version": None, "detail": "Windows x64 runtime only."}
    if platform.system() != "Windows":
        return result
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, MSVC_X64_KEY, 0,
                            winreg.KEY_QUERY_VALUE | winreg.KEY_WOW64_64KEY) as key:
            values = {}
            for name in ("Installed", "Version", "Major", "Minor", "Bld", "Rbld"):
                try:
                    values[name] = winreg.QueryValueEx(key, name)
                except FileNotFoundError:
                    pass
            installed = values.get("Installed")
            if installed == (0, winreg.REG_DWORD):
                return dict(result, status="absent", installed=False,
                            detail="The x64 registration marks the runtime as not installed.")
            if installed != (1, winreg.REG_DWORD):
                return dict(result, status="inconclusive",
                            detail="The x64 registration has no valid Installed flag.")
            result["installed"] = True
            # Prefer consistent numeric components; the documented Version
            # string may be the only representation on some installations.
            version_text = values.get("Version")
            components = [values.get(name) for name in ("Major", "Minor", "Bld", "Rbld")]
            version = None
            if version_text is not None:
                raw, kind = version_text
                if kind != winreg.REG_SZ or not isinstance(raw, str) or not re.fullmatch(r"[vV]?[0-9]{1,10}(?:\.[0-9]{1,10}){3}", raw):
                    return dict(result, status="inconclusive", detail="Malformed Version in x64 registration.")
                version = tuple(map(int, raw.lstrip("vV").split(".")))
            if any(item is not None for item in components):
                for index, item in enumerate(components):
                    if item is None:
                        continue
                    number, kind = item
                    if kind != winreg.REG_DWORD or type(number) is not int or not 0 <= number <= 0xFFFFFFFF:
                        return dict(result, status="inconclusive", detail="Malformed numeric runtime version.")
                    if version is not None and version[index] != number:
                        return dict(result, status="inconclusive", detail="Registry version fields disagree.")
                if all(item is not None for item in components):
                    version = tuple(item[0] for item in components)
            if version is None or any(part > 0xFFFFFFFF for part in version):
                return dict(result, status="inconclusive", detail="Incomplete or invalid runtime version.")
            result["version"] = ".".join(map(str, version))
            if version[0] < 14:
                return dict(result, status="incompatible", detail="The registered runtime is older than the required v14 family.")
            if version[0] > 14:
                return dict(result, status="inconclusive", detail="Unexpected runtime family; compatibility is unknown.")
            if version[1] == 0:
                return dict(result, status="potentially_incompatible",
                            detail="Legacy v14.0 runtime (Visual Studio 2015); the exact wheel minimum is unverified.")
            return dict(result, status="present",
                        detail="v14 x64 is registered; exact wheel minimum and backend compatibility are not yet verified.")
    except FileNotFoundError:
        return dict(result, status="absent", installed=False,
                    detail="No x64 runtime registration in the 64-bit registry view.")
    except (OSError, ImportError) as error:
        return dict(result, status="query_error", detail=f"Cannot read x64 runtime registration: {error}")


def windows_runtime_preflight():
    """Assess central runtime evidence; only verified incompatibilities block."""
    registry = windows_msvc_registry()
    dlls = windows_native_runtime()
    result = {"status": "inconclusive", "decision": "warn",
              "compatibility": "unverified", "registry": registry, "dlls": dlls}
    if registry["status"] == "not_applicable":
        return dict(result, status="not_applicable", decision="skip",
                    compatibility="not_applicable", reason="non_windows")

    # The installer requires an x86-64 Python interpreter. Unlike the registry,
    # a known unsupported interpreter architecture is a definitive blocker.
    bits = struct.calcsize("P") * 8
    machine = platform.machine().lower()
    result["python_architecture"] = {"bits": bits, "machine": machine}
    if bits != 64 or machine in ("x86", "i386", "i686", "arm", "arm64", "aarch64", "armv7l", "armv8l"):
        return dict(result, status="incompatible", decision="block",
                    compatibility="incompatible", reason="unsupported_python_architecture")
    if machine not in ("amd64", "x86_64"):
        return dict(result, reason="unknown_python_architecture")

    # These probes examine the central registration and System32 only.
    # App-local libraries may still satisfy the wheel's imports; even a
    # registered older family does not prove the actual loader must fail.
    all_available = len(dlls) == 4 and all(value == "available" for value in dlls.values())
    if registry["status"] == "present" and all_available:
        return dict(result, status="present", decision="continue",
                    reason="central_runtime_detected")
    return dict(result, reason="central_runtime_unverified")


_NATIVE_PROBE = """
from llama_cpp import Llama, llama_backend_init, llama_backend_free, llama_supports_gpu_offload
llama_backend_init()
try:
    gpu = bool(llama_supports_gpu_offload())
finally:
    llama_backend_free()
print("DRAGONIC_NATIVE_OK:" + str(int(gpu)))
"""


def native_backend_check(backend="CPU", timeout=60):
    """Initialize/free the actual installed wheel in an isolated child process.

    No model is required. A crash, timeout, missing marker or GPU mismatch
    is a failure, not a successful redistributable check.
    """
    try:
        process = subprocess.run(
            [sys.executable, "-I", "-c", _NATIVE_PROBE],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "gpu_offload": None, "detail": "Native backend check timed out."}
    except OSError as error:
        return {"status": "failed", "gpu_offload": None, "failure_kind": "probe_launch", "detail": str(error)}
    output = process.stdout.splitlines()
    markers = [line for line in output if line in ("DRAGONIC_NATIVE_OK:0", "DRAGONIC_NATIVE_OK:1")]
    if process.returncode != 0 or len(markers) != 1:
        detail = (process.stderr.strip() or process.stdout.strip() or "No successful native initialization marker.")
        return {"status": "failed", "gpu_offload": None, "returncode": process.returncode,
                "failure_kind": "native_process" if process.returncode != 0 else "probe_protocol",
                "detail": detail}
    gpu = markers[0].endswith("1")
    if backend != "CPU" and not gpu:
        return {"status": "failed", "gpu_offload": gpu, "detail": "The requested GPU backend does not support offload."}
    return {"status": "passed", "gpu_offload": gpu, "detail": "Native backend initialized and freed; no GGUF was loaded."}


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


def backend_diagnostic(version):
    """Classify the installed distribution and the functional probe separately."""
    if not version:
        # Metadata absence alone is not proof that a vendored module is absent.
        # A discoverable module without distribution metadata is inconclusive;
        # do not execute it or call it a verified installation.
        try:
            spec = importlib.util.find_spec("llama_cpp")
        except (ImportError, ValueError, OSError):
            spec = True
        if spec is None:
            return {"status": "not_installed", "installed": False, "gpu_offload": None,
                    "detail": "llama-cpp-python distribution and module not found."}
        return {"status": "inconclusive", "installed": None, "gpu_offload": None,
                "detail": "Distribution metadata is absent; module presence or version cannot be verified."}

    native = native_backend_check()
    status = native.get("status")
    if status == "passed" and type(native.get("gpu_offload")) is bool:
        classification = "initialized"
    elif status == "failed" and native.get("failure_kind") not in ("probe_launch", "probe_protocol"):
        classification = "initialization_failed"
    else:
        # A timeout, failed probe launch or invalid protocol is not proof that
        # the installed backend is missing or intrinsically incompatible.
        classification = "inconclusive"
    return dict(native, probe_status=status, status=classification, installed=True)


def generate_report():
    gpu = _gpu_nvidia()
    gpu_source = "nvidia-smi"
    if not gpu:
        gpu = _system_gpus()
        gpu_source = "operating system detection" if gpu else "not detected"
    dependencies = _dependency_versions()
    native = backend_diagnostic(dependencies["llama_cpp_python"])
    status = native["status"]
    if status == "initialized":
        backend = "GPU enabled" if native["gpu_offload"] else "CPU"
    elif status == "not_installed":
        backend = "llama-cpp-python not installed"
    elif status == "initialization_failed":
        backend = "llama-cpp-python initialization failed"
    else:
        backend = "llama-cpp-python diagnosis inconclusive"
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
        "backend_status": status,
        "backend_check": native,
        "dependencias": dependencies,
        "windows_native_runtime": windows_native_runtime(),
        "windows_msvc_registry": windows_msvc_registry(),
        "windows_backend_check": (
            dict(native, status=native.get("probe_status", native["status"]))
            if platform.system() == "Windows" else None
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", "-o", type=Path, help="Write the JSON report to the specified file.")
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--windows-runtime-preflight", action="store_true",
                        help="Read-only MSVC x64 preflight before installing native wheels.")
    checks.add_argument("--native-backend-check", choices=("CPU", "Vulkan", "CUDA"),
                        help="Initialize and free the installed backend without GGUF.")
    checks.add_argument("--install-msvc-runtime", choices=("CPU", "Vulkan", "CUDA"),
                        help="Interactively download, verify and install Microsoft's x64 runtime, then let the caller retry the backend.")
    parser.add_argument("--offer-msvc-download", action="store_true",
                        help="Offer an optional verified download after a failed Windows native check.")
    args = parser.parse_args(argv)
    if args.offer_msvc_download and not args.native_backend_check:
        parser.error("--offer-msvc-download requires --native-backend-check")
    if args.windows_runtime_preflight:
        result = windows_runtime_preflight()
        print(json.dumps(result, ensure_ascii=True, indent=2))
        if result["decision"] == "block":
            if result.get("reason") == "unsupported_python_architecture":
                print("Unsupported Python architecture. Use CPython x86-64 (AMD64), not x86 or ARM64.")
            else:
                print("A verified prerequisite is incompatible. Review the diagnostic: " + MSVC_OFFICIAL_URL)
            return 2
        if result["decision"] == "warn":
            print("MSVC compatibility is unverified; central registry/System32 evidence is not definitive. "
                  "App-local dependencies may still work. Native backend check is required. "
                  "Official runtime: " + MSVC_OFFICIAL_URL)
        elif result["decision"] == "continue":
            print("MSVC registration and DLLs detected; compatibility remains unverified until native initialization.")
        return 0
    if args.install_msvc_runtime:
        from MSVC_Download import install_verified_runtime, should_offer_download
        native = native_backend_check(args.install_msvc_runtime)
        if native["status"] == "passed":
            result = {"status": "not_needed", "detail": "The native backend is already functional.", "installed": False}
        elif not should_offer_download(windows_runtime_preflight(), native):
            result = {"status": "not_offered",
                      "detail": "The diagnostics do not justify an automatic MSVC installation.",
                      "installed": False, "native": native}
        else:
            result = install_verified_runtime()
            result["native"] = native
            if result.get("status") == "installer_completed":
                post_install_native = native_backend_check(args.install_msvc_runtime)
                result["post_install_native"] = post_install_native
                if post_install_native.get("status") == "passed":
                    result["status"] = "installed_and_validated"
                    result["installed"] = True
                else:
                    result["status"] = "post_install_validation_failed"
                    result["installed"] = False
                    result["detail"] = "The installer finished, but the native backend failed post-install validation."
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0 if result["status"] in ("not_needed", "installed_and_validated") else 1
    if args.native_backend_check:
        result = native_backend_check(args.native_backend_check)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        if args.offer_msvc_download and result["status"] != "passed" and platform.system() == "Windows":
            from MSVC_Download import download_verified_runtime, should_offer_download
            if should_offer_download(windows_runtime_preflight(), result):
                print("Central MSVC evidence suggests a possible runtime issue, but the native failure cause is unverified.")
                print(json.dumps(download_verified_runtime(), ensure_ascii=True, indent=2))
            else:
                print("No MSVC download offered: the available evidence does not justify it.")
        # Download verification never changes the native check result.
        return 0 if result["status"] == "passed" else 1
    content = json.dumps(generate_report(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(content, encoding="utf-8")
        print(f"Diagnostic report saved to: {args.output}")
    else:
        sys.stdout.write(content)


if __name__ == "__main__":
    raise SystemExit(main())
