import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Backup_Chat
import Chat
import Chat_Historico


class HistoricoTurnosTests(unittest.TestCase):
    def verificar_chat(self, limite_mensagens, limite_turnos, quantidade_anterior):
        historico_anterior = []
        for numero in range(quantidade_anterior):
            historico_anterior.extend((
                {"papel": "usuario", "conteudo": f"Pergunta antiga {numero}"},
                {"papel": "assistente", "conteudo": f"Resposta antiga {numero}"},
            ))
        historico_esperado = historico_anterior.copy()
        perguntas = [f"Pergunta nova {numero}" for numero in range(7)]
        prompts = []
        entradas = iter([*perguntas, "sair"])
        system_prompt = "Sistema de teste"

        def modelo(prompt, **_):
            prompts.append(prompt)
            return {"choices": [{"text": f"Resposta nova {len(prompts) - 1}"}]}

        with tempfile.TemporaryDirectory() as diretorio:
            configuracao = {
                **Chat.PADROES_CONFIG,
                "historico_max_mensagens": limite_mensagens,
                "mcp_local_habilitado": False,
                "backup_chats_habilitado": True,
                "diretorio_backup_chats": diretorio,
            }
            with patch.object(Chat, "config", configuracao):
                Chat.chat(
                    modelo,
                    entrada=lambda _: next(entradas),
                    saida=lambda _: None,
                    historico_inicial=historico_anterior,
                    system_prompt=system_prompt,
                )
            arquivos = list(Path(diretorio).glob("*.json"))
            self.assertEqual(len(arquivos), 1)
            backup = Backup_Chat.carregar_backup(arquivos[0])

        self.assertEqual(len(prompts), len(perguntas))
        for numero, (pergunta, prompt) in enumerate(zip(perguntas, prompts)):
            quantidade_mensagens = limite_turnos * 2
            inicio = max(0, len(historico_esperado) - quantidade_mensagens)
            contexto = historico_esperado[inicio:]
            self.assertEqual(
                prompt,
                Chat_Historico.montar_prompt(system_prompt, contexto, pergunta),
            )
            historico_esperado.extend((
                {"papel": "usuario", "conteudo": pergunta},
                {"papel": "assistente", "conteudo": f"Resposta nova {numero}"},
            ))

        self.assertEqual(backup["formato"], "dragonic-chat-backup-v1")
        self.assertEqual(backup["system_prompt"], system_prompt)
        self.assertEqual(backup["mensagens"], historico_esperado)

    def test_chat_novo_aplica_limite_sem_perder_turnos_do_backup(self):
        for mensagens, turnos in ((0, 0), (1, 0), (4, 2), (5, 2), (10, 5)):
            with self.subTest(limite_mensagens=mensagens):
                self.verificar_chat(mensagens, turnos, quantidade_anterior=0)

    def test_chat_retomado_aplica_limite_desde_o_primeiro_prompt(self):
        for mensagens, turnos in ((0, 0), (1, 0), (4, 2), (5, 2), (10, 5)):
            with self.subTest(limite_mensagens=mensagens):
                self.verificar_chat(mensagens, turnos, quantidade_anterior=6)
