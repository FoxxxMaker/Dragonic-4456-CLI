import ctypes
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import Carregar_Modelo as CM
import Chat
import Checar_Tamanho as CHK
import Diagnostico
import empacotar


class Modelo:
    def __init__(self, metadata=None):
        self.metadata = metadata or {}
        self._model = self
        self.tokenizacoes = []

    def token_bos(self):
        return 1

    def token_eos(self):
        return 2

    def token_get_text(self, indice):
        return {1: '<s>', 2: '</s>'}[indice]

    def tokenize(self, texto, add_bos=True, special=False):
        self.tokenizacoes.append((texto, add_bos, special))
        return list(texto)

    def create_completion(self, **kwargs):
        self.prompt_inferencia = kwargs['prompt']
        return {'id': 'teste', 'created': 0, 'model': 'teste',
                'choices': [{'text': 'oi', 'finish_reason': 'stop', 'logprobs': None}],
                'usage': {'prompt_tokens': len(kwargs['prompt']), 'completion_tokens': 2, 'total_tokens': len(kwargs['prompt']) + 2}}


class TemplatesTests(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.raiz = Path(self.pasta.name)
        self.patch = patch.object(CM, 'TEMPLATES', self.raiz)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def test_integrado_tem_prioridade_sobre_externo_invalido(self):
        (self.raiz / 'modelo.jinja').write_text('{% inválido %}')
        for chave in ('tokenizer.chat_template', 'tokenizer.chat_template.default'):
            modelo = Modelo({chave: 'integrado {{ messages[0].content }}'})
            CM.configurar_template(modelo, 'modelo.gguf')
            self.assertEqual(modelo._dragonic_formatador(messages=[{'role': 'user', 'content': 'oi'}]).prompt, 'integrado oi')

    def test_externo_inferencia_e_contagem_usam_mesmos_tokens(self):
        (self.raiz / 'modelo.v1.jinja').write_text('\ufeff{{ bos_token }}{{ messages[0].content }}{{ eos_token }}', encoding='utf-8')
        modelo = Modelo({'tokenizer.chat_template': '  '})
        CM.configurar_template(modelo, 'Models/modelo.v1.gguf')
        self.assertTrue(Chat._template_gguf_disponivel(modelo))
        mensagens = [{'role': 'user', 'content': 'olá'}]
        total = Chat._contar_tokens_mensagens(modelo, mensagens)
        modelo.chat_handler(llama=modelo, messages=mensagens, max_tokens=2)
        self.assertEqual(total, len(modelo.prompt_inferencia))
        self.assertEqual(modelo.tokenizacoes[0], modelo.tokenizacoes[1])
        self.assertEqual(modelo.tokenizacoes[0], ('<s>olá</s>'.encode(), False, True))
        self.assertNotIn('tokenizer.chat_template.default', modelo.metadata)

    def test_sem_template_preserva_fallback(self):
        modelo = Modelo()
        CM.configurar_template(modelo, 'ausente.gguf')
        self.assertFalse(Chat._template_gguf_disponivel(modelo))
        self.assertFalse(hasattr(modelo, 'chat_handler'))

    def test_externo_vazio_ou_invalido_gera_erro(self):
        for conteudo in (' ', '{% inválido %}'):
            (self.raiz / 'modelo.jinja').write_text(conteudo)
            with self.assertRaisesRegex(ValueError, 'template'):
                CM.configurar_template(Modelo(), 'modelo.gguf')

    def test_ferramentas_entram_na_contagem_antes_da_inferencia(self):
        (self.raiz / 'modelo.jinja').write_text('{{ messages[0].content }}{{ tools | tojson }}')
        modelo = Modelo()
        modelo.create_chat_completion = Mock()
        CM.configurar_template(modelo, 'modelo.gguf')
        with patch.object(Chat, 'config', {**Chat.PADROES_CONFIG, 'n_ctx': 128, 'max_tokens': 80}):
            with self.assertRaisesRegex(ValueError, 'ferramentas MCP'):
                Chat._gerar_chat_com_ferramentas(modelo, [{'role': 'user', 'content': 'oi'}], True)
        modelo.create_chat_completion.assert_not_called()

    def test_erro_de_tokenizacao_nao_vira_estimativa(self):
        modelo = Modelo({'tokenizer.chat_template': '{{ messages[0].content }}'})
        CM.configurar_template(modelo, 'modelo.gguf')
        modelo.tokenize = Mock(side_effect=RuntimeError('tokenizador indisponível'))
        with self.assertRaisesRegex(ValueError, 'tokenizador indisponível'):
            Chat._contar_tokens_mensagens(modelo, [{'role': 'user', 'content': 'oi'}])

    def test_erro_de_renderizacao_e_reportado(self):
        modelo = Modelo({'tokenizer.chat_template': '{{ ausente.content }}'})
        CM.configurar_template(modelo, 'modelo.gguf')
        with self.assertRaisesRegex(ValueError, 'contabilizar'):
            Chat._contar_tokens_mensagens(modelo, [{'role': 'user', 'content': 'oi'}])

    def test_aviso_ocorre_antes_de_llama_e_erro_libera_modelo(self):
        eventos = []
        modelo = Mock(metadata={})
        with patch.object(CM, 'verificar_recursos', side_effect=lambda *a: eventos.append('aviso')), \
             patch('llama_cpp.Llama', side_effect=lambda **k: eventos.append('carga') or modelo), \
             patch.object(CM, 'configurar_template', side_effect=ValueError('template')):
            with self.assertRaises(ValueError):
                CM.carregar_modelo('modelo.gguf', 4096)
        self.assertEqual(eventos, ['aviso', 'carga'])
        modelo.close.assert_called_once()

    def test_pacote_inclui_instrucoes_templates(self):
        self.assertIn('Templates/README.md', empacotar._arquivos_do_projeto())


class RecursosTests(unittest.TestCase):
    def test_ram_linux_usa_memavailable(self):
        with patch.object(Diagnostico.platform, 'system', return_value='Linux'), \
             patch.object(Path, 'read_text', return_value='MemTotal: 100 kB\nMemFree: 3 kB\nMemAvailable: 42 kB\n'):
            self.assertEqual(Diagnostico._memoria_total_bytes(disponivel=True), 42 * 1024)

    def test_ram_windows_usa_globalmemorystatusex(self):
        def consultar(ponteiro):
            ponteiro._obj.ullAvailPhys = 123
            ponteiro._obj.ullTotalPhys = 456
            return 1
        api = SimpleNamespace(kernel32=SimpleNamespace(GlobalMemoryStatusEx=consultar))
        with patch.object(Diagnostico.platform, 'system', return_value='Windows'), \
             patch.object(Diagnostico.os, 'sysconf', side_effect=AttributeError, create=True), \
             patch.object(ctypes, 'windll', api, create=True):
            self.assertEqual(Diagnostico._memoria_total_bytes(disponivel=True), 123)
            self.assertEqual(Diagnostico._memoria_total_bytes(), 456)

    def test_ram_indisponivel_nao_e_zero(self):
        with patch.object(Diagnostico.platform, 'system', return_value='Linux'), \
             patch.object(Path, 'read_text', side_effect=OSError):
            self.assertIsNone(Diagnostico._memoria_total_bytes(disponivel=True))

    def test_nvidia_memoria_livre_e_nao_detectavel(self):
        resultado = SimpleNamespace(returncode=0, stdout='GPU A, 8192, 4096\nGPU B, N/A, N/A\n')
        with patch.object(Diagnostico.shutil, 'which', return_value='nvidia-smi'), \
             patch.object(Diagnostico.subprocess, 'run', return_value=resultado):
            placas = Diagnostico._gpu_nvidia()
        self.assertEqual(placas[0]['vram_disponivel_bytes'], 4096 * 1024**2)
        self.assertIsNone(placas[1]['vram_disponivel_bytes'])

    def test_nvidia_timeout_nao_impede_diagnostico(self):
        with patch.object(Diagnostico.shutil, 'which', return_value='nvidia-smi'), \
             patch.object(Diagnostico.subprocess, 'run', side_effect=subprocess.TimeoutExpired('nvidia-smi', 5)):
            self.assertEqual(Diagnostico._gpu_nvidia(), [])

    def test_alerta_nao_soma_vram_de_placas(self):
        saidas = []
        placas = [{'nome': 'GPU', 'vram_disponivel_bytes': 60, 'vram_bytes': 200}] * 2
        with patch.object(CHK.os, 'stat', return_value=SimpleNamespace(st_size=100)), \
             patch.object(Diagnostico, '_memoria_total_bytes', return_value=50), \
             patch.object(Diagnostico, '_gpu_nvidia', return_value=placas):
            CHK.verificar_recursos('modelo', 8192, -1, saidas.append)
        texto = '\n'.join(saidas)
        for trecho in ('8192 tokens', 'excede a RAM', 'VRAM de uma GPU', 'sem garantia', 'cache KV'):
            self.assertIn(trecho, texto)

    def test_recursos_desconhecidos_continuam_com_aviso(self):
        saidas = []
        with patch.object(CHK.os, 'stat', return_value=SimpleNamespace(st_size=100)), \
             patch.object(Diagnostico, '_memoria_total_bytes', return_value=None), \
             patch.object(Diagnostico, '_gpu_nvidia', return_value=[]), \
             patch.object(Diagnostico, '_gpu_sistema', return_value=[]):
            CHK.verificar_recursos('modelo', 2048, saida=saidas.append)
        self.assertIn('RAM disponível não detectável', saidas[0])
        self.assertIn('VRAM não detectável.', saidas)


if __name__ == '__main__':
    unittest.main()
