"""BIOS-inspired terminal panels."""

import os

from colorama import Fore, Style


WIDTH = 76


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def _border():
    return f"{Fore.LIGHTCYAN_EX}╠{'═' * (WIDTH - 2)}╣{Style.RESET_ALL}"


def _line(text=""):
    text = str(text)[: WIDTH - 4]
    return f"{Fore.LIGHTCYAN_EX}║{Style.RESET_ALL} {text:<{WIDTH - 4}} {Fore.LIGHTCYAN_EX}║{Style.RESET_ALL}"


def panel(title, lines, output=print):
    output(f"{Fore.LIGHTCYAN_EX}╔{'═' * (WIDTH - 2)}╗{Style.RESET_ALL}")
    output(_line(f"DRAGONIC 4456 // {title.upper()}"))
    output(_border())
    for line in lines:
        output(_line(line))
    output(f"{Fore.LIGHTCYAN_EX}╚{'═' * (WIDTH - 2)}╝{Style.RESET_ALL}")


def show_main_menu(input_fn=input, output=print, clear_fn=clear_screen):
    clear_fn()
    panel(
        "control console",
        [
            "STATUS: SYSTEM READY",
            "",
            "[1] Start local chat",
            "[2] System settings",
            "[3] View or resume saved chats",
            "[4] Local MCP and integrations",
            "[5] Shut down Dragonic",
        ],
        output,
    )
    return input_fn("Select an option: ").strip()


def show_config(configuration, output=print):
    panel(
        "editable settings",
        [
            f"[1] System prompt: {configuration['system_prompt']}",
            f"[2] Temperature: {configuration['temperature']}",
            f"[3] Maximum tokens: {configuration['max_tokens']}",
            f"[4] Model context (n_ctx): {configuration.get('n_ctx', 2048)}",
            f"[5] Prompt history: {configuration.get('historico_max_mensagens', 10)} messages",
            f"[6] Stop: {' | '.join(configuration['stop']) or '(none)'}",
            f"[7] Echo: {'ENABLED' if configuration['echo'] else 'DISABLED'}",
            f"[8] Backup: {'ENABLED' if configuration.get('backup_chats_habilitado', True) else 'DISABLED'}",
            f"[9] Backup folder: {configuration.get('diretorio_backup_chats', 'backups_chats')}",
            f"[10] GPU layers (Vulkan/CUDA): {configuration.get('n_gpu_layers', 0)} "
            "(0 = CPU, -1 = all)",
            "[B] Run model benchmark     [0] Back",
        ],
        output,
    )


def show_backups(summaries, output=print):
    panel("saved chats", summaries or ["No chat backups found."], output)


def show_conversation(messages, output=print):
    lines = []
    for message in messages[-12:]:
        role = "You" if message.get("papel") == "usuario" else "Model"
        text = message.get("conteudo", "").replace("\n", " ")
        lines.append(f"{role}: {text}")
    panel("chat preview (last 12 messages)", lines or ["Empty conversation."], output)


def show_mcp(local_enabled, servers, folder, output=print):
    lines = [
        f"Local MCP: {'ENABLED' if local_enabled else 'DISABLED'}",
        f"Integrations folder: {folder}",
        "",
        "[1] Toggle local MCP",
        "[2] List external integrations",
        "[3] Add stdio MCP server",
        "[4] Remove integration",
        "[5] Show folder path",
        "[0] Back",
    ]
    lines.extend(
        f"- {server['nome']} ({'active' if server.get('habilitado', True) else 'inactive'})"
        for server in servers
    )
    panel("MCP and integrations", lines, output)


def show_message(message, output=print):
    panel("system message", [message], output)
