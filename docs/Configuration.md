# Configuration

Open **2 — System settings** in the main console. Instead of a long scrolling list,
settings are grouped by topic:

1. **AI profile:** Coding, Productivity, Custom.
2. **Sampling:** temperature, top_p, top_k, min_p, repeat_penalty, seed.
3. **Context and generation:** max_tokens, n_ctx, history length.
4. **Model and performance:** GPU layers, CPU threads, chat format, models folder.
5. **Instructions and output:** system prompt, stop strings, echo, local MCP.
6. **Conversation backups:** enabled/disabled and backup directory.

You can also edit `Config.json` while Dragonic is closed. The language still
changes from main menu option **6**.

## Profiles

| Profile | Intended use | Behavior |
|---|---|---|
| `coding` | Programming and debugging | Conservative sampling; careful coding system prompt |
| `productivity` | Research notes, summaries, planning | Clear actionable responses; moderately varied sampling |
| `custom` | User-defined settings | Keeps the current values and enables individual adjustments |

Changing a preset **does not** modify `n_ctx`, `n_gpu_layers`, `n_threads`, or
`chat_format`. Those depend on the chosen model and computer. Changing one of
a preset's generation parameters or the system prompt automatically switches
to **Custom**, preserving your edits. Selecting Custom **does not
restore previous values**; it keeps the currently active settings.

Preset changes are saved in `Config.json`. They can be selected either in the
settings menu or interactively within a Prompt Toolkit chat:

- `/profile` or `/perfil`: display the current profile.
- `/profile coding`: activate Coding.
- `/profile productivity`: activate Productivity.
- `/profile custom`: activate Custom.

The equivalent `/perfil coding`, `/perfil productivity`, and
`/perfil custom` commands also work. Completions are available in Prompt
Toolkit. Switching profiles inside a chat changes generation options and system
instructions for subsequent replies; it does not replace previous messages.

## Available settings

| Key | Meaning |
|---|---|
| `profile` | Active preset name |
| `temperature` | Sampling randomness |
| `top_p` | Nucleus sampling threshold |
| `top_k` | Candidate-token count |
| `min_p` | Probability-relative filtering |
| `repeat_penalty` | Repetition penalty multiplier |
| `seed` | Generation seed; `-1` requests a random seed |
| `max_tokens` | Maximum generated tokens |
| `n_ctx` | Context length available to prompt, history, tools, and output |
| `n_gpu_layers` | GPU offload layer count; `0` for CPU, `-1` for all |
| `n_threads` | CPU inference threads; `0` lets backend decide |
| `chat_format` | Default for models without an override. `auto` detects the format and `text` uses plain prompts |
| `disable_thinking` | `false` keeps the template default. `true` requests `enable_thinking=false` for compatible chat templates. |
| `template_overrides` | Per-model ID, `auto` or `text`, keyed by a digest of the resolved path |
| `models_directory` | Model folder; relative to project root or an absolute path |
| `last_model_path` | Last successfully loaded GGUF; set automatically, ENTER reloads if still listed |
| `system_prompt` | Instruction for the model |
| `stop` | Stop strings (list of text sequences) |
| `echo` | Whether text completions include the prompt |
| `historico_max_mensagens` | Messages retained in rolling context |
| `backup_chats_habilitado` | Whether chats are saved |
| `diretorio_backup_chats` | Backup folder |
| `mcp_local_habilitado` | Allow local MCP tools |

Invalid fields are reset to defaults when loaded. `max_tokens` must be less
than `n_ctx`. Very large contexts or output budgets can exhaust memory; the
resource check is an estimate, not a guarantee.

**Important:** `n_ctx`, `n_gpu_layers`, and `n_threads` are model-load-time
settings. After editing them, load the model again to apply changes. The
`text` chat format is a fallback, not a named template override. Prefer
`auto` for instruct-tuned GGUF models with supported templates. No profile
guarantees higher-quality answers or a particular level of RAM/VRAM usage.

## Thinking mode

Under **System settings → 8**, choose **1** for the template default or **2** to disable thinking where supported. This preference applies to all models. Check `/template info` after loading or switching templates. The setting changes the prompt before generation, including token counting and MCP follow-ups. It does not filter generated text.

The bundled Qwen 3, Qwen 3.5, SmolLM3 and Gemma 4 templates support the switch. Gemma 4 and Qwen 3.5 0.8B/2B already default to off. Embedded GGUF templates can differ. An explicit `/think` in the SmolLM3 system prompt takes precedence. DeepSeek R1 Distill uses thinking without this switch. Plain text and unsupported templates stay unchanged.

## Interface language

The language selected in **6 — Language / Idioma** controls menu titles,
settings categories, profile labels and all Prompt Toolkit command descriptions.
Both `/profile` and `/perfil` remain valid command aliases in either language.
English display text is used for `en_US`; Portuguese translations are used for
`pt_BR`. To update localized labels, edit the gettext source catalog
`locales/pt_BR/LC_MESSAGES/dragonic.po` and recompile its `.mo` file.
