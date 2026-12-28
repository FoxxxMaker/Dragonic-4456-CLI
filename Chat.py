import json
import logging
import sys
import time
from contextlib import contextmanager
import Benchmark
import Profiles
import Template_Manager as Templates
from pathlib import Path
from i18n import DEFAULT_LANGUAGE, is_supported, set_language, tr

import Backup_Chat as BACKUP
import Chat_History as HISTORY
import MCP_Local as MCP
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.keys import Keys

CONFIG_PATH = Path(__file__).resolve().parent / "Config.json"
LOG = logging.getLogger("dragonic.chat")
LOG.addHandler(logging.NullHandler())

commands_path = Path(__file__).resolve().parent / "Commands.json"

with commands_path.open(encoding="utf-8") as file:
    commands = json.load(file)

DEFAULT_CONFIG = {
    "language": DEFAULT_LANGUAGE,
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
    "profile": "custom",
    "top_p": 0.95,
    "top_k": 40,
    "min_p": 0.05,
    "repeat_penalty": 1.1,
    "seed": -1,
    "n_threads": 0,
    "chat_format": "auto",
    "disable_thinking": False,
    "template_overrides": {},
    "models_directory": "Models",
    "last_model_path": "",
}

CONFIG_LIMITS = {
    "max_tokens": (1, 32768),
    "n_ctx": (128, 131072),
    "historico_max_mensagens": (0, 10000),
    "temperature": (0.0, 5.0),
    "n_gpu_layers": (-1, 4096),
    "top_p": (0.01, 1.0),
    "top_k": (0, 10000),
    "min_p": (0.0, 1.0),
    "repeat_penalty": (0.1, 3.0),
    "seed": (-1, 2147483647),
    "n_threads": (0, 256),
}



def validate_config(data):
    """Validate known keys and replace only invalid values with defaults."""
    
    result = dict(DEFAULT_CONFIG)
    if not isinstance(data, dict):
        return result
    result.update(data)
    errors = []
    if not is_supported(result.get("language")):
        errors.append("language")
        result["language"] = DEFAULT_LANGUAGE
    key = "system_prompt_erro_mcp"
    value = result.get(key)
    
    if not isinstance(value, str) or not value.strip():
        errors.append(key)
        result[key] = DEFAULT_CONFIG[key]
    allowed = set(DEFAULT_CONFIG)
    unknown = sorted(set(result) - allowed)
    if unknown:
        for key in unknown:
            result.pop(key, None)
        errors.extend(unknown)
    for key, (minimum, maximum) in CONFIG_LIMITS.items():
        value = result.get(key)
        valid_type = type(value) in (int, float) if key in ("temperature", "top_p", "min_p", "repeat_penalty") else type(value) is int
        if not valid_type or not minimum <= value <= maximum:
            errors.append(key)
            result[key] = DEFAULT_CONFIG[key]
    if (
        not isinstance(result.get("system_prompt"), str)
        or not result["system_prompt"].strip()
        or len(result["system_prompt"]) > 100000
    ):
        errors.append("system_prompt")
        result["system_prompt"] = DEFAULT_CONFIG["system_prompt"]
    if (
        not isinstance(result.get("diretorio_backup_chats"), str)
        or not result["diretorio_backup_chats"].strip()
        or len(result["diretorio_backup_chats"]) > 4096
    ):
        errors.append("diretorio_backup_chats")
        result["diretorio_backup_chats"] = DEFAULT_CONFIG["diretorio_backup_chats"]
    for key in ("models_directory", "last_model_path"):
        value = result.get(key)
        if (not isinstance(value, str) or "\x00" in value or len(value) > 32767
                or (key == "models_directory" and not value.strip())):
            errors.append(key)
            result[key] = DEFAULT_CONFIG[key]
    for key in ("backup_chats_habilitado", "echo", "mcp_local_habilitado", "disable_thinking"):
        if type(result.get(key)) is not bool:
            errors.append(key)
            result[key] = DEFAULT_CONFIG[key]
    if not isinstance(result.get("profile"), str) or result["profile"] not in Profiles.PROFILE_NAMES:
        errors.append("profile")
        result["profile"] = "custom"
    if result.get("chat_format") not in ("auto", "text"):
        errors.append("chat_format")
        result["chat_format"] = "auto"
    overrides = result["template_overrides"]
    valid = {}
    if isinstance(overrides, dict):
        for key, value in overrides.items():
            if (isinstance(key, str) and len(key) == 64 and all(c in "0123456789abcdef" for c in key)
                    and isinstance(value, str) and value.isprintable() and 0 < len(value) <= 512):
                valid[key] = value
    if valid != overrides:
        errors.append("template_overrides")
    result["template_overrides"] = valid
    stop = result.get("stop")
    if not isinstance(stop, list) or len(stop) > 100 or any(
        not isinstance(item, str) or len(item) > 500 for item in stop
    ):
        errors.append("stop")
        result["stop"] = DEFAULT_CONFIG["stop"][:]
    if errors:
        LOG.warning("Invalid configuration fields: %s", ", ".join(sorted(set(errors))))
        print(tr("Invalid configuration fields: {fields}; using defaults for those fields.").format(
            fields=", ".join(sorted(set(errors)))
        ))
    if result["max_tokens"] >= result["n_ctx"]:
        LOG.warning("max_tokens must be less than n_ctx; using the default")
        print(tr("Invalid configuration: max_tokens must be less than n_ctx; using the default max_tokens."))
        result["max_tokens"] = DEFAULT_CONFIG["max_tokens"]
    return result


