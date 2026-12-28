import unittest
import builtins
from formatter_fixture import FormatterFixtureMixin
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import Model_Loader as MODEL_LOADER
import Chat
import Check_Size as RESOURCE_CHECKS
import Diagnostics
import Main
from test_technical_review import ChatModel


class ConfirmationTests(unittest.TestCase):
    def test_escape_during_sampling_discards_only_current_turn(self):
        class Backend:
            def sample(self):
                return "ok"

            def __call__(self, **kwargs):
                return {"choices": [{"text": self.sample()}]}

        with patch.dict("sys.modules", llama_cpp=SimpleNamespace(Llama=Backend)):
            model = MODEL_LOADER._new_llama()
        output = []
        with patch("prompt_toolkit.PromptSession") as session, patch("sys.stdin.isatty", return_value=True), \
             patch.object(Chat, "config", dict(Chat.DEFAULT_CONFIG, mcp_local_habilitado=False)), \
             patch.object(Chat.BACKUP, "save_backup", return_value=None) as save:
            session.return_value.prompt.side_effect = ["discard", "keep", "/exit"]
            keyboard = session.return_value.app.input
            keyboard.read_keys.return_value = []
            keyboard.flush_keys.side_effect = [[SimpleNamespace(key=Chat.Keys.Escape)], []]
            Chat.chat(model, output=output.append)
        self.assertIn("Response cancelled.", output)
        self.assertIn("Model: ok", output)
        self.assertEqual([m["conteudo"] for m in save.call_args.args[0]], ["keep", "ok"])
        self.assertIsNone(model.check_cancel)
        self.assertEqual(keyboard.raw_mode.return_value.__exit__.call_count, 2)

    def test_negative_default_and_invalid_confirmation_do_not_initialize(self):
        for response in ('', 'n', 'sim?', 'qualquer'):
            with self.subTest(response=response), \
                 patch.object(MODEL_LOADER, 'check_resources', return_value=True), \
                 patch('builtins.input', return_value=response) as input_fn, \
                 patch.object(MODEL_LOADER, '_new_llama') as llama:
                self.assertIsNone(MODEL_LOADER.load_model('modelo'))
                llama.assert_not_called()
                input_fn.assert_called_once_with('Resources may be insufficient. Continue? [y/N]:')

    def test_cpu_cancel_does_not_import_native_backend_and_accept_surfaces_error(self):
        original_import = builtins.__import__
        calls = []

        def native_missing(name, *args, **kwargs):
            if name == "llama_cpp" or name.startswith("llama_cpp."):
                calls.append(name)
                raise RuntimeError("mock native DLL missing")
            return original_import(name, *args, **kwargs)

        with patch.object(MODEL_LOADER, "check_resources", return_value=True), \
             patch.object(builtins, "__import__", side_effect=native_missing), \
             patch.object(builtins, "input", return_value="no"):
            self.assertIsNone(MODEL_LOADER.load_model("modelo"))
            self.assertEqual(calls, [])
        with patch.object(MODEL_LOADER, "check_resources", return_value=True), \
             patch.object(builtins, "__import__", side_effect=native_missing), \
             patch.object(builtins, "input", return_value="y"):
            with self.assertRaisesRegex(RuntimeError, "native DLL missing"):
                MODEL_LOADER.load_model("modelo")
        self.assertEqual(calls, ["llama_cpp"])

    def test_confirmation_loads_with_original_parameters(self):
        with patch.object(MODEL_LOADER, 'check_resources', return_value=True), \
             patch('builtins.input', return_value=' Y '), \
             patch.object(MODEL_LOADER, '_new_llama') as llama, patch.object(MODEL_LOADER, 'configure_template'):
            self.assertIs(MODEL_LOADER.load_model('modelo', 4096), llama.return_value)
        llama.assert_called_once_with(model_path='modelo', n_ctx=4096, n_gpu_layers=0, verbose=False)

    def test_legacy_portuguese_confirmation(self):
        with patch.object(MODEL_LOADER, 'check_resources', return_value=True), \
             patch('builtins.input', return_value=' S '), \
             patch.object(MODEL_LOADER, '_new_llama') as llama, patch.object(MODEL_LOADER, 'configure_template'):
            self.assertIs(MODEL_LOADER.load_model('modelo'), llama.return_value)

    def test_no_warning_does_not_prompt(self):
        with patch.object(MODEL_LOADER, 'check_resources', return_value=False), \
             patch('builtins.input') as input_fn, patch.object(MODEL_LOADER, '_new_llama'), \
             patch.object(MODEL_LOADER, 'configure_template'):
            MODEL_LOADER.load_model('modelo')
        input_fn.assert_not_called()

    def test_interruption_cancels(self):
        for error in (EOFError, KeyboardInterrupt):
            with patch.object(MODEL_LOADER, 'check_resources', return_value=True), \
                 patch('builtins.input', side_effect=error), patch.object(MODEL_LOADER, '_new_llama') as llama:
                self.assertIsNone(MODEL_LOADER.load_model('modelo'))
                llama.assert_not_called()

    def test_cancellation_returns_to_menu(self):
        with patch.object(Main, 'load_model', return_value=Path('modelo')), \
             patch.object(RESOURCE_CHECKS, 'check_size', return_value=True), \
             patch.object(MODEL_LOADER, 'load_model', return_value=None):
            self.assertIsNone(Main.get_model())

    def test_ram_vram_warnings_and_unknown_resources(self):
        for ram, vram, layers, expected in ((50, 200, 0, True), (200, 50, -1, True),
                                           (200, 50, 0, False), (200, 200, -1, False),
                                           (None, None, -1, False)):
            with self.subTest(ram=ram, vram=vram, layers=layers), \
                 patch.object(RESOURCE_CHECKS.os, 'stat', return_value=SimpleNamespace(st_size=100)), \
                 patch.object(Diagnostics, '_memory_bytes', return_value=ram), \
                 patch.object(Diagnostics, '_gpu_nvidia', return_value=[{
                     'nome': 'GPU', 'vram_disponivel_bytes': vram} ]):
                self.assertIs(RESOURCE_CHECKS.check_resources('modelo', 2048, layers, output=lambda _: None), expected)

    def test_size_above_900_gib_is_not_blocked(self):
        with patch.object(RESOURCE_CHECKS.os, 'stat', return_value=SimpleNamespace(st_size=901 * 1024**3)), \
             patch.object(RESOURCE_CHECKS.os, 'system'), patch.object(RESOURCE_CHECKS.time, 'sleep'), patch('builtins.print'):
            self.assertTrue(RESOURCE_CHECKS.check_size('modelo'))


