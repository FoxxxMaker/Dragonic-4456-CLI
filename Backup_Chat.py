"""Local, readable backup of Dragonic conversations."""

import json
from datetime import datetime
from pathlib import Path


RAIZ_PROJETO = Path(__file__).resolve().parent


def resolver_diretorio_backup(diretorio):
    """Resolve a relative directory from the project folder."""
    caminho = Path(diretorio)
    if not caminho.is_absolute():
        caminho = RAIZ_PROJETO / caminho
    return caminho


def salvar_backup(historico, system_prompt, diretorio="backups_chats", momento=None):
    """Save a complete session as JSON and return its path."""
    if not historico:
        return None

    momento = momento or datetime.now()
    pasta_backup = resolver_diretorio_backup(diretorio)
    pasta_backup.mkdir(parents=True, exist_ok=True)

    nome_arquivo = f"chat_{momento.strftime('%Y-%m-%d_%H-%M-%S_%f')}.json"
    caminho_backup = pasta_backup / nome_arquivo
    caminho_temporario = caminho_backup.with_suffix(".tmp")
    conteudo = {
        "formato": "dragonic-chat-backup-v1",
        "criado_em": momento.isoformat(timespec="seconds"),
        "system_prompt": system_prompt,
        "mensagens": historico,
    }

    with caminho_temporario.open("w", encoding="utf-8") as arquivo:
        json.dump(conteudo, arquivo, ensure_ascii=False, indent=2)
        arquivo.write("\n")

    caminho_temporario.replace(caminho_backup)
    return caminho_backup


def listar_backups(diretorio="backups_chats"):
    """List the newest backups first."""
    pasta_backup = resolver_diretorio_backup(diretorio)
    if not pasta_backup.exists():
        return []
    return sorted(pasta_backup.glob("chat_*.json"), reverse=True)


def carregar_backup(caminho):
    """Read and validate a Dragonic backup."""
    with Path(caminho).open("r", encoding="utf-8") as arquivo:
        backup = json.load(arquivo)
    if not isinstance(backup, dict) or backup.get("formato") != "dragonic-chat-backup-v1":
        raise ValueError("The file is not a valid Dragonic backup.")
    mensagens = backup.get("mensagens")
    if not isinstance(mensagens, list) or any(
        not isinstance(item, dict)
        or item.get("papel") not in {"usuario", "assistente"}
        or not isinstance(item.get("conteudo"), str)
        for item in mensagens
    ):
        raise ValueError("The backup contains invalid messages.")
    return backup
