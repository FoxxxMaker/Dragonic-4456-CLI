"""BIOS-inspired terminal panels."""

import os
import sys
import textwrap

from colorama import Fore, Style
from prompt_toolkit import PromptSession
from prompt_toolkit.key_binding import KeyBindings
from i18n import LANGUAGES, LANGUAGE_CHOICES, get_language, tr


WIDTH = 76
_DEFAULT_OUTPUT = print
_DEFAULT_INPUT = input
_menu_keys = KeyBindings()


@_menu_keys.add("escape", eager=True)
def _back(event):
    event.app.exit(result="0")


def read_choice(message, input_fn=None):
    """Esc is the keyboard shortcut for the numbered Back option."""
    reader = input_fn or input
    if reader is _DEFAULT_INPUT and sys.stdin.isatty() and sys.stdout.isatty():
        session = PromptSession(key_bindings=_menu_keys)
        session.app.ttimeoutlen = 0.08
        return session.prompt(message).strip()
    answer = reader(message).strip()
    return "0" if answer == "\x1b" else answer


def clear_screen():
    # CLS may fail when stdout is redirected to a file or PowerShell pipeline.
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def _line(text="", vertical="║"):
    text = str(text)[: WIDTH - 4]
    return f"{Fore.LIGHTCYAN_EX}{vertical}{Style.RESET_ALL} {text:<{WIDTH - 4}} {Fore.LIGHTCYAN_EX}{vertical}{Style.RESET_ALL}"


def panel(title, lines, output=print):
    # Default print may target a legacy Windows code page or redirected stream.
    # Keep Unicode for UTF-8 consoles and for injected output callbacks, whose
    # encoding is not ours to choose. Do not reconfigure the caller's stream.
    encoding = getattr(sys.stdout, "encoding", None) if output is _DEFAULT_OUTPUT else None
    top_left, top_right, mid_left, mid_right, bottom_left, bottom_right, horizontal, vertical = "╔╗╠╣╚╝═║"
    if encoding:
        try:
            "╔╗╠╣╚╝═║".encode(encoding)
        except UnicodeEncodeError:
            top_left = top_right = mid_left = mid_right = bottom_left = bottom_right = "+"
            horizontal, vertical = "-", "|"

    def emit(text):
        if encoding:
            # Preserve encodable text (including Portuguese accents); escape
            # only unrepresentable user content, instead of crashing the menu.
            text = text.encode(encoding, errors="backslashreplace").decode(encoding)
        output(text)

    def border(left, right):
        emit(f"{Fore.LIGHTCYAN_EX}{left}{horizontal * (WIDTH - 2)}{right}{Style.RESET_ALL}")

    border(top_left, top_right)
    emit(_line(f"DRAGONIC 4456 // {title.upper()}", vertical))
    border(mid_left, mid_right)
    for line in lines:
        emit(_line(line, vertical))
    border(bottom_left, bottom_right)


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
            tr("[0] Back (Esc)"),
        ],
        output,
    )
    return read_choice(tr("Select an option: "), input_fn)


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
        tr("[7] Chat format by model"),
        tr("[8] Thinking mode"),
        tr("[B] Run model benchmark"),
        tr("[0] Back (Esc)"),
    ], output)


def show_setting_group(title, rows, output=print):
    panel(title, [*rows, "", tr("[0] Back (Esc)")], output)


def choose_number(title, options, *details):
    """Display numbered labels and return the stable key, or None for Back."""
    choices = {str(i): key for i, key in enumerate(options, 1)}
    rows = list(details)
    for number, key in choices.items():
        rows.extend(textwrap.wrap(f"[{number}] {options[key]}", WIDTH - 4, subsequent_indent="     "))
    clear_screen()
    show_setting_group(title, rows)
    while True:
        answer = read_choice(tr("Select an option: "))
        if answer == "0":
            return None
        if answer in choices:
            return choices[answer]
        print(tr("Invalid option."))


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
        tr("[0] Back (Esc)"),
    ]
    lines.extend(
        f"- {server['nome']} ({tr('active') if server.get('habilitado', True) else tr('inactive')})"
        for server in servers
    )
    panel(tr("MCP and integrations"), lines, output)


def show_message(message, output=print):
    panel(tr("system message"), [message], output)
