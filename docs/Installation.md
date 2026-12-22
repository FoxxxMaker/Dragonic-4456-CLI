# Installation

[Português (Brasil)](pt-BR.md#instalação)

## Supported Beta target

- Linux on x86-64, with the CPU backend (`n_gpu_layers=0`). The local test machine is Fedora x86-64; other distributions require validation and compatible binary wheels.
- Python **3.12 or 3.13**, with the `venv` module and pip available. Python 3.14 and newer are outside the Beta support range.
- Internet access during the standard installation and model download. Once installed, local inference and the built-in MCP-style tools work offline.
- Sufficient available RAM and storage for the model, Python environment, KV cache, and working buffers. There is no universal minimum for every GGUF. For initial testing, start with a compact quantized model and 8 GiB of RAM or more if available; close other memory-heavy applications and watch the pre-load estimate.

## Fresh installation

Clone the repository or extract the release ZIP. From the directory containing `Main.py`, run:

```bash
bash install_linux.sh
```

The installer tries `python3.13`, `python3.12`, then an eligible `python3`. To select an interpreter explicitly:

```bash
PYTHON=python3.12 bash install_linux.sh
# or
PYTHON=python3.13 bash install_linux.sh
```

It creates `.venv`, updates pip and installs pinned dependencies using `--only-binary=:all:` and the llama-cpp-python CPU wheel index. It checks `pip check`, imports the dependencies, and initializes the native backend. No local C++ build is attempted. If the required binary wheel is unavailable, installation fails rather than silently compiling.

Place one GGUF file in `Models/`, then start:

```bash
.venv/bin/python Main.py
```

## Clean-install verification

From a source checkout or extracted package, run `PYTHON=python3.12 bash tests/linux_clean_install.sh` and repeat with `python3.13`. The script creates a ZIP, extracts it into a temporary folder, runs the actual installer, verifies dependency consistency, compiles modules, runs unit tests, exports diagnostics, and starts/exits the CLI. It does not require a GGUF or prove every model can run. See [validation status](Beta.md).

## Troubleshooting

- **Incompatible Python:** install 3.12 or 3.13. Use `PYTHON` to specify the interpreter; don't change the distribution's system Python. If the existing `.venv` has an incompatible version, rename only `.venv` to preserve it and reinstall. Do not delete `Models/`, `Config.json`, or backups.
- **Missing package / `No matching distribution found`:** use the installer rather than a bare `pip install -r requirements.txt`. Confirm network access, supported Python and architecture. If no binary wheel exists, report it; do not assume compilation is safe or supported by this Beta.
- **Native backend initialization fails:** capture the exact error and diagnosis; do not consider a successful Python import alone a pass.
- **No model listed:** use a valid `.gguf` file directly inside `Models/` and check read permissions.
- **Out of memory or very slow inference:** use a smaller quantization/model, reduce `n_ctx`, close other applications and keep GPU layers at 0. Cancel when the resource warning indicates a risk. A preliminary estimate cannot prevent every OOM or system failure.
- **Incomplete answers:** increase `max_tokens` only if context and available memory permit. Reserve room for the system prompt, history, tool schemas and output.

## Unsupported / experimental platforms

The Windows installer and GPU-related options remain in the repository for development, but Windows, Vulkan, CUDA, and ROCm are not supported in the first Linux CPU Beta. Do not enable GPU layers or rely on GPU detection as proof of GPU inference. See the roadmap and [known limitations](Beta.md).


### Windows 11 x86-64 compatibility candidate (experimental)

Install official Python 3.12 or 3.13 x64. Use a writable project folder rather than Program Files.
In PowerShell, from the project folder, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -Launch
```

The installer uses the pinned upstream CPU wheel, checks native initialization, and does not require elevated privileges. If the native import reports a missing MSVC runtime, obtain the official [Microsoft Visual C++ x64 Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/). Do not download individual DLLs. Repeat with 3.13 in a separate fresh checkout or use the clean-install script, which creates an isolated copy.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\windows_clean_install.ps1 -PythonVersion 3.12 -GGUF "C:\path\to\small-model.gguf"
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\windows_clean_install.ps1 -PythonVersion 3.13 -GGUF "C:\path\to\small-model.gguf"
```

Use a trusted small single-file GGUF, not a split model. The optional GGUF test copies the same file into isolated folders and loads, generates a short chat answer, exits, and reloads it in a new Python process for each case. The original model and personal configuration are not modified. Without `-GGUF`, the native inference cases are not executed. The maintainer reported 15/15 manual checks passing on real Windows 11 x86-64 with Python 3.12 and Qwen 3.5 2B Q5_K_S, after installing the official x64 Visual C++ Redistributable. The automated Windows clean-install suite and Python 3.13 Windows validation remain pending; Windows support remains experimental. See the [technical validation report (Português)](Windows11-Validation.md).
