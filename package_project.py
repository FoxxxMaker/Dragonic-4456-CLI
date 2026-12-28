"""Create a reproducible ZIP with Dragonic source, documentation, and tests."""

import argparse
import json
import zipfile
from pathlib import Path

import Template_Manager as Templates


ROOT = Path(__file__).resolve().parent
EXCLUDED_COMPONENTS = {
    ".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache", ".mypy_cache",
    "backups_chats", "dist", "build", ".aws", ".codex", ".agents",
}
EXCLUDED_NAMES = {"servidores.json", ".env", ".env.local", "Config.local.json"}
EXCLUDED_SUFFIXES = {".gguf", ".bin", ".pyc", ".pyo", ".log", ".tmp", ".pem", ".key"}
ROOT_FILES = {
    "Template_Manager.py", "Backup_Chat.py", "Benchmark.py", "Model_Loader.py", "Chat.py", "Chat_History.py",
    "Check_Size.py", "Config.json", "Diagnostics.py", "MSVC_Download.py", "MSVC_Assisted.py", "package_project.py", "Interface_CLI.py",
    "LICENSE", "Main.py", "Profiles.py", "MCP_Integrations.py", "MCP_Local.py", "README.md",
    "install_linux.sh", "run_linux", "install_windows.ps1", "Instalar_Dragonic_Windows.cmd",
    "Abrir_Dragonic_Windows.cmd", "requirements.txt", "Commands.json", "i18n.py"
}
DISTRIBUTION_CONFIG = {
    "language": "en_US",
    "system_prompt": "System: You are a helpful, polite, and intelligent assistant. Respond naturally in English. Do not repeat phrases unnecessarily. Do not generate random symbols. Be clear and friendly.",
    "system_prompt_erro_mcp": "Explain the error, its cause, and a solution concisely.",
    "max_tokens": 80,
    "n_ctx": 2048,
    "historico_max_mensagens": 10,
    "backup_chats_habilitado": True,
    "diretorio_backup_chats": "backups_chats",
    "temperature": 0.2,
    "stop": [],
    "echo": False,
    "n_gpu_layers": 0,
    "mcp_local_habilitado": True,
    "profile": "custom",
    "top_p": 0.95,
    "top_k": 40,
    "min_p": 0.05,
    "repeat_penalty": 1.1,
    "seed": -1,
    "n_threads": 0,
    "chat_format": "auto",
    "disable_thinking": False,
    "template_overrides": {},
    "models_directory": "Models",
    "last_model_path": "",
}


def _project_files():
    root = ROOT / "Templates"
    paths = {"Templates/registry.json", "Templates/LICENSES.txt", "Templates/Custom/.gitkeep"}
    # Clean installers run before Jinja is installed. Verify the pinned, render-tested content.
    for item in Templates.catalog(root).values():
        Templates.builtin(root, item)
        paths.add("Templates/" + item["path"])
    for path in ROOT.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(ROOT)
        if (
            (len(relative.parts) == 1 and relative.name in ROOT_FILES)
            or (relative.parts[0] in {"docs", "tests"} and len(relative.parts) > 1)
            or (relative.parts[0] == "locales" and relative.suffix in {".po", ".mo", ".md"})
            or relative.as_posix() in {"MCP_Servers/README.md", "Models/README.md", "Templates/README.md"}
        ) and _is_allowed(relative):
            paths.add(relative.as_posix())
    for name in paths:
        if (ROOT / name).resolve() != (ROOT / name).absolute():
            raise ValueError(f"Unsafe package path: {name}")
    return sorted(paths)


def _is_allowed(path):
    if any(part in EXCLUDED_COMPONENTS for part in path.parts):
        return False
    if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    if path.name.startswith("id_") or path.name.endswith((".token", ".secret")):
        return False
    return True


def create_package(destination):
    destination = Path(destination)
    if not destination.is_absolute():
        destination = ROOT / destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = _project_files()
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
        for name in files:
            input_fn = zipfile.ZipInfo(f"Dragonic-4456-CLI/{name}", date_time=(2020, 1, 1, 0, 0, 0))
            input_fn.compress_type = zipfile.ZIP_DEFLATED
            input_fn.create_system = 3  # Preserve Unix permissions even when packaging on Windows.
            input_fn.external_attr = (0o100755 if name == "run_linux" else 0o100644) << 16
            content = (
                b"" if name.endswith("/.gitkeep") else
                json.dumps(DISTRIBUTION_CONFIG, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
                if name == "Config.json"
                else (ROOT / name).read_bytes()
            )
            package.writestr(input_fn, content)
    return destination, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="dist/Dragonic-4456-CLI.zip")
    args = parser.parse_args()
    destination, files = create_package(args.output)
    print(f"Package created: {destination} ({len(files)} files)")


if __name__ == "__main__":
    main()
