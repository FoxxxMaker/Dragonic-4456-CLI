import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import Carregar_Modelo as CM
import Chat
import Checar_Tamanho as CHK
import Diagnostico
import Main
from test_revisao_tecnica import ModeloChat


class ConfirmacaoTests(unittest.TestCase):
    def test_cancelamento_padrao_negativo_e_invalido_nao_inicializa(self):
        for resposta in ('', 'n', 'sim?', 'qualquer'):
            with self.subTest(resposta=resposta), \
                 patch.object(CM, 'verificar_recursos', return_value=True), \
                 patch('builtins.input', return_value=resposta) as entrada, \
                 patch('llama_cpp.Llama') as llama:
                self.assertIsNone(CM.carregar_modelo('modelo'))
                llama.assert_not_called()
                entrada.assert_called_once_with('Resources may be insufficient. Continue? [y/N]:')

    def test_confirmacao_carrega_com_parametros_originais(self):
        with patch.object(CM, 'verificar_recursos', return_value=True), \
             patch('builtins.input', return_value=' Y '), \
             patch('llama_cpp.Llama') as llama, patch.object(CM, 'configurar_template'):
            self.assertIs(CM.carregar_modelo('modelo', 4096), llama.return_value)
        llama.assert_called_once_with(model_path='modelo', n_ctx=4096, n_gpu_layers=0, verbose=False)

    def test_legacy_portuguese_confirmation(self):
        with patch.object(CM, 'verificar_recursos', return_value=True), \
             patch('builtins.input', return_value=' S '), \
             patch('llama_cpp.Llama') as llama, patch.object(CM, 'configurar_template'):
            self.assertIs(CM.carregar_modelo('modelo'), llama.return_value)

    def test_sem_alerta_nao_pergunta(self):
        with patch.object(CM, 'verificar_recursos', return_value=False), \
             patch('builtins.input') as entrada, patch('llama_cpp.Llama'), \
             patch.object(CM, 'configurar_template'):
            CM.carregar_modelo('modelo')
        entrada.assert_not_called()

    def test_interrupcao_cancela(self):
        for erro in (EOFError, KeyboardInterrupt):
            with patch.object(CM, 'verificar_recursos', return_value=True), \
                 patch('builtins.input', side_effect=erro), patch('llama_cpp.Llama') as llama:
                self.assertIsNone(CM.carregar_modelo('modelo'))
                llama.assert_not_called()

    def test_cancelamento_retorna_ao_menu(self):
        with patch.object(Main, 'carregar_modelo', return_value=Path('modelo')), \
             patch.object(CHK, 'checar_tamanho', return_value=True), \
             patch.object(CM, 'carregar_modelo', return_value=None):
            self.assertIsNone(Main.obter_modelo())

    def test_alertas_ram_vram_e_recursos_desconhecidos(self):
        for ram, vram, camadas, esperado in ((50, 200, 0, True), (200, 50, -1, True),
                                           (200, 50, 0, False), (200, 200, -1, False),
                                           (None, None, -1, False)):
            with self.subTest(ram=ram, vram=vram, camadas=camadas), \
                 patch.object(CHK.os, 'stat', return_value=SimpleNamespace(st_size=100)), \
                 patch.object(Diagnostico, '_memoria_total_bytes', return_value=ram), \
                 patch.object(Diagnostico, '_gpu_nvidia', return_value=[{
                     'nome': 'GPU', 'vram_disponivel_bytes': vram} ]):
                self.assertIs(CHK.verificar_recursos('modelo', 2048, camadas, saida=lambda _: None), esperado)

    def test_tamanho_acima_de_900_gib_nao_e_bloqueado(self):
        with patch.object(CHK.os, 'stat', return_value=SimpleNamespace(st_size=901 * 1024**3)), \
             patch.object(CHK.os, 'system'), patch.object(CHK.time, 'sleep'), patch('builtins.print'):
            self.assertTrue(CHK.checar_tamanho('modelo'))


