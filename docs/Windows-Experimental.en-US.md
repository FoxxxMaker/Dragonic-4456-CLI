# Dragonic 4456 CLI v4.1.0-WindowsExperimental — Windows guide

**BETA for Windows 10/11 x64** · [Português (Brasil)](Windows-Experimental.pt-BR.md) · [Download](https://github.com/FoxxxMaker/Dragonic-4456-CLI/releases/tag/v4.1.0-WindowsExperimental)

> [!WARNING]
> **Older PCs, including motherboards with the Intel H61 chipset, may have driver compatibility issues.** Check the motherboard and GPU manufacturers’ support pages for drivers that match your exact hardware and Windows version. Start with CPU mode (`n_gpu_layers=0`). If Vulkan or CUDA fails, retry with the CPU installer. Compatibility varies by system.

## 1. Before you install

Use an Intel or AMD x64 test machine, internet access and a writable folder outside Program Files. Back up `Config.json`, `Models/` and `backups_chats/` before upgrading. Extract the full ZIP into a new folder. Keep the files together.

This installer requires **Python 3.12 x64**. It checks the project’s `.venv` first. For a new environment it looks for a compatible interpreter, including the Python launcher, PATH and the default per-user folder. Python 3.13 is outside this Windows build’s scope.

If Python is missing, the Portuguese prompt asks whether to install it. Enter **S** or **Y** to accept, or **N** to stop. The script downloads CPython 3.12.10 from python.org, checks the Python Software Foundation signature and installs it for your account without changing PATH or adding the launcher. You can also [install Python 3.12 x64 manually](https://www.python.org/downloads/release/python-31210/) and retry. If an existing `.venv` is incomplete or incompatible, inspect and rename just that folder before retrying.

Choose **one** installation method, section 2 or 3. Both install the CPU backend. Continue with section 4 after setup succeeds.

## 2. Install without elevated repair

Open PowerShell in the extracted folder containing `Main.py`. To skip the Visual C++ download offer, run the command below. The Python prompt still applies if needed.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -SkipMSVCDownloadOffer
```

The script creates a local `.venv`, installs pinned binary wheels, checks dependencies, and probes native initialization. If the Visual C++ runtime is missing, obtain the official x64 package from [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/), install it manually, and retry. Never download individual DLLs, disable antivirus, or run an installer of unknown origin.

## 3. Assisted setup with the Windows shortcut

In a test environment only, double-click `Instalar_Dragonic_Windows.cmd` or run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -InstallMSVCRedist
```

The script probes the backend and, if the evidence warrants runtime intervention, offers a download from Microsoft's official URL and asks for consent. It checks Authenticode, the Microsoft signer, and file integrity; it asks again before elevated execution, revalidates the artifact, and requests UAC. Read the prompts and decline if the publisher or source is unexpected. If a restart is required, save your work and restart manually. No automatic reboot is intended.

**Limitation:** revalidation narrows but does not eliminate the file substitution race between the final check and path-based elevated execution. Actual Windows installation, UAC, backend recovery, exit codes and adversarial cases remain pending. Use section 2 to install the runtime manually. Exit code 0/1638 alone does not certify installation or compatibility; the subsequent native probe must pass.

## 4. Load and use a GGUF

1. Obtain a trusted GGUF, check its license and memory needs, and copy it into `Models`. No model is bundled.
2. After installation, double-click `Abrir_Dragonic_Windows.cmd` or run `.\.venv\Scripts\python.exe Main.py`.
3. Choose local chat in the menu, select the listed model, and review resource warnings. Start with a small quantized model.
4. Enter a short prompt, verify a response, exit and restart. The last valid path should persist; test paths containing spaces and accented characters as well.
5. Use the menu for language, settings, context, profiles and chat history. Preserve models, `Config.json` and backups before updating.

## 5. Troubleshooting and tests

```powershell
.\.venv\Scripts\python.exe Diagnostics.py --windows-runtime-preflight
.\.venv\Scripts\python.exe Diagnostics.py --native-backend-check CPU
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

A missing-DLL error alone does not identify the missing dependency. The native probe does not load a GGUF. Unit tests may pass without a functioning native backend by design; that is not inference validation. The real formatter integration test is opt-in (see Installation.md). Report failing test names, Python/Windows versions, exit codes and errors without credentials, personal paths or chat content.

## 6. What still needs testing

Earlier [Windows 11 checks](Windows11-Validation.md) covered GGUF paths after manual runtime installation. A [later diagnostic](Windows11-Diagnostico-P0.2-B1-R1.md) recorded a native library loading failure. This BETA still needs full installation and inference tests on Windows 10/11, including UAC and older hardware.

[Report an issue](https://github.com/FoxxxMaker/Dragonic-4456-CLI/issues) with your Windows build, CPU, motherboard, GPU, driver version, selected backend and exact error. Remove private paths and chat text first.
