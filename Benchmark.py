"""Short benchmark to verify generation with the loaded model."""

import logging
from time import perf_counter


LOG = logging.getLogger("dragonic.benchmark")
LOG.addHandler(logging.NullHandler())
PROMPT_BENCHMARK = "Reply only: benchmark complete."


def run(model, configuration):
    LOG.info("Starting benchmark")
    try:
        result = _run(model, configuration)
    except Exception:
        LOG.exception("Benchmark failed")
        raise
    LOG.info("Benchmark complete; tokens=%s; duration_seconds=%.2f; tokens_per_second=%.2f",
             result["tokens"], result["duracao_segundos"], result["tokens_por_segundo"])
    return result


def _run(model, configuration):
    start_time = perf_counter()
    response = model(
        prompt=PROMPT_BENCHMARK,
        max_tokens=min(configuration["max_tokens"], 32),
        temperature=0.0,
        stop=configuration["stop"],
        echo=False,
    )
    duration = perf_counter() - start_time
    text = response["choices"][0]["text"].strip()
    tokens = response.get("usage", {}).get("completion_tokens", len(text.split()))
    return {
        "duracao_segundos": duration,
        "tokens": tokens,
        "tokens_por_segundo": tokens / duration if duration else 0.0,
        "texto": text,
    }
