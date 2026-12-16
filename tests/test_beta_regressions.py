"""Regression cases from real Linux Beta testing."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Backup_Chat
import Chat
import MCP_Local as MCP


class BetaCommandTests(unittest.TestCase):
    def test_chats_lists_saved_files_without_model_or_benchmark(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = Backup_Chat.save_backup(
                [{"papel": "usuario", "conteudo": "Hello"}], "System", folder
            )
            inputs = iter(["/chats", "/exit"])
            outputs = []
            with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG,
                 "diretorio_backup_chats": folder, "backup_chats_habilitado": False}), \
                 patch.object(Chat, "_generate") as generate, \
                 patch.object(Chat.Benchmark, "run") as benchmark:
                Chat.chat(object(), input_fn=lambda _: next(inputs), output=outputs.append)
            self.assertIn(saved.name, outputs)
            generate.assert_not_called()
            benchmark.assert_not_called()

    def test_chats_empty_and_then_calculate(self):
        with tempfile.TemporaryDirectory() as folder:
            inputs = iter(["/chats", "/calculate 6*7", "/exit"])
            outputs = []
            with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG,
                 "diretorio_backup_chats": folder, "backup_chats_habilitado": False}):
                Chat.chat(object(), input_fn=lambda _: next(inputs), output=outputs.append)
            self.assertIn("No saved conversations.", outputs)
            self.assertIn("Model: Result: 42", outputs)


class BetaMCPTests(unittest.TestCase):
    def test_spaced_case_varied_tags_from_smollm(self):
        for opening, closing in (("< mcp >", "</mcp>"), ("<MCP>", "< / MCP >"),
                                 ("<mcp>", "</mcp>")):
            text = '<think>\n</think>\n' + opening + '{"name":"current_time","arguments":{}}' + closing
            with self.subTest(text=text):
                self.assertEqual(MCP.extract_call(text), ("current_time", {}))

    def test_invalid_tags_and_arguments_are_not_repaired(self):
        for text in ('< mcp >{"name":"calculate","arguments":[]}</mcp>',
                     '<mcp>{"name":"calculate"', '< mcp >{broken}</mcp>',
                     '<mcp>{"name":"current_time"}</mcp'):
            with self.subTest(text=text):
                self.assertTrue(MCP.has_call_marker(text))
                self.assertIsNone(MCP.extract_call(text))
        call = MCP.extract_call('< mcp >{"name":"calculate","arguments":{"expression":"2+2","operation":"addition"}}</mcp>')
        self.assertTrue(MCP.call_tool(*call)["isError"])
        self.assertFalse(MCP.has_call_marker("MCP tools are useful."))

    def test_spaced_call_executes_and_uses_real_result(self):
        text = '<think>\n</think>\n< mcp >{"name":"calculate","arguments":{"expression":"4450*80"}}</mcp>\nFabricated result: 1'
        messages = [{"role": "user", "content": "Calculate"}]
        with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG}), \
             patch.object(Chat, "_generate_chat_with_tools", return_value=(text, None)), \
             patch.object(Chat, "_generate_chat", return_value="356000") as followup, \
             patch.object(Chat, "_count_message_tokens", return_value=1), \
             patch.object(MCP, "call_tool", wraps=MCP.call_tool) as call:
            self.assertEqual(Chat.generate_chat_response(object(), messages), "356000")
        call.assert_called_once_with("calculate", {"expression": "4450*80"})
        self.assertIn("Result: 356000", followup.call_args.args[1][-1]["content"])
        self.assertNotIn("Fabricated result", followup.call_args.args[1][-2]["content"])

    def test_bad_tag_reports_error_without_inference_or_logging_payload(self):
        bad = '< mcp >{"name":"calculate","arguments":"private-data"}</mcp>'
        with patch.object(Chat, "_generate_chat_with_tools", return_value=(bad, None)), \
             patch.object(Chat, "_generate_chat") as followup, \
             patch.object(MCP, "call_tool") as call, \
             self.assertLogs("dragonic.chat", level="WARNING") as log:
            result = Chat.generate_chat_response(object(), [])
        self.assertIn("invalid call", result)
        self.assertNotIn("private-data", "\n".join(log.output))
        call.assert_not_called()
        followup.assert_not_called()

    def test_plain_prompt_rejects_bad_tag_and_disabled_mcp_leaves_text(self):
        bad = '< mcp >{broken}</mcp>'
        with patch.object(Chat, "_generate", return_value=bad) as generate, \
             patch.object(MCP, "call_tool") as call, \
             self.assertLogs("dragonic.chat", level="WARNING"):
            self.assertIn("invalid call", Chat.generate_response(object(), "Prompt"))
            self.assertEqual(Chat.generate_response(object(), "Prompt", mcp_enabled=False), bad)
        self.assertEqual(generate.call_count, 2)
        call.assert_not_called()

    def test_fallback_prompt_includes_exact_schemas_and_examples(self):
        prompt = MCP.model_instruction()
        self.assertIn(json.dumps(MCP.list_tools(), ensure_ascii=False, separators=(",", ":")), prompt)
        self.assertIn('"expression":"2+2"', prompt)
        self.assertIn('"name":"current_time","arguments":{}', prompt)


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "Linux shell test")
class BetaInstallerTests(unittest.TestCase):
    def test_unsupported_python_fails_before_creating_venv(self):
        installer = Path(__file__).resolve().parents[1] / "install_linux.sh"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / installer.name
            shutil.copyfile(installer, script)
            unsupported = root / "unsupported-python"
            unsupported.write_text("#!/bin/sh\nexit 1\n")
            unsupported.chmod(0o755)
            result = subprocess.run(["bash", str(script)], env={**os.environ, "PYTHON": str(unsupported)},
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("Python 3.12 and 3.13", result.stderr)
            self.assertFalse((root / ".venv").exists())

    def test_discovery_prefers_python313(self):
        installer = Path(__file__).resolve().parents[1] / "install_linux.sh"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / installer.name
            shutil.copyfile(installer, script)
            # Fake interpreters accept version probes but deliberately stop before installation.
            for version in ("3.13", "3.12"):
                shim = root / f"python{version}"
                shim.write_text(f'#!/bin/sh\nif [ "$1" = "-c" ]; then exit 0; fi\necho "Selected {version}"\nexit 1\n')
                shim.chmod(0o755)
            env = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"]}
            env.pop("PYTHON", None)
            result = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
            self.assertIn("Selected 3.13", result.stdout)
            self.assertNotIn("Selected 3.12", result.stdout)
            self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
