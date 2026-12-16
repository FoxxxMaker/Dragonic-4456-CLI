"""Local, readable backup of Dragonic conversations."""

from i18n import tr
import json
from datetime import datetime
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


def resolve_backup_directory(directory):
    """Resolve a relative directory from the project folder."""
    path = Path(directory)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def save_backup(history, system_prompt, directory="backups_chats", timestamp=None):
    """Save a complete session as JSON and return its path."""
    if not history:
        return None

    timestamp = timestamp or datetime.now()
    backup_folder = resolve_backup_directory(directory)
    backup_folder.mkdir(parents=True, exist_ok=True)

    filename = f"chat_{timestamp.strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
    backup_path = backup_folder / filename
    temporary_path = backup_path.with_suffix(".tmp")
    content = {
        "formato": "dragonic-chat-backup-v1",
        "criado_em": timestamp.isoformat(timespec="seconds"),
        "system_prompt": system_prompt,
        "mensagens": history,
    }

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(content, file, ensure_ascii=False, indent=2)
        file.write("\n")

    temporary_path.replace(backup_path)
    return backup_path


def list_backups(directory="backups_chats"):
    """List the newest backups first."""
    backup_folder = resolve_backup_directory(directory)
    if not backup_folder.exists():
        return []
    return sorted(backup_folder.glob("chat_*.json"), reverse=True)


def load_backup(path):
    """Read and validate a Dragonic backup."""
    with Path(path).open("r", encoding="utf-8") as file:
        backup = json.load(file)
    if not isinstance(backup, dict) or backup.get("formato") != "dragonic-chat-backup-v1":
        raise ValueError(tr("The file is not a valid Dragonic backup."))
    messages = backup.get("mensagens")
    if not isinstance(messages, list) or any(
        not isinstance(item, dict)
        or item.get("papel") not in {"usuario", "assistente"}
        or not isinstance(item.get("conteudo"), str)
        for item in messages
    ):
        raise ValueError(tr("The backup contains invalid messages."))
    return backup
