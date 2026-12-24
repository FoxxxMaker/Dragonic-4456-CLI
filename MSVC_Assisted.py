"""P0.2-B1: assisted MSVC installation workflow, simulation ONLY.

There is deliberately no real executor, download adapter, elevation, reboot,
registry writer, or production CLI entry point. The existing A-R2 download-only
flow is unchanged apart from shared bilingual consent. All external effects in
this module are injected simulations; only owned temporary fixture files are
written. Results never describe a real installation as completed.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import os
import shutil
from pathlib import Path
import stat
import tempfile
from typing import Callable

from MSVC_Download import (
    CHUNK_SIZE, DownloadError, EXPECTED_PUBLISHER, MAX_BYTES, OFFICIAL_URL,
    _validate_evidence, request_consent, should_offer_download,
)

# No executable name or path is exposed to the simulated installer. These are
# planning parameters only, not a runnable command. Passive shows progress;
# no automatic restart is permitted. B2 must independently implement the
# Windows execution boundary and handle locking before any real use.
_SIMULATED_ARGUMENTS = ("/install", "/passive", "/norestart")
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_WINDOWS = os.name == "nt"


@dataclass(frozen=True)
class SimulationPlan:
    sha256: str
    size: int
    publisher: str = EXPECTED_PUBLISHER
    arguments: tuple = _SIMULATED_ARGUMENTS
    requires_administrator_consent: bool = True
    restart_allowed: bool = False
    simulation_only: bool = True


@dataclass(frozen=True)
class SimulationServices:
    """Required explicit mock adapters; there are no real default adapters.

    The transfer callback writes a dummy fixture to the designated partial path.
    The signature callback returns mock R2 evidence. The exit simulator receives
    only immutable evidence/intent, never a path, file bytes, or file handle.
    Runtime/backend callbacks return simulated existing diagnostic snapshots.
    """
    transfer_fixture: Callable[[Path], int]
    signature_fixture: Callable[[Path], dict]
    simulate_exit: Callable[[SimulationPlan], int]
    runtime_fixture: Callable[[], dict]
    backend_fixture: Callable[[], dict]


@dataclass(frozen=True)
class _FileIdentity:
    device: int
    inode: int
    size: int
    mtime_ns: int
    ctime_ns: int
    birthtime_ns: int | None


@dataclass(frozen=True)
class _RetainedIdentity:
    by_path: _FileIdentity
    by_fd: _FileIdentity


def _check_non_reparse(info, *, directory=False):
    if (not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            or getattr(info, "st_file_attributes", 0) & _REPARSE_POINT
            or not info.st_ino or (not directory and info.st_nlink != 1)):
        raise DownloadError("Unsafe temporary file or directory identity (link, reparse point, or missing file ID).")


def _directory_identity(directory):
    info = directory.lstat()
    _check_non_reparse(info, directory=True)
    return info.st_dev, info.st_ino


@contextmanager
def _owned_fixture_directory():
    """Clean only the directory whose identity was created by this workflow.

    Unlike blind cleanup by pathname, a replaced directory is never removed
    deliberately. A same-user race between identity check and rmtree is still
    possible; no real binary is retained/launched by this phase.
    """
    folder = Path(tempfile.mkdtemp(prefix="dragonic-msvc-sim-"))
    directory_id = _directory_identity(folder)
    try:
        yield folder, directory_id
    finally:
        if _directory_identity(folder) != directory_id:
            raise DownloadError("Temporary directory identity changed; cleanup refused.")
        shutil.rmtree(folder)


def _identity(info):
    _check_non_reparse(info)
    return _FileIdentity(info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                         info.st_ctime_ns, getattr(info, "st_birthtime_ns", None))


def _bind_retained_identity(by_path, handle):
    by_fd = _identity(os.fstat(handle.fileno()))
    if _WINDOWS:
        # CPython 3.12/3.13 win32_xstat copies creation time to st_ctime,
        # while fstat can expose NTFS change time. Those are not comparable.
        # Keep BOTH original ctimes for same-API checks, and require matching
        # creation time, file ID, volume, byte length and last write time.
        def common(info):
            return (info.device, info.inode, info.size, info.mtime_ns, info.birthtime_ns)
        matches = by_path.birthtime_ns is not None and common(by_path) == common(by_fd)
    else:
        matches = by_path == by_fd
    if not matches:
        raise DownloadError("Temporary path and retained handle identity do not match.")
    return _RetainedIdentity(by_path, by_fd)


def _hash_open(handle, expected_size):
    handle.seek(0)
    digest = hashlib.sha256()
    size = 0
    while block := handle.read(CHUNK_SIZE):
        size += len(block)
        if size > expected_size or size > MAX_BYTES:
            raise DownloadError("Temporary file grew during hashing.")
        digest.update(block)
    if size != expected_size:
        raise DownloadError("Temporary file is incomplete or changed.")
    return digest.hexdigest()


def _assert_identity(path, handle, original, directory_id):
    if _directory_identity(path.parent) != directory_id:
        raise DownloadError("Temporary directory was replaced or modified.")
    if _identity(path.lstat()) != original.by_path:
        raise DownloadError("Temporary file path identity changed (lstat).")
    if _identity(os.fstat(handle.fileno())) != original.by_fd:
        raise DownloadError("Retained file handle identity changed (fstat).")


def _verify_retained(path, handle, original, directory_id, expected_hash, verify):
    """Check path/held-handle identity and exact bytes around R2 evidence.

    This reduces observable replacement races but is NOT a Windows file-share
    lock or proof against a same-user attacker swapping and restoring a file.
    No real launch follows these checks in B1.
    """
    _assert_identity(path, handle, original, directory_id)
    if _hash_open(handle, original.by_fd.size) != expected_hash:
        raise DownloadError("Temporary file hash changed before verification.")
    evidence = verify(path)
    _validate_evidence(evidence)
    _assert_identity(path, handle, original, directory_id)
    if _hash_open(handle, original.by_fd.size) != expected_hash:
        raise DownloadError("Temporary file hash changed during verification.")
    _assert_identity(path, handle, original, directory_id)
    return dict(evidence)


def _result(status, detail, **extra):
    # Actual effects are always false, including simulated exit code 0/1641.
    return dict(status=status, detail=detail, mode="simulation", installed=False,
                executed=False, restarted=False, real_execution_enabled=False,
                simulated_ready=False, **extra)


def _ready_result(status, detail, **extra):
    result = _result(status, detail, **extra)
    result["simulated_ready"] = True
    return result


def _normalize_exit(code):
    # A bootstrapper can return signed LONG/HRESULT_FROM_WIN32(MSI error) as
    # well as plain Win32 codes; never discard an arbitrary high word.
    if type(code) is not int or not -(1 << 31) <= code <= 0xffffffff:
        raise DownloadError("Missing or invalid simulated installer exit code.")
    unsigned = code & 0xffffffff
    if (unsigned & 0xffff0000) == 0x80070000 and (unsigned & 0xffff):
        return unsigned & 0xffff
    return unsigned


def _post_validate(services, code):
    runtime = services.runtime_fixture()
    backend = services.backend_fixture()
    # Preserve the existing P0.1 criterion: central detection is not a proof
    # of compatibility. Independently require actual backend probe success in
    # the simulated evidence. Unknown or contradictory states never claim ready.
    if not isinstance(runtime, dict) or not isinstance(backend, dict):
        raise DownloadError("Invalid simulated post-install diagnostic evidence.")
    registry = runtime.get("registry", {})
    dlls = runtime.get("dlls", {})
    expected_dlls = {"MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll", "VCOMP140.dll"}
    runtime_ok = (runtime.get("decision") == "continue" and runtime.get("reason") == "central_runtime_detected"
                  and isinstance(registry, dict) and registry.get("status") == "present"
                  and isinstance(dlls, dict) and set(dlls) == expected_dlls
                  and all(value == "available" for value in dlls.values()))
    backend_ok = backend.get("status") == "passed" and type(backend.get("gpu_offload")) is bool
    extra = dict(simulated_exit_code=code, simulated_runtime_detected=runtime_ok,
                 simulated_backend_functional=backend_ok)
    if not runtime_ok:
        return _result("simulated_runtime_unverified", "Central runtime evidence remains unverified; no success claimed.", **extra)
    if not backend_ok:
        return _result("simulated_backend_failed", "Native backend still fails or is inconclusive; no success claimed.", **extra)
    status = "simulated_existing_runtime_validated" if code == 1638 else "simulated_ready"
    return _ready_result(status, "Mock runtime and backend validation passed; no real installation occurred.", **extra)


def _interpret_exit(raw_code, services):
    code = _normalize_exit(raw_code)
    if code in (0, 1638):
        # 1638: another version is already installed, not proof of readiness.
        return _post_validate(services, code)
    details = {
        3010: ("simulated_restart_required", "Installation reports reboot required; defer validation until a manual restart."),
        1641: ("simulated_unexpected_restart", "Installer reports it initiated a restart despite /norestart; stop and investigate."),
        1603: ("simulated_fatal_error", "Fatal installation error; review diagnostics, no automatic retry."),
        1618: ("simulated_installer_busy", "Another installation is running; retry only after it finishes and new consent."),
        1223: ("simulated_uac_cancelled", "User cancelled elevation; no retry or privilege bypass."),
        1602: ("simulated_install_cancelled", "User cancelled the installer; no automatic retry."),
        740: ("simulated_elevation_required", "Administrator authorization is required; no elevation attempted."),
        5: ("simulated_access_denied", "Administrative access denied; no privilege bypass."),
    }
    status, detail = details.get(code, ("simulated_unknown_exit", "Unrecognized installer exit code; no success claimed."))
    return _result(status, detail, simulated_exit_code=code,
                   simulated_restart_required=code == 3010, simulated_restart_reported=code == 1641)


def simulate_assisted_install(preflight, native, *, services=None, confirm=input):
    """Run the B1 state machine with explicitly supplied *mock* services only.

    No services means a hard block before any consent, filesystem, or network
    access. No user-facing production entry point invokes this function. The
    existing installer still only offers A-R2 download/verification and stops.
    """
    if not isinstance(services, SimulationServices):
        return _result("execution_blocked", "B1 is simulation-only; real installation is disabled.")
    if (not isinstance(preflight, dict) or not isinstance(native, dict)
            or not isinstance(preflight.get("registry", {}), dict) or not isinstance(preflight.get("dlls", {}), dict)):
        return _result("not_offered", "Invalid initial diagnostic evidence.")
    if native.get("status") == "passed":
        return _result("not_needed", "Backend already functional; no intervention required.")
    if not should_offer_download(preflight, native):
        return _result("not_offered", "Existing diagnosis does not justify MSVC intervention.")
    print("SIMULATION ONLY / SOMENTE SIMULAÇÃO: Visual C++ Redistributable x64.")
    print("The existing diagnosis suggests a possible MSVC issue, not a confirmed cause of the backend failure.")
    print("Mock download from official source: " + OFFICIAL_URL + ". No network or real install in B1.")
    if not request_consent(confirm, "Authorize simulated download? / Autorizar download simulado? [s/sim/y/yes; n/não/no]: "):
        return _result("download_declined", "No simulated download authorized.")
    try:
        with _owned_fixture_directory() as (folder, directory_id):
            partial = folder / "runtime.part"
            size = services.transfer_fixture(partial)
            if type(size) is not int or not 0 < size <= MAX_BYTES:
                raise DownloadError("Invalid simulated download size evidence.")
            if _directory_identity(folder) != directory_id:
                raise DownloadError("Temporary directory changed during mock transfer.")
            original = _identity(partial.lstat())
            if original.size != size:
                raise DownloadError("Incomplete simulated download.")
            candidate = folder / "vc_redist.x64.exe"
            if candidate.exists() or candidate.is_symlink():
                raise DownloadError("Unexpected candidate already exists.")
            partial.rename(candidate)
            # Rename can change ctime on POSIX; establish the identity at
            # the final private name and compare file ID with the staged file.
            current = _identity(candidate.lstat())
            if (current.device, current.inode, current.size) != (original.device, original.inode, size):
                raise DownloadError("Mock candidate changed during staging.")
            flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
            descriptor = os.open(candidate, flags)
            try:
                handle = os.fdopen(descriptor, "rb")
            except BaseException:
                os.close(descriptor)
                raise
            with handle:
                retained = _bind_retained_identity(current, handle)
                _assert_identity(candidate, handle, retained, directory_id)
                digest = _hash_open(handle, size)
                first = _verify_retained(candidate, handle, retained, directory_id, digest, services.signature_fixture)
                print("Mock artifact verified. A real installation would modify system components and may require UAC.")
                print("This step only simulates installation with /norestart; no executable is launched.")
                if not request_consent(confirm, "Authorize simulated installation? / Autorizar instalação simulada? [s/sim/y/yes; n/não/no]: "):
                    result = _result("installation_declined", "Mock download verified; simulated installation declined.")
                else:
                    second = _verify_retained(candidate, handle, retained, directory_id, digest, services.signature_fixture)
                    if first["thumbprint"].casefold() != second["thumbprint"].casefold():
                        raise DownloadError("Mock signing certificate changed between verifications.")
                    # Last observable identity check on the retained handle.
                    # The simulated executor has NO path or bytes to execute.
                    _assert_identity(candidate, handle, retained, directory_id)
                    plan = SimulationPlan(sha256=digest, size=size)
                    try:
                        raw_code = services.simulate_exit(plan)
                    except OSError as error:
                        code = getattr(error, "winerror", None)
                        if code not in (5, 740, 1223):
                            raise
                        raw_code = code
                    result = _interpret_exit(raw_code, services)
        # Do not claim a successful simulation if the owned temp cleanup fails.
        return result
    except (RuntimeError, OSError, ValueError, TypeError, KeyboardInterrupt) as error:
        return _result("simulation_failed", f"Simulation or temporary cleanup failed: {error}")