class ToolContextTests(FormatterFixtureMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.model = ChatModel()
        self.model.metadata = {'tokenizer.chat_template':
            '{% for m in messages %}[{{ m.role }}]{{ m.content }}{% endfor %}'
            '{% if tools is defined %}{{ tools | tojson }}{{ tool_choice }}{% endif %}'}
        self.tool_definition = {'name': 'teste', 'description': 'x' * 100, 'inputSchema': {}}
        self.history = [
            {'papel': role, 'conteudo': str(i) * 30}
            for i in range(2) for role in ('usuario', 'assistente')]
        self.cfg = {**Chat.DEFAULT_CONFIG, 'n_ctx': 340, 'max_tokens': 20}

    def run_chat(self, questions, enabled=True):
        inputs = iter([*questions, 'sair'])
        outputs = []
        with patch.object(Chat, 'config', {**self.cfg, 'mcp_local_habilitado': enabled}), \
             patch.object(Chat.MCP, 'model_instruction', return_value=''), \
             patch.object(Chat.MCP, 'list_tools', return_value=[self.tool_definition]) as list_fn, \
             patch.object(Chat.BACKUP, 'save_backup') as save:
            Chat.chat(self.model, input_fn=lambda _: next(inputs), output=outputs.append,
                      initial_history=self.history, system_prompt='S')
        return outputs, save.call_args.args[0], list_fn

    def test_trims_complete_turn_with_tools_and_preserves_backup(self):
        _, backup, list_fn = self.run_chat(['oi'])
        call = self.model.calls[0]
        self.assertEqual([m['role'] for m in call['messages']], ['system', 'user', 'assistant', 'user'])
        self.assertEqual(call['messages'][1]['content'], '1' * 30)
        self.assertEqual(backup[:4], self.history)
        self.assertEqual(len(backup), 6)
        self.assertEqual(call['tool_choice'], 'auto')
        self.assertEqual(call['tools'][0]['function']['description'], 'x' * 100)
        list_fn.assert_called_once()
        self.assertLessEqual(Chat._count_message_tokens(
            self.model, call['messages'], tools=call['tools'], tool_choice='auto'), 312)

    def test_disabled_mcp_preserves_history_without_counting_tools(self):
        _, _, list_fn = self.run_chat(['oi'], enabled=False)
        list_fn.assert_not_called()
        call = self.model.calls[0]
        self.assertNotIn('tools', call)
        self.assertEqual(len(call['messages']), 6)

    def test_context_overflow_without_history_allows_new_question(self):
        outputs, backup, _ = self.run_chat(['x' * 500, 'oi'])
        self.assertTrue(any('context window' in s for s in outputs))
        self.assertEqual(len(self.model.calls), 1)
        self.assertEqual(self.model.calls[0]['messages'][-1]['content'], 'oi')
        self.assertEqual(backup[:4], self.history)
        self.assertEqual(len(backup), 6)

    def test_mcp_result_followup_does_not_count_tools(self):
        messages = [{'role': 'user', 'content': 'oi'}]
        with patch.object(Chat, '_generate_chat_with_tools', return_value=('', ('teste', {}))), \
             patch.object(Chat.MCP, 'call_tool', return_value={'content': [{'text': 'ok'}]}), \
             patch.object(Chat, '_count_message_tokens', return_value=1) as count:
            Chat.generate_chat_response(self.model, messages, history=[], system='S', question='oi')
        self.assertEqual(count.call_args.kwargs, {})
        self.assertNotIn('tools', self.model.calls[0])
