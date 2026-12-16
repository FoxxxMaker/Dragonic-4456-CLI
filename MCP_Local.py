"""Initial local MCP core: safe tools for chat."""

import ast
import json
import logging
import re
from datetime import datetime


PADRAO_CHAMADA = re.compile(r"<mcp>\s*(\{.*?\})\s*</mcp>", re.DOTALL)
LOG = logging.getLogger("dragonic.mcp")
LOG.addHandler(logging.NullHandler())


def listar_ferramentas():
    """Expose a list in MCP tool format for future integrations."""
    return [
        {
            "name": "current_time",
            "description": "Return the current date and time in the computer's local time zone. No arguments required.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        {
            "name": "calculate",
            "description": "Evaluate a simple arithmetic expression with numbers, parentheses, and +, -, *, /, ** or %. Provide the expression in the expression field.",
            "inputSchema": {
                "type": "object",
                "properties": {"expression": {"type": "string", "description": "Short mathematical expression, for example: (12 + 3) * 2"}},
                "required": ["expression"],
                "additionalProperties": False,
            },
        },
    ]


def _calcular(expressao):
    if not isinstance(expressao, str) or not expressao.strip() or len(expressao) > 200:
        raise ValueError("The expression must be a short string.")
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
                raise ValueError("The maximum allowed exponent is 100.")
            resultado = operadores[type(no.op)](esquerda, direita)
            if isinstance(resultado, (int, float)) and abs(resultado) > 1e100:
                raise ValueError("The result exceeds the allowed limit.")
            return resultado
        raise ValueError("The expression accepts only numbers and basic mathematical operations.")

    return avaliar(arvore)


def chamar_ferramenta(nome, argumentos):
    """Execute a tool and return a response inspired by tools/call."""
    LOG.info("Executing MCP tool: %s", nome)
    try:
        if not isinstance(argumentos, dict):
            raise ValueError("Arguments must be a JSON object.")
        # Keep accepting existing Portuguese tool calls without changing their callers.
        nome_efetivo = {"hora_atual": "current_time", "calcular": "calculate"}.get(nome, nome)
        if nome == "calcular" and "expressao" in argumentos and "expression" not in argumentos:
            argumentos = {**argumentos}
            argumentos["expression"] = argumentos.pop("expressao")
        esquemas = {item["name"]: item["inputSchema"] for item in listar_ferramentas()}
        if nome_efetivo not in esquemas:
            raise ValueError("Unknown MCP tool.")
        esquema = esquemas[nome_efetivo]
        faltantes = set(esquema.get("required", ())) - argumentos.keys()
        extras = argumentos.keys() - esquema["properties"].keys()
        if faltantes or extras:
            raise ValueError("Invalid or missing required arguments.")
        if nome_efetivo == "current_time":
            texto = datetime.now().strftime("Local date and time: %d/%m/%Y %H:%M:%S")
        elif nome_efetivo == "calculate":
            texto = f"Result: {_calcular(argumentos['expression'])}"
        else:
            raise ValueError(f"Unknown MCP tool: {nome}")
        LOG.info("MCP tool completed: %s", nome)
        return {"content": [{"type": "text", "text": texto}], "isError": False}
    except (KeyError, TypeError, SyntaxError, ValueError, ZeroDivisionError, OverflowError) as erro:
        try:
            raise RuntimeError(type(erro).__name__) from None
        except RuntimeError:
            LOG.exception("MCP tool failed: %s", nome)
        return {"content": [{"type": "text", "text": f"MCP error: {erro}"}], "isError": True}
    except Exception:
        LOG.exception("Unexpected MCP tool failure: %s", nome)
        raise


def extrair_chamada(texto):
    """Read a delimited MCP call or a plain JSON object."""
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
        "\n\nAvailable local MCP tools: " + ferramentas + ". "
        "When you need one, respond only with "
        '<mcp>{"name":"tool_name","arguments":{}}</mcp>. '
        "You will receive the result and then respond to the user."
    )

def Tratamento_Erros():
    """Return instructions and examples for the model to handle errors."""

    