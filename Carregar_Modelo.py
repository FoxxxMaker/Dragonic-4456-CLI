import subprocess
from pathlib import Path

from Checar_Tamanho import verificar_recursos

TEMPLATES = Path(__file__).resolve().parent / "Templates"


def detectar_nvidia(executar=subprocess.run):
    """Return the NVIDIA GPU detected by the driver, or None if unavailable."""
    try:
        resultado = executar(
            ["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    if resultado.returncode != 0:
        return None
    return resultado.stdout.strip() or None


def gpu_disponivel():
    """Report whether the current llama.cpp wheel was built with GPU offloading."""
    try:
        from llama_cpp import llama_supports_gpu_offload
    except ImportError:
        return False
    return bool(llama_supports_gpu_offload())


def template_integrado(modelo):
    metadados = getattr(modelo, "metadata", {}) or {}
    for chave in ("tokenizer.chat_template", "tokenizer.chat_template.default"):
        valor = metadados.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor
    return None


def criar_formatador(modelo, template):
    from llama_cpp.llama_chat_format import Jinja2ChatFormatter

    def token(nome):
        indice = getattr(modelo, nome, lambda: -1)()
        interno = getattr(modelo, "_model", None)
        return interno.token_get_text(indice) if interno is not None and indice >= 0 else ""

    return Jinja2ChatFormatter(template=template, bos_token=token("token_bos"),
                               eos_token=token("token_eos"), stop_token_ids=[getattr(modelo, "token_eos", lambda: -1)()])


def configurar_template(modelo, caminho):
    template = template_integrado(modelo)
    if template is None:
        externo = TEMPLATES / (Path(caminho).stem + ".jinja")
        if not externo.is_file():
            return
        template = externo.read_text(encoding="utf-8-sig")
        if not template.strip():
            raise ValueError(f"Empty chat template: {externo.name}")
    try:
        formatador = criar_formatador(modelo, template)
    except Exception as erro:
        raise ValueError(f"Invalid chat template: {erro}") from erro
    modelo.chat_handler = formatador.to_chat_handler()
    modelo._dragonic_formatador = formatador


def carregar_modelo(caminho, n_ctx=2048, n_gpu_layers=0):
    # Import the native dependency only when a model is actually used.
    # This lets selection functions and tests run without initializing llama.cpp.
    from llama_cpp import Llama

    if n_gpu_layers and not gpu_disponivel():
        raise RuntimeError(
            "GPU acceleration was selected, but the current llama-cpp-python build is CPU-only. "
            "Run install_windows.ps1 -Backend Vulkan or -Backend CUDA."
        )

    if verificar_recursos(caminho, n_ctx, n_gpu_layers):
        try:
            resposta = input("Resources may be insufficient. Continue? [y/N]:")
        except (EOFError, KeyboardInterrupt):
            return None
        if resposta.strip().lower() not in ("y", "s"):
            return None
    llm = Llama(
        model_path=str(caminho),
        n_ctx=n_ctx,
        n_gpu_layers=n_gpu_layers,
        verbose=False,
    )
    try:
        configurar_template(llm, caminho)
    except Exception:
        llm.close()
        raise
    return llm
