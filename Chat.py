import json
import logging
import time
import Benchmark
from pathlib import Path

import Backup_Chat as BACKUP
import Chat_Historico as HISTORICO
import MCP_Local as MCP
from prompt_toolkit import PromptSession
from prompt_toolkit.completion import WordCompleter

CAMINHO_CONFIGURACAO = Path(__file__).resolve().parent / "Config.json"
LOG = logging.getLogger("dragonic.chat")
LOG.addHandler(logging.NullHandler())

caminho_comandos = Path(__file__).resolve().parent / "Comandos.json"

with caminho_comandos.open(encoding="utf-8") as arquivo:
    comandos = json.load(arquivo)

PADROES_CONFIG = {
    "system_prompt": "System: You are a helpful, polite, and intelligent assistant.",
    "system_prompt_erro_mcp": "Explain the error in English in three lines: Error, Cause, and Solution. State only the known cause and suggest a practical solution. If the exact cause is unknown, say so. Do not invent information, use Markdown, or execute tools. Use at most 40 words.",
    "max_tokens": 80,
    "n_ctx": 2048,
    "historico_max_mensagens": 10,
    "backup_chats_habilitado": True,
    "diretorio_backup_chats": "backups_chats",
    "temperature": 0.2,
    "stop": [],
    "echo": False,
    "n_gpu_layers": 0,
    "mcp_local_habilitado": True,
}

LIMITES_CONFIG = {
    "max_tokens": (1, 32768),
    "n_ctx": (128, 131072),
    "historico_max_mensagens": (0, 10000),
    "temperature": (0.0, 5.0),
    "n_gpu_layers": (-1, 4096),
}



def validar_configuracao(dados):
    """Validate known keys and replace only invalid values with defaults."""
    
    resultado = dict(PADROES_CONFIG)
    if not isinstance(dados, dict):
        return resultado
    resultado.update(dados)
    erros = []
    chave = "system_prompt_erro_mcp"
    valor = resultado.get(chave)
    
    if not isinstance(valor, str) or not valor.strip():
        erros.append(chave)
        resultado[chave] = PADROES_CONFIG[chave]
    permitidas = set(PADROES_CONFIG)
    desconhecidas = sorted(set(resultado) - permitidas)
    if desconhecidas:
        for chave in desconhecidas:
            resultado.pop(chave, None)
        erros.extend(desconhecidas)
    for chave, (minimo, maximo) in LIMITES_CONFIG.items():
        valor = resultado.get(chave)
        tipo_correto = type(valor) is int if chave != "temperature" else type(valor) in (int, float)
        if not tipo_correto or not minimo <= valor <= maximo:
            erros.append(chave)
            resultado[chave] = PADROES_CONFIG[chave]
    if (
        not isinstance(resultado.get("system_prompt"), str)
        or not resultado["system_prompt"].strip()
        or len(resultado["system_prompt"]) > 100000
    ):
        erros.append("system_prompt")
        resultado["system_prompt"] = PADROES_CONFIG["system_prompt"]
    if (
        not isinstance(resultado.get("diretorio_backup_chats"), str)
        or not resultado["diretorio_backup_chats"].strip()
        or len(resultado["diretorio_backup_chats"]) > 4096
    ):
        erros.append("diretorio_backup_chats")
        resultado["diretorio_backup_chats"] = PADROES_CONFIG["diretorio_backup_chats"]
    for chave in ("backup_chats_habilitado", "echo", "mcp_local_habilitado"):
        if type(resultado.get(chave)) is not bool:
            erros.append(chave)
            resultado[chave] = PADROES_CONFIG[chave]
    stop = resultado.get("stop")
    if not isinstance(stop, list) or len(stop) > 100 or any(
        not isinstance(item, str) or len(item) > 500 for item in stop
    ):
        erros.append("stop")
        resultado["stop"] = PADROES_CONFIG["stop"][:]
    if erros:
        LOG.warning("Invalid configuration fields: %s", ", ".join(sorted(set(erros))))
        print("Invalid configuration fields: " + ", ".join(sorted(set(erros))) + "; using defaults for those fields.")
    if resultado["max_tokens"] >= resultado["n_ctx"]:
        LOG.warning("max_tokens must be less than n_ctx; using the default")
        print("Invalid configuration: max_tokens must be less than n_ctx; using the default max_tokens.")
        resultado["max_tokens"] = PADROES_CONFIG["max_tokens"]
    return resultado