def _load_config():
    try:
        with CONFIG_PATH.open("r", encoding="utf-8-sig") as file:
            data = json.load(file)
        if not isinstance(data, dict):
            raise ValueError(tr("the root must be a JSON object"))
    except (OSError, json.JSONDecodeError, ValueError) as error:
        LOG.warning("Failed to read configuration; using defaults: %s", error)
        print(tr("Invalid configuration; using defaults ({error}).").format(error=error))
        data = {}
    return validate_config(data)


config = _load_config()
set_language(config["language"])


def save_config():
    temporary_path = CONFIG_PATH.with_suffix(".tmp")
    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(config, file, ensure_ascii=False, indent=2)
        file.write("\n")
    temporary_path.replace(CONFIG_PATH)
    set_language(config.get("language", DEFAULT_LANGUAGE))


def select_profile(name):
    """Persist a profile change, rolling back changes if saving fails."""
    if name not in Profiles.PROFILE_NAMES:
        return False
    previous = config.copy()
    Profiles.apply_profile(config, name)
    validated = validate_config(config)
    config.clear()
    config.update(validated)
    try:
        save_config()
    except (OSError, ValueError, TypeError):
        config.clear()
        config.update(previous)
        raise
    return True


def template_choice(path):
    return config.get("template_overrides", {}).get(Templates.model_key(path), config.get("chat_format", "auto"))


def change_template(model, path, choice, *, skip=(), output=print):
    """Persist one model's preference atomically, including a legacy text default."""
    from Model_Loader import configure_template

    def save(effective):
        previous = config.get("template_overrides", {})
        updated = previous.copy()
        key = Templates.model_key(path)
        if effective == "auto" and config.get("chat_format", "auto") == "auto":
            updated.pop(key, None)
        else:
            updated[key] = effective
        if updated == previous:
            return
        config["template_overrides"] = updated
        try:
            save_config()
        except (OSError, TypeError, ValueError):
            config["template_overrides"] = previous
            raise

    if model is None and choice == "auto":
        save(choice)  # GGUF metadata is only available after loading.
    else:
        configure_template(model, path, choice, save=save, skip=skip, output=output,
                           probe=choice == "auto", disable_thinking=config.get("disable_thinking", False))
    return template_choice(path)


