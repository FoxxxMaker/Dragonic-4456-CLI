# Using Dragonic

[Português (Brasil)](pt-BR.md#uso)

1. Put an instruction-tuned `.gguf` file in `Models/` and run `./run_linux` on Linux or open `Abrir_Dragonic_Windows.cmd` on Windows.
2. Press Enter after the startup screen and select **1**. Choose a model from the list. If a resource warning is shown, cancel unless you are confident that the model fits.
3. Type a single-line message and press Enter. Use **Tab** or type `/` to discover commands. Multiline input editing is not implemented in this Beta; model output can have multiple lines.
4. Press **Esc** during generation to discard the current turn and keep chatting. Dragonic checks for cancellation before each token. In numbered submenus, **Esc** or **0** goes back.
5. Exit the chat with `/exit`. Use main menu option **3** to view or resume backups and option **5** to shut down.

## Main menu

| Option | Function |
|---|---|
| 1 | Start local chat |
| 2 | System settings; `B` runs a short benchmark |
| 3 | View or resume saved conversations |
| 4 | Enable/disable local MCP and manage external server registrations |
| 5 | Shut down |
| 6 | Switch interface language between `en_US` and `pt_BR` |

## Chat commands

| Command | Behavior |
|---|---|
| `/template`, `/template info` | Show the active format or its details and sources |
| `/templates` | List built-in and personal IDs |
| `/template set 1`, `/template set qwen3` | Choose by number from `/templates` or by ID for this model |
| `/template auto`, `/template text` | Restore detection or use legacy text |
| `/mcp` | List available local MCP-style tools |
| `/current_time` | Read the machine's local date and time directly |
| `/calculate 1537 * 293` | Evaluate arithmetic directly (450341) |
| `/chats` | List saved backup filenames without model inference; option 3 resumes a conversation |
| `/benchmark` | Generate up to 32 tokens and report measured tokens/s |
| `/exit` | Return to the main menu, saving the conversation if enabled |

Legacy aliases `/hora_atual`, `/calcular`, `sair`, `exit`, and `quit` remain available. Direct clock/calculator commands run Python tools, not the model. A natural-language request may trigger a model tool call; inspect `logs/dragonic.log` for actual execution and completion.

## Local tools and errors

The calculator supports numbers, parentheses, `+`, `-`, `*`, `/`, `**`, and `%` (remainder, not percentage). Use `*` instead of `x`, `**` instead of `^`, and a decimal point. The calculator does not solve symbolic equations, perform calculus, or execute arbitrary Python code. Limits include expression length, exponent magnitude (100), and result magnitude. Divide-by-zero and malformed or unexpected arguments are rejected.

Models can use native function calls where supported, or a text fallback:

```text
<mcp>{"name":"current_time","arguments":{}}</mcp>
<mcp>{"name":"calculate","arguments":{"expression":"6*7"}}</mcp>
```

The fallback accepts whitespace/case differences in the tags, not invented arguments or arbitrary JSON repair. A malformed tagged call is reported and logged without executing a tool. One tool call is supported per turn; final model-generated wording can still be wrong. Use direct commands for a deterministic calculator/clock result. The external MCP menu only registers server configurations; it does not connect to or execute those servers.

## Chat backups, language and privacy

By default, a complete conversation is written as a readable JSON file under `backups_chats/` on normal chat exit (including the handled keyboard interruption). The rolling inference history may be shorter than the saved conversation. Use main menu option 3 to resume with a selected model; the backup preserves the system prompt and messages, not all generation settings or the original model identity.

The language option updates interface strings and direct tool results, persists in `Config.json`, and does not change the model prompt or guarantee the language of its answers. Edit the system prompt separately if you want Portuguese responses.

Logs live in `logs/dragonic.log`. Backups and logs are local and excluded from the source distribution. Review them before sharing. Do not rely on a backup being saved after a forced stop, sudden power loss or crash.