class ContextoFerramentasTests(unittest.TestCase):
    def setUp(self):
        self.modelo = ModeloChat()
        self.modelo.metadata = {'tokenizer.chat_template':
            '{% for m in messages %}[{{ m.role }}]{{ m.content }}{% endfor %}'
            '{% if tools is defined %}{{ tools | tojson }}{{ tool_choice }}{% endif %}'}
        self.ferramenta = {'name': 'teste', 'description': 'x' * 100, 'inputSchema': {}}
        self.historico = [
            {'papel': papel, 'conteudo': str(i) * 30}
            for i in range(2) for papel in ('usuario', 'assistente')]
        self.cfg = {**Chat.PADROES_CONFIG, 'n_ctx': 340, 'max_tokens': 20}

    def executar_chat(self, perguntas, habilitado=True):
        entradas = iter([*perguntas, 'sair'])
        saidas = []
        with patch.object(Chat, 'config', {**self.cfg, 'mcp_local_habilitado': habilitado}), \
             patch.object(Chat.MCP, 'instrucao_para_modelo', return_value=''), \
             patch.object(Chat.MCP, 'listar_ferramentas', return_value=[self.ferramenta]) as listar, \
             patch.object(Chat.BACKUP, 'salvar_backup') as salvar:
            Chat.chat(self.modelo, entrada=lambda _: next(entradas), saida=saidas.append,
                      historico_inicial=self.historico, system_prompt='S')
        return saidas, salvar.call_args.args[0], listar

    def test_reduz_turno_completo_com_ferramentas_e_preserva_backup(self):
        _, backup, listar = self.executar_chat(['oi'])
        chamada = self.modelo.chamadas[0]
        self.assertEqual([m['role'] for m in chamada['messages']], ['system', 'user', 'assistant', 'user'])
        self.assertEqual(chamada['messages'][1]['content'], '1' * 30)
        self.assertEqual(backup[:4], self.historico)
        self.assertEqual(len(backup), 6)
        self.assertEqual(chamada['tool_choice'], 'auto')
        self.assertEqual(chamada['tools'][0]['function']['description'], 'x' * 100)
        listar.assert_called_once()
        self.assertLessEqual(Chat._contar_tokens_mensagens(
            self.modelo, chamada['messages'], tools=chamada['tools'], tool_choice='auto'), 312)

    def test_mcp_desativado_preserva_historico_sem_contar_tools(self):
        _, _, listar = self.executar_chat(['oi'], habilitado=False)
        listar.assert_not_called()
        chamada = self.modelo.chamadas[0]
        self.assertNotIn('tools', chamada)
        self.assertEqual(len(chamada['messages']), 6)

    def test_excesso_sem_historico_permite_nova_pergunta(self):
        saidas, backup, _ = self.executar_chat(['x' * 500, 'oi'])
        self.assertTrue(any('context window' in s for s in saidas))
        self.assertEqual(len(self.modelo.chamadas), 1)
        self.assertEqual(self.modelo.chamadas[0]['messages'][-1]['content'], 'oi')
        self.assertEqual(backup[:4], self.historico)
        self.assertEqual(len(backup), 6)

    def test_resposta_ao_resultado_mcp_nao_conta_ferramentas(self):
        mensagens = [{'role': 'user', 'content': 'oi'}]
        with patch.object(Chat, '_gerar_chat_com_ferramentas', return_value=('', ('teste', {}))), \
             patch.object(Chat.MCP, 'chamar_ferramenta', return_value={'content': [{'text': 'ok'}]}), \
             patch.object(Chat, '_contar_tokens_mensagens', return_value=1) as contar:
            Chat.gerar_resposta_chat(self.modelo, mensagens, historico=[], sistema='S', pergunta='oi')
        self.assertEqual(contar.call_args.kwargs, {})
        self.assertNotIn('tools', self.modelo.chamadas[0])
