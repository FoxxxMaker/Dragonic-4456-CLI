import ctypes
import os
import subprocess
import tempfile
import unittest
from formatter_fixture import FormatterFixtureMixin
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import Model_Loader as MODEL_LOADER
import Chat
import Check_Size as RESOURCE_CHECKS
import Diagnostics
import package_project


class Model:
    def __init__(self, metadata=None):
        self.metadata = metadata or {}
        self._model = self
        self.tokenizations = []

    def token_bos(self):
        return 1

    def token_eos(self):
        return 2

    def token_get_text(self, index):
        return {1: '<s>', 2: '</s>'}[index]

    def tokenize(self, text, add_bos=True, special=False):
        self.tokenizations.append((text, add_bos, special))
        return list(text)

    def create_completion(self, **kwargs):
        self.inference_prompt = kwargs['prompt']
        return {'id': 'teste', 'created': 0, 'model': 'teste',
                'choices': [{'text': 'oi', 'finish_reason': 'stop', 'logprobs': None}],
                'usage': {'prompt_tokens': len(kwargs['prompt']), 'completion_tokens': 2, 'total_tokens': len(kwargs['prompt']) + 2}}


class TemplatesTests(FormatterFixtureMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.patch = patch.object(MODEL_LOADER, 'TEMPLATES', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_embedded_template_precedes_invalid_external_template(self):
        (self.root / 'modelo.jinja').write_text('{% inválido %}', encoding='utf-8')
        for key in ('tokenizer.chat_template', 'tokenizer.chat_template.default'):
            model = Model({key: 'integrado {{ messages[0].content }}'})
            MODEL_LOADER.configure_template(model, 'modelo.gguf')
            self.assertEqual(model._dragonic_formatter(messages=[{'role': 'user', 'content': 'oi'}]).prompt, 'integrado oi')

    def test_external_template_inference_and_count_use_same_tokens(self):
        (self.root / 'modelo.v1.jinja').write_text('\ufeff{{ bos_token }}{{ messages[0].content }}{{ eos_token }}', encoding='utf-8')
        model = Model({'tokenizer.chat_template': '  '})
        MODEL_LOADER.configure_template(model, 'Models/modelo.v1.gguf')
        self.assertTrue(Chat._has_gguf_template(model))
        messages = [{'role': 'user', 'content': 'olá'}]
        total = Chat._count_message_tokens(model, messages)
        model.chat_handler(llama=model, messages=messages, max_tokens=2)
        self.assertEqual(total, len(model.inference_prompt))
        self.assertEqual(model.tokenizations[0], model.tokenizations[1])
        self.assertEqual(model.tokenizations[0], ('<s>olá</s>'.encode(), False, True))
        self.assertNotIn('tokenizer.chat_template.default', model.metadata)

    def test_no_template_preserves_fallback(self):
        model = Model()
        MODEL_LOADER.configure_template(model, 'ausente.gguf')
        self.assertFalse(Chat._has_gguf_template(model))
        self.assertFalse(hasattr(model, 'chat_handler'))

    def test_empty_or_invalid_external_template_raises_error(self):
        for content in (' ', '{% inválido %}'):
            (self.root / 'modelo.jinja').write_text(content, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'template'):
                MODEL_LOADER.configure_template(Model(), 'modelo.gguf')

    def test_tools_counted_before_inference(self):
        (self.root / 'modelo.jinja').write_text('{{ messages[0].content }}{{ tools | tojson }}', encoding='utf-8')
        model = Model()
        model.create_chat_completion = Mock()
        MODEL_LOADER.configure_template(model, 'modelo.gguf')
        with patch.object(Chat, 'config', {**Chat.DEFAULT_CONFIG, 'n_ctx': 128, 'max_tokens': 80}):
            with self.assertRaisesRegex(ValueError, 'MCP tools'):
                Chat._generate_chat_with_tools(model, [{'role': 'user', 'content': 'oi'}], True)
        model.create_chat_completion.assert_not_called()

    def test_tokenization_error_is_not_estimated(self):
        model = Model({'tokenizer.chat_template': '{{ messages[0].content }}'})
        MODEL_LOADER.configure_template(model, 'modelo.gguf')
        model.tokenize = Mock(side_effect=RuntimeError('tokenizador indisponível'))
        with self.assertRaisesRegex(ValueError, 'tokenizador indisponível'):
            Chat._count_message_tokens(model, [{'role': 'user', 'content': 'oi'}])

    def test_rendering_error_is_reported(self):
        model = Model({'tokenizer.chat_template': '{{ ausente.content }}'})
        MODEL_LOADER.configure_template(model, 'modelo.gguf')
        with self.assertRaisesRegex(ValueError, 'count tokens'):
            Chat._count_message_tokens(model, [{'role': 'user', 'content': 'oi'}])

    def test_warning_precedes_llama_and_error_releases_model(self):
        events = []
        model = Mock(metadata={})
        with patch.object(MODEL_LOADER, 'check_resources', side_effect=lambda *a: events.append('aviso')), \
             patch.object(MODEL_LOADER, '_new_llama', side_effect=lambda **k: events.append('carga') or model), \
             patch.object(MODEL_LOADER, 'configure_template', side_effect=ValueError('template')):
            with self.assertRaises(ValueError):
                MODEL_LOADER.load_model('modelo.gguf', 4096)
        self.assertEqual(events, ['aviso', 'carga'])
        model.close.assert_called_once()

    def test_package_includes_template_instructions(self):
        self.assertIn('Templates/README.md', package_project._project_files())


@unittest.skipUnless(os.environ.get("DRAGONIC_TEST_NATIVE_FORMATTER") == "1",
                     "Opt-in native formatter integration; requires functional llama_cpp")
class NativeFormatterIntegrationTests(unittest.TestCase):
    def test_actual_formatter_renders_and_tokenizes_same_prompt(self):
        model = Model({"tokenizer.chat_template": "{{ bos_token }}{{ messages[0].content }}{{ eos_token }}"})
        MODEL_LOADER.configure_template(model, "modelo.gguf")
        messages = [{"role": "user", "content": "olá"}]
        total = Chat._count_message_tokens(model, messages)
        model.chat_handler(llama=model, messages=messages, max_tokens=2)
        self.assertEqual(total, len(model.inference_prompt))
        self.assertEqual(model.tokenizations[0], model.tokenizations[1])
        self.assertEqual(model.tokenizations[0], ("<s>olá</s>".encode("utf-8"), False, True))


class ResourceTests(unittest.TestCase):
    def test_linux_ram_uses_memavailable(self):
        with patch.object(Diagnostics.platform, 'system', return_value='Linux'), \
             patch.object(Path, 'read_text', return_value='MemTotal: 100 kB\nMemFree: 3 kB\nMemAvailable: 42 kB\n'):
            self.assertEqual(Diagnostics._memory_bytes(available=True), 42 * 1024)

    def test_windows_ram_uses_globalmemorystatusex(self):
        def query(pointer):
            pointer._obj.ullAvailPhys = 123
            pointer._obj.ullTotalPhys = 456
            return 1
        api = SimpleNamespace(kernel32=SimpleNamespace(GlobalMemoryStatusEx=query))
        with patch.object(Diagnostics.platform, 'system', return_value='Windows'), \
             patch.object(Diagnostics.os, 'sysconf', side_effect=AttributeError, create=True), \
             patch.object(ctypes, 'windll', api, create=True):
            self.assertEqual(Diagnostics._memory_bytes(available=True), 123)
            self.assertEqual(Diagnostics._memory_bytes(), 456)

    def test_unavailable_ram_is_not_zero(self):
        with patch.object(Diagnostics.platform, 'system', return_value='Linux'), \
             patch.object(Path, 'read_text', side_effect=OSError):
            self.assertIsNone(Diagnostics._memory_bytes(available=True))

    def test_nvidia_free_and_unknown_memory(self):
        result = SimpleNamespace(returncode=0, stdout='GPU A, 8192, 4096\nGPU B, N/A, N/A\n')
        with patch.object(Diagnostics.shutil, 'which', return_value='nvidia-smi'), \
             patch.object(Diagnostics.subprocess, 'run', return_value=result):
            gpus = Diagnostics._gpu_nvidia()
        self.assertEqual(gpus[0]['vram_disponivel_bytes'], 4096 * 1024**2)
        self.assertIsNone(gpus[1]['vram_disponivel_bytes'])

    def test_nvidia_timeout_does_not_prevent_diagnostics(self):
        with patch.object(Diagnostics.shutil, 'which', return_value='nvidia-smi'), \
             patch.object(Diagnostics.subprocess, 'run', side_effect=subprocess.TimeoutExpired('nvidia-smi', 5)):
            self.assertEqual(Diagnostics._gpu_nvidia(), [])

    def test_warning_does_not_sum_vram_across_gpus(self):
        outputs = []
        gpus = [{'nome': 'GPU', 'vram_disponivel_bytes': 60, 'vram_bytes': 200}] * 2
        with patch.object(RESOURCE_CHECKS.os, 'stat', return_value=SimpleNamespace(st_size=100)), \
             patch.object(Diagnostics, '_memory_bytes', return_value=50), \
             patch.object(Diagnostics, '_gpu_nvidia', return_value=gpus):
            RESOURCE_CHECKS.check_resources('modelo', 8192, -1, outputs.append)
        text = '\n'.join(outputs)
        for snippet in ('8192 tokens', 'exceeds available RAM', "GPU's VRAM", 'not a guarantee', 'KV cache'):
            self.assertIn(snippet, text)

    def test_unknown_resources_still_show_warning(self):
        outputs = []
        with patch.object(RESOURCE_CHECKS.os, 'stat', return_value=SimpleNamespace(st_size=100)), \
             patch.object(Diagnostics, '_memory_bytes', return_value=None), \
             patch.object(Diagnostics, '_gpu_nvidia', return_value=[]), \
             patch.object(Diagnostics, '_system_gpus', return_value=[]):
            RESOURCE_CHECKS.check_resources('modelo', 2048, output=outputs.append)
        self.assertIn('available RAM not detected', outputs[0])
        self.assertIn('VRAM not detected.', outputs)


if __name__ == '__main__':
    unittest.main()
