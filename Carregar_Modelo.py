import contextlib
import os
import subprocess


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


def carregar_modelo(caminho, n_ctx=2048, n_gpu_layers=0):
    # Importa a dependência nativa apenas quando um modelo for realmente usado.
    # Assim, funções de seleção e testes não precisam inicializar llama.cpp.
    from llama_cpp import Llama

    if n_gpu_layers and not gpu_disponivel():
        raise RuntimeError(
            "A aceleração GPU foi selecionada, mas o llama-cpp-python atual é CPU. "
            "Execute install_windows.ps1 -Backend Vulkan ou -Backend CUDA."
        )

    with open(os.devnull, "w") as fnull, contextlib.redirect_stderr(fnull):
        llm = Llama(
            model_path=str(caminho),
            n_ctx=n_ctx,
            n_gpu_layers=n_gpu_layers,
            verbose=False,
        )
    if llm.metadata.get("tokenizer.chat_template") or llm.metadata.get("tokenizer.chat_template.default"):
        llm.chat_format = "chat_template.default"
    return llm