def template_info(model, details=False):
    key, source, choice, item = Templates.current(model)
    mode = tr("Automatic") if choice == "auto" else tr("Manual")
    lines = [tr("Chat template: {key} | {source} | {mode}").format(key=key, source=source, mode=mode)]
    if key == "text" and choice == "auto":
        lines.append(tr("No unique match. Using text. Choose a template with /template set <id>."))
    if key != "text":
        lines.append(tr("Tool calling: unverified") if not item
                     else tr("Experimental template | MCP via text only"))
    if config.get("disable_thinking"):
        lines.append(tr("Thinking: disabled via template") if model._dragonic_thinking_disabled
                     else tr("Thinking: no switch in this format"))
    elif details:
        lines.append(tr("Thinking: template default"))
    if details:
        lines.append(Templates.architecture(model))
    if details and item:
        lines.append(f'{item["path"]} | {item["license"]}')
        lines.extend(f'https://huggingface.co/{repo}/blob/{rev}/{item["file"]}'
                     for repo, rev in item["sources"].items())
    return lines


def list_templates(output=print):
    output(tr("Use /template set <number or ID> | /template auto | /template info | /template text"))
    for number, (key, name) in enumerate(Templates.available().items(), 1):
        output(f"[{number}] {key} - {name}")


def _template_command(model, command, argument, output):
    try:
        if command in ("/templates", "/moldes"):
            return list_templates(output)
        if not Templates.current(model):
            return output(tr("Template controls require a loaded model."))
        parts = argument.strip().split(maxsplit=1)
        action = parts[0].lower() if parts else ""
        if action in ("set", "definir") and len(parts) == 2 and parts[1] not in ("auto", "text"):
            key = parts[1]
            if key.isdecimal():
                choices = {str(i): name for i, name in enumerate(Templates.available(), 1)}
                if key not in choices:
                    return output(tr("Invalid option."))
                key = choices[key]
            change_template(model, model._dragonic_path, key, output=output)
        elif argument.strip().lower() in ("auto", "text", "texto"):
            change_template(model, model._dragonic_path, "auto" if action == "auto" else "text", output=output)
        elif argument.strip().lower() not in ("", "info"):
            return list_templates(output)
        for line in template_info(model, action == "info"):
            output(line)
    except (ValueError, OSError, TypeError, RuntimeError, ImportError) as error:
        output(tr("Template error: {error}").format(error=error))


class ResponseCancelled(Exception):
    """Discard only the current turn."""


@contextmanager
def _cancel_on_escape(model, keyboard):
    if keyboard is None:
        yield
        return

    def check_cancel():
        for key in keyboard.read_keys() + keyboard.flush_keys():
            if key.key == Keys.Escape:
                raise ResponseCancelled
            if key.key == Keys.ControlC:
                raise KeyboardInterrupt

    with keyboard.raw_mode():
        model.check_cancel = check_cancel
        try:
            yield
        finally:
            model.check_cancel = None


def _generation_kwargs():
    """Common options for text, chat, and MCP tool calling."""
    return {
        "max_tokens": config.get("max_tokens", DEFAULT_CONFIG["max_tokens"]),
        "temperature": config.get("temperature", DEFAULT_CONFIG["temperature"]),
        "top_p": config.get("top_p", DEFAULT_CONFIG["top_p"]),
        "top_k": config.get("top_k", DEFAULT_CONFIG["top_k"]),
        "min_p": config.get("min_p", DEFAULT_CONFIG["min_p"]),
        "repeat_penalty": config.get("repeat_penalty", DEFAULT_CONFIG["repeat_penalty"]),
        "seed": None if config.get("seed", -1) == -1 else config["seed"],
        "stop": config.get("stop", []),
    }


def show_history(history, output=print):
    if not history:
        return
    output(tr("\n=== RESUMED CHAT: PREVIOUS MESSAGES ==="))
    for message in history:
        role = tr("You") if message.get("papel") == "usuario" else tr("Model")
        output(f"{role}: {message.get('conteudo', '')}")
    output(tr("=== END OF HISTORY ===\n"))


