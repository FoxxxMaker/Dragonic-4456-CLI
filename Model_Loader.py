from i18n import tr
import subprocess
from pathlib import Path

from Check_Size import check_resources

TEMPLATES = Path(__file__).resolve().parent / "Templates"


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


def embedded_template(model):
    metadata = getattr(model, "metadata", {}) or {}
    for key in ("tokenizer.chat_template", "tokenizer.chat_template.default"):
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None


def _new_formatter(**options):
    """Load the real formatter lazily; unit tests can replace this boundary."""
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter
    return Jinja2ChatFormatter(**options)


def _new_llama(**options):
    """Initialize the real backend only after the resource checks/consent."""
    from llama_cpp import Llama
    return Llama(**options)


def create_formatter(model, template):
    def token(name):
        index = getattr(model, name, lambda: -1)()
        internal = getattr(model, "_model", None)
        return internal.token_get_text(index) if internal is not None and index >= 0 else ""

    return _new_formatter(template=template, bos_token=token("token_bos"),
                          eos_token=token("token_eos"), stop_token_ids=[getattr(model, "token_eos", lambda: -1)()])


def configure_template(model, path):
    template = embedded_template(model)
    if template is None:
        external = TEMPLATES / (Path(path).stem + ".jinja")
        if not external.is_file():
            return
        template = external.read_text(encoding="utf-8-sig")
        if not template.strip():
            raise ValueError(tr("Empty chat template: {name}").format(name=external.name))
    try:
        formatter = create_formatter(model, template)
    except Exception as error:
        raise ValueError(tr("Invalid chat template: {error}").format(error=error)) from error
    model.chat_handler = formatter.to_chat_handler()
    model._dragonic_formatter = formatter


def load_model(path, n_ctx=2048, n_gpu_layers=0, n_threads=0):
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
        configure_template(llm, path)
    except Exception:
        llm.close()
        raise
    return llm
