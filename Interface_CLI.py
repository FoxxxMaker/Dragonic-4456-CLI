"""BIOS-inspired terminal panels."""

import os

from colorama import Fore, Style


LARGURA = 76


def limpar_tela():
    os.system("cls" if os.name == "nt" else "clear")


def _borda():
    return f"{Fore.LIGHTCYAN_EX}╠{'═' * (LARGURA - 2)}╣{Style.RESET_ALL}"


def _linha(texto=""):
    texto = str(texto)[: LARGURA - 4]
    return f"{Fore.LIGHTCYAN_EX}║{Style.RESET_ALL} {texto:<{LARGURA - 4}} {Fore.LIGHTCYAN_EX}║{Style.RESET_ALL}"


def painel(titulo, linhas, saida=print):
    saida(f"{Fore.LIGHTCYAN_EX}╔{'═' * (LARGURA - 2)}╗{Style.RESET_ALL}")
    saida(_linha(f"DRAGONIC 4456 // {titulo.upper()}"))
    saida(_borda())
    for linha in linhas:
        saida(_linha(linha))
    saida(f"{Fore.LIGHTCYAN_EX}╚{'═' * (LARGURA - 2)}╝{Style.RESET_ALL}")


def mostrar_menu_principal(entrada=input, saida=print, limpar=limpar_tela):
    limpar()
    painel(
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
        saida,
    )
    return entrada("Select an option: ").strip()


def mostrar_configuracao(configuracao, saida=print):
    painel(
        "editable settings",
        [
            f"[1] System prompt: {configuracao['system_prompt']}",
            f"[2] Temperature: {configuracao['temperature']}",
            f"[3] Maximum tokens: {configuracao['max_tokens']}",
            f"[4] Model context (n_ctx): {configuracao.get('n_ctx', 2048)}",
            f"[5] Prompt history: {configuracao.get('historico_max_mensagens', 10)} messages",
            f"[6] Stop: {' | '.join(configuracao['stop']) or '(none)'}",
            f"[7] Echo: {'ENABLED' if configuracao['echo'] else 'DISABLED'}",
            f"[8] Backup: {'ENABLED' if configuracao.get('backup_chats_habilitado', True) else 'DISABLED'}",
            f"[9] Backup folder: {configuracao.get('diretorio_backup_chats', 'backups_chats')}",
            f"[10] GPU layers (Vulkan/CUDA): {configuracao.get('n_gpu_layers', 0)} "
            "(0 = CPU, -1 = all)",
            "[B] Run model benchmark     [0] Back",
        ],
        saida,
    )


def mostrar_backups(resumos, saida=print):
    painel("saved chats", resumos or ["No chat backups found."], saida)


def mostrar_conversa(mensagens, saida=print):
    linhas = []
    for mensagem in mensagens[-12:]:
        papel = "You" if mensagem.get("papel") == "usuario" else "Model"
        texto = mensagem.get("conteudo", "").replace("\n", " ")
        linhas.append(f"{papel}: {texto}")
    painel("chat preview (last 12 messages)", linhas or ["Empty conversation."], saida)


def mostrar_mcp(local_habilitado, servidores, pasta, saida=print):
    linhas = [
        f"Local MCP: {'ENABLED' if local_habilitado else 'DISABLED'}",
        f"Integrations folder: {pasta}",
        "",
        "[1] Toggle local MCP",
        "[2] List external integrations",
        "[3] Add stdio MCP server",
        "[4] Remove integration",
        "[5] Show folder path",
        "[0] Back",
    ]
    linhas.extend(
        f"- {servidor['nome']} ({'active' if servidor.get('habilitado', True) else 'inactive'})"
        for servidor in servidores
    )
    painel("MCP and integrations", linhas, saida)


def mostrar_mensagem(mensagem, saida=print):
    painel("system message", [mensagem], saida)
