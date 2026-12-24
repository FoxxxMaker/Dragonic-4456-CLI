# Dragonic-4456-CLI V4.1.0-EXP — Windows 10 and 11 guide (EN-US)

**Experimental pre-release.** This is not a stable or certified Windows release. Use a disposable VM or test computer and back up important files. The elevated UAC repair flow has mock coverage; real execution remains to be validated. Do not replace a stable installation with this candidate.

[Português (Brasil)](Windows-Experimental.pt-BR.md) | [Technical installation guide](Installation.md)

## 1. Requirements

- Windows 10/11 x64 (Intel/AMD); x86 and ARM64 are not targets for this candidate.
- [Official 64-bit Python 3.12 or 3.13 for Windows](https://www.python.org/downloads/windows/). Start with 3.12; Windows 3.13 real validation remains pending.
- Internet for dependencies, a writable project folder, and enough storage for the virtual environment and GGUF model. Avoid Program Files. Dragonic itself does not need administrator privileges.
- Official Microsoft Visual C++ Redistributable x64 when required: [Microsoft Learn](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/).

CPU is the primary backend. GPU detection alone does not prove Vulkan/CUDA inference support.

## 2. Recommended test installation

1. Download the source ZIP from the pre-release page and extract it into a new folder.
2. Open PowerShell in the folder containing Main.py.
3. Install without automated elevated repair:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -SkipMSVCDownloadOffer -Launch
```

The script creates a local `.venv`, installs pinned binary wheels, checks dependencies, and probes native initialization. If the Visual C++ runtime is missing, obtain the official x64 package from Microsoft using the link above, install it manually, and retry. Never download individual DLLs, disable antivirus, or run an installer of unknown origin.

## 3. Optional experimental assisted installer

In a test environment only, double-click `Instalar_Dragonic_Windows.cmd` or run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -InstallMSVCRedist -Launch
```

The script probes the backend and, if the evidence warrants runtime intervention, offers a download from Microsoft's official URL and asks for consent. It checks Authenticode, the Microsoft signer, and file integrity; it asks again before elevated execution, revalidates the artifact, and requests UAC. Read the prompts and decline if the publisher or source is unexpected. If a restart is required, save your work and restart manually. No automatic reboot is intended.

**Limitation:** revalidation narrows but does not eliminate the file substitution race between the final check and path-based elevated execution. Actual Windows installation, UAC, backend recovery, exit codes and adversarial cases remain pending. Prefer the manual path in section 2 for normal use. Exit code 0/1638 alone does not certify installation or compatibility; the subsequent native probe must pass.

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

## 6. Validation status

- Linux x64, Python 3.12/3.13: 268 passed, 1 skip (optional native integration) in the reviewed candidate; also tested with native imports blocked and CP1252 output.
- Windows 11 x64 / Python 3.12: 15/15 manual GGUF path checks in the earlier candidate after manual VC++ installation; 33 B1-R1 focused tests passed and 1 was skipped. Neither proves the current elevated install path.
- V4.1.0-EXP: actual assisted installation, complete Windows suite, Windows 10 and Windows Python 3.13 **pending**. Report issues at [GitHub Issues](https://github.com/FoxxxMaker/Dragonic-4456-CLI/issues).

Do not include `.venv`, DLLs, logs, GGUFs, chat histories or personal data in issues or commits. This pre-release is intended for controlled testing and feedback.
