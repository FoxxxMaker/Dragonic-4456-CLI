# Chat templates · Biblioteca local

[English guide](../docs/Models.md) · [Guia em português](../docs/pt-BR.md#modelos-e-templates) · [Registry / Catálogo](registry.json) · [Licenses / Licenças](LICENSES.txt)

## Formats / Formatos

The 21 IDs share 19 unchanged Jinja files. Only the listed text variants were checked.
Os 21 IDs compartilham 19 arquivos Jinja sem adaptações. A verificação se limita às variantes de texto abaixo.

| ID | Official variant / Variante oficial |
|---|---|
| qwen2.5 | Instruct 1.5B, 7B |
| qwen2.5-coder | Coder Instruct 0.5B, 1.5B, 3B¹, 7B |
| qwen3 | 0.6B, 1.7B, 4B, 8B, 14B, 32B |
| qwen3-coder / qwen3-coder-next | Coder 30B A3B Instruct / Coder Next |
| qwen3.5 / qwen3.5-small | 4B, 9B, 27B / 0.8B, 2B |
| gemma4 | E2B IT, E4B IT |
| phi3 / phi3.5 | Mini 4K & 128K Instruct / Mini Instruct |
| phi4 / phi4-mini | Phi-4 / Mini Instruct |
| mistral-v0.2 / mistral-v0.3 / mistral-nemo | 7B Instruct v0.2 / v0.3 / NeMo Instruct 2407 |
| r1-distill-qwen / r1-distill-llama | DeepSeek R1 Distill Qwen 1.5B, 7B / Llama 8B |
| smollm2 / smollm3 | 135M, 360M, 1.7B Instruct / 3B |
| tinyllama / yi1.5 | 1.1B Chat v1.0 / 6B, 9B Chat |

¹ [3B](https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct/blob/488639f1ff808d1d3d0ba301aef8c11461451ec5/tokenizer_config.json) is a matching alias only. The identical file comes from the Apache-2.0 sources in the registry.
O 3B é apenas um alias de reconhecimento. O arquivo idêntico vem das fontes Apache-2.0 do catálogo.

## Validation / Validação

All IDs rendered with llama-cpp-python 0.3.38 on Linux. Short CPU inference covered Qwen2.5 Coder 3B and Gemma 4 E2B only. Other models, Windows, GPU and native tool parsing remain experimental. The two Qwen3.5 groups use different thinking defaults. Dates in SmolLM3 can change between calls.

Todos os IDs renderizaram com llama-cpp-python 0.3.38 no Linux. A inferência curta em CPU cobriu somente Qwen2.5 Coder 3B e Gemma 4 E2B. Outros modelos, Windows, GPU e interpretação de chamadas nativas permanecem experimentais. Os dois grupos Qwen3.5 têm padrões de raciocínio diferentes. A data no SmolLM3 pode mudar entre chamadas.

## Outside the catalog / Fora do catálogo

- Gemma 2/3 and Llama 3/3.1/3.2/3.3 require gated access and separate terms. DeepSeek Coder has a custom restricted license. Qwen3.5 Coder was not confirmed in the official collection. GPT-OSS 20B renders, but the CLI lacks a Harmony channel parser.
- Gemma 2/3 e Llama 3/3.1/3.2/3.3 exigem acesso restrito e termos próprios. DeepSeek Coder tem licença específica com restrições. Qwen3.5 Coder não foi confirmado na coleção oficial. GPT-OSS 20B renderiza, mas o CLI ainda não separa os canais do Harmony.

[Google](https://huggingface.co/google/gemma-3-1b-it) · [Meta](https://huggingface.co/meta-llama/Llama-3.3-70B-Instruct) · [DeepSeek](https://huggingface.co/deepseek-ai/deepseek-coder-6.7b-instruct/blob/main/LICENSE) · [Qwen](https://huggingface.co/Qwen/collections) · [OpenAI](https://huggingface.co/openai/gpt-oss-20b)
