import os
import json
import subprocess
import sys
import tempfile
import unittest
from formatter_fixture import FormatterFixtureMixin
import zipfile
from pathlib import Path
from unittest.mock import patch

import Chat
import Chat_History
import Diagnostics
import package_project


class ConfigurationTests(unittest.TestCase):
    def test_only_invalid_values_revert_to_defaults(self):
        configuration = Chat.validate_config({
            "max_tokens": True,
            "temperature": "muito",
            "stop": [None],
            "echo": "sim",
            "n_ctx": 128,
        })
        self.assertEqual(configuration["max_tokens"], Chat.DEFAULT_CONFIG["max_tokens"])
        self.assertEqual(configuration["temperature"], Chat.DEFAULT_CONFIG["temperature"])
        self.assertEqual(configuration["stop"], Chat.DEFAULT_CONFIG["stop"])
        self.assertIs(configuration["echo"], False)

    def test_unknown_keys_are_not_applied(self):
        self.assertNotIn("segredo", Chat.validate_config({"segredo": "x"}))

    def test_invalid_json_config_returns_defaults(self):
        original = Chat.CONFIG_PATH
        with tempfile.TemporaryDirectory() as folder:
            Chat.CONFIG_PATH = Path(folder) / "Config.json"
            Chat.CONFIG_PATH.write_text("[inválido]", encoding="utf-8")
            try:
                configuration = Chat._load_config()
            finally:
                Chat.CONFIG_PATH = original
        self.assertEqual(configuration, Chat.DEFAULT_CONFIG)


class ChatTemplateTests(FormatterFixtureMixin, unittest.TestCase):
    def test_prefers_gguf_metadata_template_and_generates_mcp_followup(self):
        class Model:
            metadata = {"tokenizer.chat_template": "{{ messages }}"}

            def __init__(self):
                self.calls = []

            def create_chat_completion(self, **kwargs):
                self.calls.append(kwargs["messages"])
                text = '<mcp>{"name":"calcular","arguments":{"expressao":"2+2"}}</mcp>' if len(self.calls) == 1 else "Resultado 4"
                return {"choices": [{"message": {"content": text}}]}

        model = Model()
        original = Chat.config
        Chat.config = {**original, "max_tokens": 20, "temperature": 0.0}
        try:
            result = Chat.generate_chat_response(
                model, [{"role": "user", "content": "calcule"}], True
            )
        finally:
            Chat.config = original
        self.assertEqual(result, "Resultado 4")
        self.assertIn("Result of MCP tool calcular", model.calls[1][-1]["content"])
        self.assertEqual(model.calls[1][-1]["role"], "user")

    def test_chat_uses_metadata_template_and_saves_response(self):
        class Model:
            metadata = {"tokenizer.chat_template": "template gguf"}

            def __init__(self):
                self.messages = []

            def tokenize(self, text, add_bos=False, special=False):
                return list(text)

            def create_chat_completion(self, **kwargs):
                self.messages.append(kwargs["messages"])
                return {"choices": [{"message": {"content": "Resposta do template"}}]}

        model = Model()
        original = Chat.config
        Chat.config = {**original, "backup_chats_habilitado": False, "mcp_local_habilitado": False}
        input_fn = iter(["pergunta", "sair"])
        outputs = []
        try:
            Chat.chat(model, input_fn=lambda _: next(input_fn), output=outputs.append)
        finally:
            Chat.config = original
        self.assertEqual(model.messages[0][-1], {"role": "user", "content": "pergunta"})
        self.assertIn("Model: Resposta do template", outputs)

    def test_real_token_count_used_when_available(self):
        class Model:
            def tokenize(self, text, add_bos=False):
                return [1] * 50

        self.assertEqual(Chat._count_tokens(Model(), "curto"), 50)


class HistoryTurnTests(unittest.TestCase):
    def test_limit_discards_complete_turns(self):
        history = [
            {"papel": "usuario", "conteudo": "q1"},
            {"papel": "assistente", "conteudo": "a1"},
            {"papel": "usuario", "conteudo": "q2"},
            {"papel": "assistente", "conteudo": "a2"},
            {"papel": "usuario", "conteudo": "q3"},
            {"papel": "assistente", "conteudo": "a3"},
        ]
        Chat_History.trim_history_turns(history, 2)
        self.assertEqual([m["conteudo"] for m in history], ["q2", "a2", "q3", "a3"])


class DiagnosticTests(unittest.TestCase):
    def test_report_excludes_conversations_and_credentials(self):
        with patch.object(Diagnostics, "_gpu_nvidia", return_value=[]), \
             patch.object(Diagnostics, "backend_diagnostic", return_value={
                 "status": "initialization_failed", "probe_status": "failed", "installed": True,
                 "failure_kind": "native_process", "gpu_offload": None, "detail": "mock native dependency missing"}):
            report = Diagnostics.generate_report()
        serialized = json.dumps(report)
        for field in ("conversa", "credential", "senha", "token"):
            self.assertNotIn(field, serialized.lower())
        self.assertIn("ram_total_bytes", report)

    def test_export_writes_valid_json(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "relatorio.json"
            with patch.object(Diagnostics, "generate_report", return_value={"ok": True}):
                Diagnostics.main(["--output", str(destination)])
            self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), {"ok": True})


class PackagingTests(unittest.TestCase):
    def test_package_excludes_local_data_and_is_reproducible(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "primeiro.zip"
            second = Path(folder) / "segundo.zip"
            package_project.create_package(first)
            package_project.create_package(second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with zipfile.ZipFile(first) as package:
                names = package.namelist()
                launcher = package.getinfo("Dragonic-4456-CLI/run_linux")
                self.assertTrue((launcher.external_attr >> 16) & 0o100)
            self.assertIn("Dragonic-4456-CLI/install_linux.sh", names)
            self.assertIn("Dragonic-4456-CLI/install_windows.ps1", names)
            self.assertIn("Dragonic-4456-CLI/tests/test_beta_readiness.py", names)
            self.assertFalse(any(".git/" in name or "backups_chats/" in name for name in names))
            self.assertFalse(any(name.endswith(".gguf") for name in names))
            self.assertFalse(any(name.endswith("servidores.json") or "/.aws/" in name for name in names))
            with zipfile.ZipFile(first) as package:
                config = json.loads(package.read("Dragonic-4456-CLI/Config.json"))
            self.assertEqual(config["system_prompt"], package_project.DISTRIBUTION_CONFIG["system_prompt"])


@unittest.skipIf(os.name == "nt", "Linux installer only")
class LinuxInstallerTests(unittest.TestCase):
    def test_help_does_not_install_or_modify_environment(self):
        installer = Path(__file__).resolve().parents[1] / "install_linux.sh"
        result = subprocess.run(["bash", str(installer), "--help"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertIn("cpu|vulkan|cuda", result.stdout)

    def test_unknown_backend_is_rejected(self):
        installer = Path(__file__).resolve().parents[1] / "install_linux.sh"
        result = subprocess.run(
            ["bash", str(installer), "--backend", "other"], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid backend", result.stderr)


if __name__ == "__main__":
    unittest.main()
