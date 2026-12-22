"""BIOS-inspired terminal panels."""

import os
import sys

from colorama import Fore, Style
from i18n import LANGUAGES, LANGUAGE_CHOICES, get_language, tr


WIDTH = 76


def clear_screen():
    # CLS may fail when stdout is redirected to a file or PowerShell pipeline.
    if sys.stdout.isatty():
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
        tr("control console"),
        [
            tr("STATUS: SYSTEM READY"),
            "",
            tr("[1] Start local chat"),
            tr("[2] System settings"),
            tr("[3] View or resume saved chats"),
            tr("[4] Local MCP and integrations"),
            tr("[5] Shut down Dragonic"),
            tr("[6] Language / Idioma"),
        ],
        output,
    )
    return input_fn(tr("Select an option: ")).strip()


def show_language_menu(input_fn=input, output=print, clear_fn=clear_screen):
    clear_fn()
    panel(
        tr("Language / Idioma"),
        [
            tr("Current language: {language}").format(language=LANGUAGES[get_language()]),
            "",
            *(f"[{choice}] {LANGUAGES[code]}" for choice, code in LANGUAGE_CHOICES.items()),
            tr("[0] Back"),
        ],
        output,
    )
    return input_fn(tr("Select an option: ")).strip()


def _status(enabled):
    return tr("ENABLED") if enabled else tr("DISABLED")


def show_config(configuration, output=print):
    panel(
        tr("editable settings"),
        [
            tr("[1] System prompt: {value}").format(value=configuration["system_prompt"]),
            tr("[2] Temperature: {value}").format(value=configuration["temperature"]),
            tr("[3] Maximum tokens: {value}").format(value=configuration["max_tokens"]),
            tr("[4] Model context (n_ctx): {value}").format(value=configuration.get("n_ctx", 2048)),
            tr("[5] Prompt history: {value} messages").format(value=configuration.get("historico_max_mensagens", 10)),
            tr("[6] Stop: {value}").format(value=" | ".join(configuration["stop"]) or tr("(none)")),
            tr("[7] Echo: {value}").format(value=_status(configuration["echo"])),
            tr("[8] Backup: {value}").format(value=_status(configuration.get("backup_chats_habilitado", True))),
            tr("[9] Backup folder: {value}").format(value=configuration.get("diretorio_backup_chats", "backups_chats")),
            tr("[10] GPU layers (Vulkan/CUDA): {value} (0 = CPU, -1 = all)").format(value=configuration.get("n_gpu_layers", 0)),
            tr("[B] Run model benchmark     [0] Back"),
        ],
        output,
    )


def show_settings_categories(profile, output=print):
    panel(tr("settings categories"), [
        tr("Active profile: {profile}").format(profile=profile), "",
        tr("[1] AI profile"),
        tr("[2] Sampling"),
        tr("[3] Context and generation"),
        tr("[4] Model and performance"),
        tr("[5] Instructions and output"),
        tr("[6] Conversation backups"),
        tr("[B] Run model benchmark"),
        tr("[0] Back"),
    ], output)


def show_setting_group(title, rows, output=print):
    panel(title, [*rows, "", tr("[0] Back")], output)


def show_backups(summaries, output=print):
    panel(tr("saved chats"), summaries or [tr("No chat backups found.")], output)


def show_conversation(messages, output=print):
    lines = []
    for message in messages[-12:]:
        role = tr("You") if message.get("papel") == "usuario" else tr("Model")
        text = message.get("conteudo", "").replace("\n", " ")
        lines.append(f"{role}: {text}")
    panel(tr("chat preview (last 12 messages)"), lines or [tr("Empty conversation.")], output)


def show_mcp(local_enabled, servers, folder, output=print):
    lines = [
        tr("Local MCP: {value}").format(value=_status(local_enabled)),
        tr("Integrations folder: {folder}").format(folder=folder),
        "",
        tr("[1] Toggle local MCP"),
        tr("[2] List external integrations"),
        tr("[3] Add stdio MCP server"),
        tr("[4] Remove integration"),
        tr("[5] Show folder path"),
        tr("[0] Back"),
    ]
    lines.extend(
        f"- {server['nome']} ({tr('active') if server.get('habilitado', True) else tr('inactive')})"
        for server in servers
    )
    panel(tr("MCP and integrations"), lines, output)


def show_message(message, output=print):
    panel(tr("system message"), [message], output)
