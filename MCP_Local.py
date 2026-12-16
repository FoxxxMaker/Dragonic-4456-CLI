"""Initial local MCP core: safe tools for chat."""

import ast
import json
import logging
import re
from datetime import datetime
from i18n import tr, mark


# Tolerate harmless whitespace/case variations emitted by small models.
CALL_PATTERN = re.compile(r"<\s*mcp\s*>\s*(.*?)\s*<\s*/\s*mcp\s*>", re.DOTALL | re.IGNORECASE)
CALL_MARKER = re.compile(r"<\s*/?\s*mcp\b", re.IGNORECASE)
LOG = logging.getLogger("dragonic.mcp")
LOG.addHandler(logging.NullHandler())


def list_tools():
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


def _calculate(expression):
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 200:
        raise ValueError(mark("The expression must be a short string."))
    tree = ast.parse(expression, mode="eval")

    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return (+1 if isinstance(node.op, ast.UAdd) else -1) * evaluate(node.operand)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)):
            operators = {
                ast.Add: lambda a, b: a + b,
                ast.Sub: lambda a, b: a - b,
                ast.Mult: lambda a, b: a * b,
                ast.Div: lambda a, b: a / b,
                ast.Pow: lambda a, b: a**b,
                ast.Mod: lambda a, b: a % b,
            }
            left_value, right_value = evaluate(node.left), evaluate(node.right)
            if isinstance(node.op, ast.Pow) and abs(right_value) > 100:
                raise ValueError(mark("The maximum allowed exponent is 100."))
            result = operators[type(node.op)](left_value, right_value)
            if isinstance(result, (int, float)) and abs(result) > 1e100:
                raise ValueError(mark("The result exceeds the allowed limit."))
            return result
        raise ValueError(mark("The expression accepts only numbers and basic mathematical operations."))

    return evaluate(tree)


def call_tool(name, arguments, *, localize=False):
    """Execute a tool and return a response inspired by tools/call."""
    translate = tr if localize else mark
    LOG.info("Executing MCP tool: %s", name)
    try:
        if not isinstance(arguments, dict):
            raise ValueError(mark("Arguments must be a JSON object."))
        # Keep accepting existing Portuguese tool calls without changing their callers.
        effective_name = {"hora_atual": "current_time", "calcular": "calculate"}.get(name, name)
        if name == "calcular" and "expressao" in arguments and "expression" not in arguments:
            arguments = {**arguments}
            arguments["expression"] = arguments.pop("expressao")
        schemas = {item["name"]: item["inputSchema"] for item in list_tools()}
        if effective_name not in schemas:
            raise ValueError(mark("Unknown MCP tool."))
        schema = schemas[effective_name]
        missing = set(schema.get("required", ())) - arguments.keys()
        extras = arguments.keys() - schema["properties"].keys()
        if missing or extras:
            raise ValueError(mark("Invalid or missing required arguments."))
        if effective_name == "current_time":
            text = datetime.now().strftime(translate("Local date and time: %d/%m/%Y %H:%M:%S"))
        elif effective_name == "calculate":
            text = translate("Result: {value}").format(value=_calculate(arguments["expression"]))
        else:
            raise ValueError(translate("Unknown MCP tool: {name}").format(name=name))
        LOG.info("MCP tool completed: %s", name)
        return {"content": [{"type": "text", "text": text}], "isError": False}
    except (KeyError, TypeError, SyntaxError, ValueError, ZeroDivisionError, OverflowError) as error:
        try:
            raise RuntimeError(type(error).__name__) from None
        except RuntimeError:
            LOG.exception("MCP tool failed: %s", name)
        return {"content": [{"type": "text", "text": translate("MCP error: {error}").format(error=translate(str(error)))}], "isError": True}
    except Exception:
        LOG.exception("Unexpected MCP tool failure: %s", name)
        raise


def has_call_marker(text):
    """Recognize attempted MCP tags, including incomplete or spaced tags."""
    return isinstance(text, str) and CALL_MARKER.search(text) is not None


def extract_call(text):
    """Read a delimited MCP call or a plain JSON object."""
    if not isinstance(text, str):
        return None
    match = CALL_PATTERN.search(text)
    if match is None and has_call_marker(text):
        return None
    try:
        call = json.loads(match.group(1) if match else text.strip())
        if not isinstance(call, dict) or not isinstance(call.get("name"), str):
            return None
        arguments = call.get("arguments", {})
        if not isinstance(arguments, dict):
            return None
        return call["name"], arguments
    except (json.JSONDecodeError, TypeError):
        return None


def model_instruction():
    schemas = json.dumps(list_tools(), ensure_ascii=False, separators=(",", ":"))
    return (
        "\n\nAvailable local MCP tools (JSON schemas): " + schemas + ". "
        "When you need one, respond only with a single <mcp> JSON call </mcp>. "
        'Examples: <mcp>{"name":"current_time","arguments":{}}</mcp> or '
        '<mcp>{"name":"calculate","arguments":{"expression":"2+2"}}</mcp>. '
        "Use exactly the declared arguments; do not invent fields or tool results. "
        "You will receive the actual result and then respond to the user."
    )

def error_handling():
    """Return instructions and examples for the model to handle errors."""

    