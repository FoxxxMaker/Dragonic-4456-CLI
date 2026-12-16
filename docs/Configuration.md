# Configuration

Use main menu option **2** or edit `Config.json` while Dragonic is closed. The interface language is changed from menu option **6**. Invalid fields are validated at startup; `max_tokens` must be lower than `n_ctx`, and the prompt plus output budget must fit in context.

| Key | Description |
|---|---|
| `language` | Interface language: `en_US` or `pt_BR` |
| `system_prompt` | Initial model instructions, independent of interface language |
| `system_prompt_erro_mcp` | Instructions for explaining recognized tool execution errors |
| `max_tokens` | Maximum generated tokens, not a guaranteed output length |
| `n_ctx` | Loaded model context window, including prompt, tools, history and reply |
| `temperature` | Sampling randomness (lower values are more conservative) |
| `stop` | Extra stop strings; keep `[]` unless a model needs them |
| `echo` | Include prompt in text-completion output (normally `false`) |
| `historico_max_mensagens` | Maximum previous messages in rolling context; old complete turns can be removed early to fit token budget |
| `backup_chats_habilitado` | Save conversation when exiting the chat |
| `diretorio_backup_chats` | Backup location (relative paths resolve from project root) |
| `n_gpu_layers` | Keep `0` for Beta CPU usage |
| `mcp_local_habilitado` | Enable local clock/calculator tools and model tool-call attempts |

A conservative starting profile is `n_ctx=2048`, `max_tokens=256`, `temperature=0.2`, history `10`, `stop=[]`, `echo=false`, GPU layers `0`. For capable machines try `n_ctx=4096` and `max_tokens=512`. These are suggestions, not guaranteed RAM requirements. The packaged baseline deliberately uses a short generation budget; a source checkout may have different saved defaults. Edit the values before running a benchmark comparison.

Increasing context does not guarantee accuracy and does not override `max_tokens`. Very high values may exhaust RAM; the preventive check is only an estimate. Tool schemas also consume context and the usable history can shrink. The short benchmark includes prompt evaluation and is not a standardized model-quality benchmark.
