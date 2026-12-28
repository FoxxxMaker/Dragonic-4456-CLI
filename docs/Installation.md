# Installation

[Windows setup](Windows-Experimental.en-US.md) · [Português (Brasil)](pt-BR.md#instalação)

## Linux CPU requirements

- Linux on x86-64, with the CPU backend (`n_gpu_layers=0`). The local test machine is Fedora x86-64; other distributions require validation and compatible binary wheels.
- Python **3.12 or 3.13**, with the `venv` module and pip available. Python 3.14 and newer are outside the Beta support range.
- Internet access during the standard installation and model download. Once installed, local inference and the built-in MCP-style tools work offline.
- Sufficient available RAM and storage for the model, Python environment, KV cache, and working buffers. There is no universal minimum for every GGUF. For initial testing, start with a compact quantized model and 8 GiB of RAM or more if available; close other memory-heavy applications and watch the pre-load estimate.

## Fresh Linux installation

Clone the repository or extract the release ZIP. From the directory containing `Main.py`, run:

```bash
./run_linux
```

If the ZIP extractor drops executable permissions, use `bash run_linux`. The launcher runs the CPU installer when `.venv/bin/python` is missing. To use Vulkan or CUDA, run `bash install_linux.sh --backend vulkan` or `PYTHON=python3.12 bash install_linux.sh --backend cuda` before the first launch.

The installer tries `python3.13`, `python3.12`, then an eligible `python3`. To select an interpreter explicitly:

```bash
PYTHON=python3.12 bash install_linux.sh
# or
PYTHON=python3.13 bash install_linux.sh
```

It creates `.venv`, updates pip and installs pinned dependencies using `--only-binary=:all:` and the llama-cpp-python CPU wheel index. It checks `pip check`, imports the dependencies, and initializes the native backend. No local C++ build is attempted. If the required binary wheel is unavailable, installation fails rather than silently compiling.

Place a GGUF file in `Models/`. You can start Dragonic from any directory using the path to `run_linux`. It uses the project's virtual environment automatically.

## Linux clean-install verification

From a source checkout or extracted package, run `PYTHON=python3.12 bash tests/linux_clean_install.sh` and repeat with `python3.13`. The script creates a ZIP, extracts it into a temporary folder, runs the actual installer, verifies dependency consistency, compiles modules, runs unit tests, exports diagnostics, and starts/exits the CLI. It does not require a GGUF or prove every model can run. See [validation status](Beta.md).

## Linux troubleshooting

- **Incompatible Python:** install 3.12 or 3.13. Use `PYTHON` to specify the interpreter; don't change the distribution's system Python. If the existing `.venv` has an incompatible version, rename only `.venv` to preserve it and reinstall. Do not delete `Models/`, `Config.json`, or backups.
- **Missing package / `No matching distribution found`:** use the installer rather than a bare `pip install -r requirements.txt`. Confirm network access, supported Python and architecture. If no binary wheel exists, report it; do not assume compilation is safe or supported by this Beta.
- **Native backend initialization fails:** capture the exact error and diagnosis; do not consider a successful Python import alone a pass.
- **No model listed:** use a valid `.gguf` file directly inside `Models/` and check read permissions.
- **Out of memory or very slow inference:** use a smaller quantization/model, reduce `n_ctx`, close other applications and keep GPU layers at 0. Cancel when the resource warning indicates a risk. A preliminary estimate cannot prevent every OOM or system failure.
- **Incomplete answers:** increase `max_tokens` only if context and available memory permit. Reserve room for the system prompt, history, tool schemas and output.

## Windows 10/11 x64 — v4.1.0-WindowsExperimental BETA

[Windows guide (EN)](Windows-Experimental.en-US.md) · [Guia do Windows (PT-BR)](Windows-Experimental.pt-BR.md)

> [!WARNING]
> **Older PCs, including motherboards with the Intel H61 chipset, may have driver compatibility issues.** Check the motherboard and GPU manufacturers’ support pages for drivers that match your exact hardware and Windows version. Start with CPU mode (`n_gpu_layers=0`). If Vulkan or CUDA fails, retry with the CPU installer. Compatibility varies by system.

Extract the ZIP into a writable folder rather than Program Files, then double-click `Instalar_Dragonic_Windows.cmd`. Windows currently requires Python 3.12 x64. An existing compatible interpreter or `.venv` is reused. Otherwise, the installer asks before downloading CPython 3.12.10 from python.org, verifies its Windows Authenticode signature and publisher, and installs it for the current user without changing PATH or installing the launcher. This normally does not require administrator privileges. If declined or unsuccessful, install [Python 3.12 x64 manually](https://www.python.org/downloads/release/python-31210/) and retry. After validation, start Dragonic with `Abrir_Dragonic_Windows.cmd`.

If you prefer PowerShell, from the project folder run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -InstallMSVCRedist
```

The `-InstallMSVCRedist` option is opt-in. If the native backend cannot load, the installer asks before downloading and before running the official Microsoft x64 Visual C++ Redistributable through UAC. It verifies the embedded Microsoft Authenticode signature and retries `llama.dll`; canceling UAC or a failed post-install probe leaves the environment in place and reports the manual Microsoft URL.

Before installing Python dependencies, the installer performs a read-only Visual C++ v14 x64 runtime check. It reads the 64-bit registry view and checks the existing System32 DLL diagnostic; it does not download or run a Redistributable. These are central-installation observations only: a missing x64 registration (or Installed=0) proves only the absence of that registration, and a DLL not loadable from System32 does not rule out valid app-local libraries. Even an older incompatible registered major runtime family is not proof that the actual backend cannot load. Those cases, inaccessible registry, conflicting version data, legacy v14.0, and mixed DLL evidence produce an inconclusive preflight warning and require the post-install native test. A registered v14 runtime plus loadable DLLs permits continuation, but compatibility remains unverified; the exact wheel minimum is unknown.

The preflight reports the central observations under `registry` and `dlls`, an overall `status`, `decision`, `reason`, and `compatibility`. All supported-architecture Windows paths before native testing carry `compatibility: unverified`. A known unsupported Python architecture (non-64-bit or a known non-x86-64 architecture) blocks immediately, consistent with the installer architecture requirement. An unknown architecture is inconclusive in the diagnostic; the installer still requires its explicit x64 check. A native probe that fails, crashes, times out, produces invalid evidence, or lacks the requested GPU support blocks the install from being declared complete. No fault is attributed specifically to MSVC without evidence.

The checks may also be run separately using the selected Python interpreter:

```powershell
.\.venv\Scripts\python.exe Diagnostics.py --windows-runtime-preflight
.\.venv\Scripts\python.exe Diagnostics.py --native-backend-check CPU
```

Preflight returns 2 for a confirmed blocking prerequisite, 0 for continue/warn/not applicable. A zero preflight exit code is not a pass for the native backend. The native check returns 0 only after successful initialization and cleanup without a GGUF, or 1 if validation fails or is inconclusive. A successful backend check does not verify GGUF inference or Windows release compatibility.

The normal `Diagnostics.py` JSON report provides `backend_status` and `backend_check` for Windows and Linux:

| Status | Meaning |
|---|---|
| `not_installed` | Neither distribution metadata nor a discoverable module was found in the diagnostic interpreter. |
| `initialization_failed` | The installed library's native-process check returned a failure; this does not identify MSVC as the cause. |
| `initialized` | Native initialization and cleanup passed; CPU/GPU offload capability is reported separately. |
| `inconclusive` | Module metadata cannot be verified, the probe cannot start or complete, or success evidence is missing/invalid. |

`backend_check.installed` is true when distribution metadata was found, false when neither metadata nor module was found, and null when installation presence is unverified. The existing `backend_inferencia` field remains a readable label and only reports CPU or GPU enabled after verified native initialization. The Windows-specific `windows_backend_check` retains the underlying probe status when available. A timeout or probe-launch/protocol error is not the same as an absent library or a proven runtime incompatibility.

The official runtime version must be at least the version of the compiler toolset used to build the application ([Microsoft documentation](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/)). The Windows CPU wheel 0.3.36 was previously inspected for v14 imports, but its exact minimum runtime was not established. The [tagged build workflow](https://github.com/abetlen/llama-cpp-python/blob/v0.3.36/.github/workflows/build-and-release.yaml) uses a Windows 2022 AMD64 runner without pinning a particular MSVC compiler revision.

#### Optional verified MSVC download (P0.2-A-R2, experimental)

The Windows installer performs a read-only preflight before pip and a real native probe afterward. The legacy `--offer-msvc-download` diagnostic remains **download-only**. For the easy interactive repair, use `install_windows.ps1 -InstallMSVCRedist` or double-click `Instalar_Dragonic_Windows.cmd`: after a failed native process and matching evidence, it asks for consent, verifies the Microsoft-signed executable, asks for separate UAC consent, revalidates the same hash and signer immediately before execution, installs with `/install /passive /norestart`, and retries the native probe. An installer exit code `0` or `1638` is only an installer result; the repair is successful only when the post-install native probe passes. This is a reason to investigate, **not proof that MSVC caused every native failure**. GPU driver problems, unsupported architectures and inconclusive probe errors remain outside this automatic repair path.

The installer explains the component and official source, then accepts only `s`, `sim`, `y`, or `yes`, case-insensitively after trimming surrounding whitespace. `n`, `não`, `nao`, `no`, empty input, invalid input, EOF or cancellation declines; nothing is downloaded. The regular standalone diagnostic remains read-only. To reproduce the optional flow after installing dependencies, use:

```powershell
.\.venv\Scripts\python.exe Diagnostics.py --native-backend-check CPU --offer-msvc-download
```

The verified download always starts from Microsoft's official x64 permalink, `https://aka.ms/vc14/vc_redist.x64.exe`. Every redirect must use HTTPS with normal certificate/hostname verification and an exact approved setup hostname documented by Microsoft (`aka.ms`, `go.microsoft.com`, `download.visualstudio.microsoft.com`, `download.microsoft.com`, `download.visualstudio.com`); no arbitrary mirrors, credentials, nonstandard ports or insecure downgrade. A maximum of five redirects is allowed. A dedicated isolated Python subprocess enforces a 180-second transfer deadline, with a 20-second socket timeout; size is capped at 64 MiB. Only a full HTTP 200 response with one valid Content-Length and matching bytes **or** complete HTTP/1.1 chunked framing (terminal zero chunk and empty trailer terminator checked) is accepted. Ambiguous Transfer-Encoding plus Content-Length, invalid or truncated chunks, forbidden framing trailers, unsupported encoding, partial responses and connection-close-only unknown lengths fail closed. Chunk lines and trailers are bounded. The actual VC permalink's redirect chain and transfer framing have not been observed in this test phase. Direct HTTPS is used, so proxy-only networks and a new Microsoft CDN host may require a reviewed change rather than an insecure fallback.

A fresh private temporary directory and exclusive `.part` file prevent overwriting existing files. After complete transfer, the downloaded PE is verified with Windows' native `WinVerifyTrust` Authenticode policy (`WINTRUST_ACTION_GENERIC_VERIFY_V2`, `WTD_CHOICE_FILE`, embedded signature). The x86-64 Python verifier loads only `wintrust.dll` and `crypt32.dll` via `LOAD_LIBRARY_SEARCH_SYSTEM32`; the installer still uses PowerShell 5.1, but signature verification no longer depends on locating or launching a PowerShell executable, shell quoting, or module autoload. Non-x64 Python is refused before consent. An exact zero trust result is mandatory. The verifier explicitly selects primary signature index 0 (`WSS_VERIFY_SPECIFIC`) and requests the secondary count (`WSS_GET_SECONDARY_SIG_COUNT`), following the [Microsoft embedded-signature sample](https://github.com/microsoft/Windows-classic-samples/blob/main/Samples/Security/CodeSigning/cpp/codesigning.cpp). Both outputs start with a sentinel, not zero. If Windows reports index 0, it is recorded. If the index remains unreported, the primary is unambiguous only when Windows explicitly reports **zero secondary signatures** and the same successful provider state contains exactly one non-timestamp signer with no signer error and a nonempty certificate chain. The result then records the missing index as JSON `null` and the separate uniqueness evidence; it never manufactures a reported index 0. Any conflicting index, unknown/nonzero secondary count with an unreported index, missing or ambiguous provider signer/chain, or signature error is rejected with diagnostic details. The publisher and certificate thumbprint are taken from that same verified signing chain. A package whose primary signature fails but whose secondary signature would pass is conservatively refused. This narrowly addresses a real Windows 11 report of the prior index-confirmation error. The maintainer subsequently reported a successful R2 download-only verification on Windows 11 x64/Python 3.12 with an unreported index, zero secondary signatures and one provider signer; see the [Windows validation record](Windows11-Validation.md#9-validação-real-p02-a-r2--dragonic-v410-beta). The original R1 screenshot did not identify the precise raw output value, and the new positive test does not certify every security case. The simple publisher name must exactly equal `Microsoft Corporation`. The native policy requests whole-chain revocation checking excluding the root, allows network retrieval for revocation, rejects MD2/MD4, and applies the downloaded-file policy with `WTD_MOTW`. It does not bypass default code-signing policy. Windows validates trusted timestamps/countersignatures as part of Authenticode, without an extra current-time X509Chain rebuild that would reject valid timestamped binaries solely because the signer has since expired. The verifier fails closed on any native trust error or unconfirmed signer/state. The native Windows trust store and policy, system clock, and revocation availability remain prerequisites. Certificate renewal is allowed; the observed thumbprint is evidence, not a pin.

The signature subprocess has a separate 90-second deadline. Both subprocesses use the chosen interpreter in isolated mode (`-I`) with a static worker, argument-separated path and JSON result, no shell and no executable invocation. The parent rejects nonzero exit even with a success marker, invalid or missing evidence, and terminates/reaps a timed-out or interrupted child before normal temporary cleanup. Termination or cleanup failure is reported as failed. A forced shutdown, process creation or system-level termination failure can still leave a temporary file; this is not a successful verification.

SHA-256 and size are checked before and after signature verification, and a successful result prints the SHA-256, size, signer and signature/chain status as local JSON audit evidence. The dynamically updated permalink has no fixed digest in this implementation; hashing the downloaded file is not authenticity proof. Future version-specific downloads must use a separately authenticated published digest when available. P0.2-A deliberately removes the temporary file **even after success**; it does not produce a runnable artifact, install the runtime, request UAC, change the registry or automatically retry the backend. Failed or interrupted attempts clean only their own temporary directory; cleanup failures are reported as failures, not successes. The native check still returns failure and the installer still stops, even when the download is verified. A subsequent installation/verification workflow is outside this phase.

Security behavior is covered by simulated tests (`python -m unittest discover -s tests -p test_msvc_download.py -v`). The maintainer-reported Windows 11/Python 3.12 positive case verified 18,863,152 bytes with `installed: false`; the native backend still failed to load `llama.dll` or a dependency. The observed SHA-256 is recorded in the [Windows validation record](Windows11-Validation.md#9-validação-real-p02-a-r2--dragonic-v410-beta), not a pin for the mutable official URL. The full redirect chain, adversarial trust/revocation/timestamp cases, Windows 10 and Python 3.13 Windows, worker termination and temporary directory permissions, and end-to-end native backend recovery still require Windows validation. No real Redistributable was downloaded or executed in the automated tests, and the maintainer did not execute or install the Redistributable during the positive manual download-only test. Do not equate these simulations or one positive real test with general certification.

#### Assisted installation test infrastructure

B1's `MSVC_Assisted.py` remains a **simulation-only** state machine for unit tests; the production installer uses the separately reviewed `install_verified_runtime` path in `MSVC_Download.py`. Without explicit mock `SimulationServices`, `simulate_assisted_install` returns `execution_blocked` before any prompt, download or file creation. The simulator must not be interpreted as a real installation.

The simulated flow reuses `should_offer_download` and the R2 `_validate_evidence` gates. A successful backend, unsupported/inconclusive platform or evidence insufficient to justify MSVC intervention bypasses the flow. The two prompts independently require affirmative consent (`s`, `sim`, `y`, `yes`, case-insensitive with surrounding whitespace removed); any denial, empty or invalid answer stops that stage. A positive download answer never authorizes installation.

For an authorized simulation, the mock transfer writes a fixture into a newly owned temporary directory. The workflow checks size, regular-file identity, single hardlink, no symbolic link/reparse-point, SHA-256 and full R2 signature evidence. It retains the candidate until the distinct simulated installation decision. A held read descriptor, directory/file identity comparisons, and repeated hashes and signature validation after that second decision narrow observable replacement/TOCTOU risks. The same certificate thumbprint must remain consistent and the last identity check precedes the simulated dispatch. The simulator receives only an immutable plan containing size/hash/editor and intended flags `/install /passive /norestart` (not an actual executable path, file handle or bytes). There is no execution route in production. Cleanup is limited to the directory that the simulation created; an identity replacement or cleanup failure results in `simulation_failed`, not success. File-descriptor and hash checks do not guarantee protection against another process of the same account swapping and restoring files; real Windows share-mode/ACL/reparse checks, handle-bound trust, secure launch and UAC integration are prerequisites for a later separately authorized implementation.

**B1-R1 (Windows file identity):** on CPython 3.12/3.13 for Windows, the path APIs `stat/lstat` can expose creation time in `st_ctime_ns`, whereas `fstat` can expose NTFS metadata-change time. Comparing those different timestamps directly may reject an unchanged fixture. The workflow now binds the path and held descriptor by volume, nonzero file ID, size, last-write time and matching creation time (`st_birthtime_ns`); each API's complete snapshot, including its own `st_ctime_ns`, must remain unchanged thereafter. On Linux, the full initial snapshots must still match. Hash, signature, link/reparse, directory identity and cleanup checks remain mandatory. See [CPython issue #157671](https://github.com/python/cpython/issues/157671) and [Python 3.12 stat documentation](https://docs.python.org/3.12/library/os.html#os.stat_result). The maintainer reported 30/31 B1 tests passing on Windows 11/Python 3.12; the personal-file preservation test returned `simulation_failed` instead of mock exit 1603. The timestamp mismatch was reproduced with mocks. The maintainer subsequently reported the R1 focused suite on Windows 11/Python 3.12 with 34 tests collected, no failures or errors and one skip (symbolic link unavailable). The exact original Windows detail remains unconfirmed. The broader Windows suite still exposed unit-test imports of the unavailable native backend and legacy console encoding problems; these are separate from the B1 simulator.

The simulated exit interpreter distinguishes success `0`, required manual reboot `3010`, unexpected reboot initiation `1641` (stop, investigate), existing product version `1638` (validate the actual diagnostic state, never uninstall/downgrade), fatal failure `1603`, installer busy `1618` (no auto retry), UAC cancellation `1223`, user cancellation `1602`, elevation required `740`, access denied `5`, and unknown failures. Known Win32 HRESULT-wrapped exit codes are normalized without masking arbitrary codes. A reboot-required result is unresolved until a future manual reboot and fresh checks; no reboot is ever performed by B1. Code 0 or 1638 alone does not establish readiness; the two separate simulated snapshots must show the central runtime detected and the native backend probe passed. Every B1 result explicitly records `installed: false`, `executed: false`, `restarted: false`, `real_execution_enabled: false`, `mode: simulation`; `simulated_ready` describes only a mock outcome. No user configuration, models or histories are passed to the fixture or executor.

Offline simulation tests: `python -m unittest discover -s tests -p test_msvc_assisted.py -v`. The mocks use artificial bytes, not a real Redistributable. See [Microsoft Visual C++ deployment options](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files/) and [Windows Installer return codes](https://learn.microsoft.com/en-us/windows/win32/msi/error-codes). Actual Windows execution and post-install validation are outside P0.2-B1.

#### Unit tests without a loadable native backend

The default suite uses injectable factories for artificial llama.cpp models and Jinja formatter fixtures. It does not require a functional native DLL merely to exercise model selection, consent, context, templates, Unicode paths or the diagnostic report. The test-only formatter renders real Jinja syntax but models only the subset used by fixtures. It does not certify the upstream formatter or GGUF inference. Mock failures are not counted as successful native initialization.

Run the unit suite from the project root using the existing environment:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

To check a legacy redirected terminal as well as UTF-8, vary process-local settings in a fresh PowerShell session (no system setting changes):

```powershell
$env:PYTHONUTF8 = "0"
$env:PYTHONIOENCODING = "cp1252:strict"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:PYTHONIOENCODING
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:PYTHONUTF8
```

The separate native probe remains explicit: `python Diagnostics.py --native-backend-check CPU`. It loads and frees the actual backend, requires no GGUF, and does not download or install anything. After that probe actually passes, enable the optional integration test:

```powershell
$env:DRAGONIC_TEST_NATIVE_FORMATTER = "1"
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_resources_and_templates.py -k NativeFormatterIntegrationTests -v
Remove-Item Env:DRAGONIC_TEST_NATIVE_FORMATTER
```

On Linux use `DRAGONIC_TEST_NATIVE_FORMATTER=1 python -m unittest discover -s tests -p test_resources_and_templates.py -k NativeFormatterIntegrationTests -v`. The opt-in test imports the real formatter, uses artificial model/tokenizer objects, and checks the exact rendered prompt. It does not run GGUF inference. The existing GGUF path smoke test is the separate real-model step. Default skips must be reported as skips, not passes.


The installer uses the pinned upstream CPU wheel and checks native initialization. The normal install does not require elevation; `-InstallMSVCRedist` requests UAC only for the official Microsoft runtime repair. Do not download individual DLLs. The clean-install script creates an isolated copy and requires an existing Python 3.12 x64; it performs a real installation of project dependencies.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\windows_clean_install.ps1 -PythonVersion 3.12 -GGUF "C:\path\to\small-model.gguf"
```

Use a trusted small single-file GGUF, not a split model. The optional GGUF test copies the same file into isolated folders and loads, generates a short chat answer, exits, and reloads it in a new Python process for each case. The original model and personal configuration are not modified. Without `-GGUF`, the native inference cases are not executed. The maintainer reported 15/15 manual checks passing on real Windows 11 x86-64 with Python 3.12 and Qwen 3.5 2B Q5_K_S, after installing the official x64 Visual C++ Redistributable. The automated Windows clean-install suite and Python 3.13 Windows validation remain pending; Windows support remains experimental. See the [technical validation report (Português)](Windows11-Validation.md).
