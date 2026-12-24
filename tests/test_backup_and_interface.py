import json
import io
from contextlib import redirect_stdout
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import Backup_Chat
import Benchmark
import Chat
import Interface_CLI
import MCP_Integrations
import MCP_Local


class BackupChatTests(unittest.TestCase):
    def test_save_config_persists_json(self):
        original_path = Chat.CONFIG_PATH
        original_configuration = Chat.config
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_path = Path(temporary_directory) / "Config.json"
            Chat.CONFIG_PATH = temporary_path
            Chat.config = {"temperature": 0.7, "max_tokens": 120}
            try:
                Chat.save_config()
                content = json.loads(temporary_path.read_text(encoding="utf-8"))
            finally:
                Chat.CONFIG_PATH = original_path
                Chat.config = original_configuration

        self.assertEqual(content["temperature"], 0.7)
        self.assertEqual(content["max_tokens"], 120)

    def test_save_backup_preserves_all_messages_in_utf8_json(self):
        messages = [
            {"papel": "usuario", "conteudo": "Olá"},
            {"papel": "assistente", "conteudo": "Oi, lobo!"},
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Backup_Chat.save_backup(
                messages,
                "Sistema de teste",
                temporary_directory,
                timestamp=datetime(2026, 10, 12, 14, 30, 0, 1),
            )
            content = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(content["formato"], "dragonic-chat-backup-v1")
        self.assertEqual(content["mensagens"], messages)
        self.assertEqual(path.name, "chat_2026-10-12_14-30-00_000001.json")

    def test_chat_creates_full_backup_with_limited_context(self):
        original_configuration = Chat.config
        with tempfile.TemporaryDirectory() as temporary_directory:
            Chat.config = {
                **original_configuration,
                "historico_max_mensagens": 1,
                "backup_chats_habilitado": True,
                "diretorio_backup_chats": temporary_directory,
            }
            inputs = iter(["primeira", "segunda", "sair"])
            outputs = []

            def model(**_):
                return {"choices": [{"text": "resposta"}]}

            try:
                Chat.chat(model, input_fn=lambda _: next(inputs), output=outputs.append)
            finally:
                Chat.config = original_configuration

            files = list(Path(temporary_directory).glob("*.json"))
            content = json.loads(files[0].read_text(encoding="utf-8"))

        self.assertEqual(len(files), 1)
        self.assertEqual(len(content["mensagens"]), 4)
        self.assertIn("Backup saved to:", "\n".join(outputs))

    def test_list_and_load_backup(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Backup_Chat.save_backup(
                [{"papel": "usuario", "conteudo": "continuar"}],
                "prompt",
                temporary_directory,
            )
            backups = Backup_Chat.list_backups(temporary_directory)
            content = Backup_Chat.load_backup(path)

        self.assertEqual(backups, [path])
        self.assertEqual(content["mensagens"][0]["conteudo"], "continuar")

    def test_chat_resumes_history_and_uses_original_prompt(self):
        original_configuration = Chat.config
        Chat.config = {**original_configuration, "backup_chats_habilitado": False}
        inputs = iter(["nova mensagem", "sair"])
        prompts = []

        def model(**arguments):
            prompts.append(arguments["prompt"])
            return {"choices": [{"text": "continuação"}]}

        outputs = []
        try:
            Chat.chat(
                model,
                input_fn=lambda _: next(inputs),
                output=outputs.append,
                initial_history=[{"papel": "usuario", "conteudo": "mensagem antiga"}],
                system_prompt="prompt antigo",
            )
        finally:
            Chat.config = original_configuration

        self.assertIn("prompt antigo", prompts[0])
        self.assertIn("mensagem antiga", prompts[0])
        self.assertIn("RESUMED CHAT", "\n".join(outputs))
        self.assertIn("You: mensagem antiga", "\n".join(outputs))


class BenchmarkTests(unittest.TestCase):
    def test_benchmark_returns_response_metrics(self):
        result = Benchmark.run(
            lambda **_: {"choices": [{"text": "ok"}], "usage": {"completion_tokens": 3}},
            {"max_tokens": 80, "stop": []},
        )

        self.assertEqual(result["tokens"], 3)
        self.assertGreaterEqual(result["duracao_segundos"], 0)


class McpLocalTests(unittest.TestCase):
    def test_register_stdio_mcp_integration(self):
        original_directory = MCP_Integrations.SERVERS_DIRECTORY
        original_file = MCP_Integrations.CONFIG_FILE
        with tempfile.TemporaryDirectory() as temporary_directory:
            MCP_Integrations.SERVERS_DIRECTORY = Path(temporary_directory)
            MCP_Integrations.CONFIG_FILE = Path(temporary_directory) / "servidores.json"
            try:
                MCP_Integrations.add_server("teste", "python", ["servidor.py"])
                servers = MCP_Integrations.list_servers()
                MCP_Integrations.remove_server("teste")
            finally:
                MCP_Integrations.SERVERS_DIRECTORY = original_directory
                MCP_Integrations.CONFIG_FILE = original_file

        self.assertEqual(servers[0]["nome"], "teste")
        self.assertEqual(servers[0]["argumentos"], ["servidor.py"])

    def test_mcp_calculator_supports_basic_operations(self):
        result = MCP_Local.call_tool("calcular", {"expressao": "2 * (3 + 4)"})

        self.assertFalse(result["isError"])
        self.assertEqual(result["content"][0]["text"], "Result: 14")

    def test_chat_displays_gguf_name_and_uses_mcp_result(self):
        original_configuration = Chat.config
        Chat.config = {**original_configuration, "backup_chats_habilitado": False}
        responses = iter([
            '<mcp>{"name":"calcular","arguments":{"expressao":"2+2"}}</mcp>',
            "O resultado é 4.",
        ])
        outputs = []

        def model(**_):
            return {"choices": [{"text": next(responses)}]}

        try:
            Chat.chat(
                model,
                input_fn=lambda _: "sair" if len(outputs) > 1 else "quanto é 2+2?",
                output=outputs.append,
                model_name="modelo-teste.gguf",
            )
        finally:
            Chat.config = original_configuration

        self.assertEqual(outputs[0], "modelo-teste.gguf")
        self.assertIn("Model: O resultado é 4.", outputs)


class InterfaceCliTests(unittest.TestCase):
    def test_menu_displays_options_and_returns_choice(self):
        outputs = []
        choice = Interface_CLI.show_main_menu(
            input_fn=lambda _: "2",
            output=outputs.append,
            clear_fn=lambda: None,
        )

        self.assertEqual(choice, "2")
        screen = "\n".join(outputs)
        self.assertIn("DRAGONIC 4456 // CONTROL CONSOLE", screen)
        self.assertIn("[1] Start local chat", screen)
        self.assertIn("[3] View or resume saved chats", screen)
        self.assertIn("[4] Local MCP and integrations", screen)
        self.assertIn("[5] Shut down Dragonic", screen)

    def test_legacy_cp1252_panel_preserves_accents_and_escapes_unencodable_text(self):
        data = io.BytesIO()
        with io.TextIOWrapper(data, encoding="cp1252", errors="strict") as terminal:
            with redirect_stdout(terminal):
                Interface_CLI.panel("teste", ["São Paulo", "模型.gguf"])
            terminal.flush()
            screen = data.getvalue().decode("cp1252")
            self.assertEqual(terminal.encoding, "cp1252")
        self.assertIn("+" + "-" * (Interface_CLI.WIDTH - 2) + "+", screen)
        self.assertIn("São Paulo", screen)
        self.assertIn(r"\u6a21\u578b.gguf", screen)
        self.assertNotIn("╔", screen)

    def test_utf8_panel_keeps_unicode_borders_and_content(self):
        data = io.BytesIO()
        with io.TextIOWrapper(data, encoding="utf-8", errors="strict") as terminal:
            with redirect_stdout(terminal):
                Interface_CLI.panel("teste", ["São Paulo", "模型.gguf"])
            terminal.flush()
            screen = data.getvalue().decode("utf-8")
        self.assertIn("╔" + "═" * (Interface_CLI.WIDTH - 2) + "╗", screen)
        self.assertIn("São Paulo", screen)
        self.assertIn("模型.gguf", screen)

    def test_injected_output_is_not_limited_by_stdout_encoding(self):
        outputs = []
        with io.TextIOWrapper(io.BytesIO(), encoding="cp1252", errors="strict") as terminal:
            with redirect_stdout(terminal):
                Interface_CLI.panel("teste", ["模型.gguf"], output=outputs.append)
        self.assertIn("╔", outputs[0])
        self.assertIn("模型.gguf", "\n".join(outputs))

    def test_configuration_displays_gpu_layers_control(self):
        outputs = []

        Interface_CLI.show_config({
            "system_prompt": "teste",
            "temperature": 0.7,
            "max_tokens": 10,
            "stop": [],
            "echo": False,
            "n_gpu_layers": -1,
        }, output=outputs.append)

        self.assertIn("[10] GPU layers (Vulkan/CUDA): -1", "\n".join(outputs))


if __name__ == "__main__":
    unittest.main()
