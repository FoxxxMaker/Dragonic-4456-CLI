"""Núcleo MCP local inicial: ferramentas seguras para o chat."""

import ast
import json
import logging
import re
from datetime import datetime


PADRAO_CHAMADA = re.compile(r"<mcp>\s*(\{.*?\})\s*</mcp>", re.DOTALL)
LOG = logging.getLogger("dragonic.mcp")
LOG.addHandler(logging.NullHandler())


def listar_ferramentas():
    """Expõe uma lista no formato de ferramentas MCP para futuras integrações."""
    return [
        {
            "name": "hora_atual",
            "description": "Retorna a data e a hora atuais no fuso horário local do computador. Não requer argumentos.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        {
            "name": "calcular",
            "description": "Avalia uma expressão aritmética simples com números, parênteses e +, -, *, /, ** ou %. Envie a expressão no campo expressao.",
            "inputSchema": {
                "type": "object",
                "properties": {"expressao": {"type": "string", "description": "Expressão matemática curta, por exemplo: (12 + 3) * 2"}},
                "required": ["expressao"],
                "additionalProperties": False,
            },
        },
    ]


def _calcular(expressao):
    if not isinstance(expressao, str) or not expressao.strip() or len(expressao) > 200:
        raise ValueError("A expressão precisa ser um texto curto.")
    arvore = ast.parse(expressao, mode="eval")

    def avaliar(no):
        if isinstance(no, ast.Expression):
            return avaliar(no.body)
        if isinstance(no, ast.Constant) and isinstance(no.value, (int, float)):
            return no.value
        if isinstance(no, ast.UnaryOp) and isinstance(no.op, (ast.UAdd, ast.USub)):
            return (+1 if isinstance(no.op, ast.UAdd) else -1) * avaliar(no.operand)
        if isinstance(no, ast.BinOp) and isinstance(no.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)):
            operadores = {
                ast.Add: lambda a, b: a + b,
                ast.Sub: lambda a, b: a - b,
                ast.Mult: lambda a, b: a * b,
                ast.Div: lambda a, b: a / b,
                ast.Pow: lambda a, b: a**b,
                ast.Mod: lambda a, b: a % b,
            }
            esquerda, direita = avaliar(no.left), avaliar(no.right)
            if isinstance(no.op, ast.Pow) and abs(direita) > 100:
                raise ValueError("O expoente máximo permitido é 100.")
            resultado = operadores[type(no.op)](esquerda, direita)
            if isinstance(resultado, (int, float)) and abs(resultado) > 1e100:
                raise ValueError("O resultado excede o limite permitido.")
            return resultado
        raise ValueError("A expressão aceita apenas números e operações matemáticas básicas.")

    return avaliar(arvore)


def chamar_ferramenta(nome, argumentos):
    """Executa uma ferramenta e devolve uma resposta inspirada em tools/call."""
    LOG.info("Executando ferramenta MCP: %s", nome)
    try:
        if not isinstance(argumentos, dict):
            raise ValueError("Os argumentos precisam ser um objeto JSON.")
        esquemas = {item["name"]: item["inputSchema"] for item in listar_ferramentas()}
        if nome not in esquemas:
            raise ValueError("Ferramenta MCP desconhecida.")
        esquema = esquemas[nome]
        faltantes = set(esquema.get("required", ())) - argumentos.keys()
        extras = argumentos.keys() - esquema["properties"].keys()
        if faltantes or extras:
            raise ValueError("Argumentos inválidos ou obrigatórios ausentes.")
        if nome == "hora_atual":
            texto = datetime.now().strftime("Data e hora local: %d/%m/%Y %H:%M:%S")
        elif nome == "calcular":
            texto = f"Resultado: {_calcular(argumentos['expressao'])}"
        else:
            raise ValueError(f"Ferramenta MCP desconhecida: {nome}")
        LOG.info("Ferramenta MCP concluída: %s", nome)
        return {"content": [{"type": "text", "text": texto}], "isError": False}
    except (KeyError, TypeError, SyntaxError, ValueError, ZeroDivisionError, OverflowError) as erro:
        try:
            raise RuntimeError(type(erro).__name__) from None
        except RuntimeError:
            LOG.exception("Falha na ferramenta MCP: %s", nome)
        return {"content": [{"type": "text", "text": f"Erro MCP: {erro}"}], "isError": True}
    except Exception:
        LOG.exception("Falha inesperada na ferramenta MCP: %s", nome)
        raise


def extrair_chamada(texto):
    """Lê uma chamada MCP delimitada ou um objeto JSON puro."""
    if not isinstance(texto, str):
        return None
    encontrado = PADRAO_CHAMADA.search(texto)
    try:
        chamada = json.loads(encontrado.group(1) if encontrado else texto.strip())
        if not isinstance(chamada, dict) or not isinstance(chamada.get("name"), str):
            return None
        argumentos = chamada.get("arguments", {})
        if not isinstance(argumentos, dict):
            return None
        return chamada["name"], argumentos
    except (json.JSONDecodeError, TypeError):
        return None


def instrucao_para_modelo():
    ferramentas = ", ".join(ferramenta["name"] for ferramenta in listar_ferramentas())
    return (
        "\n\nFerramentas MCP locais disponíveis: " + ferramentas + ". "
        "Quando precisar de uma, responda somente com "
        '<mcp>{"name":"nome_da_ferramenta","arguments":{}}</mcp>. '
        "Você receberá o resultado para então responder ao usuário."
    )

def Tratamento_Erros():
    """Retorna instruções e exemplos para o modelo lidar com erros."""

    