"""Consent-gated verification and optional installation of Microsoft's x64 runtime.

The default download helper is verification-only. The separate opt-in install
helper executes only the verified Microsoft installer through the Windows UAC
boundary and removes its private temporary directory afterward.
"""
import ctypes
import hashlib
import http.client
import json
import platform
import re
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

OFFICIAL_URL = "https://aka.ms/vc14/vc_redist.x64.exe"
# Exact hosts only; never allow arbitrary subdomains, mirrors or HTTP.
ALLOWED_HOSTS = frozenset(("aka.ms", "go.microsoft.com", "download.visualstudio.microsoft.com",
                           "download.microsoft.com", "download.visualstudio.com"))
MAX_BYTES = 64 * 1024 * 1024
MAX_REDIRECTS = 5
IO_TIMEOUT = 20
DOWNLOAD_TIMEOUT = 180
SIGNATURE_TIMEOUT = 90
CHUNK_SIZE = 64 * 1024
EXPECTED_PUBLISHER = "Microsoft Corporation"
MAX_HTTP_LINE = 8192
MAX_TRAILERS = 64 * 1024
MAX_WORKER_OUTPUT = 16 * 1024
WORKER_CLEANUP_TIMEOUT = 5


class DownloadError(RuntimeError):
    """A download or verification could not be safely completed."""


def _checked_url(url):
    if not isinstance(url, str) or not url or any(ord(c) <= 32 or ord(c) >= 127 or c == "\\" for c in url):
        raise DownloadError("Malformed download URL.")
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS
                or parsed.username is not None or parsed.password is not None
                or parsed.port not in (None, 443) or parsed.fragment
                or not parsed.path.startswith("/")
                or parsed.netloc.lower() not in (parsed.hostname, parsed.hostname + ":443")):
            raise DownloadError("Redirect rejected: only approved Microsoft HTTPS hosts are allowed.")
    except ValueError as error:
        raise DownloadError("Malformed download URL.") from error
    return parsed


def _chunk_line(stream):
    line = stream.readline(MAX_HTTP_LINE + 1)
    if len(line) > MAX_HTTP_LINE or not line.endswith(b"\r\n"):
        raise DownloadError("Incomplete or malformed chunk framing.")
    return line[:-2]