def _carregar_configuracao():
    try:
        with CAMINHO_CONFIGURACAO.open("r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, dict):
            raise ValueError("the root must be a JSON object")
    except (OSError, json.JSONDecodeError, ValueError) as erro:
        LOG.warning("Failed to read configuration; using defaults: %s", erro)
        print(f"Invalid configuration; using defaults ({erro}).")
        dados = {}
    return validar_configuracao(dados)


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
    saida("\n=== RESUMED CHAT: PREVIOUS MESSAGES ===")
    for mensagem in historico:
        papel = "You" if mensagem.get("papel") == "usuario" else "Model"
        saida(f"{papel}: {mensagem.get('conteudo', '')}")
    saida("=== END OF HISTORY ===\n")


def _gerar(modelo, prompt):
    resposta = modelo(
        prompt=prompt,
        max_tokens=config["max_tokens"],
        temperature=config["temperature"],
        stop=config["stop"],
        echo=config["echo"],
    )
    try:
        return resposta["choices"][0]["text"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as erro:
        raise RuntimeError("The backend returned an invalid text response.") from erro

def _gerar_chat(modelo, mensagens):
    resposta = modelo.create_chat_completion(
        messages=mensagens,
        max_tokens=config["max_tokens"],
        temperature=config["temperature"],
        stop=config["stop"],
    )
    try:
        conteudo = resposta["choices"][0]["message"].get("content", "")
        if not isinstance(conteudo, str):
            raise TypeError("non-text content")
        return conteudo.strip()
    except (KeyError, IndexError, TypeError, AttributeError) as erro:
        raise RuntimeError("The backend returned an invalid chat response.") from erro

def _explicar_erro_mcp(modelo, erro):
    menssagens = [
        {
            "role": "system",   
            "content": config["system_prompt_erro_mcp"],
        },
        {
            "role": "user",
            "content": erro,
        }
    ]

    try:
        resposta = _gerar_chat(modelo, menssagens)

        if resposta and "<mcp" not in resposta.lower() and not resposta.startswith("{"):
            return resposta
    except Exception as e:
        LOG.exception("Failed to explain MCP error: %s", type(e).__name__)
    return erro



def _opcoes_ferramentas(habilitado):
    if not habilitado:
        return {}
    ferramentas = [{"type": "function", "function": {
        "name": item["name"], "description": item["description"], "parameters": item["inputSchema"]
    }} for item in MCP.listar_ferramentas()]
    return {"tools": ferramentas, "tool_choice": "auto"}


def _gerar_chat_com_ferramentas(modelo, mensagens, habilitado, opcoes=None):
    """Try native function calling; incompatible versions or formats use regular chat."""
    if not habilitado:
        return _gerar_chat(modelo, mensagens), None
    opcoes = _opcoes_ferramentas(habilitado) if opcoes is None else opcoes
    if _template_gguf_disponivel(modelo):
        total = _contar_tokens_mensagens(modelo, mensagens, **opcoes)
        if total > config["n_ctx"] - config["max_tokens"] - 8:
            raise ValueError("Messages and MCP tools exceed the configured context window.")
    try:
        resposta = modelo.create_chat_completion(
            messages=mensagens, **opcoes,
            max_tokens=config["max_tokens"], temperature=config["temperature"], stop=config["stop"],
        )
        mensagem = resposta["choices"][0]["message"]
        chamadas = mensagem.get("tool_calls") or []
        if chamadas:
            funcao = chamadas[0].get("function", {})
            try:
                argumentos = json.loads(funcao.get("arguments", "{}"))
            except (json.JSONDecodeError, TypeError):
                argumentos = None
            return mensagem.get("content") or "", (funcao.get("name"), argumentos)
        conteudo = mensagem.get("content", "")
        if not isinstance(conteudo, str):
            raise RuntimeError("The backend returned an invalid chat response.")
        return conteudo.strip(), None
    except TypeError:
        return _gerar_chat(modelo, mensagens), None


def _template_gguf_disponivel(modelo):
    from Carregar_Modelo import template_integrado
    return getattr(modelo, "_dragonic_formatador", None) is not None or template_integrado(modelo) is not None


def _contar_tokens(modelo, texto, special=False):
    """Use the actual llama.cpp tokenizer when available; otherwise estimate."""
    tokenizar = getattr(modelo, "tokenize", None)
    if callable(tokenizar):
        try:
            return len(tokenizar(texto.encode("utf-8"), add_bos=False, special=special))
        except TypeError:
            return len(tokenizar(texto.encode("utf-8"), add_bos=False))
        except (ValueError, RuntimeError):
            pass
    return (len(texto) + 2) // 3


def _contar_tokens_mensagens(modelo, mensagens, **kwargs):
    """Use the same formatter and tokenization options as inference."""
    from Carregar_Modelo import criar_formatador, template_integrado
    from jinja2 import TemplateError

    try:
        formatador = getattr(modelo, "_dragonic_formatador", None)
        if formatador is None:
            formatador = criar_formatador(modelo, template_integrado(modelo))
        formato = formatador(messages=mensagens, **kwargs)
        if callable(getattr(modelo, "tokenize", None)):
            return len(modelo.tokenize(formato.prompt.encode("utf-8"), add_bos=False, special=True))
        return _contar_tokens(modelo, formato.prompt, special=True)
    except (TypeError, ValueError, RuntimeError, TemplateError) as erro:
        raise ValueError(f"Could not count tokens in the GGUF chat template: {erro}") from erro


def _ajustar_contexto_chat(modelo, historico, sistema, pergunta, extras=(), opcoes=None):
    limite = max(1, config["n_ctx"] - config["max_tokens"] - 8)
    while True:
        mensagens = HISTORICO.montar_mensagens(sistema, historico, pergunta) + list(extras)
        if _contar_tokens_mensagens(modelo, mensagens, **(opcoes or {})) <= limite:
            return mensagens
        if not historico:
            raise ValueError("The instruction, question, tools, or MCP result exceed the configured context window.")
        turno_completo = (len(historico) >= 2 and historico[0]["papel"] == "usuario"
                          and historico[1]["papel"] == "assistente")
        del historico[:2 if turno_completo else 1]


def _reduzir_prompt(prompt, historico, system_prompt, pergunta, n_ctx, max_tokens, modelo=None, sufixo=""):
    """Remove old turns until the prompt fits the context window."""
    limite_tokens = max(1, int(n_ctx) - int(max_tokens) - 8)
    while _contar_tokens(modelo, prompt) > limite_tokens and historico:
        turno_completo = (
            len(historico) >= 2
            and historico[0]["papel"] == "usuario"
            and historico[1]["papel"] == "assistente"
        )
        quantidade = 2 if turno_completo else 1
        del historico[:quantidade]
        prompt = HISTORICO.montar_prompt(system_prompt, historico, pergunta) + sufixo
    if _contar_tokens(modelo, prompt) > limite_tokens:
        raise ValueError(
            "The system instruction, question, or MCP result exceed the configured context window. "
            "Shorten the text or increase n_ctx."
        )
    return prompt


def gerar_resposta(modelo, prompt, mcp_habilitado=True, historico=None, sistema=None, pergunta=None):
    """Generate a reply and execute at most one MCP tool per turn."""
    texto = _gerar(modelo, prompt)
    if config.get("echo") and texto.startswith(prompt):
        texto = texto[len(prompt):].lstrip()
    chamada = MCP.extrair_chamada(texto) if mcp_habilitado else None
    if chamada is None:
        return texto

    nome, argumentos = chamada
    resultado = MCP.chamar_ferramenta(nome, argumentos)
    texto_resultado = resultado["content"][0]["text"]
    sufixo = (
        f"\n\nResult of MCP tool {nome}: {texto_resultado}"
        "\n\nNow respond to the user using this result.\nAssistant:"
    )
    prompt_com_resultado = _reduzir_prompt(
        prompt + sufixo, historico if historico is not None else [],
        sistema, pergunta, config["n_ctx"], config["max_tokens"], modelo, sufixo,
    )
    return _gerar(modelo, prompt_com_resultado)

def gerar_resposta_chat(modelo, mensagens, mcp_habilitado=True, historico=None, sistema=None, pergunta=None, opcoes=None):
    """Generate structured replies and retain local MCP integration."""
    texto, nativa = _gerar_chat_com_ferramentas(modelo, mensagens, mcp_habilitado, opcoes)
    chamada = nativa or (MCP.extrair_chamada(texto) if mcp_habilitado else None)
    if chamada is None:
        if mcp_habilitado and "<mcp>" in texto:
            erro = "MCP error: invalid call. Check the argument format."
            return _explicar_erro_mcp(modelo, erro)
        return texto
    nome, argumentos = chamada
    resultado = MCP.chamar_ferramenta(nome, argumentos)
    texto_resultado = resultado["content"][0]["text"]
    if resultado.get("isError", False):
        return _explicar_erro_mcp(modelo, texto_resultado)
    mensagens_mcp = mensagens + [
        {"role": "assistant", "content": texto},
        {"role": "user", "content": f"Result of MCP tool {nome}: {texto_resultado}\n\nNow respond to the user using this result."},
    ]
    if historico is not None:
        mensagens_mcp = _ajustar_contexto_chat(modelo, historico, sistema, pergunta, mensagens_mcp[-2:])
    else:
        limite = max(1, config["n_ctx"] - config["max_tokens"] - 8)
        if _contar_tokens_mensagens(modelo, mensagens_mcp) > limite:
            raise ValueError("The MCP result exceeds the configured context window.")
    return _gerar_chat(modelo, mensagens_mcp)

def chat(
    modelo,
    entrada=input,
    saida=print,
    historico_inicial=None,
    system_prompt=None,
    nome_modelo=None,
):
    completer = WordCompleter(
    list(comandos),
    sentence=True,
    meta_dict=comandos
)

    """Run a new or resumed chat and save its session on exit."""
    historico_backup = list(historico_inicial or [])
    limite_mensagens = config.get("historico_max_mensagens", 10)
    limite_turnos = limite_mensagens // 2
    historico_contexto = historico_backup.copy()
    HISTORICO.VerificadorLimiteTurnos(historico_contexto, limite_turnos)
    system_prompt = system_prompt or config["system_prompt"]
    prompt_com_mcp = system_prompt
    if config.get("mcp_local_habilitado", True):
        prompt_com_mcp += MCP.instrucao_para_modelo()

    if nome_modelo:
        saida(nome_modelo)
    exibir_historico(historico_backup, saida)

    try:
        if entrada is input:
            from prompt_toolkit import PromptSession
            entrada = PromptSession(
                completer=completer,
                complete_while_typing=True,
            ).prompt

        while True:
            pergunta = entrada("You: ")
            if pergunta.lower() in ["sair", "exit", "quit", "/exit"]:
                saida("Closing chat. See you later!")
                break

            if pergunta.strip() == "/mcp":
                if config.get("mcp_local_habilitado", True):
                    ferramentas = MCP.listar_ferramentas()
                    saida(
                        "MCP tools: " + ", ".join(item["name"] for item in ferramentas)
                    )
                else:
                    saida("Local MCP is disabled in settings.")
                continue

            partes = pergunta.split(maxsplit=1)
            comando = partes[0] if partes else ""
            argumento = partes[1] if len(partes) > 1 else ""
            if (comando in ("/current_time", "/hora_atual") and not argumento) or comando in ("/calculate", "/calcular"):
                mcp_habilitado = config.get("mcp_local_habilitado", True)
                if not mcp_habilitado:
                    saida("Local MCP is disabled in settings.")
                    continue
                if comando in ("/current_time", "/hora_atual"):
                    nome, argumentos = "current_time", {}
                else:
                    expressao = argumento.strip()
                    if not expressao:
                        saida("Usage: /calculate <expression>")
                        continue
                    nome, argumentos = "calculate", {"expression": expressao}
                resultado = MCP.chamar_ferramenta(nome, argumentos)
                texto_resposta = resultado["content"][0]["text"]
                HISTORICO.adicionar_turno(historico_contexto, pergunta, texto_resposta)
                HISTORICO.VerificadorLimiteTurnos(historico_contexto, limite_turnos)
                HISTORICO.adicionar_turno(historico_backup, pergunta, texto_resposta)
                saida(f"Model: {texto_resposta}")
                continue
            if pergunta.strip().lower() == "/benchmark":
                resultado = Benchmark.executar(modelo, config)
                saida(f"{resultado['tokens_por_segundo']:.2f} tokens/s")
                continue 
                if pergunta.strip().lower() == "/chats":
                    backups = BACKUP.listar_backups(
                    config["diretorio_backup_chats"]
        )

                for arquivo in backups:
                    saida(arquivo.name) 

                if not backups:
                    saida("No saved conversations.")
                continue

            mcp_habilitado = config.get("mcp_local_habilitado", True)
            usar_template = _template_gguf_disponivel(modelo) and callable(
                getattr(modelo, "create_chat_completion", None)
            )
            inicio = time.perf_counter()
            LOG.info("Generating response; model=%s; mode=%s; history_messages=%s; mcp=%s",
                     nome_modelo or "unknown", "chat" if usar_template else "text",
                     len(historico_contexto), mcp_habilitado)
            try:
                if usar_template:
                    opcoes = _opcoes_ferramentas(mcp_habilitado)
                    mensagens = _ajustar_contexto_chat(
                        modelo, historico_contexto, prompt_com_mcp, pergunta, opcoes=opcoes
                    )
                    texto_resposta = gerar_resposta_chat(
                        modelo, mensagens, mcp_habilitado, historico_contexto, prompt_com_mcp, pergunta, opcoes
                    )
                else:
                    prompt = HISTORICO.montar_prompt(prompt_com_mcp, historico_contexto, pergunta)
                    prompt = _reduzir_prompt(prompt, historico_contexto, prompt_com_mcp, pergunta,
                                            config["n_ctx"], config["max_tokens"], modelo)
                    texto_resposta = gerar_resposta(
                        modelo, prompt, mcp_habilitado, historico_contexto, prompt_com_mcp, pergunta
                    )
            except ValueError as erro:
                LOG.exception("Failed to prepare context; model=%s", nome_modelo or "unknown")
                saida(f"Could not generate a response: {erro}")
                continue
            LOG.info("Response generated; model=%s; duration_seconds=%.2f",
                     nome_modelo or "unknown", time.perf_counter() - inicio)

            HISTORICO.adicionar_turno(historico_contexto, pergunta, texto_resposta)
            HISTORICO.VerificadorLimiteTurnos(historico_contexto, limite_turnos)
            HISTORICO.adicionar_turno(historico_backup, pergunta, texto_resposta)

            saida(f"Model: {texto_resposta}")

    except (EOFError, KeyboardInterrupt):
        saida("Chat interrupted. Saving the current conversation...")
    except (ValueError, RuntimeError, KeyError, TypeError) as erro:
        LOG.exception("Failed to generate response; model=%s", nome_modelo or "unknown")
        saida(f"Could not generate a response: {erro}")
    finally:
        if config.get("backup_chats_habilitado", True):
            try:
                caminho_backup = BACKUP.salvar_backup(
                    historico_backup,
                    system_prompt,
                    config.get("diretorio_backup_chats", "backups_chats"),
                )
            except (OSError, TypeError, ValueError) as erro:
                LOG.exception("Failed to save backup")
                saida(f"Could not save the backup: {erro}")
                caminho_backup = None

            if caminho_backup is not None:
                LOG.info("Backup saved: %s", caminho_backup.name)
                saida(f"Backup saved to: {caminho_backup}")