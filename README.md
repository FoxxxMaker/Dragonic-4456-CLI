# Dragonic 4456 CLI v4.1.0-WindowsExperimental

**BETA · Windows 10/11 x64 · CPU · Python 3.12 x64**

[Download the pre-release](https://github.com/FoxxxMaker/Dragonic-4456-CLI/releases/tag/v4.1.0-WindowsExperimental) · [Windows guide (EN)](docs/Windows-Experimental.en-US.md) · [Guia do Windows (PT-BR)](docs/Windows-Experimental.pt-BR.md) · [Português (Brasil)](docs/pt-BR.md)

Dragonic runs GGUF language models locally in your terminal using Python and `llama-cpp-python`. Once the dependencies and a model are on your computer, you can chat offline.

> [!WARNING]
> **Older PCs, including motherboards with the Intel H61 chipset, may have driver compatibility issues.** Check the motherboard and GPU manufacturers’ support pages for drivers that match your exact hardware and Windows version. Start with CPU mode (`n_gpu_layers=0`). If Vulkan or CUDA fails, retry with the CPU installer. Compatibility varies by system.

## Windows quick start

1. Extract the entire ZIP into a new writable folder. Keep an existing installation and its backups separate.
2. Double-click `Instalar_Dragonic_Windows.cmd`. It reuses Python 3.12 x64 or asks before installing signed CPython 3.12.10 for your account. The optional Visual C++ repair may request administrator approval. See the [Windows guide](docs/Windows-Experimental.en-US.md) for manual setup and limitations.
3. Copy a trusted instruction-tuned `.gguf` file into `Models/`. Check the model license and memory requirements. No model is bundled.
4. Double-click `Abrir_Dragonic_Windows.cmd`. Press Enter, then choose **1** to select a model or **6** to switch interface languages.

This experimental build still needs end-to-end Windows validation, including assisted setup and UAC. Keep a backup before testing.

## Linux quick start

Install Python 3.12 or 3.13 (including its `venv` support), Git if cloning, and make sure the system has internet access to download compatible wheels. In a terminal:

```bash
git clone --branch v4.1.0-WindowsExperimental https://github.com/FoxxxMaker/Dragonic-4456-CLI.git
cd Dragonic-4456-CLI
bash install_linux.sh
```

You can also extract the distribution ZIP and run the same installer in its root. The installer selects Python 3.13 first, then 3.12; set `PYTHON=python3.12` to choose explicitly. It creates `.venv`, installs pinned binary wheels, checks dependencies and initializes the native backend. It does not compile C++.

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