def _chunked_blocks(response):
    """Strict HTTP/1.1 framing: require a terminal zero chunk AND empty line.

    CPython 3.12/3.13 HTTPResponse exposes its buffered body as fp. Its
    default chunk decoder tolerates EOF in trailers and discards delimiters
    without checking CRLF, so validate those bytes explicitly here.
    """
    stream = response.fp
    if stream is None:
        raise DownloadError("Chunked response has no readable body.")
    total = 0
    while True:
        line = _chunk_line(stream)
        size_text, _, extensions = line.partition(b";")
        if not re.fullmatch(rb"[0-9A-Fa-f]{1,16}", size_text) or any(
                byte < 32 and byte != 9 or byte >= 127 for byte in extensions):
            raise DownloadError("Invalid chunk size or extension.")
        remaining = int(size_text, 16)
        if remaining == 0:
            trailer_bytes = 0
            while True:
                trailer = _chunk_line(stream)
                trailer_bytes += len(trailer) + 2
                if trailer_bytes > MAX_TRAILERS:
                    raise DownloadError("Chunk trailer size limit exceeded.")
                if not trailer:
                    return
                name, separator, value = trailer.partition(b":")
                if (not separator or not re.fullmatch(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+", name)
                        or name.lower() in (b"content-length", b"transfer-encoding", b"content-range", b"content-encoding", b"host")
                        or any(byte < 32 and byte != 9 or byte == 127 for byte in value)):
                    raise DownloadError("Invalid or forbidden chunk trailer.")
        if total + remaining > MAX_BYTES:
            raise DownloadError("Chunked download exceeded its allowed size.")
        total += remaining
        while remaining:
            block = stream.read(min(CHUNK_SIZE, remaining))
            if not block:
                raise DownloadError("Incomplete chunk body.")
            remaining -= len(block)
            yield block
        if stream.read(2) != b"\r\n":
            raise DownloadError("Missing chunk data delimiter.")


def _length_blocks(response):
    while block := response.read1(CHUNK_SIZE):
        yield block


def _transfer(destination):
    """Download to a new .part file, never follow an unchecked redirect."""
    url = OFFICIAL_URL
    visited = set()
    deadline = time.monotonic() + DOWNLOAD_TIMEOUT
    context = ssl.create_default_context()
    for redirect_count in range(MAX_REDIRECTS + 1):
        parsed = _checked_url(url)
        if url in visited or time.monotonic() >= deadline:
            raise DownloadError("Redirect loop or download deadline exceeded.")
        visited.add(url)
        target = parsed.path + ("?" + parsed.query if parsed.query else "")
        connection = http.client.HTTPSConnection(parsed.hostname, port=443,
                                                  timeout=IO_TIMEOUT, context=context)
        response = None
        try:
            connection.request("GET", target, headers={"Accept-Encoding": "identity", "User-Agent": "Dragonic-4456-CLI"})
            response = connection.getresponse()
            if response.headers.defects:
                raise DownloadError("Malformed HTTP response headers.")
            if response.status in (301, 302, 303, 307, 308):
                locations = response.headers.get_all("Location", [])
                if len(locations) != 1 or not locations[0] or redirect_count == MAX_REDIRECTS:
                    raise DownloadError("Missing, ambiguous or excessive redirects.")
                # Validate raw Location as well: urljoin can normalize controls.
                if any(ord(c) <= 32 or ord(c) >= 127 or c == "\\" for c in locations[0]):
                    raise DownloadError("Malformed redirect URL.")
                url = urljoin(url, locations[0])
                _checked_url(url)
                continue
            if response.status != 200:
                raise DownloadError(f"Unexpected HTTP status {response.status}; full file required.")
            if response.headers.get_all("Content-Range"):
                raise DownloadError("Partial responses are not accepted.")
            encodings = response.headers.get_all("Content-Encoding", [])
            if encodings and (len(encodings) != 1 or encodings[0].strip().lower() != "identity"):
                raise DownloadError("Encoded responses are not accepted.")
            lengths = response.headers.get_all("Content-Length", [])
            transfer = response.headers.get_all("Transfer-Encoding", [])
            if transfer:
                if (lengths or len(transfer) != 1 or transfer[0].strip().lower() != "chunked"
                        or response.version != 11):
                    raise DownloadError("Ambiguous or unsupported transfer framing.")
                expected = None
                blocks = _chunked_blocks(response)
            else:
                if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
                    raise DownloadError("Content-Length or complete chunked framing is required.")
                expected = int(lengths[0])
                if not 0 < expected <= MAX_BYTES:
                    raise DownloadError("Download size is empty or exceeds the 64 MiB limit.")
                blocks = _length_blocks(response)
            received = 0
            with destination.open("xb") as file:
                for block in blocks:
                    if time.monotonic() >= deadline:
                        raise DownloadError("Download deadline exceeded.")
                    received += len(block)
                    if received > MAX_BYTES or (expected is not None and received > expected):
                        raise DownloadError("Download exceeded its allowed size.")
                    if file.write(block) != len(block):
                        raise DownloadError("Incomplete write to temporary storage.")
                if received == 0 or (expected is not None and received != expected):
                    raise DownloadError("Incomplete or empty download.")
            if time.monotonic() >= deadline:
                raise DownloadError("Download deadline exceeded.")
            return received
        finally:
            try:
                if response is not None:
                    response.close()
            finally:
                connection.close()
    raise DownloadError("Too many redirects.")


# Windows Authenticode structures from wintrust.h. Explicit 32-bit DWORD/LONG
# widths keep the ABI layout testable even on LP64 Linux. Pointer-width fields
# follow ctypes' native alignment. No DLL is loaded at import time.
_DWORD = ctypes.c_uint32
_PTR = ctypes.c_void_p


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", _DWORD), ("Data2", ctypes.c_uint16), ("Data3", ctypes.c_uint16),
                ("Data4", ctypes.c_ubyte * 8)]


class _WINTRUST_FILE_INFO(ctypes.Structure):
    _fields_ = [("cbStruct", _DWORD), ("pcwszFilePath", ctypes.c_wchar_p), ("hFile", _PTR),
                ("pgKnownSubject", ctypes.POINTER(_GUID))]


class _WINTRUST_SIGNATURE_SETTINGS(ctypes.Structure):
    _fields_ = [("cbStruct", _DWORD), ("dwIndex", _DWORD), ("dwFlags", _DWORD),
                ("cSecondarySigs", _DWORD), ("dwVerifiedSigIndex", _DWORD), ("pCryptoPolicy", _PTR)]


class _WINTRUST_DATA(ctypes.Structure):
    _fields_ = [("cbStruct", _DWORD), ("pPolicyCallbackData", _PTR), ("pSIPClientData", _PTR),
                ("dwUIChoice", _DWORD), ("fdwRevocationChecks", _DWORD), ("dwUnionChoice", _DWORD),
                ("pFile", ctypes.POINTER(_WINTRUST_FILE_INFO)), ("dwStateAction", _DWORD),
                ("hWVTStateData", _PTR), ("pwszURLReference", ctypes.c_wchar_p), ("dwProvFlags", _DWORD),
                ("dwUIContext", _DWORD), ("pSignatureSettings", ctypes.POINTER(_WINTRUST_SIGNATURE_SETTINGS))]


