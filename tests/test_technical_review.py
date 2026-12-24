import os
import tempfile
import subprocess
import unittest
from formatter_fixture import FormatterFixtureMixin
import zipfile
from pathlib import Path
from unittest.mock import patch

import Backup_Chat
import Chat
import Diagnostics
import package_project


class ChatModel:
    metadata = {"tokenizer.chat_template": "{{ bos_token }}{% for m in messages %}[{{ m.role }}]{{ m.content }}{% endfor %}[assistant]"}

    def __init__(self):
        self.calls = []
        self.tokenizations = []
        self._model = self

    def token_bos(self):
        return 1

    def token_eos(self):
        return 2

    def token_get_text(self, token):
        return {1: "<s>", 2: "</s>"}[token]

    def tokenize(self, text, add_bos=False, special=False):
        self.tokenizations.append((text, add_bos, special))
        return list(text)

    def create_chat_completion(self, **kwargs):
        self.calls.append(kwargs)
        content = "chamada" if len(self.calls) == 1 else "resposta"
        return {"choices": [{"message": {"content": content}}]}


class StructuredContextTests(FormatterFixtureMixin, unittest.TestCase):
    def test_counts_rendered_gguf_prompt_with_special_tokens(self):
        model = ChatModel()
        messages = [{"role": "user", "content": "oi"}]
        total = Chat._count_message_tokens(model, messages)
        self.assertEqual(total, len(b"<s>[user]oi[assistant]"))
        self.assertEqual(model.tokenizations[-1], (b"<s>[user]oi[assistant]", False, True))

    def test_revalidates_mcp_and_preserves_backup_turns(self):
        model = ChatModel()
        history = [
            {"papel": "usuario", "conteudo": "pergunta antiga 1"},
            {"papel": "assistente", "conteudo": "resposta antiga 1"},
            {"papel": "usuario", "conteudo": "pergunta antiga 2"},
            {"papel": "assistente", "conteudo": "resposta antiga 2"},
        ]
        with tempfile.TemporaryDirectory() as folder:
            configuration = {**Chat.DEFAULT_CONFIG, "n_ctx": 260, "max_tokens": 20,
                            "diretorio_backup_chats": folder}
            with patch.object(Chat, "config", configuration), patch.object(Chat.MCP, "model_instruction", return_value=""), \
                 patch.object(Chat.MCP, "extract_call", side_effect=[("calcular", {}), None]), \
                 patch.object(Chat.MCP, "call_tool", return_value={"content": [{"text": "x" * 50}]}):
                inputs = iter(["nova pergunta", "sair"])
                Chat.chat(model, input_fn=lambda _: next(inputs), output=lambda _: None,
                          initial_history=history, system_prompt="Sistema")
            backup = Backup_Chat.load_backup(next(Path(folder).glob("*.json")))

        self.assertEqual(len(model.calls), 2)
        self.assertEqual(model.calls[0]["stop"], [])
        first = model.calls[0]["messages"]
        second = model.calls[1]["messages"]
        self.assertGreater(len(first), len(second))
        self.assertEqual([m["role"] for m in second[:2]], ["system", "user"])
        self.assertEqual(backup["mensagens"][:4], history)
        self.assertEqual(backup["mensagens"][-2:], [
            {"papel": "usuario", "conteudo": "nova pergunta"},
            {"papel": "assistente", "conteudo": "resposta"},
        ])

    def test_oversized_mcp_result_prevents_second_inference(self):
        model = ChatModel()
        configuration = {**Chat.DEFAULT_CONFIG, "n_ctx": 128, "max_tokens": 20}
        with patch.object(Chat, "config", configuration), \
             patch.object(Chat.MCP, "extract_call", return_value=("calcular", {})), \
             patch.object(Chat.MCP, "call_tool", return_value={"content": [{"text": "x" * 300}]}):
            with self.assertRaisesRegex(ValueError, "context window"):
                Chat.generate_chat_response(model, [{"role": "user", "content": "oi"}])
        self.assertEqual(len(model.calls), 1)

    def test_plain_prompt_also_revalidates_mcp_result(self):
        calls = []
        def model(**kwargs):
            calls.append(kwargs)
            return {"choices": [{"text": "chamada"}]}

        configuration = {**Chat.DEFAULT_CONFIG, "n_ctx": 128, "max_tokens": 20}
        with patch.object(Chat, "config", configuration), \
             patch.object(Chat.MCP, "extract_call", return_value=("calcular", {})), \
             patch.object(Chat.MCP, "call_tool", return_value={"content": [{"text": "x" * 300}]}):
            with self.assertRaisesRegex(ValueError, "context window"):
                Chat.generate_response(model, "User: oi\nAssistant:")
        self.assertEqual(len(calls), 1)

    def test_custom_stop_reaches_backend(self):
        model = ChatModel()
        with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG, "stop": ["FIM"]}):
            Chat._generate_chat(model, [{"role": "user", "content": "oi"}])
        self.assertEqual(model.calls[0]["stop"], ["FIM"])


class PackageAndDiagnosticsTests(unittest.TestCase):
    @unittest.skipIf(os.name == "nt", "Linux installer only")
    def test_linux_installer_rejects_unsupported_cuda_index(self):
        installer = Path(__file__).resolve().parents[1] / "install_linux.sh"
        result = subprocess.run(["bash", str(installer), "--backend", "cuda", "--cuda-version", "cu126"],
                                   capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid CUDA version", result.stderr)

    def test_zip_includes_models_folder_without_gguf(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / "pacote.zip"
            package_project.create_package(destination)
            with zipfile.ZipFile(destination) as package:
                names = package.namelist()
        self.assertIn("Dragonic-4456-CLI/Models/README.md", names)
        self.assertFalse(any(name.endswith(".gguf") for name in names))

    def test_linux_uses_cpuinfo_and_fallback(self):
        with patch.object(Diagnostics.platform, "system", return_value="Linux"), \
             patch.object(Diagnostics.Path, "read_text", return_value="processor : 0\nmodel name : CPU de teste\n"):
            self.assertEqual(Diagnostics._processor_name(), "CPU de teste")
        with patch.object(Diagnostics.platform, "system", return_value="Linux"), \
             patch.object(Diagnostics.Path, "read_text", side_effect=OSError), \
             patch.object(Diagnostics.platform, "processor", return_value=""), \
             patch.object(Diagnostics.platform, "machine", return_value="x86_64"):
            self.assertEqual(Diagnostics._processor_name(), "x86_64")


if __name__ == "__main__":
    unittest.main()
