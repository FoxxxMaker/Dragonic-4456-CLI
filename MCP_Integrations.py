"""Local registry of external stdio MCP servers."""

from i18n import tr
import json
from pathlib import Path


SERVERS_DIRECTORY = Path(__file__).resolve().parent / "MCP_Servers"
CONFIG_FILE = SERVERS_DIRECTORY / "servidores.json"


def _ensure_directory():
    SERVERS_DIRECTORY.mkdir(exist_ok=True)


def list_servers():
    _ensure_directory()
    if not CONFIG_FILE.exists():
        return []
    with CONFIG_FILE.open("r", encoding="utf-8") as file:
        return json.load(file).get("servidores", [])


def save_servers(servers):
    _ensure_directory()
    temporary = CONFIG_FILE.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as file:
        json.dump({"servidores": servers}, file, ensure_ascii=False, indent=2)
        file.write("\n")
    temporary.replace(CONFIG_FILE)


def add_server(name, command, arguments):
    name, command = name.strip(), command.strip()
    if not name or not command:
        raise ValueError(tr("Name and command are required."))
    servers = list_servers()
    if any(server["nome"].lower() == name.lower() for server in servers):
        raise ValueError(tr("An integration with this name already exists."))
    servers.append({"nome": name, "comando": command, "argumentos": arguments, "habilitado": True})
    save_servers(servers)


def remove_server(name):
    servers = list_servers()
    remaining = [server for server in servers if server["nome"].lower() != name.lower()]
    if len(remaining) == len(servers):
        raise ValueError(tr("Integration not found."))
    save_servers(remaining)