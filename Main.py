import atexit
import logging
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configurar_logging():
    """Record local diagnostics without cluttering the terminal."""
    logger = logging.getLogger("dragonic")
    if logger.handlers:
        return
    logger.setLevel(logging.INFO)
    logger.propagate = False
    try:
        pasta = Path(__file__).resolve().parent / "logs"
        pasta.mkdir(exist_ok=True)
        handler = RotatingFileHandler(
            pasta / "dragonic.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s"
    ))
    logger.addHandler(handler)


if __name__ == "__main__":
    configurar_logging()
    logging.getLogger("dragonic.main").info("Starting Dragonic")

    def registrar_encerramento():
        logging.getLogger("dragonic.main").info("Dragonic shut down")
        logging.shutdown()

    atexit.register(registrar_encerramento)

try:
    from colorama import Fore, Style, init

    import Backup_Chat as BACKUP
    import Benchmark
    import Carregar_Modelo as CM
    import Chat as CH
    import Checar_Tamanho as CHK
    import Interface_CLI as INTERFACE
    import MCP_Integracoes as MCP_INTEGRACOES
except Exception:
    logging.getLogger("dragonic.main").exception("Failed to import Dragonic dependencies")
    raise


LOG = logging.getLogger("dragonic.main")
DIRETORIO_MODELOS = Path(__file__).resolve().parent / "Models"


def listar_modelos(pasta=DIRETORIO_MODELOS):
    return sorted(Path(pasta).glob("*.gguf"))


def Mostrar_Modelos(modelos, saida=print):
    saida("Available models:")
    for numero, arquivo in enumerate(modelos, start=1):
        saida(f"[{numero}] - {arquivo.name}")


def carregar_modelo(entrada=input, saida=print, pasta=DIRETORIO_MODELOS):
    modelos = listar_modelos(pasta)
    if not modelos:
        saida("No .gguf models were found in the Models folder.")
        return None
    Mostrar_Modelos(modelos, saida)
    while True:
        try:
            indice = int(entrada("Enter the number of the model to load: ").strip()) - 1
        except ValueError:
            saida("Enter only the number of a listed model.")
            continue
        if 0 <= indice < len(modelos):
            return modelos[indice]
        saida(f"Choose a number between 1 and {len(modelos)}.")


def obter_modelo():
    path = carregar_modelo()
    if path is None or not CHK.checar_tamanho(path):
        return None
    LOG.info("Loading model %s; n_ctx=%s; n_gpu_layers=%s",
             path.name, CH.config.get("n_ctx", 2048), CH.config.get("n_gpu_layers", 0))
    try:
        modelo = CM.carregar_modelo(
            path,
            CH.config.get("n_ctx", 2048),
            CH.config.get("n_gpu_layers", 0),
        )
    except (ImportError, OSError, RuntimeError, ValueError) as erro:
        LOG.exception("Failed to load model %s", path.name)
        INTERFACE.mostrar_mensagem(str(erro))
        input("Press ENTER to return: ")
        return None
    if modelo is None:
        return None
    LOG.info("Model loaded: %s", path.name)
    return modelo, path.name


def _salvar_alteracao(chave, valor):
    configuracao_validada = CH.validar_configuracao({**CH.config, chave: valor})
    if configuracao_validada.get(chave) != valor:
        INTERFACE.mostrar_mensagem(
            f"Rejected value for {chave}; check the limits in the documentation."
        )
        return False
    anterior = CH.config.copy()
    CH.config.clear()
    CH.config.update(configuracao_validada)
    try:
        CH.salvar_configuracao()
    except (OSError, TypeError, ValueError) as erro:
        LOG.exception("Failed to save configuration")
        CH.config.clear()
        CH.config.update(anterior)
        INTERFACE.mostrar_mensagem(f"Could not save the configuration: {erro}")
        return False
    return True


