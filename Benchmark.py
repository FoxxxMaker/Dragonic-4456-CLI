"""Short benchmark to verify generation with the loaded model."""

import logging
from time import perf_counter


LOG = logging.getLogger("dragonic.benchmark")
LOG.addHandler(logging.NullHandler())
PROMPT_BENCHMARK = "Reply only: benchmark complete."


def executar(modelo, configuracao):
    LOG.info("Starting benchmark")
    try:
        resultado = _executar(modelo, configuracao)
    except Exception:
        LOG.exception("Benchmark failed")
        raise
    LOG.info("Benchmark complete; tokens=%s; duration_seconds=%.2f; tokens_per_second=%.2f",
             resultado["tokens"], resultado["duracao_segundos"], resultado["tokens_por_segundo"])
    return resultado


def _executar(modelo, configuracao):
    inicio = perf_counter()
    resposta = modelo(
        prompt=PROMPT_BENCHMARK,
        max_tokens=min(configuracao["max_tokens"], 32),
        temperature=0.0,
        stop=configuracao["stop"],
        echo=False,
    )
    duracao = perf_counter() - inicio
    texto = resposta["choices"][0]["text"].strip()
    tokens = resposta.get("usage", {}).get("completion_tokens", len(texto.split()))
    return {
        "duracao_segundos": duracao,
        "tokens": tokens,
        "tokens_por_segundo": tokens / duracao if duracao else 0.0,
        "texto": texto,
    }
