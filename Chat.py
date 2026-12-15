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
    "system_prompt": "System: Você é uma assistente útil, educada e inteligente.",
    "system_prompt_erro_mcp": "Explique o erro em português, organizando a resposta em três linhas: Erro, Causa e Solução. Informe apenas a causa conhecida e apresente uma solução prática ao usuário. Se a causa exata for desconhecida, informe isso. Não invente informações, não utilize Markdown e não execute ferramentas. Utilize no máximo 40 palavras.",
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
    """Valida chaves conhecidas e substitui somente valores inválidos por padrões."""
    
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
        LOG.warning("Configuração inválida nos campos: %s", ", ".join(sorted(set(erros))))
        print("Configuração inválida nos campos " + ", ".join(sorted(set(erros))) + "; usando padrões nesses campos.")
    if resultado["max_tokens"] >= resultado["n_ctx"]:
        LOG.warning("max_tokens deve ser menor que n_ctx; usando o padrão")
        print("Configuração inválida: max_tokens deve ser menor que n_ctx; usando o padrão de max_tokens.")
        resultado["max_tokens"] = PADROES_CONFIG["max_tokens"]
    return resultado


def _carregar_configuracao():
    try:
        with CAMINHO_CONFIGURACAO.open("r", encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        if not isinstance(dados, dict):
            raise ValueError("a raiz precisa ser um objeto JSON")
    except (OSError, json.JSONDecodeError, ValueError) as erro:
        LOG.warning("Falha ao ler configuração; usando padrões: %s", erro)
        print(f"Configuração inválida; usando padrões ({erro}).")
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
    try:
        return resposta["choices"][0]["text"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as erro:
        raise RuntimeError("O backend retornou uma resposta de texto inválida.") from erro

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
            raise TypeError("conteúdo não textual")
        return conteudo.strip()
    except (KeyError, IndexError, TypeError, AttributeError) as erro:
        raise RuntimeError("O backend retornou uma resposta de chat inválida.") from erro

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
        LOG.exception("Falha ao explicar erro MCP: %s", type(e).__name__)
    return erro



def _opcoes_ferramentas(habilitado):
    if not habilitado:
        return {}
    ferramentas = [{"type": "function", "function": {
        "name": item["name"], "description": item["description"], "parameters": item["inputSchema"]
    }} for item in MCP.listar_ferramentas()]
    return {"tools": ferramentas, "tool_choice": "auto"}


def _gerar_chat_com_ferramentas(modelo, mensagens, habilitado, opcoes=None):
    """Tenta Function Calling nativo; versões/formatos incompatíveis usam chat comum."""
    if not habilitado:
        return _gerar_chat(modelo, mensagens), None
    opcoes = _opcoes_ferramentas(habilitado) if opcoes is None else opcoes
    if _template_gguf_disponivel(modelo):
        total = _contar_tokens_mensagens(modelo, mensagens, **opcoes)
        if total > config["n_ctx"] - config["max_tokens"] - 8:
            raise ValueError("As mensagens e ferramentas MCP excedem a janela de contexto configurada.")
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
            raise RuntimeError("O backend retornou uma resposta de chat inválida.")
        return conteudo.strip(), None
    except TypeError:
        return _gerar_chat(modelo, mensagens), None


def _template_gguf_disponivel(modelo):
    from Carregar_Modelo import template_integrado
    return getattr(modelo, "_dragonic_formatador", None) is not None or template_integrado(modelo) is not None


def _contar_tokens(modelo, texto, special=False):
    """Usa o tokenizador real do llama.cpp quando disponível; fallback estimado."""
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
    """Usa o mesmo formatador e as mesmas opções de tokenização da inferência."""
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
        raise ValueError(f"Não foi possível contabilizar o chat template GGUF: {erro}") from erro


def _ajustar_contexto_chat(modelo, historico, sistema, pergunta, extras=(), opcoes=None):
    limite = max(1, config["n_ctx"] - config["max_tokens"] - 8)
    while True:
        mensagens = HISTORICO.montar_mensagens(sistema, historico, pergunta) + list(extras)
        if _contar_tokens_mensagens(modelo, mensagens, **(opcoes or {})) <= limite:
            return mensagens
        if not historico:
            raise ValueError("A instrução, a pergunta, as ferramentas ou o resultado MCP excedem a janela de contexto configurada.")
        turno_completo = (len(historico) >= 2 and historico[0]["papel"] == "usuario"
                          and historico[1]["papel"] == "assistente")
        del historico[:2 if turno_completo else 1]


def _reduzir_prompt(prompt, historico, system_prompt, pergunta, n_ctx, max_tokens, modelo=None, sufixo=""):
    """Remove turnos antigos até o prompt caber na janela de contexto."""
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
            "A instrução do sistema, a pergunta ou o resultado MCP excedem a janela de contexto configurada. "
            "Reduza o texto ou aumente n_ctx."
        )
    return prompt


def gerar_resposta(modelo, prompt, mcp_habilitado=True, historico=None, sistema=None, pergunta=None):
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
    sufixo = (
        f"\n\nResultado da ferramenta MCP {nome}: {texto_resultado}"
        "\n\nAgora responda ao usuário usando esse resultado.\nAssistente:"
    )
    prompt_com_resultado = _reduzir_prompt(
        prompt + sufixo, historico if historico is not None else [],
        sistema, pergunta, config["n_ctx"], config["max_tokens"], modelo, sufixo,
    )
    return _gerar(modelo, prompt_com_resultado)

def gerar_resposta_chat(modelo, mensagens, mcp_habilitado=True, historico=None, sistema=None, pergunta=None, opcoes=None):
    """Gera respostas estruturadas e mantém a integração com MCP local."""
    texto, nativa = _gerar_chat_com_ferramentas(modelo, mensagens, mcp_habilitado, opcoes)
    chamada = nativa or (MCP.extrair_chamada(texto) if mcp_habilitado else None)
    if chamada is None:
        if mcp_habilitado and "<mcp>" in texto:
            erro = "Erro MCP: chamada inválida. Verifique o formato dos argumentos."
            return _explicar_erro_mcp(modelo, erro)
        return texto
    nome, argumentos = chamada
    resultado = MCP.chamar_ferramenta(nome, argumentos)
    texto_resultado = resultado["content"][0]["text"]
    if resultado.get("isError", False):
        return _explicar_erro_mcp(modelo, texto_resultado)
    mensagens_mcp = mensagens + [
        {"role": "assistant", "content": texto},
        {"role": "user", "content": f"Resultado da ferramenta MCP {nome}: {texto_resultado}\n\nAgora responda ao usuário usando esse resultado."},
    ]
    if historico is not None:
        mensagens_mcp = _ajustar_contexto_chat(modelo, historico, sistema, pergunta, mensagens_mcp[-2:])
    else:
        limite = max(1, config["n_ctx"] - config["max_tokens"] - 8)
        if _contar_tokens_mensagens(modelo, mensagens_mcp) > limite:
            raise ValueError("O resultado MCP excede a janela de contexto configurada.")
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

    """Executa um chat novo ou retomado e salva sua sessão ao encerrar."""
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
            pergunta = entrada("Você: ")
            if pergunta.lower() in ["sair", "exit", "quit", "/exit"]:
                saida("Encerrando o chat. Até mais!")
                break

            if pergunta.strip() == "/mcp":
                if config.get("mcp_local_habilitado", True):
                    ferramentas = MCP.listar_ferramentas()
                    saida(
                        "Ferramentas MCP: " + ", ".join(item["name"] for item in ferramentas)
                    )
                else:
                    saida("O MCP local está desativado nas configurações.")
                continue

            if pergunta.strip() == "/hora_atual" or pergunta.strip().startswith("/calcular"):
                mcp_habilitado = config.get("mcp_local_habilitado", True)
                if not mcp_habilitado:
                    saida("O MCP local está desativado nas configurações.")
                    continue
                if pergunta.strip() == "/hora_atual":
                    nome, argumentos = "hora_atual", {}
                else:
                    expressao = pergunta.strip()[len("/calcular"):].strip()
                    if not expressao:
                        saida("Uso: /calcular <expressão>")
                        continue
                    nome, argumentos = "calcular", {"expressao": expressao}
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
                    saida("Nenhuma conversa salva.")
                continue

            mcp_habilitado = config.get("mcp_local_habilitado", True)
            usar_template = _template_gguf_disponivel(modelo) and callable(
                getattr(modelo, "create_chat_completion", None)
            )
            inicio = time.perf_counter()
            LOG.info("Gerando resposta; modelo=%s; modo=%s; historico_mensagens=%s; mcp=%s",
                     nome_modelo or "desconhecido", "chat" if usar_template else "texto",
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
                LOG.exception("Falha ao preparar contexto; modelo=%s", nome_modelo or "desconhecido")
                saida(f"Não foi possível gerar a resposta: {erro}")
                continue
            LOG.info("Resposta gerada; modelo=%s; duracao_segundos=%.2f",
                     nome_modelo or "desconhecido", time.perf_counter() - inicio)

            HISTORICO.adicionar_turno(historico_contexto, pergunta, texto_resposta)
            HISTORICO.VerificadorLimiteTurnos(historico_contexto, limite_turnos)
            HISTORICO.adicionar_turno(historico_backup, pergunta, texto_resposta)

            saida(f"Model: {texto_resposta}")

    except (EOFError, KeyboardInterrupt):
        saida("Chat interrompido. Salvando a conversa atual...")
    except (ValueError, RuntimeError, KeyError, TypeError) as erro:
        LOG.exception("Falha ao gerar resposta; modelo=%s", nome_modelo or "desconhecido")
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
                LOG.exception("Falha ao salvar backup")
                saida(f"Não foi possível salvar o backup: {erro}")
                caminho_backup = None

            if caminho_backup is not None:
                LOG.info("Backup salvo: %s", caminho_backup.name)
                saida(f"Backup salvo em: {caminho_backup}")