def _editar_numero(chave, tipo, minimo, rotulo):
    try:
        valor = tipo(input(f"New value for {rotulo}: ").strip())
        if valor < minimo:
            raise ValueError
    except ValueError:
        INTERFACE.mostrar_mensagem(f"Use a number greater than or equal to {minimo}.")
        input("Press ENTER to continue: ")
        return
    _salvar_alteracao(chave, valor)


def configurar_sistema():
    while True:
        INTERFACE.limpar_tela()
        INTERFACE.mostrar_configuracao(CH.config)
        escolha = input("Select a field to change: ").strip().lower()
        if escolha == "0":
            return
        if escolha == "1":
            valor = input("New system prompt: ").strip()
            if valor:
                _salvar_alteracao("system_prompt", valor)
        elif escolha == "2":
            _editar_numero("temperature", float, 0.0, "temperature")
        elif escolha == "3":
            _editar_numero("max_tokens", int, 1, "maximum tokens")
        elif escolha == "4":
            _editar_numero("n_ctx", int, 128, "model context")
        elif escolha == "5":
            _editar_numero("historico_max_mensagens", int, 0, "prompt history")
        elif escolha == "6":
            valor = input("Stop sequences separated by | (empty clears all): ")
            _salvar_alteracao("stop", [item.strip() for item in valor.split("|") if item.strip()])
        elif escolha == "7":
            _salvar_alteracao("echo", not CH.config["echo"])
        elif escolha == "8":
            _salvar_alteracao("backup_chats_habilitado", not CH.config.get("backup_chats_habilitado", True))
        elif escolha == "9":
            valor = input("Backup folder: ").strip()
            if valor:
                _salvar_alteracao("diretorio_backup_chats", valor)
        elif escolha == "10":
            try:
                camadas = int(input("Vulkan/CUDA GPU layers (-1 for all, 0 for CPU): ").strip())
                if camadas < -1:
                    raise ValueError
            except ValueError:
                INTERFACE.mostrar_mensagem("Use -1, 0, or a positive integer.")
                input("Press ENTER to continue: ")
                continue
            _salvar_alteracao("n_gpu_layers", camadas)
            if camadas and not CM.gpu_disponivel():
                INTERFACE.mostrar_mensagem(
                    "Configuration saved, but the current wheel is still CPU-only. "
                    "Run install_windows.ps1 -Backend Vulkan or -Backend CUDA."
                )
                input("Press ENTER to continue: ")
        elif escolha == "b":
            carregado = obter_modelo()
            if carregado is not None:
                modelo, _ = carregado
                try:
                    resultado = Benchmark.executar(modelo, CH.config)
                    INTERFACE.mostrar_mensagem(
                        f"{resultado['tokens']} tokens in {resultado['duracao_segundos']:.2f}s "
                        f"({resultado['tokens_por_segundo']:.2f} tokens/s)."
                    )
                    input("Press ENTER to return to settings: ")
                finally:
                    if hasattr(modelo, "close"):
                        modelo.close()
                    del modelo
        else:
            INTERFACE.mostrar_mensagem("Invalid option.")
            input("Press ENTER to continue: ")


def gerenciar_chats():
    backups = BACKUP.listar_backups(CH.config.get("diretorio_backup_chats", "backups_chats"))
    resumos = [f"[{indice}] {arquivo.name}" for indice, arquivo in enumerate(backups, start=1)]
    INTERFACE.limpar_tela()
    INTERFACE.mostrar_backups(resumos)
    if not backups:
        input("Press ENTER to return: ")
        return
    try:
        indice = int(input("Choose a chat (0 to return): ")) - 1
    except ValueError:
        return
    if indice < 0 or indice >= len(backups):
        return
    try:
        backup = BACKUP.carregar_backup(backups[indice])
    except (OSError, ValueError):
        LOG.exception("Failed to open backup %s", backups[indice].name)
        INTERFACE.mostrar_mensagem("Could not open this backup.")
        input("Press ENTER to return: ")
        return
    INTERFACE.limpar_tela()
    INTERFACE.mostrar_conversa(backup["mensagens"])
    if input("[1] Resume this chat  [0] Back: ").strip() == "1":
        carregado = obter_modelo()
        if carregado is not None:
            modelo, nome_modelo = carregado
            CH.chat(
                modelo,
                historico_inicial=backup["mensagens"],
                system_prompt=backup.get("system_prompt"),
                nome_modelo=nome_modelo,
            )


