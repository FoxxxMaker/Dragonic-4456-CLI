import atexit
import logging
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
    import Chat as CHAT
    import Check_Size as RESOURCE_CHECKS
    import Interface_CLI as INTERFACE
    import MCP_Integrations as MCP_INTEGRATIONS
except Exception:
    logging.getLogger("dragonic.main").exception("Failed to import Dragonic dependencies")
    raise


LOG = logging.getLogger("dragonic.main")
MODELS_DIRECTORY = Path(__file__).resolve().parent / "Models"
VERSION_LABEL = "V4.0.0 BETA"


def list_models(folder=MODELS_DIRECTORY):
    return sorted(Path(folder).glob("*.gguf"))


def show_models(models, output=print):
    output(tr("Available models:"))
    for number, file in enumerate(models, start=1):
        output(f"[{number}] - {file.name}")


def load_model(input_fn=input, output=print, folder=MODELS_DIRECTORY):
    models = list_models(folder)
    if not models:
        output(tr("No .gguf models were found in the Models folder."))
        return None
    show_models(models, output)
    while True:
        try:
            index = int(input_fn(tr("Enter the number of the model to load: ")).strip()) - 1
        except ValueError:
            output(tr("Enter only the number of a listed model."))
            continue
        if 0 <= index < len(models):
            return models[index]
        output(tr("Choose a number between 1 and {count}.").format(count=len(models)))


def get_model():
    path = load_model()
    if path is None or not RESOURCE_CHECKS.check_size(path):
        return None
    LOG.info("Loading model %s; n_ctx=%s; n_gpu_layers=%s",
             path.name, CHAT.config.get("n_ctx", 2048), CHAT.config.get("n_gpu_layers", 0))
    try:
        model = MODEL_LOADER.load_model(
            path,
            CHAT.config.get("n_ctx", 2048),
            CHAT.config.get("n_gpu_layers", 0),
        )
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        LOG.exception("Failed to load model %s", path.name)
        INTERFACE.show_message(str(error))
        input(tr("Press ENTER to return: "))
        return None
    if model is None:
        return None
    LOG.info("Model loaded: %s", path.name)
    return model, path.name


def _save_change(key, value):
    validated_configuration = CHAT.validate_config({**CHAT.config, key: value})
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


def configure_system():
    while True:
        INTERFACE.clear_screen()
        INTERFACE.show_config(CHAT.config)
        choice = input(tr("Select a field to change: ")).strip().lower()
        if choice == "0":
            return
        if choice == "1":
            value = input(tr("New system prompt: ")).strip()
            if value:
                _save_change("system_prompt", value)
        elif choice == "2":
            _edit_number("temperature", float, 0.0, tr("temperature"))
        elif choice == "3":
            _edit_number("max_tokens", int, 1, tr("maximum tokens"))
        elif choice == "4":
            _edit_number("n_ctx", int, 128, tr("model context"))
        elif choice == "5":
            _edit_number("historico_max_mensagens", int, 0, tr("prompt history"))
        elif choice == "6":
            value = input(tr("Stop sequences separated by | (empty clears all): "))
            _save_change("stop", [item.strip() for item in value.split("|") if item.strip()])
        elif choice == "7":
            _save_change("echo", not CHAT.config["echo"])
        elif choice == "8":
            _save_change("backup_chats_habilitado", not CHAT.config.get("backup_chats_habilitado", True))
        elif choice == "9":
            value = input(tr("Backup folder: ")).strip()
            if value:
                _save_change("diretorio_backup_chats", value)
        elif choice == "10":
            try:
                layers = int(input(tr("Vulkan/CUDA GPU layers (-1 for all, 0 for CPU): ")).strip())
                if layers < -1:
                    raise ValueError
            except ValueError:
                INTERFACE.show_message(tr("Use -1, 0, or a positive integer."))
                input(tr("Press ENTER to continue: "))
                continue
            _save_change("n_gpu_layers", layers)
            if layers and not MODEL_LOADER.gpu_available():
                INTERFACE.show_message(
                    tr("Configuration saved, but the current wheel is still CPU-only. "
                    "Run install_windows.ps1 -Backend Vulkan or -Backend CUDA.")
                )
                input(tr("Press ENTER to continue: "))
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
        index = int(input(tr("Choose a chat (0 to return): "))) - 1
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
    if input(tr("[1] Resume this chat  [0] Back: ")).strip() == "1":
        loaded = get_model()
        if loaded is not None:
            model, model_name = loaded
            CHAT.chat(
                model,
                initial_history=backup["mensagens"],
                system_prompt=backup.get("system_prompt"),
                model_name=model_name,
            )


def manage_mcp():
    while True:
        servers = MCP_INTEGRATIONS.list_servers()
        INTERFACE.clear_screen()
        INTERFACE.show_mcp(
            CHAT.config.get("mcp_local_habilitado", True),
            servers,
            MCP_INTEGRATIONS.SERVERS_DIRECTORY,
        )
        choice = input(tr("Select an MCP option: ")).strip()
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
    except Exception:
        LOG.exception("Unexpected console failure")
        print(tr("An unexpected error occurred. Check the Dragonic log or error output."))
        raise SystemExit(1)