class _CRYPT_PROVIDER_DATA_PREFIX(ctypes.Structure):
    # Documented leading fields through pasSigners; read only while the
    # WinVerifyTrust state is open. HCRYPTPROV is pointer-width on Windows.
    _fields_ = [("cbStruct", _DWORD), ("pWintrustData", _PTR), ("fOpenedFile", ctypes.c_int32),
                ("hWndParent", _PTR), ("pgActionID", _PTR), ("hProv", _PTR), ("dwError", _DWORD),
                ("dwRegSecuritySettings", _DWORD), ("dwRegPolicySettings", _DWORD), ("psPfns", _PTR),
                ("cdwTrustStepErrors", _DWORD), ("padwTrustStepErrors", _PTR), ("chStores", _DWORD),
                ("pahStores", _PTR), ("dwEncoding", _DWORD), ("hMsg", _PTR), ("csSigners", _DWORD),
                ("pasSigners", _PTR)]


class _CRYPT_PROVIDER_SGNR_PREFIX(ctypes.Structure):
    _fields_ = [("cbStruct", _DWORD), ("sftVerifyAsOf", _DWORD * 2), ("csCertChain", _DWORD),
                ("pasCertChain", _PTR), ("dwSignerType", _DWORD), ("psSigner", _PTR), ("dwError", _DWORD)]


class _CRYPT_PROVIDER_CERT_PREFIX(ctypes.Structure):
    # Only the documented leading members are accessed, never passed as a new
    # provider struct or used for array indexing.
    _fields_ = [("cbStruct", _DWORD), ("pCert", _PTR)]


class _CERT_CONTEXT_PREFIX(ctypes.Structure):
    _fields_ = [("dwCertEncodingType", _DWORD), ("pbCertEncoded", _PTR), ("cbCertEncoded", _DWORD)]


_WTD_UI_NONE = 2
_WTD_REVOKE_WHOLECHAIN = 1
_WTD_CHOICE_FILE = 1
_WTD_STATEACTION_VERIFY = 1
_WTD_STATEACTION_CLOSE = 2
_WTD_REVOCATION_CHECK_CHAIN_EXCLUDE_ROOT = 0x80
_WTD_DISABLE_MD2_MD4 = 0x2000
# Do not set WTD_LIFETIME_SIGNING_FLAG: a *trusted* Authenticode timestamp
# permits validation after the signing certificate expires. The native trust
# provider validates the timestamp/countersignature, not an arbitrary date.
_WTD_MOTW = 0x4000
_WSS_VERIFY_SPECIFIC = 0x1
_WSS_GET_SECONDARY_SIG_COUNT = 0x2
_SIGNATURE_OUTPUT_UNSET = 0xffffffff
_SGNR_TYPE_TIMESTAMP = 0x10
_CERT_NAME_SIMPLE_DISPLAY_TYPE = 4
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x800

# ShellExecuteEx with the ``runas`` verb lets the official redistributable
# request UAC only when Windows requires it.  The installer path is passed as
# a typed API argument; no shell command or interpolated script is used.
_SEE_MASK_NOCLOSEPROCESS = 0x00000040
_SW_SHOWNORMAL = 1
_WAIT_OBJECT_0 = 0x00000000
_WAIT_TIMEOUT = 0x00000102
_INSTALLER_TIMEOUT_MS = 10 * 60 * 1000


class _SHELLEXECUTEINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("fMask", ctypes.c_uint32),
        ("hwnd", _PTR),
        ("lpVerb", ctypes.c_wchar_p),
        ("lpFile", ctypes.c_wchar_p),
        ("lpParameters", ctypes.c_wchar_p),
        ("lpDirectory", ctypes.c_wchar_p),
        ("nShow", ctypes.c_int),
        ("hInstApp", _PTR),
        ("lpIDList", _PTR),
        ("lpClass", ctypes.c_wchar_p),
        ("hkeyClass", _PTR),
        ("dwHotKey", ctypes.c_uint32),
        ("hIcon", _PTR),
        ("hProcess", _PTR),
    ]


def _supported_windows_process():
    return (platform.system() == "Windows" and struct.calcsize("P") == 8
            and platform.machine().lower() in ("amd64", "x86_64"))