def gerenciar_mcp():
    while True:
        servidores = MCP_INTEGRACOES.listar_servidores()
        INTERFACE.limpar_tela()
        INTERFACE.mostrar_mcp(
            CH.config.get("mcp_local_habilitado", True),
            servidores,
            MCP_INTEGRACOES.DIRETORIO_SERVIDORES,
        )
        escolha = input("Select an MCP option: ").strip()
        if escolha == "0":
            return
        if escolha == "1":
            _salvar_alteracao("mcp_local_habilitado", not CH.config.get("mcp_local_habilitado", True))
        elif escolha == "2":
            input("Press ENTER to return: ")
        elif escolha == "3":
            nome = input("Integration name: ")
            comando = input("Command (e.g., npx): ")
            argumentos = [item.strip() for item in input("Arguments separated by |: ").split("|") if item.strip()]
            try:
                MCP_INTEGRACOES.adicionar_servidor(nome, comando, argumentos)
            except ValueError as erro:
                INTERFACE.mostrar_mensagem(str(erro))
                input("Press ENTER to continue: ")
        elif escolha == "4":
            try:
                MCP_INTEGRACOES.remover_servidor(input("Name of the integration to remove: "))
            except ValueError as erro:
                INTERFACE.mostrar_mensagem(str(erro))
                input("Press ENTER to continue: ")
        elif escolha == "5":
            INTERFACE.mostrar_mensagem(f"MCP folder: {MCP_INTEGRACOES.DIRETORIO_SERVIDORES}")
            input("Press ENTER to return: ")
        else:
            INTERFACE.mostrar_mensagem("Invalid MCP option.")
            input("Press ENTER to continue: ")


def exibir_abertura():
    init()
    INTERFACE.limpar_tela()
    for cor, linha in [
        (Fore.LIGHTCYAN_EX, "   ______________________      /\\"),
        (Fore.CYAN, "            ________          \\/"),
        (Fore.LIGHTBLUE_EX, "            ______            /\\"),
        (Fore.BLUE, "   _____________________)"),
    ]:
        print(cor + linha)
    print(Style.RESET_ALL + "=" * 30)
    print("Dragonic 4456 Console V0.3 // BIOS MODE")
    for i in range(21):
        sys.stdout.write(f"\r[{'#' * i}{' ' * (20 - i)}] {i * 5}%")
        sys.stdout.flush()
        time.sleep(0.15)
    print("\nSystem ready!")


def main():
    exibir_abertura()
    input("Press ENTER to access the console: ")
    while True:
        escolha = INTERFACE.mostrar_menu_principal()
        if escolha == "1":
            carregado = obter_modelo()
            if carregado is not None:
                modelo, nome_modelo = carregado
                try:
                    CH.chat(modelo, nome_modelo=nome_modelo)
                finally:
                    if hasattr(modelo, "close"):
                        modelo.close()
                    del modelo
        elif escolha == "2":
            configurar_sistema()
        elif escolha == "3":
            gerenciar_chats()
        elif escolha == "4":
            gerenciar_mcp()
        elif escolha == "5":
            INTERFACE.mostrar_mensagem("Dragonic shut down. See you next time!")
            return
        else:
            INTERFACE.mostrar_mensagem("Invalid option. Choose 1, 2, 3, 4, or 5.")
            input("Press ENTER to try again: ")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        LOG.exception("Unexpected console failure")
        print("An unexpected error occurred. Check the Dragonic log or error output.")
        raise SystemExit(1)
