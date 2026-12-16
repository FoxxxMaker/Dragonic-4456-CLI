# First Linux Beta — validation and known limitations

## Release scope and evidence

The supported target is Linux x86-64 with CPU inference, Python 3.12 and 3.13. The clean-install matrix passed for both supported Python versions on Ubuntu 24.04 in [GitHub Actions run 49704921402](https://github.com/FoxxxMaker/Dragonic-4456-CLI/actions/runs/49704921402). Require green checks on the final release commit. Additional distributions and hardware are not exhaustively validated.

| Check | Evidence / status |
|---|---|
| Python 3.12 | Ubuntu 24.04 clean-install CI passed; fresh venv on Fedora with Python 3.12.16 and locally cached binary wheels: dependency check, native CPU backend initialization, clean extracted-ZIP smoke test, diagnostics and real menu startup/shutdown passed. |
| Python 3.13 | Ubuntu 24.04 clean-install CI passed (Python 3.13 was not installed on the local Fedora test machine). |
| Unsupported interpreter | Python 3.15 explicitly rejected by revised Linux installer. |
| Automated regressions | 97 tests passed locally on Python 3.12; the same clean-install test suite passed in CI on Python 3.12 and 3.13, including spaced MCP tags and `/chats` regressions. |
| Model inference | Actual Linux sessions with SmolLM3 and Phi-4 Mini loaded and generated text in the previous revision; earlier Gemma tests also generated text. |
| Benchmark | SmolLM3 Q4_K_M: 32 tokens in 2.13 s (15.05 tokens/s) on the maintainer's test PC; not a performance guarantee. |
| Local tools | Direct calculator/clock verified in manual testing; Phi-4 Mini called the real clock automatically (confirmed in logs). SmolLM3 malformed tags motivated the final parser fix. A fresh-environment SmolLM3 inference test with the revised parser rejected a still-invalid model call without execution, then returned 356000 through the direct calculator and exited normally. |
| History/backup | Earlier manual SmolLM3 backup preserved 28 messages while rolling history was limited to 10. |
| Language | Menu switching and persistence tested on Linux with English and Portuguese catalogs. |
| Windows / GPU | Not validated for release; experimental only. |

## Known limitations

- The model can hallucinate, repeat content, generate a wrong answer or skip a tool. A correct-looking number or time is not proof of tool execution. Check the logs or run `/calculate` and `/current_time` directly.
- Automatic local tool calling depends on a model's chat format and instruction following. The parser handles harmless spacing/case in tags but does not invent missing arguments or execute arbitrary Python code. The application handles at most one tool invocation per turn. A model can still generate misleading text after a real result. The earlier SmolLM3 spaced-tag issue was reproduced in regression tests. A fresh-environment manual test also confirmed that unrecoverable calls are still rejected; successful automatic tool calling with SmolLM3 is not guaranteed.
- `calculate` is arithmetic only, with safety limits; no symbolic algebra, dates/duration math, trigonometric functions, or calculus service is implemented.
- External MCP servers can be registered locally but their tools cannot yet be invoked by Dragonic. Do not advertise general MCP server/client interoperability.
- Large contexts/model weights can exhaust memory. Resource reporting is preliminary and cannot guarantee prevention of OOM, freezes, driver failures, or system crashes.
- Single-line user entry; reasoning tags/Markdown/LaTeX are not rendered as rich text. Chat templates may vary by model and quantization.
- Switching interface language does not translate system prompts or generated answers. Installation scripts, standalone diagnostics and log events are primarily English.
- Backups are saved at chat exit; a hard process termination or power loss can prevent saving. No automatic crash recovery or streaming output guarantee.
- Python 3.14/3.15, Windows, and GPU offload backends are outside the first Beta support target. Do not interpret their presence in the code as support.

## Tester checklist

- [ ] Clean Linux CPU installation (`tests/linux_clean_install.sh`) on Python 3.12 / 3.13.
- [ ] Load a small instruction GGUF; check resource estimate and cancel an insufficient-resource warning instead of intentionally exhausting memory.
- [ ] Start a new chat, test normal inference and previous-turn recall, run `/benchmark`.
- [ ] Check `/mcp`, `/current_time`, `/calculate 1537 * 293` (450341), `/calculate 1/0`, and `/calculate 2**101` (expected errors).
- [ ] Ask a compatible model to use the clock/calculator; confirm tool execution in logs. Test a malformed call gracefully without fabricating a valid result.
- [ ] Run `/chats`, exit with `/exit`, resume a saved conversation from menu option 3.
- [ ] Change interface language via option 6; restart and verify persistence and unchanged system prompt.
- [ ] If available, load a model with no embedded template and an authentic external `.jinja` template; also test rejection of an invalid template without changing a real model file.
- [ ] Exit from the main menu and review logs.

## Report a bug

Use the repository's issue tracker. Include the Dragonic commit/release, Linux distribution/architecture, Python version, model name, quantization, context and max tokens, exact steps, expected vs. actual behavior, and a concise log excerpt. Generate a local diagnosis with `.venv/bin/python Diagnostics.py --output diagnostics.json`. Redact personal paths, model prompts, chat logs and other sensitive data before uploading. Only share conversations if necessary and with consent.
