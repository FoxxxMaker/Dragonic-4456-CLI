# GGUF models and chat templates

Dragonic loads individual `.gguf` model files using `llama-cpp-python`. It does not download models automatically. Put the file directly in `Models/` (the default) or choose a custom Models folder under System settings > Model and performance. Relative folders are interpreted from the project directory and absolute paths are retained. Spaces and Unicode are preserved. After a successful load, the last selected model is saved; ENTER selects it again when it is still present. Architecture and quantization compatibility depend on the installed native backend, not only on the file extension.

## Choosing a model

For a first CPU test, use an instruction/chat model (often named `Instruct` or `it`) with a small number of parameters and a four-bit quantization such as `Q4_K_M`. The actual file size plus KV cache and buffers determine RAM needs; the preliminary check compares the file size against available memory and cannot guarantee a successful load. Increasing `n_ctx` increases memory use. Do not use an unfamiliar model at a large context without checking resources.

Manual Linux tests before the final stabilization PR demonstrated inference using SmolLM3 3B Q4_K_M, Phi-4 Mini Instruct Q5_K_L, and Gemma 4 E2B Q4_0 in earlier builds. This is evidence for the tested files, not a guarantee for all variants. Phi-4 Mini successfully invoked the clock automatically; SmolLM3 had malformed fallback calls in the earlier build. See [Beta limitations](Beta.md).

Download from a trusted publisher or quantizer and verify the file checksum when provided. Model licenses vary; the MIT license of Dragonic does not license GGUF weights.

## Embedded and external templates

Embedded metadata (`tokenizer.chat_template` or `tokenizer.chat_template.default`) takes priority. If the GGUF has no embedded template, place a UTF-8 Jinja file with exactly the same base name in `Templates/`:

```text
Models/example-Q4_K_M.gguf
Templates/example-Q4_K_M.jinja
```

Use the model author's template, compatible with `Jinja2ChatFormatter`. Invalid or empty external templates produce an error rather than silently choosing a different one. If neither embedded nor external format is available, Dragonic uses its legacy text prompt, which may cause repetitions or poor tool calling for some models. Model-generated Markdown, LaTeX and reasoning tags are shown as plain terminal text. The Base model and Instruct model of the same family can require different formats.
