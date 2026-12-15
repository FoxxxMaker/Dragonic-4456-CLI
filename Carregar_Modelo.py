import subprocess
from pathlib import Path

from Checar_Tamanho import verificar_recursos

TEMPLATES = Path(__file__).resolve().parent / "Templates"


def detectar_nvidia(executar=subprocess.run):
    """Retorna a GPU NVIDIA detectada pelo driver, ou None quando não houver uma."""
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
    """Informa se o wheel atual do llama.cpp foi compilado com offload de GPU."""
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
            raise ValueError(f"Chat template vazio: {externo.name}")
    try:
        formatador = criar_formatador(modelo, template)
    except Exception as erro:
        raise ValueError(f"Chat template inválido: {erro}") from erro
    modelo.chat_handler = formatador.to_chat_handler()
    modelo._dragonic_formatador = formatador


def carregar_modelo(caminho, n_ctx=2048, n_gpu_layers=0):
    # Importa a dependência nativa apenas quando um modelo for realmente usado.
    # Assim, funções de seleção e testes não precisam inicializar llama.cpp.
    from llama_cpp import Llama

    if n_gpu_layers and not gpu_disponivel():
        raise RuntimeError(
            "A aceleração GPU foi selecionada, mas o llama-cpp-python atual é CPU. "
            "Execute install_windows.ps1 -Backend Vulkan ou -Backend CUDA."
        )

    if verificar_recursos(caminho, n_ctx, n_gpu_layers):
        try:
            resposta = input("Recursos possivelmente insuficientes. Deseja continuar? [s/N]:")
        except (EOFError, KeyboardInterrupt):
            return None
        if resposta.strip().lower() != "s":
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
