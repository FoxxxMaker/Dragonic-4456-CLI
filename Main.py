import atexit
import logging
import os
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from i18n import LANGUAGE_CHOICES, tr


def configure_logging():
    """Record local diagnostics without cluttering the terminal."""
    logger = logging.getLogger("dragonic")
    if logger.handlers:
        return
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        folder = Path(__file__).resolve().parent / "logs"
        folder.mkdir(exist_ok=True)
        handler = RotatingFileHandler(
            folder / "dragonic.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    ))
    logger.addHandler(handler)


if __name__ == "__main__":
    if os.name == "nt" and not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        # Windows terminal streams already support Unicode; redirected streams
        # may otherwise use a legacy code page and fail on the menu/path text.
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    configure_logging()
    logging.getLogger("dragonic.main").info("Starting Dragonic")

    def log_shutdown():
        logging.getLogger("dragonic.main").info("Dragonic shut down")
        logging.shutdown()

    atexit.register(log_shutdown)

try:
    from colorama import Fore, Style, init

    import Backup_Chat as BACKUP
    import Benchmark
    import Model_Loader as MODEL_LOADER
    import Template_Manager as Templates
    import Chat as CHAT
    import Profiles as PROFILES
    import Check_Size as RESOURCE_CHECKS
    import Interface_CLI as INTERFACE
    import MCP_Integrations as MCP_INTEGRATIONS
except Exception:
    logging.getLogger("dragonic.main").exception("Failed to import Dragonic dependencies")
    raise


LOG = logging.getLogger("dragonic.main")
PROJECT_ROOT = Path(__file__).resolve().parent
MODELS_DIRECTORY = PROJECT_ROOT / "Models"
VERSION_LABEL = "v4.1.0-WindowsExperimental BETA"


def resolve_model_path(value):
    """Resolve relative model paths against the project, never the current shell."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else PROJECT_ROOT / path


def list_models(folder=MODELS_DIRECTORY):
    # iterdir surfaces access errors rather than silently hiding them.
    try:
        return sorted(path for path in Path(folder).iterdir()
                      if path.suffix.lower() == ".gguf" and path.is_file())
    except FileNotFoundError:
        return []


def show_models(models, output=print):
    output(tr("Available models:"))
    for number, file in enumerate(models, start=1):
        output(f"[{number}] - {file.name}")
    output(tr("[0] Back (Esc)"))


def load_model(input_fn=None, output=print, folder=None, *, for_settings=False):
    if folder is None:
        folder = resolve_model_path(CHAT.config.get("models_directory", "Models"))
    models = list_models(folder)
    if not models:
        output(tr("No .gguf models were found in the Models folder."))
        if for_settings:
            input(tr("Press ENTER to continue: "))
        return None
    if for_settings:
        return INTERFACE.choose_number(tr("Choose a model"), {p: p.name for p in models},
                                       tr("Only this model's chat format will change."))
    show_models(models, output)
    saved = CHAT.config.get("last_model_path", "")
    last = resolve_model_path(saved) if saved else None
    if last in models:
        output(tr("Press ENTER to reload the last model: {name}").format(name=last.name))
    while True:
        try:
            choice = INTERFACE.read_choice(tr("Enter the number of the model to load: "), input_fn)
            if choice == "0":
                return None
            if not choice and last in models:
                return last
            index = int(choice) - 1
        except ValueError:
            output(tr("Enter only the number of a listed model."))
            continue
        if 0 <= index < len(models):
            return models[index]
        output(tr("Choose a number between 1 and {count}.").format(count=len(models)))


def get_model():
    path = None
    try:
        path = load_model()
        if path is None or not RESOURCE_CHECKS.check_size(path):
            return None
        LOG.info("Loading model %s; n_ctx=%s; n_gpu_layers=%s",
                 path.name, CHAT.config.get("n_ctx", 2048), CHAT.config.get("n_gpu_layers", 0))
        model_options = {}
        if CHAT.config.get("disable_thinking"):
            model_options["disable_thinking"] = True
        choice = CHAT.template_choice(path)
        if choice != "auto":
            model_options["template_choice"] = choice
        if CHAT.config.get("n_threads", 0) > 0:
            model_options["n_threads"] = CHAT.config["n_threads"]
        model = MODEL_LOADER.load_model(
            path, CHAT.config.get("n_ctx", 2048),
            CHAT.config.get("n_gpu_layers", 0), **model_options,
        )
    except (EOFError, KeyboardInterrupt):
        return None
    except Exception as error:
        LOG.exception("Failed to select or load model %s", path)
        # Do not truncate native DLL or Unicode path errors in the fixed-width panel.
        INTERFACE.show_message(tr("Could not load the model. See the error below."))
        print(f"{type(error).__name__}: {error}")
        try:
            input(tr("Press ENTER to return: "))
        except (EOFError, KeyboardInterrupt):
            pass
        return None
    if model is None:
        return None
    LOG.info("Model loaded: %s", path.name)
    if Templates.current(model):
        if choice != "auto" and Templates.current(model).choice == "auto":
            try:
                CHAT.change_template(None, path, "auto")
            except (OSError, TypeError, ValueError) as error:
                print(tr("Could not save the configuration: {error}").format(error=error))
        INTERFACE.panel(tr("Model information"), [
            path.name, Templates.architecture(model), *CHAT.template_info(model),
            tr("/templates lists options. Use /template info for details."),
        ])
    # Only remember successfully initialized models. Failure to save must not
    # discard a usable loaded model, nor overwrite an earlier valid selection.
    try:
        relative = path.relative_to(PROJECT_ROOT)
        persisted = relative.as_posix()
    except ValueError:
        persisted = str(path.absolute())
    if CHAT.config.get("last_model_path") != persisted:
        if not _save_change("last_model_path", persisted):
            LOG.warning("Model loaded but last selection could not be saved")
    return model, path.name


def _save_change(key, value):
    proposed = {**CHAT.config, key: value}
    if key in PROFILES.PRESET_KEYS and proposed.get("profile") != "custom":
        proposed["profile"] = "custom"
    validated_configuration = CHAT.validate_config(proposed)
    if validated_configuration.get(key) != value:
        INTERFACE.show_message(
            tr("Rejected value for {key}; check the limits in the documentation.").format(key=key)
        )
        return False
    previous = CHAT.config.copy()
    CHAT.config.clear()
    CHAT.config.update(validated_configuration)
    try:
        CHAT.save_config()
    except (OSError, TypeError, ValueError) as error:
        LOG.exception("Failed to save configuration")
        CHAT.config.clear()
        CHAT.config.update(previous)
        INTERFACE.show_message(tr("Could not save the configuration: {error}").format(error=error))
        return False
    return True


def _edit_number(key, value_type, minimum, label):
    try:
        value = value_type(input(tr("New value for {label}: ").format(label=label)).strip())
        if value < minimum:
            raise ValueError
    except ValueError:
        INTERFACE.show_message(tr("Use a number greater than or equal to {minimum}.").format(minimum=minimum))
        input(tr("Press ENTER to continue: "))
        return
    _save_change(key, value)


SETTINGS_GROUPS = {
    "2": ( "Sampling", [
        ("temperature", "Temperature", "float", 0.0),
        ("top_p", "Top P", "float", 0.01),
        ("top_k", "Top K", "int", 0),
        ("min_p", "Min P", "float", 0.0),
        ("repeat_penalty", "Repeat penalty", "float", 0.1),
        ("seed", "Seed (-1 = random)", "int", -1),
    ]),
    "3": ("Context and generation", [
        ("max_tokens", "Maximum output tokens", "int", 1),
        ("n_ctx", "Model context", "int", 128),
        ("historico_max_mensagens", "Prompt history", "int", 0),
    ]),
    "4": ("Model and performance", [
        ("n_gpu_layers", "GPU layers (-1 = all)", "int", -1),
        ("n_threads", "CPU threads (0 = automatic)", "int", 0),
        ("chat_format", "Default chat format", "format", None),
        ("models_directory", "Models folder", "path", None),
    ]),
    "5": ("Instructions and output", [
        ("system_prompt", "System prompt", "text", None),
        ("stop", "Stop sequences", "stop", None),
        ("echo", "Echo prompt", "bool", None),
        ("mcp_local_habilitado", "Local MCP", "bool", None),
    ]),
    "6": ("Conversation backups", [
        ("backup_chats_habilitado", "Save backups", "bool", None),
        ("diretorio_backup_chats", "Backup folder", "text", None),
    ]),
}


def _format_label(value):
    if value == "auto":
        return tr("Automatic")
    if value == "text":
        return tr("Plain text")
    return f"{tr('Manual')} ({value})"


def _choose_format(path=None):
    current = CHAT.template_choice(path) if path else CHAT.config["chat_format"]
    return INTERFACE.choose_number(
        tr("Chat format") if path else tr("Default chat format"),
        {
            "auto": tr("Automatic - detect the template"),
            "manual": tr("Manual - choose a template") if path else tr("Manual - choose a model and template"),
            "text": tr("Plain text - no template"),
        },
        path.name if path else tr("Defaults apply to models without a saved preference."),
        tr("Current preference: {choice}").format(choice=_format_label(current)), "",
    )


def _configure_chat_format(by_model=False):
    """The model and mode screens swap order when editing the default."""
    try:
        path = mode = None
        while True:
            if by_model:
                path = path or load_model(for_settings=True)
                if not path:
                    return
                mode = _choose_format(path)
                if not mode:
                    path = None
                    continue
            else:
                mode = mode or _choose_format()
                if not mode:
                    return
                if mode != "manual":
                    _save_change("chat_format", mode)
                    return
                path = load_model(for_settings=True)
                if not path:
                    mode = None
                    continue
            if mode == "manual":
                choice = INTERFACE.choose_number(tr("Choose a template"), Templates.available(), path.name, "")
                if not choice:
                    continue
                mode = choice
            mode = CHAT.change_template(None, path, mode)
            print(tr("Saved for {model}: {format}").format(model=path.name, format=_format_label(mode)))
            break
    except (ValueError, OSError, TypeError, RuntimeError, ImportError) as error:
        print(tr("Template error: {error}").format(error=error))
    input(tr("Press ENTER to continue: "))


def _setting_value(key):
    value = CHAT.config.get(key, CHAT.DEFAULT_CONFIG.get(key))
    if key == "chat_format":
        return _format_label(value)
    if isinstance(value, bool):
        return tr("ENABLED") if value else tr("DISABLED")
    if isinstance(value, list):
        value = " | ".join(value) or tr("(none)")
    return str(value).replace("\n", " ")[:44]


def _change_setting(key, label, kind, minimum):
    if kind in ("int", "float"):
        _edit_number(key, int if kind == "int" else float, minimum, tr(label))
        if key == "n_gpu_layers" and CHAT.config.get(key) and not MODEL_LOADER.gpu_available():
            INTERFACE.show_message(tr(
                "GPU layers were requested, but this llama-cpp-python build is CPU-only."
            ))
            input(tr("Press ENTER to continue: "))
    elif kind == "bool":
        _save_change(key, not CHAT.config.get(key, False))
    elif kind == "format":
        _configure_chat_format()
    elif kind == "stop":
        value = input(tr("Stop sequences separated by | (empty clears all): "))
        _save_change(key, [item.strip() for item in value.split("|") if item.strip()])
    elif kind == "path":
        value = input(tr("New value for {label}: ").format(label=tr(label))).strip()
        # Explorer's Copy as path may include surrounding double quotes.
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        try:
            if not value or not resolve_model_path(value).is_dir():
                raise ValueError(tr("Models folder does not exist."))
            # Check actual directory access before persisting.
            list_models(resolve_model_path(value))
        except (OSError, ValueError, RuntimeError) as error:
            print(f"{type(error).__name__}: {error}")
            input(tr("Press ENTER to continue: "))
        else:
            _save_change(key, value)
    elif kind == "text":
        value = input(tr("New value for {label}: ").format(label=tr(label))).strip()
        if value:
            _save_change(key, value)


def _configure_group(group_id):
    title, fields = SETTINGS_GROUPS[group_id]
    while True:
        INTERFACE.clear_screen()
        rows = [f"[{index}] {tr(label)}: {_setting_value(key)}"
                for index, (key, label, _, _) in enumerate(fields, 1)]
        INTERFACE.show_setting_group(tr(title), rows)
        choice = INTERFACE.read_choice(tr("Select a field to change: "))
        if choice == "0":
            return
        if choice.isdecimal() and 1 <= int(choice) <= len(fields):
            _change_setting(*fields[int(choice) - 1])
        else:
            INTERFACE.show_message(tr("Invalid option."))
            input(tr("Press ENTER to continue: "))


def _configure_profile():
    while True:
        INTERFACE.clear_screen()
        active = tr(PROFILES.PROFILE_NAMES.get(CHAT.config.get("profile", "custom"), "Custom"))
        INTERFACE.show_setting_group(tr("AI profile"), [
            tr("Active profile: {profile}").format(profile=active), "",
            tr("[1] Coding"), tr("[2] Productivity"), tr("[3] Custom"),
        ])
        choice = INTERFACE.read_choice(tr("Select a profile: "))
        if choice == "0":
            return
        name = {"1": "coding", "2": "productivity", "3": "custom"}.get(choice)
        if name is None:
            INTERFACE.show_message(tr("Invalid option."))
            input(tr("Press ENTER to continue: "))
            continue
        try:
            CHAT.select_profile(name)
        except (OSError, ValueError, TypeError) as error:
            INTERFACE.show_message(tr("Could not save the configuration: {error}").format(error=error))
        else:
            INTERFACE.show_message(tr("Active profile: {profile}.").format(
                profile=tr(PROFILES.PROFILE_NAMES[name])
            ))
        input(tr("Press ENTER to continue: "))


def configure_system():
    """Compact category menu; individual parameters appear only on selection."""
    while True:
        INTERFACE.clear_screen()
        INTERFACE.show_settings_categories(
            tr(PROFILES.PROFILE_NAMES.get(CHAT.config.get("profile", "custom"), "Custom"))
        )
        choice = INTERFACE.read_choice(tr("Select a settings category: ")).lower()
        if choice == "0":
            return
        if choice == "1":
            _configure_profile()
        elif choice == "7":
            _configure_chat_format(by_model=True)
        elif choice == "8":
            options = {False: tr("Use the template default"), True: tr("Disable when supported")}
            current = options[CHAT.config.get("disable_thinking", False)]
            value = INTERFACE.choose_number(
                tr("Thinking mode"), options,
                tr("Current preference: {choice}").format(choice=current),
                tr("Applies to all chat templates that support this setting."), "",
            )
            if value is not None:
                _save_change("disable_thinking", value)
        elif choice in SETTINGS_GROUPS:
            _configure_group(choice)
        elif choice == "b":
            loaded = get_model()
            if loaded is not None:
                model, _ = loaded
                try:
                    result = Benchmark.run(model, CHAT.config)
                    INTERFACE.show_message(
                        tr("{tokens} tokens in {duration:.2f}s ({speed:.2f} tokens/s).").format(
                            tokens=result["tokens"], duration=result["duracao_segundos"],
                            speed=result["tokens_por_segundo"],
                        )
                    )
                    input(tr("Press ENTER to return to settings: "))
                finally:
                    if hasattr(model, "close"):
                        model.close()
                    del model
        else:
            INTERFACE.show_message(tr("Invalid option."))
            input(tr("Press ENTER to continue: "))


def change_language():
    """Persist a selected interface language without restarting the program."""
    while True:
        choice = INTERFACE.show_language_menu()
        if choice == "0":
            return
        language = LANGUAGE_CHOICES.get(choice)
        if language is None:
            INTERFACE.show_message(tr("Invalid option."))
            input(tr("Press ENTER to continue: "))
            continue
        if _save_change("language", language):
            INTERFACE.show_message(tr("Interface language changed."))
        input(tr("Press ENTER to return: "))
        return


def manage_chats():
    backups = BACKUP.list_backups(CHAT.config.get("diretorio_backup_chats", "backups_chats"))
    summaries = [f"[{index}] {file.name}" for index, file in enumerate(backups, start=1)]
    INTERFACE.clear_screen()
    INTERFACE.show_backups(summaries)
    if not backups:
        input(tr("Press ENTER to return: "))
        return
    try:
        index = int(INTERFACE.read_choice(tr("Choose a chat (0 or Esc to return): "))) - 1
    except ValueError:
        return
    if index < 0 or index >= len(backups):
        return
    try:
        backup = BACKUP.load_backup(backups[index])
    except (OSError, ValueError):
        LOG.exception("Failed to open backup %s", backups[index].name)
        INTERFACE.show_message(tr("Could not open this backup."))
        input(tr("Press ENTER to return: "))
        return
    INTERFACE.clear_screen()
    INTERFACE.show_conversation(backup["mensagens"])
    if INTERFACE.read_choice(tr("[1] Resume this chat  [0] Back (Esc): ")) == "1":
        loaded = get_model()
        if loaded is not None:
            model, model_name = loaded
            try:
                CHAT.chat(
                    model,
                    initial_history=backup["mensagens"],
                    system_prompt=backup.get("system_prompt"),
                    model_name=model_name,
                )
            finally:
                if hasattr(model, "close"):
                    model.close()


def manage_mcp():
    while True:
        servers = MCP_INTEGRATIONS.list_servers()
        INTERFACE.clear_screen()
        INTERFACE.show_mcp(
            CHAT.config.get("mcp_local_habilitado", True),
            servers,
            MCP_INTEGRATIONS.SERVERS_DIRECTORY,
        )
        choice = INTERFACE.read_choice(tr("Select an MCP option: "))
        if choice == "0":
            return
        if choice == "1":
            _save_change("mcp_local_habilitado", not CHAT.config.get("mcp_local_habilitado", True))
        elif choice == "2":
            input(tr("Press ENTER to return: "))
        elif choice == "3":
            name = input(tr("Integration name: "))
            command = input(tr("Command (e.g., npx): "))
            arguments = [item.strip() for item in input(tr("Arguments separated by |: ")).split("|") if item.strip()]
            try:
                MCP_INTEGRATIONS.add_server(name, command, arguments)
            except ValueError as error:
                INTERFACE.show_message(str(error))
                input(tr("Press ENTER to continue: "))
        elif choice == "4":
            try:
                MCP_INTEGRATIONS.remove_server(input(tr("Name of the integration to remove: ")))
            except ValueError as error:
                INTERFACE.show_message(str(error))
                input(tr("Press ENTER to continue: "))
        elif choice == "5":
            INTERFACE.show_message(tr("MCP folder: {folder}").format(folder=MCP_INTEGRATIONS.SERVERS_DIRECTORY))
            input(tr("Press ENTER to return: "))
        else:
            INTERFACE.show_message(tr("Invalid MCP option."))
            input(tr("Press ENTER to continue: "))


def show_startup():
    init()
    INTERFACE.clear_screen()
    for color, line in [
        (Fore.LIGHTCYAN_EX, "   ______________________      /\\"),
        (Fore.CYAN, "            ________          \\/"),
        (Fore.LIGHTBLUE_EX, "            ______            /\\"),
        (Fore.BLUE, "   _____________________)"),
    ]:
        print(color + line)
    print(Style.RESET_ALL + "=" * 30)
    print(tr("Dragonic 4456 Console {version} // BIOS MODE").format(version=VERSION_LABEL))
    for i in range(21):
        sys.stdout.write(f"\r[{'#' * i}{' ' * (20 - i)}] {i * 5}%")
        sys.stdout.flush()
        time.sleep(0.15)
    print(tr("\nSystem ready!"))


def main():
    show_startup()
    input(tr("Press ENTER to access the console: "))
    while True:
        choice = INTERFACE.show_main_menu()
        if choice == "1":
            loaded = get_model()
            if loaded is not None:
                model, model_name = loaded
                try:
                    CHAT.chat(model, model_name=model_name)
                finally:
                    if hasattr(model, "close"):
                        model.close()
                    del model
        elif choice == "2":
            configure_system()
        elif choice == "3":
            manage_chats()
        elif choice == "4":
            manage_mcp()
        elif choice == "6":
            change_language()
        elif choice == "5":
            INTERFACE.show_message(tr("Dragonic shut down. See you next time!"))
            return
        else:
            INTERFACE.show_message(tr("Invalid option. Choose a listed number."))
            input(tr("Press ENTER to try again: "))


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        LOG.info("Console input ended")
    except Exception:
        LOG.exception("Unexpected console failure")
        print(tr("An unexpected error occurred. Check the Dragonic log or error output."))
        raise SystemExit(1)
