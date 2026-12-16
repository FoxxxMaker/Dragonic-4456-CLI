import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Backup_Chat
import Chat
import Chat_Historico


class HistoryTurnsTests(unittest.TestCase):
    def check_chat(self, message_limit, turn_limit, previous_count):
        previous_history = []
        for number in range(previous_count):
            previous_history.extend((
                {"papel": "usuario", "conteudo": f"Pergunta antiga {number}"},
                {"papel": "assistente", "conteudo": f"Resposta antiga {number}"},
            ))
        expected_history = previous_history.copy()
        questions = [f"Pergunta nova {number}" for number in range(7)]
        prompts = []
        inputs = iter([*questions, "sair"])
        system_prompt = "Sistema de teste"

        def model(prompt, **_):
            prompts.append(prompt)
            return {"choices": [{"text": f"Resposta nova {len(prompts) - 1}"}]}

        with tempfile.TemporaryDirectory() as directory:
            configuration = {
                **Chat.DEFAULT_CONFIG,
                "historico_max_mensagens": message_limit,
                "mcp_local_habilitado": False,
                "backup_chats_habilitado": True,
                "diretorio_backup_chats": directory,
            }
            with patch.object(Chat, "config", configuration):
                Chat.chat(
                    model,
                    input_fn=lambda _: next(inputs),
                    output=lambda _: None,
                    initial_history=previous_history,
                    system_prompt=system_prompt,
                )
            files = list(Path(directory).glob("*.json"))
            self.assertEqual(len(files), 1)
            backup = Backup_Chat.load_backup(files[0])

        self.assertEqual(len(prompts), len(questions))
        for number, (question, prompt) in enumerate(zip(questions, prompts)):
            message_count = turn_limit * 2
            start_time = max(0, len(expected_history) - message_count)
            context = expected_history[start_time:]
            self.assertEqual(
                prompt,
                Chat_Historico.build_prompt(system_prompt, context, question),
            )
            expected_history.extend((
                {"papel": "usuario", "conteudo": question},
                {"papel": "assistente", "conteudo": f"Resposta nova {number}"},
            ))

        self.assertEqual(backup["formato"], "dragonic-chat-backup-v1")
        self.assertEqual(backup["system_prompt"], system_prompt)
        self.assertEqual(backup["mensagens"], expected_history)

    def test_new_chat_limits_history_without_losing_backup_turns(self):
        for messages, turns in ((0, 0), (1, 0), (4, 2), (5, 2), (10, 5)):
            with self.subTest(message_limit=messages):
                self.check_chat(messages, turns, previous_count=0)

    def test_resumed_chat_limits_history_from_first_prompt(self):
        for messages, turns in ((0, 0), (1, 0), (4, 2), (5, 2), (10, 5)):
            with self.subTest(message_limit=messages):
                self.check_chat(messages, turns, previous_count=6)
