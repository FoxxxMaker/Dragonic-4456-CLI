# Dragonic 4456 CLI — V4.1.0-EXP

> **Experimental pre-release.** Windows 10/11 x64 is a test target, not certified support.
> [Windows guide (EN-US)](docs/Windows-Experimental.en-US.md) · [Guia Windows (PT-BR)](docs/Windows-Experimental.pt-BR.md)

[Português (Brasil)](docs/pt-BR.md)

Dragonic is a local terminal application for chatting with GGUF language models. It uses Python and `llama-cpp-python` to run inference on your own computer, without a hosted AI API.

**Beta target: Linux x86-64, CPU inference, Python 3.12 or 3.13.** Windows and GPU backends are experimental, not part of the supported Beta release. See the [validation status and limitations](docs/Beta.md) before using it.

## Quick start

Install Python 3.12 or 3.13 (including its `venv` support), Git if cloning, and make sure the system has internet access to download compatible wheels. In a terminal:

```bash
git clone https://github.com/FoxxxMaker/Dragonic-4456-CLI.git
cd Dragonic-4456-CLI
bash install_linux.sh
```

You can also extract the distribution ZIP and run the same installer in its root. The installer selects Python 3.13 first, then 3.12; set `PYTHON=python3.12` to choose explicitly. It creates `.venv`, installs pinned binary wheels, checks dependencies and initializes the native backend. It does not compile C++.

### Windows 10/11 x64

Extract the distribution ZIP into a writable folder and double-click `Instalar_Dragonic_Windows.cmd`. It installs the CPU backend, creates `.venv`, and starts Dragonic when the native check passes. If the Microsoft Visual C++ runtime is missing, the installer downloads only from Microsoft's official URL, verifies the Authenticode signature, asks for consent before the UAC step, and retries the native check. Python 3.12 or 3.13 x64 must be installed first. To launch an existing installation, double-click `Abrir_Dragonic_Windows.cmd`.

Download an instruction-tuned `.gguf` model from a reputable source, check its license, and place it in `Models/`. No model is bundled. Start Dragonic with:

```bash
.venv/bin/python Main.py
```

Select **1 — Start local chat**, choose a model and type a message. Select **6 — Language / Idioma** to switch between English (US) and Portuguese (Brazil); this changes interface labels, not the model's language.

## Features

- Local GGUF inference, model selection and preliminary RAM/VRAM checks; the checks are estimates, not a guarantee of available resources.
- Configurable context, generation length, temperature and conversation history.
- Automatic full-session JSON backups and saved-chat resumption.
- Command autocomplete, a short benchmark, model-specific embedded or external chat templates.
- Two local MCP-style tools: `current_time` and `calculate`; use them through explicit commands or compatible models' tool calls.
- English (US) and Portuguese (Brazil) interface; no additional localization dependency.
- Local diagnostic reports and rotating logs. No automatic telemetry or upload of conversation data is implemented.

## Documentation

- [Installation and troubleshooting](docs/Installation.md)
- [Usage and commands](docs/Usage.md)
- [GGUF models and templates](docs/Models.md)
- [Configuration](docs/Configuration.md)
- [Beta testing, validation and known limitations](docs/Beta.md)
- [Guia em português](docs/pt-BR.md)
- [Roadmap](docs/roadmap.md)

Run the automated suite in the installed environment:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

To reproduce a clean installation from a generated ZIP, run `PYTHON=python3.12 bash tests/linux_clean_install.sh` (or use `python3.13`). To build the release archive, run `.venv/bin/python package_project.py`; it excludes models, environments, backups, logs and local MCP registrations.

When reporting a bug, include the Python version, model/quantization, settings, steps to reproduce, a relevant log excerpt, and a diagnostic report (`.venv/bin/python Diagnostics.py --output diagnostics.json`). Review files for personal information before sharing. See [Beta testing](docs/Beta.md).

## License

Dragonic is licensed under [MIT](LICENSE). Downloaded models have their own licenses. Built with Python, [llama-cpp-python](https://github.com/abetlen/llama-cpp-python), Prompt Toolkit, Colorama and the Python standard library.
