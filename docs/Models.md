# GGUF models and chat templates

Dragonic loads individual `.gguf` model files using `llama-cpp-python`. It does not download models automatically. Put the file directly in `Models/` (the default) or choose a custom Models folder under System settings > Model and performance. Relative folders are interpreted from the project directory and absolute paths are retained. Spaces and Unicode are preserved. After a successful load, the last selected model is saved; ENTER selects it again when it is still present. Architecture and quantization compatibility depend on the installed native backend, not only on the file extension.

## Choosing a model

For a first CPU test, use an instruction/chat model (often named `Instruct` or `it`) with a small number of parameters and a four-bit quantization such as `Q4_K_M`. The actual file size plus KV cache and buffers determine RAM needs; the preliminary check compares the file size against available memory and cannot guarantee a successful load. Increasing `n_ctx` increases memory use. Do not use an unfamiliar model at a large context without checking resources.

Manual Linux tests before the final stabilization PR demonstrated inference using SmolLM3 3B Q4_K_M, Phi-4 Mini Instruct Q5_K_L, and Gemma 4 E2B Q4_0 in earlier builds. This is evidence for the tested files, not a guarantee for all variants. Phi-4 Mini successfully invoked the clock automatically; SmolLM3 had malformed fallback calls in the earlier build. See [Beta limitations](Beta.md).

Download from a trusted publisher or quantizer and verify the file checksum when provided. Model licenses vary; the MIT license of Dragonic does not license GGUF weights.

## Offline templates

In **System settings → 7**, choose a model by number. Select **1** for automatic detection, **2** to pick a numbered template or **3** for plain text. **0** goes back. Under **Model and performance → 3**, automatic and plain text set the default. Manual selection always applies to one model. You can also use [chat commands](Usage.md#chat-commands). Changes apply on the next turn without reloading weights. Profiles leave them alone. Moving a GGUF changes its preference key.

1. An explicit template or `text` takes priority. `auto` first checks `tokenizer.chat_template` and `tokenizer.chat_template.default`.
2. For `example.gguf`, try `Templates/Custom/example.jinja`, then the older `Templates/example.jinja`. Select them explicitly as `custom:example` or `local:example`.
3. Match an official name using GGUF metadata and filename, checking architecture when available. With no clear match, Dragonic warns and uses plain text. Check the actual fine-tune before overriding it.

Use trusted UTF-8 Jinja files up to 128 KiB. The sandbox limits access but cannot guarantee CPU or memory bounds. When Dragonic detects an incompatible template during selection, loading or chat, it warns you and saves `auto` for that model only. It skips failed candidates and uses plain text if none works. Invalid IDs and unsafe files are rejected without changing your preference. The backend itself can reject a GGUF before Dragonic receives its metadata.

[Formats, tested variants and limits](../Templates/README.md) · [Licenses](../Templates/LICENSES.txt). Built-ins use text MCP only. Embedded and personal templates retain the existing tool flow. Counting and chat inference share a formatter. Reasoning tags can appear literally.

To add a format, place the authorized `chat_template.jinja` under its family and version. Add an ID to [registry.json](../Templates/registry.json) with architecture, HF repositories mapped to commit IDs, original filename, license and SHA-256 of UTF-8 text with LF endings. Reuse the same path for identical templates. Preserve notices and test with `DRAGONIC_TEST_NATIVE_FORMATTER=1 python -m unittest discover -s tests`. The ZIP verifies the registered digests and excludes personal templates.
