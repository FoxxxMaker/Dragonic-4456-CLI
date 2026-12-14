"""Benchmark curto para verificar a geração do modelo carregado."""

import logging
from time import perf_counter


LOG = logging.getLogger("dragonic.benchmark")
LOG.addHandler(logging.NullHandler())
PROMPT_BENCHMARK = "Responda somente: benchmark concluído."


def executar(modelo, configuracao):
    LOG.info("Iniciando benchmark")
    try:
        resultado = _executar(modelo, configuracao)
    except Exception:
        LOG.exception("Falha no benchmark")
        raise
    LOG.info("Benchmark concluído; tokens=%s; duracao_segundos=%.2f; tokens_por_segundo=%.2f",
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
