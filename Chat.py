import json
from pathlib import Path

import Backup_Chat as BACKUP
import Chat_Historico as HISTORICO
import MCP_Local as MCP


CAMINHO_CONFIGURACAO = Path(__file__).resolve().parent / "Config.json"

PADROES_CONFIG = {
    "system_prompt": "System: Você é uma assistente útil, educada e inteligente.",
    "max_tokens": 80,
    "n_ctx": 2048,
    "historico_max_mensagens": 10,
    "backup_chats_habilitado": True,
    "diretorio_backup_chats": "backups_chats",
    "temperature": 0.2,
    "stop": ["Usuário:", "\n\n"],
    "echo": False,
    "n_gpu_layers": 0,
    "mcp_local_habilitado": True,
}


def _carregar_configuracao():
    try:
        with CAMINHO_CONFIGURACAO.open("r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, dict):
            raise ValueError("a raiz precisa ser um objeto JSON")
    except (OSError, json.JSONDecodeError, ValueError) as erro:
        print(f"Configuração inválida; usando padrões ({erro}).")
        dados = {}
    configuracao = {**PADROES_CONFIG, **dados}
    if not isinstance(configuracao["stop"], list) or not all(isinstance(item, str) for item in configuracao["stop"]):
        configuracao["stop"] = PADROES_CONFIG["stop"][:]
    return configuracao


config = _carregar_configuracao()


def salvar_configuracao():
    caminho_temporario = CAMINHO_CONFIGURACAO.with_suffix(".tmp")
    with caminho_temporario.open("w", encoding="utf-8") as arquivo:
        json.dump(config, arquivo, ensure_ascii=False, indent=2)
        arquivo.write("\n")
    caminho_temporario.replace(CAMINHO_CONFIGURACAO)


def exibir_historico(historico, saida=print):
    if not historico:
        return
    saida("\n=== CHAT RETOMADO: MENSAGENS ANTERIORES ===")
    for mensagem in historico:
        papel = "Você" if mensagem.get("papel") == "usuario" else "Model"
        saida(f"{papel}: {mensagem.get('conteudo', '')}")
    saida("=== FIM DO HISTÓRICO ===\n")


def _gerar(modelo, prompt):
    resposta = modelo(
        prompt=prompt,
        max_tokens=config["max_tokens"],
        temperature=config["temperature"],
        stop=config["stop"],
        echo=config["echo"],
    )
    return resposta["choices"][0]["text"].strip()


def _reduzir_prompt(prompt, historico, system_prompt, pergunta, n_ctx, max_tokens):
    """Reduz turnos antigos usando uma estimativa conservadora de caracteres/token."""
    limite_caracteres = max(512, (int(n_ctx) - int(max_tokens) - 32) * 4)
    while len(prompt) > limite_caracteres and historico:
        quantidade = 2 if len(historico) >= 2 else 1
        del historico[:quantidade]
        prompt = HISTORICO.montar_prompt(system_prompt, historico, pergunta)
    return prompt


def gerar_resposta(modelo, prompt, mcp_habilitado=True):
    """Gera a resposta e executa no máximo uma ferramenta MCP por turno."""
    texto = _gerar(modelo, prompt)
    if config.get("echo") and texto.startswith(prompt):
        texto = texto[len(prompt):].lstrip()
    chamada = MCP.extrair_chamada(texto) if mcp_habilitado else None
    if chamada is None:
        return texto

    nome, argumentos = chamada
    resultado = MCP.chamar_ferramenta(nome, argumentos)
    texto_resultado = resultado["content"][0]["text"]
    prompt_com_resultado = (
        f"{prompt}\n\nResultado da ferramenta MCP {nome}: {texto_resultado}"
        "\n\nAgora responda ao usuário usando esse resultado.\nAssistente:"
    )
    return _gerar(modelo, prompt_com_resultado)


def chat(modelo, entrada=input, saida=print, historico_inicial=None, system_prompt=None, nome_modelo=None):
    """Executa um chat novo ou retomado e salva sua sessão ao encerrar."""
    historico_backup = list(historico_inicial or [])
    limite_mensagens = config.get("historico_max_mensagens", 10)
    historico_contexto = historico_backup[-limite_mensagens:] if limite_mensagens > 0 else []
    system_prompt = system_prompt or config["system_prompt"]
    prompt_com_mcp = system_prompt
    if config.get("mcp_local_habilitado", True):
        prompt_com_mcp += MCP.instrucao_para_modelo()

    if nome_modelo:
        saida(nome_modelo)
    exibir_historico(historico_backup, saida)

    try:
        while True:
            pergunta = entrada("Você: ")
            if pergunta.lower() in ["sair", "exit", "quit"]:
                saida("Encerrando o chat. Até mais!")
                break
            if pergunta.strip() == "/mcp":
                if config.get("mcp_local_habilitado", True):
                    saida("Ferramentas MCP: " + ", ".join(item["name"] for item in MCP.listar_ferramentas()))
                else:
                    saida("O MCP local está desativado nas configurações.")
                continue

            prompt = HISTORICO.montar_prompt(prompt_com_mcp, historico_contexto, pergunta)
            prompt = _reduzir_prompt(
                prompt,
                historico_contexto,
                prompt_com_mcp,
                pergunta,
                config.get("n_ctx", 2048),
                config.get("max_tokens", 80),
            )
            texto_resposta = gerar_resposta(modelo, prompt, config.get("mcp_local_habilitado", True))
            for historico, limite in ((historico_contexto, limite_mensagens), (historico_backup, None)):
                HISTORICO.adicionar_mensagem(historico, "usuario", pergunta, limite)
                HISTORICO.adicionar_mensagem(historico, "assistente", texto_resposta, limite)
            saida(f"Model: {texto_resposta}")
    except (EOFError, KeyboardInterrupt):
        saida("Chat interrompido. Salvando a conversa atual...")
    except (ValueError, RuntimeError, KeyError, TypeError) as erro:
        saida(f"Não foi possível gerar a resposta: {erro}")
    finally:
        if config.get("backup_chats_habilitado", True):
            try:
                caminho_backup = BACKUP.salvar_backup(
                    historico_backup,
                    system_prompt,
                    config.get("diretorio_backup_chats", "backups_chats"),
                )
            except (OSError, TypeError, ValueError) as erro:
                saida(f"Não foi possível salvar o backup: {erro}")
                caminho_backup = None
            if caminho_backup is not None:
                saida(f"Backup salvo em: {caminho_backup}")
