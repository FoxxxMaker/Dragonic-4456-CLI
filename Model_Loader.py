from i18n import tr
import subprocess
from functools import partial
from pathlib import Path

from Check_Size import check_resources
from Template_Manager import ROOT as TEMPLATES, IncompatibleTemplate, Selection, embedded_template, fallback_notice, select


def detect_nvidia(run=subprocess.run):
    """Return the NVIDIA GPU detected by the driver, or None if unavailable."""
    try:
        result = run(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def gpu_available():
    """Report whether the current llama.cpp wheel was built with GPU offloading."""
    try:
        from llama_cpp import llama_supports_gpu_offload
    except (ImportError, OSError, RuntimeError):
        return False
    return bool(llama_supports_gpu_offload())


def _new_formatter(**options):
    """Load the real formatter lazily; unit tests can replace this boundary."""
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter
    return Jinja2ChatFormatter(**options)


def _new_llama(**options):
    """Initialize the real backend only after the resource checks/consent."""
    from llama_cpp import Llama

    class InterruptibleLlama(Llama):
        check_cancel = None

        def sample(self, *args, **kwargs):
            # Text, chat templates and tool calls all sample one token at a time.
            if self.check_cancel:
                self.check_cancel()
            return super().sample(*args, **kwargs)

    return InterruptibleLlama(**options)


def create_formatter(model, template):
    def token(name):
        index = getattr(model, name, lambda: -1)()
        internal = getattr(model, "_model", None)
        return internal.token_get_text(index) if internal is not None and index >= 0 else ""

    return _new_formatter(template=template, bos_token=token("token_bos"),
                          eos_token=token("token_eos"), stop_token_ids=[getattr(model, "token_eos", lambda: -1)()])


def _supports_thinking(formatter, messages):
    """Check actual rendering, even for GGUFs with different defaults."""
    from jinja2 import TemplateError

    try:
        off = formatter(messages=messages, enable_thinking=False).prompt
        return off != formatter(messages=messages, enable_thinking=True).prompt
    except (TemplateError, ValueError, TypeError):
        # Some templates reject explicit flags. The normal probe still validates the default.
        return False


def _prepare(model, template, probe, disable_thinking):
    if not template:
        return None, None, False
    from jinja2 import UndefinedError

    # llama-cpp-python uses ImmutableSandboxedEnvironment and owns BOS/EOS.
    formatter = create_formatter(model, template)
    handler = formatter.to_chat_handler()
    messages = [{"role": "system", "content": "DragonicSystem"},
                {"role": "user", "content": "DragonicUser"}]
    disabled = (disable_thinking and "enable_thinking" in template
                and _supports_thinking(formatter, messages))
    if disabled:
        # Bind the same option for counting and inference, including MCP follow-ups.
        formatter = partial(formatter, enable_thinking=False)
        handler = partial(handler, enable_thinking=False)
    if probe:
        try:
            prompt = formatter(messages=messages).prompt
        except (ValueError, UndefinedError) as error:
            # Jinja's raise_exception rejects unsupported roles or message layouts.
            raise IncompatibleTemplate(str(error)) from error
        if any(m["content"] not in prompt for m in messages):
            raise ValueError(tr("Template omitted the system or user message."))
    return formatter, handler, disabled


def configure_template(model, path, choice="auto", *, save=None, probe=False, disable_thinking=False,
                       skip=(), output=print):
    """Try each candidate once before committing the effective choice."""
    from jinja2 import TemplateError

    def warn(key):
        output(fallback_notice(key))

    rejected = set(skip)
    while True:
        selection = None
        try:
            selection, template = select(model, path, choice, TEMPLATES, skip=rejected, warn=warn if probe else None)
            formatter, handler, disabled = _prepare(model, template, probe or save is not None, disable_thinking)
            break
        except (ValueError, OSError, TypeError, TemplateError) as error:
            # Reject a typo or unsafe new file without replacing a working preference.
            if not probe and not isinstance(error, IncompatibleTemplate):
                raise ValueError(tr("Invalid chat template: {error}").format(error=error)) from error
            key = selection.key if selection else choice
            warn(key)
            rejected.add(key)
            if not selection and choice == "auto":
                # The catalog itself is unavailable. There are no more candidates.
                selection = Selection("text", tr("Plain text"), "auto")
                formatter, handler, disabled = None, None, False
                break
            choice, probe = "auto", True
            if model is None and save:
                return save(choice)  # Metadata will be available when the model loads.
    if save:
        save(selection.choice)
    if model is not None:
        if handler or getattr(model, "_dragonic_formatter", None):
            model.chat_handler = handler
        model._dragonic_formatter = formatter
        model._dragonic_template = selection
        model._dragonic_thinking_disabled = disabled
        model._dragonic_path = Path(path)


def load_model(path, n_ctx=2048, n_gpu_layers=0, n_threads=0, template_choice="auto", disable_thinking=False):
    # Keep the GPU capability probe, but defer model construction (and CPU
    # backend import) until after the resource warning and consent.
    if n_gpu_layers and not gpu_available():
        raise RuntimeError(
            tr("GPU acceleration was selected, but the current llama-cpp-python build is CPU-only. "
            "Run install_windows.ps1 -Backend Vulkan or -Backend CUDA.")
        )

    if check_resources(path, n_ctx, n_gpu_layers):
        try:
            response = input(tr("Resources may be insufficient. Continue? [y/N]:"))
        except (EOFError, KeyboardInterrupt):
            return None
        if response.strip().lower() not in ("y", "s"):
            return None
    options = {
        "model_path": str(path),
        "n_ctx": n_ctx,
        "n_gpu_layers": n_gpu_layers,
        "verbose": False,
    }
    # A zero setting allows llama-cpp-python to choose its own thread count.
    if n_threads:
        options["n_threads"] = n_threads
    llm = _new_llama(**options)
    try:
        configure_template(llm, path, template_choice, probe=True, disable_thinking=disable_thinking)
    except Exception:
        llm.close()
        raise
    return llm