def _signature_api():
    # Avoid PowerShell, PATH, PSModulePath, WOW64 redirection and shell encoding
    # entirely. The installer still runs in PowerShell 5.1; this child only
    # loads OS DLLs for the same supported x64 Python architecture.
    if not _supported_windows_process():
        raise DownloadError("Authenticode verification requires Windows x86-64 Python.")
    wintrust = ctypes.WinDLL("wintrust.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
    crypt32 = ctypes.WinDLL("crypt32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
    verify = wintrust.WinVerifyTrust
    verify.argtypes = [_PTR, ctypes.POINTER(_GUID), ctypes.POINTER(_WINTRUST_DATA)]
    verify.restype = ctypes.c_int32  # LONG, only exact zero is success
    provider = wintrust.WTHelperProvDataFromStateData
    provider.argtypes = [_PTR]
    provider.restype = _PTR
    signer = wintrust.WTHelperGetProvSignerFromChain
    signer.argtypes = [_PTR, _DWORD, ctypes.c_int32, _DWORD]
    signer.restype = _PTR
    certificate = wintrust.WTHelperGetProvCertFromChain
    certificate.argtypes = [_PTR, _DWORD]
    certificate.restype = ctypes.POINTER(_CRYPT_PROVIDER_CERT_PREFIX)
    name = crypt32.CertGetNameStringW
    name.argtypes = [_PTR, _DWORD, _DWORD, _PTR, ctypes.c_wchar_p, _DWORD]
    name.restype = _DWORD
    return verify, provider, signer, certificate, name


def _native_signature(path):
    """Verify embedded PE signature, chain, revocation and timestamp in one policy.

    Take the publisher from the certificate of the very signer returned by
    WinVerifyTrust's provider state, not an independently selected signature.
    """
    verify, provider, signer, certificate, name = _signature_api()
    action = _GUID(0x00AAC56B, 0xCD44, 0x11D0, (ctypes.c_ubyte * 8)(0x8C, 0xC2, 0, 0xC0, 0x4F, 0xC2, 0x95, 0xEE))
    file_info = _WINTRUST_FILE_INFO()
    file_info.cbStruct = ctypes.sizeof(file_info)
    file_info.pcwszFilePath = str(path.resolve(strict=True))
    data = _WINTRUST_DATA()
    data.cbStruct = ctypes.sizeof(data)
    data.dwUIChoice = _WTD_UI_NONE
    data.fdwRevocationChecks = _WTD_REVOKE_WHOLECHAIN
    data.dwUnionChoice = _WTD_CHOICE_FILE
    data.pFile = ctypes.pointer(file_info)
    data.dwStateAction = _WTD_STATEACTION_VERIFY
    # Ask for primary verification AND the count, as in Microsoft's
    # VerifyEmbeddedSignatures sample. Use explicit sentinels so an output
    # that Windows does not populate cannot masquerade as an observed zero.
    settings = _WINTRUST_SIGNATURE_SETTINGS()
    settings.cbStruct = ctypes.sizeof(settings)
    settings.dwIndex = 0
    settings.dwFlags = _WSS_VERIFY_SPECIFIC | _WSS_GET_SECONDARY_SIG_COUNT
    settings.cSecondarySigs = _SIGNATURE_OUTPUT_UNSET
    settings.dwVerifiedSigIndex = _SIGNATURE_OUTPUT_UNSET
    data.pSignatureSettings = ctypes.pointer(settings)
    data.dwProvFlags = _WTD_REVOCATION_CHECK_CHAIN_EXCLUDE_ROOT | _WTD_DISABLE_MD2_MD4 | _WTD_MOTW
    no_window = _PTR(-1)
    try:
        status = verify(no_window, ctypes.byref(action), ctypes.byref(data))
        if status != 0:
            raise DownloadError(f"Authenticode trust check failed (0x{status & 0xffffffff:08X}).")
        # WinVerifyTrust's exact zero is the trust verdict. The index is a
        # separate output. If it was not written, accept only independently
        # established uniqueness (zero secondary signatures AND one provider
        # signer). Never overwrite a conflicting output or assume zero.
        reported_index = settings.dwVerifiedSigIndex
        secondary_count = settings.cSecondarySigs
        index_detail = (f"WinVerifyTrust=0x00000000, requested=0, reported=0x{reported_index:08X}, "
                        f"secondary_count=0x{secondary_count:08X}")
        if reported_index not in (0, _SIGNATURE_OUTPUT_UNSET):
            raise DownloadError(f"Windows reported a different embedded signature index ({index_detail}).")
        if reported_index == _SIGNATURE_OUTPUT_UNSET and secondary_count != 0:
            raise DownloadError(f"Windows did not confirm the selected embedded signature index ({index_detail}); "
                                "a single signature could not be established.")
        if not data.hWVTStateData:
            raise DownloadError("Missing Authenticode provider state.")
        state = provider(data.hWVTStateData)
        if not state:
            raise DownloadError("Missing Authenticode provider data.")
        provider_info = ctypes.cast(state, ctypes.POINTER(_CRYPT_PROVIDER_DATA_PREFIX)).contents
        if (provider_info.cbStruct < ctypes.sizeof(_CRYPT_PROVIDER_DATA_PREFIX)
                or provider_info.csSigners != 1 or not provider_info.pasSigners):
            raise DownloadError(f"Ambiguous or missing Authenticode signer state ({index_detail}).")
        primary = signer(state, 0, 0, 0)
        if not primary or primary != provider_info.pasSigners:
            raise DownloadError("Missing or inconsistent Authenticode provider signer.")
        signer_info = ctypes.cast(primary, ctypes.POINTER(_CRYPT_PROVIDER_SGNR_PREFIX)).contents
        if (signer_info.cbStruct < ctypes.sizeof(_CRYPT_PROVIDER_SGNR_PREFIX)
                or signer_info.dwError != 0 or not signer_info.csCertChain or not signer_info.pasCertChain
                or signer_info.dwSignerType & _SGNR_TYPE_TIMESTAMP):
            raise DownloadError("Authenticode provider signer or certificate chain is not verified.")
        leaf = certificate(primary, 0)
        if (not leaf or ctypes.addressof(leaf.contents) != signer_info.pasCertChain
                or leaf.contents.cbStruct < ctypes.sizeof(_CRYPT_PROVIDER_CERT_PREFIX) or not leaf.contents.pCert):
            raise DownloadError("Missing verified signing certificate.")
        cert = leaf.contents.pCert
        count = name(cert, _CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, None, None, 0)
        if not 1 < count <= 1024:
            raise DownloadError("Missing or invalid signer publisher name.")
        buffer = ctypes.create_unicode_buffer(count)
        if name(cert, _CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, None, buffer, count) != count:
            raise DownloadError("Cannot obtain the verified signing publisher.")
        publisher = buffer.value
        if publisher != EXPECTED_PUBLISHER:
            raise DownloadError("Unexpected signing publisher; Microsoft Corporation required.")
        context = ctypes.cast(cert, ctypes.POINTER(_CERT_CONTEXT_PREFIX)).contents
        if not context.pbCertEncoded or not 0 < context.cbCertEncoded <= 1024 * 1024:
            raise DownloadError("Invalid signing certificate data.")
        der = ctypes.string_at(context.pbCertEncoded, context.cbCertEncoded)
        # SHA-1 is only the conventional certificate thumbprint for audit,
        # never a trust criterion. The package's separate SHA-256 remains.
        return {"status": "Valid", "type": "Authenticode", "publisher": publisher,
                "thumbprint": hashlib.sha1(der, usedforsecurity=False).hexdigest().upper(),
                "chain_valid": True, "trust_policy": "WinVerifyTrust/Authenticode",
                "signature_requested_index": 0,
                "signature_index": None if reported_index == _SIGNATURE_OUTPUT_UNSET else reported_index,
                "secondary_signature_count": None if secondary_count == _SIGNATURE_OUTPUT_UNSET else secondary_count,
                "provider_signer_count": provider_info.csSigners,
                "signature_index_evidence": "single_signature" if reported_index == _SIGNATURE_OUTPUT_UNSET else "reported"}
    finally:
        # Explicitly release verification state even when verification fails.
        data.dwStateAction = _WTD_STATEACTION_CLOSE
        if verify(no_window, ctypes.byref(action), ctypes.byref(data)) != 0:
            raise DownloadError("Windows could not release Authenticode verification state.")


# A subprocess instead of multiprocessing.spawn avoids re-importing arbitrary
# __main__ (including interactive callers), pickle/pipe protocol and unbounded
# process.join() in cleanup. The parent explicitly kills/reaps a timed-out
# or interrupted child before deleting its directory. No shell is used.
_WORKER_CODE = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location('dragonic_msvc_worker', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
raise SystemExit(module._worker_main(sys.argv[2], sys.argv[3]))
"""


def _worker_main(operation, destination):
    try:
        if operation == "transfer":
            evidence = _transfer(Path(destination))
        elif operation == "signature":
            evidence = _native_signature(Path(destination))
        else:
            raise DownloadError("Unknown worker operation.")
        print(json.dumps({"ok": True, "result": evidence}, ensure_ascii=True))
        return 0
    except (DownloadError, OSError, http.client.HTTPException, ValueError, AttributeError) as error:
        print(json.dumps({"ok": False, "detail": f"{type(error).__name__}: {error}"[:500]}, ensure_ascii=True))
        return 1


def _capture_worker(command, timeout):
    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=False, shell=False)
    try:
        try:
            stdout, _ = process.communicate(timeout=timeout)
            if process.returncode is None:
                raise DownloadError("Worker did not exit after returning output.")
            if len(stdout) > MAX_WORKER_OUTPUT:
                raise DownloadError("Worker evidence output limit exceeded.")
            return process.returncode, stdout.decode("utf-8", errors="strict")
        except BaseException:
            # Includes KeyboardInterrupt. Do not treat any prior stdout as
            # success; wait for process death before cleaning its files.
            try:
                if process.poll() is None:
                    process.kill()
                process.wait(timeout=WORKER_CLEANUP_TIMEOUT)
                # On Windows communicate uses reader threads; drain them after
                # the killed process has exited so pipes can be closed safely.
                process.communicate(timeout=WORKER_CLEANUP_TIMEOUT)
            except (OSError, subprocess.TimeoutExpired) as error:
                raise DownloadError("Worker termination or output cleanup could not be confirmed.") from error
            raise
    finally:
        # Never close a pipe while a still-running child's reader owns it.
        # A failure to terminate remains a failure, not a verified download.
        if process.poll() is not None:
            try:
                if process.stdout is not None:
                    process.stdout.close()
            finally:
                if process.stderr is not None:
                    process.stderr.close()


def _run_worker(operation, destination, timeout):
    command = [sys.executable, "-I", "-c", _WORKER_CODE, str(Path(__file__).resolve()), operation, str(destination)]
    try:
        returncode, stdout = _capture_worker(command, timeout)
    except subprocess.TimeoutExpired as error:
        raise DownloadError(f"{operation} worker timed out ({timeout} seconds).") from error
    except (OSError, ValueError) as error:
        raise DownloadError(f"Could not run {operation} worker.") from error
    if not isinstance(stdout, str) or len(stdout) > MAX_WORKER_OUTPUT:
        raise DownloadError("Missing or excessive worker evidence output.")
    try:
        evidence = json.loads(stdout)
    except (ValueError, TypeError) as error:
        raise DownloadError("Worker failed without valid evidence.") from error
    if not isinstance(evidence, dict):
        raise DownloadError("Invalid worker protocol.")
    if type(returncode) is not int or returncode != 0 or evidence.get("ok") is not True or "result" not in evidence:
        detail = evidence.get("detail", "no successful evidence")
        raise DownloadError(f"{operation} worker failed: {str(detail)[:500]}")
    return evidence["result"]

def _bounded_transfer(destination):
    evidence = _run_worker("transfer", destination, DOWNLOAD_TIMEOUT)
    if type(evidence) is not int or not 0 < evidence <= MAX_BYTES:
        raise DownloadError("Invalid download size evidence.")
    return evidence


def _signature_evidence(path):
    evidence = _run_worker("signature", path, SIGNATURE_TIMEOUT)
    if not isinstance(evidence, dict):
        raise DownloadError("Invalid Authenticode evidence.")
    return evidence


def _validate_evidence(evidence):
    if not isinstance(evidence, dict):
        raise DownloadError("Invalid Authenticode evidence.")
    if evidence.get("status") != "Valid" or evidence.get("type") != "Authenticode":
        raise DownloadError("Missing, invalid or non-embedded Authenticode signature.")
    if evidence.get("publisher") != EXPECTED_PUBLISHER:
        raise DownloadError("Unexpected signing publisher; Microsoft Corporation required.")
    if evidence.get("chain_valid") is not True or evidence.get("trust_policy") != "WinVerifyTrust/Authenticode":
        raise DownloadError("Signer certificate chain or revocation could not be verified.")
    if (type(evidence.get("signature_requested_index")) is not int or evidence["signature_requested_index"] != 0
            or type(evidence.get("provider_signer_count")) is not int or evidence["provider_signer_count"] != 1
            or "signature_index" not in evidence or "secondary_signature_count" not in evidence):
        raise DownloadError("Missing verified signature selection evidence.")
    index = evidence["signature_index"]
    count = evidence["secondary_signature_count"]
    if count is not None and (type(count) is not int or not 0 <= count < _SIGNATURE_OUTPUT_UNSET):
        raise DownloadError("Invalid secondary signature count evidence.")
    mode = evidence.get("signature_index_evidence")
    if not ((type(index) is int and index == 0 and mode == "reported")
            or (index is None and type(count) is int and count == 0 and mode == "single_signature")):
        raise DownloadError("Verified embedded signature index is missing or unexpected.")
    thumbprint = evidence.get("thumbprint")
    if not isinstance(thumbprint, str) or not re.fullmatch(r"[0-9A-Fa-f]{40}", thumbprint):
        raise DownloadError("Missing or invalid signing certificate thumbprint.")


def _file_sha256(path, expected):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as file:
        while block := file.read(CHUNK_SIZE):
            size += len(block)
            if size > expected or size > MAX_BYTES:
                raise DownloadError("Temporary file size changed.")
            digest.update(block)
    if size != expected:
        raise DownloadError("Temporary file is incomplete.")
    return digest.hexdigest()


def _revalidate_verified_installer(path, expected_size, expected_digest, original_evidence):
    """Recheck the exact verified artifact immediately before execution."""
    if not isinstance(path, Path) or not path.is_file() or path.is_symlink():
        raise DownloadError("Verified MSVC installer is missing or unsafe.")
    if _file_sha256(path, expected_size) != expected_digest:
        raise DownloadError("Verified installer changed after confirmation.")
    current_evidence = _signature_evidence(path)
    _validate_evidence(current_evidence)
    if (current_evidence.get("publisher") != original_evidence.get("publisher")
            or current_evidence.get("thumbprint") != original_evidence.get("thumbprint")):
        raise DownloadError("Verified installer signer changed after confirmation.")
    if _file_sha256(path, expected_size) != expected_digest:
        raise DownloadError("Verified installer changed during revalidation.")
    return current_evidence


def request_consent(confirm, prompt):
    """Only an explicit affirmative token authorizes the operation at hand."""
    try:
        answer = confirm(prompt)
    except (EOFError, KeyboardInterrupt, OSError):
        return False
    if not isinstance(answer, str):
        return False
    return answer.strip().casefold() in {"s", "sim", "y", "yes"}


def download_verified_runtime(*, confirm=input):
    """Ask explicit consent, verify a fresh download and remove it.

    Returns structured evidence, never an executable path. No pinned digest
    exists for Microsoft's mutable aka.ms URL; the local hash is audit data.
    """
    if platform.system() != "Windows":
        return {"status": "not_applicable", "detail": "MSVC download is Windows-only."}
    if not _supported_windows_process():
        return {"status": "failed", "detail": "MSVC download requires Windows x86-64 Python.", "installed": False}
    print("Optional download: Microsoft Visual C++ Redistributable x64 (native C++ runtime).")
    print("Official source: " + OFFICIAL_URL)
    print("Download and verify only; no installation, execution or elevation. The temporary file will be removed.")
    if not request_consent(confirm, "Authorize this download? / Autorizar download? [s/sim/y/yes; n/não/no]: "):
        return {"status": "cancelled", "detail": "No download authorized."}
    try:
        with tempfile.TemporaryDirectory(prefix="dragonic-msvc-") as directory:
            partial = Path(directory) / "runtime.part"
            size = _bounded_transfer(partial)
            digest = _file_sha256(partial, size)
            # An exe suffix lets Windows recognize the PE signature. The file
            # is never executed or returned, even after successful validation.
            candidate = partial.with_name("vc_redist.x64.exe")
            partial.rename(candidate)
            evidence = _signature_evidence(candidate)
            _validate_evidence(evidence)
            if _file_sha256(candidate, size) != digest:
                raise DownloadError("Temporary file changed during signature verification.")
            result = {"status": "verified", "source": OFFICIAL_URL, "bytes": size,
                      "sha256": digest, "signature": evidence, "installed": False}
        # Only report success after temporary cleanup has also succeeded.
        return result
    except (DownloadError, OSError, ValueError, KeyboardInterrupt) as error:
        return {"status": "failed", "detail": f"Download/verification/temporary cleanup failed: {error}", "installed": False}


def _run_elevated_runtime_installer(path):
    """Run a verified Microsoft installer through the Windows UAC boundary."""
    if not _supported_windows_process():
        raise DownloadError("MSVC installation requires Windows x86-64 Python.")
    if not isinstance(path, Path) or not path.is_file() or path.is_symlink():
        raise DownloadError("Verified MSVC installer is missing or unsafe.")
    shell32 = ctypes.WinDLL("shell32.dll", use_last_error=True, winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
    kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True, winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
    execute = shell32.ShellExecuteExW
    execute.argtypes = [ctypes.POINTER(_SHELLEXECUTEINFO)]
    execute.restype = ctypes.c_bool
    wait = kernel32.WaitForSingleObject
    wait.argtypes = [_PTR, ctypes.c_uint32]
    wait.restype = ctypes.c_uint32
    get_exit_code = kernel32.GetExitCodeProcess
    get_exit_code.argtypes = [_PTR, ctypes.POINTER(ctypes.c_uint32)]
    get_exit_code.restype = ctypes.c_bool
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [_PTR]
    close_handle.restype = ctypes.c_bool

    info = _SHELLEXECUTEINFO()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = _SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = str(path.resolve(strict=True))
    info.lpParameters = "/install /passive /norestart"
    info.lpDirectory = str(path.parent.resolve(strict=True))
    info.nShow = _SW_SHOWNORMAL
    if not execute(ctypes.byref(info)):
        error = ctypes.get_last_error()
        if error in (5, 1223, 740):
            return error
        raise DownloadError(f"Could not start the Microsoft installer (WinError {error}).")
    if not info.hProcess:
        raise DownloadError("Microsoft installer did not return a process handle.")
    try:
        state = wait(info.hProcess, _INSTALLER_TIMEOUT_MS)
        if state == _WAIT_TIMEOUT:
            raise DownloadError("Microsoft installer timed out; no automatic retry was attempted.")
        if state != _WAIT_OBJECT_0:
            raise DownloadError(f"Could not wait for the Microsoft installer (code 0x{state:08X}).")
        exit_code = ctypes.c_uint32()
        if not get_exit_code(info.hProcess, ctypes.byref(exit_code)):
            error = ctypes.get_last_error()
            raise DownloadError(f"Could not read the Microsoft installer exit code (WinError {error}).")
        return int(exit_code.value)
    finally:
        if not close_handle(info.hProcess):
            raise DownloadError("Could not close the Microsoft installer process handle.")


def install_verified_runtime(*, confirm=input):
    """Download, verify and interactively install the official x64 runtime.

    This is deliberately separate from ``download_verified_runtime``: callers
    must opt into a real system change, and the user confirms both the download
    and the UAC-backed installation. The temporary executable is removed after
    the installer exits, regardless of its result.
    """
    if platform.system() != "Windows":
        return {"status": "not_applicable", "detail": "MSVC installation is Windows-only.", "installed": False}
    if not _supported_windows_process():
        return {"status": "failed", "detail": "MSVC installation requires Windows x86-64 Python.", "installed": False}
    print("Microsoft Visual C++ Redistributable x64 is required by the native backend.")
    print("Official source: " + OFFICIAL_URL)
    print("The download is signature-checked; Windows may show a UAC prompt for installation.")
    if not request_consent(confirm, "Authorize download and installation? / Autorizar download e instalação? [s/sim/y/yes; n/não/no]: "):
        return {"status": "cancelled", "detail": "Installation was not authorized.", "installed": False}
    try:
        with tempfile.TemporaryDirectory(prefix="dragonic-msvc-") as directory:
            partial = Path(directory) / "runtime.part"
            size = _bounded_transfer(partial)
            digest = _file_sha256(partial, size)
            candidate = partial.with_name("vc_redist.x64.exe")
            partial.rename(candidate)
            evidence = _signature_evidence(candidate)
            _validate_evidence(evidence)
            if _file_sha256(candidate, size) != digest:
                raise DownloadError("Verified installer changed before execution.")
            print("Microsoft installer downloaded and Authenticode-verified.")
            if not request_consent(confirm, "Start the Microsoft installer with UAC? / Iniciar o instalador da Microsoft com UAC? [s/sim/y/yes; n/não/no]: "):
                return {"status": "cancelled", "detail": "Installation was not authorized.", "installed": False}
            _revalidate_verified_installer(candidate, size, digest, evidence)
            exit_code = _run_elevated_runtime_installer(candidate)
            if exit_code in (0, 1638):
                return {"status": "installer_completed", "source": OFFICIAL_URL,
                        "installer_exit_code": exit_code, "installed": False,
                        "validation_required": True}
            if exit_code == 3010:
                return {"status": "restart_required", "source": OFFICIAL_URL,
                        "installer_exit_code": exit_code, "installed": False}
            if exit_code in (5, 740, 1223):
                return {"status": "installation_not_authorized", "source": OFFICIAL_URL,
                        "installer_exit_code": exit_code, "installed": False}
            return {"status": "installer_failed", "source": OFFICIAL_URL,
                    "installer_exit_code": exit_code, "installed": False}
    except (DownloadError, OSError, ValueError, KeyboardInterrupt) as error:
        return {"status": "failed", "detail": f"Download/verification/installation failed: {error}", "installed": False}


def should_offer_download(preflight, native):
    """Offer only for an actual native-process failure plus central MSVC evidence.

    The combination is a troubleshooting lead, not proof of the cause.
    Known architecture blockers, probe/protocol failures, timeouts, GPU
    mismatch, unknown registry evidence, and a functional backend never offer.
    """
    return (preflight.get("decision") == "warn"
            and preflight.get("reason") == "central_runtime_unverified"
            and preflight.get("registry", {}).get("status") in ("absent", "incompatible", "potentially_incompatible")
            and bool(preflight.get("dlls"))
            and any(value != "available" for value in preflight["dlls"].values())
            and native.get("status") == "failed"
            and native.get("failure_kind") == "native_process"
            and native.get("gpu_offload") is None)