def _generate(model, prompt):
    response = model(prompt=prompt, **_generation_kwargs(), echo=config["echo"])
    try:
        return response["choices"][0]["text"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise RuntimeError(tr("The backend returned an invalid text response.")) from error

def _generate_chat(model, messages):
    options = _generation_kwargs()
    active = Templates.current(model)
    if active and active.entry:
        options["stop"] = options["stop"] + active.entry.get("stop", [])
    response = model.create_chat_completion(messages=messages, **options)
    try:
        content = response["choices"][0]["message"].get("content", "")
        if not isinstance(content, str):
            raise TypeError(tr("non-text content"))
        return content.strip()
    except (KeyError, IndexError, TypeError, AttributeError) as error:
        raise RuntimeError(tr("The backend returned an invalid chat response.")) from error

def _explain_mcp_error(model, error):
    messages = [
        {
            "role": "system",   
            "content": config["system_prompt_erro_mcp"],
        },
        {
            "role": "user",
            "content": error,
        }
    ]

    try:
        response = _generate_chat(model, messages)

        if response and "<mcp" not in response.lower() and not response.startswith("{"):
            return response
    except ResponseCancelled:
        raise
    except Exception as e:
        LOG.exception("Failed to explain MCP error: %s", type(e).__name__)
    return error



def _tool_options(enabled, model=None):
    # A Jinja schema alone cannot parse native calls. Keep MCP via text for the library.
    active = Templates.current(model)
    if not enabled or (active and active.entry):
        return {}
    tools = [{"type": "function", "function": {
        "name": item["name"], "description": item["description"], "parameters": item["inputSchema"]
    }} for item in MCP.list_tools()]
    return {"tools": tools, "tool_choice": "auto"}


def _generate_chat_with_tools(model, messages, enabled, options=None):
    """Try native function calling; incompatible versions or formats use regular chat."""
    options = _tool_options(enabled, model) if options is None else options
    if not enabled or not options:
        return _generate_chat(model, messages), None
    if _has_gguf_template(model):
        total = _count_message_tokens(model, messages, **options)
        if total > config["n_ctx"] - config["max_tokens"] - 8:
            raise ValueError(tr("Messages and MCP tools exceed the configured context window."))
    try:
        response = model.create_chat_completion(
            messages=messages, **options,
            **_generation_kwargs(),
        )
        message = response["choices"][0]["message"]
        calls = message.get("tool_calls") or []
        if calls:
            function = calls[0].get("function", {})
            try:
                arguments = json.loads(function.get("arguments", "{}"))
            except (json.JSONDecodeError, TypeError):
                arguments = None
            return message.get("content") or "", (function.get("name"), arguments)
        content = message.get("content", "")
        if not isinstance(content, str):
            raise RuntimeError(tr("The backend returned an invalid chat response."))
        return content.strip(), None
    except TypeError:
        return _generate_chat(model, messages), None


def _has_gguf_template(model):
    if Templates.current(model):
        return model._dragonic_formatter is not None
    if config.get("chat_format", "auto") == "text":
        return False
    from Model_Loader import embedded_template
    return getattr(model, "_dragonic_formatter", None) is not None or embedded_template(model) is not None


def _count_tokens(model, text, special=True):
    """Use the actual llama.cpp tokenizer when available; otherwise estimate."""
    tokenize_fn = getattr(model, "tokenize", None)
    if callable(tokenize_fn):
        try:
            return len(tokenize_fn(text.encode("utf-8"), add_bos=True, special=special))
        except TypeError:
            return len(tokenize_fn(text.encode("utf-8"), add_bos=True))
        except (ValueError, RuntimeError):
            pass
    return (len(text) + 2) // 3


def _count_message_tokens(model, messages, **kwargs):
    """Use the same formatter and tokenization options as inference."""
    from Model_Loader import create_formatter, embedded_template
    from jinja2 import TemplateError

    try:
        formatter = getattr(model, "_dragonic_formatter", None)
        if formatter is None:
            formatter = create_formatter(model, embedded_template(model))
        formatted = formatter(messages=messages, **kwargs)
    except (TypeError, ValueError, RuntimeError, TemplateError) as error:
        raise Templates.IncompatibleTemplate(
            tr("Could not count tokens in the GGUF chat template: {error}").format(error=error)
        ) from error
    try:
        if callable(getattr(model, "tokenize", None)):
            return len(model.tokenize(formatted.prompt.encode("utf-8"), add_bos=False, special=True))
        return _count_tokens(model, formatted.prompt)
    except (TypeError, ValueError, RuntimeError) as error:
        raise ValueError(tr("Could not count tokens in the GGUF chat template: {error}").format(error=error)) from error


def _fit_chat_context(model, history, system, question, extras=(), options=None):
    limit = max(1, config["n_ctx"] - config["max_tokens"] - 8)
    while True:
        messages = HISTORY.build_messages(system, history, question) + list(extras)
        if _count_message_tokens(model, messages, **(options or {})) <= limit:
            return messages
        if not history:
            raise ValueError(tr("The instruction, question, tools, or MCP result exceed the configured context window."))
        complete_turn = (len(history) >= 2 and history[0]["papel"] == "usuario"
                          and history[1]["papel"] == "assistente")
        del history[:2 if complete_turn else 1]


def _prepare_turn(model, history, system, question, mcp_enabled, output, extras=()):
    """Retry rendering before inference, never replay an executed MCP call."""
    rejected = set()
    if not extras and not (_has_gguf_template(model) and callable(getattr(model, "create_chat_completion", None))):
        return None, None
    while True:
        options = _tool_options(mcp_enabled, model)
        try:
            return _fit_chat_context(model, history, system, question, extras, options), options
        except Templates.IncompatibleTemplate:
            active = Templates.current(model)
            if not active or active.key in rejected:
                raise
            rejected.add(active.key)
            output(Templates.fallback_notice(active.key))
            change_template(model, model._dragonic_path, "auto", skip=rejected, output=output)
            for line in template_info(model):
                output(line)
            if not _has_gguf_template(model):
                return None, None


def _trim_prompt(prompt, history, system_prompt, question, n_ctx, max_tokens, model=None, suffix=""):
    """Remove old turns until the prompt fits the context window."""
    token_limit = max(1, int(n_ctx) - int(max_tokens) - 8)
    while _count_tokens(model, prompt) > token_limit and history:
        complete_turn = (
            len(history) >= 2
            and history[0]["papel"] == "usuario"
            and history[1]["papel"] == "assistente"
        )
        count = 2 if complete_turn else 1
        del history[:count]
        prompt = HISTORY.build_prompt(system_prompt, history, question) + suffix
    if _count_tokens(model, prompt) > token_limit:
        raise ValueError(
            tr("The system instruction, question, or MCP result exceed the configured context window. "
            "Shorten the text or increase n_ctx.")
        )
    return prompt


def _malformed_mcp_error():
    # Do not log raw model output or argument values: they may contain private data.
    LOG.warning("Malformed MCP call rejected before execution")
    return tr("MCP error: invalid call. Check the argument format.")


def generate_response(model, prompt, mcp_enabled=True, history=None, system=None, question=None):
    """Generate a reply and execute at most one MCP tool per turn."""
    text = _generate(model, prompt)
    if config.get("echo") and text.startswith(prompt):
        text = text[len(prompt):].lstrip()
    call = MCP.extract_call(text) if mcp_enabled else None
    if call is None:
        if mcp_enabled and MCP.has_call_marker(text):
            return _malformed_mcp_error()
        return text

    name, arguments = call
    result = MCP.call_tool(name, arguments)
    result_text = result["content"][0]["text"]
    return _text_tool_reply(model, prompt, history, system, question, name, result_text)


def _text_tool_reply(model, prompt, history, system, question, name, result_text):
    suffix = (
        f"\n\nResult of MCP tool {name}: {result_text}"
        "\n\nNow respond to the user using this result.\nAssistant:"
    )
    prompt_with_result = _trim_prompt(
        prompt + suffix, history if history is not None else [],
        system, question, config["n_ctx"], config["max_tokens"], model, suffix,
    )
    return _generate(model, prompt_with_result)

def generate_chat_response(model, messages, mcp_enabled=True, history=None, system=None, question=None,
                           options=None, output=print):
    """Generate structured replies and retain local MCP integration."""
    text, native_call = _generate_chat_with_tools(model, messages, mcp_enabled, options)
    call = native_call or (MCP.extract_call(text) if mcp_enabled else None)
    if call is None:
        if mcp_enabled and MCP.has_call_marker(text):
            return _malformed_mcp_error()
        return text
    name, arguments = call
    result = MCP.call_tool(name, arguments)
    result_text = result["content"][0]["text"]
    if result.get("isError", False):
        return _explain_mcp_error(model, result_text)
    # A fallback may contain fabricated result text after the call. Feed only
    # the recognized call and authentic tool result back to the model.
    assistant_call = text
    if native_call is None and MCP.has_call_marker(text):
        assistant_call = "<mcp>" + json.dumps({"name": name, "arguments": arguments}, ensure_ascii=False) + "</mcp>"
    mcp_messages = messages + [
        {"role": "assistant", "content": assistant_call},
        {"role": "user", "content": f"Result of MCP tool {name}: {result_text}\n\nNow respond to the user using this result."},
    ]
    if history is not None:
        mcp_messages, _ = _prepare_turn(model, history, system, question, False, output, mcp_messages[-2:])
        if mcp_messages is None:
            prompt = HISTORY.build_prompt(system, history, question)
            return _text_tool_reply(model, prompt, history, system, question, name, result_text)
    else:
        limit = max(1, config["n_ctx"] - config["max_tokens"] - 8)
        if _count_message_tokens(model, mcp_messages) > limit:
            raise ValueError(tr("The MCP result exceeds the configured context window."))
    return _generate_chat(model, mcp_messages)

def chat(
    model,
    input_fn=input,
    output=print,
    initial_history=None,
    system_prompt=None,
    model_name=None,
):
    """Run a new or resumed chat and save its session on exit."""
    completer = WordCompleter(
        list(commands), sentence=True,
        meta_dict={command: tr(description) for command, description in commands.items()},
    )
    backup_history = list(initial_history or [])
    message_limit = config.get("historico_max_mensagens", 10)
    turn_limit = message_limit // 2
    context_history = backup_history.copy()
    HISTORY.trim_history_turns(context_history, turn_limit)
    system_prompt = system_prompt or config["system_prompt"]
    prompt_with_mcp = system_prompt
    if config.get("mcp_local_habilitado", True):
        prompt_with_mcp += MCP.model_instruction()

    if model_name:
        output(model_name)
    show_history(backup_history, output)

    keyboard = None
    try:
        if input_fn is input:
            from prompt_toolkit import PromptSession
            session = PromptSession(
                completer=completer,
                complete_while_typing=True,
            )
            input_fn = session.prompt
            if sys.stdin.isatty() and hasattr(session, "app"):
                keyboard = session.app.input
                output(tr("Press Esc during generation to cancel the response."))

        while True:
            question = input_fn(tr("You: "))
            if question.lower() in ["sair", "exit", "quit", "/exit"]:
                output(tr("Closing chat. See you later!"))
                break

            if question.strip() == "/mcp":
                if config.get("mcp_local_habilitado", True):
                    tools = MCP.list_tools()
                    output(
                        tr("MCP tools: {tools}").format(tools=", ".join(item["name"] for item in tools))
                    )
                else:
                    output(tr("Local MCP is disabled in settings."))
                continue

            parts = question.split(maxsplit=1)
            command = parts[0].lower() if parts else ""
            argument = parts[1] if len(parts) > 1 else ""
            if command in ("/template", "/templates", "/molde", "/moldes"):
                _template_command(model, command, argument, output)
                continue
            if command in ("/profile", "/perfil"):
                requested = Profiles.PROFILE_ALIASES.get(argument.strip().lower(), argument.strip().lower())
                if not requested:
                    output(tr("Active profile: {profile}. Available: coding, productivity, custom.").format(
                        profile=tr(Profiles.PROFILE_NAMES.get(config.get("profile"), "Custom"))
                    ))
                elif requested in Profiles.PROFILE_NAMES:
                    try:
                        select_profile(requested)
                    except (OSError, ValueError, TypeError) as error:
                        output(tr("Could not save the configuration: {error}").format(error=error))
                        continue
                    system_prompt = config["system_prompt"]
                    prompt_with_mcp = system_prompt
                    if config.get("mcp_local_habilitado", True):
                        prompt_with_mcp += MCP.model_instruction()
                    output(tr("Active profile: {profile}.").format(
                        profile=tr(Profiles.PROFILE_NAMES[requested])
                    ))
                else:
                    output(tr("Unknown profile. Use coding, productivity, or custom."))
                continue
            if (command in ("/current_time", "/hora_atual") and not argument) or command in ("/calculate", "/calcular"):
                mcp_enabled = config.get("mcp_local_habilitado", True)
                if not mcp_enabled:
                    output(tr("Local MCP is disabled in settings."))
                    continue
                if command in ("/current_time", "/hora_atual"):
                    name, arguments = "current_time", {}
                else:
                    expression = argument.strip()
                    if not expression:
                        output(tr("Usage: /calculate <expression>"))
                        continue
                    name, arguments = "calculate", {"expression": expression}
                result = MCP.call_tool(name, arguments, localize=True)
                response_text = result["content"][0]["text"]
                HISTORY.add_turn(context_history, question, response_text)
                HISTORY.trim_history_turns(context_history, turn_limit)
                HISTORY.add_turn(backup_history, question, response_text)
                output(tr("Model: {response}").format(response=response_text))
                continue
            if question.strip().lower() == "/benchmark":
                result = Benchmark.run(model, config)
                output(f"{result['tokens_por_segundo']:.2f} tokens/s")
                continue
            if question.strip().lower() == "/chats":
                backups = BACKUP.list_backups(config["diretorio_backup_chats"])
                for file in backups:
                    output(file.name)
                if not backups:
                    output(tr("No saved conversations."))
                continue

            mcp_enabled = config.get("mcp_local_habilitado", True)
            start_time = time.perf_counter()
            previous_history = context_history.copy()
            try:
                messages, options = _prepare_turn(
                    model, context_history, prompt_with_mcp, question, mcp_enabled, output
                )
                LOG.info("Generating response; model=%s; mode=%s; history_messages=%s; mcp=%s",
                         model_name or "unknown", "chat" if messages else "text",
                         len(context_history), mcp_enabled)
                with _cancel_on_escape(model, keyboard):
                    if messages:
                        response_text = generate_chat_response(
                            model, messages, mcp_enabled, context_history, prompt_with_mcp, question, options, output
                        )
                    else:
                        prompt = HISTORY.build_prompt(prompt_with_mcp, context_history, question)
                        prompt = _trim_prompt(prompt, context_history, prompt_with_mcp, question,
                                              config["n_ctx"], config["max_tokens"], model)
                        response_text = generate_response(
                            model, prompt, mcp_enabled, context_history, prompt_with_mcp, question
                        )
            except ResponseCancelled:
                context_history = previous_history
                output(tr("Response cancelled."))
                continue
            except (ValueError, OSError) as error:
                LOG.warning("Failed to prepare context; model=%s", model_name or "unknown")
                output(tr("Could not generate a response: {error}").format(error=error))
                continue
            LOG.info("Response generated; model=%s; duration_seconds=%.2f",
                     model_name or "unknown", time.perf_counter() - start_time)

            HISTORY.add_turn(context_history, question, response_text)
            HISTORY.trim_history_turns(context_history, turn_limit)
            HISTORY.add_turn(backup_history, question, response_text)

            output(tr("Model: {response}").format(response=response_text))

    except (EOFError, KeyboardInterrupt):
        output(tr("Chat interrupted. Saving the current conversation..."))
    except (ValueError, RuntimeError, KeyError, TypeError) as error:
        LOG.exception("Failed to generate response; model=%s", model_name or "unknown")
        output(tr("Could not generate a response: {error}").format(error=error))
    finally:
        if config.get("backup_chats_habilitado", True):
            try:
                backup_path = BACKUP.save_backup(
                    backup_history,
                    system_prompt,
                    config.get("diretorio_backup_chats", "backups_chats"),
                )
            except (OSError, TypeError, ValueError) as error:
                LOG.exception("Failed to save backup")
                output(tr("Could not save the backup: {error}").format(error=error))
                backup_path = None

            if backup_path is not None:
                LOG.info("Backup saved: %s", backup_path.name)
                output(tr("Backup saved to: {path}").format(path=backup_path))
