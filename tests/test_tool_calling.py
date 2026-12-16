import unittest
from unittest.mock import patch

import Chat
import MCP_Local


class ToolCallingTests(unittest.TestCase):
    def test_chamada_mcp_json_puro_e_invalidos(self):
        self.assertEqual(MCP_Local.extrair_chamada('{"name":"calcular","arguments":{"expressao":"2+2"}}'),
                         ("calcular", {"expressao": "2+2"}))
        self.assertEqual(MCP_Local.extrair_chamada('<mcp>{"name":"hora_atual"}</mcp>'), ("hora_atual", {}))
        self.assertIsNone(MCP_Local.extrair_chamada('{"name":"calcular","arguments":[]}'))
        self.assertIsNone(MCP_Local.extrair_chamada("texto normal"))

    def test_validacao_de_argumentos_e_ferramenta(self):
        self.assertFalse(MCP_Local.chamar_ferramenta("calcular", {"expressao": "2+2"})["isError"])
        for nome, argumentos in (("calcular", {}), ("calcular", {"expressao": "2+2", "extra": 1}),
                                 ("ausente", {}), ("hora_atual", {"x": 1})):
            self.assertTrue(MCP_Local.chamar_ferramenta(nome, argumentos)["isError"])

    def test_english_mcp_schema_and_legacy_aliases(self):
        tools = {tool["name"]: tool for tool in MCP_Local.listar_ferramentas()}
        self.assertEqual(set(tools), {"calculate", "current_time"})
        self.assertEqual(tools["calculate"]["inputSchema"]["required"], ["expression"])
        arguments = {"expressao": "6*7"}
        legacy = MCP_Local.chamar_ferramenta("calcular", arguments)
        english = MCP_Local.chamar_ferramenta("calculate", {"expression": "6*7"})
        self.assertEqual(legacy, english)
        self.assertEqual(arguments, {"expressao": "6*7"})
        self.assertEqual(english["content"][0]["text"], "Result: 42")
        self.assertFalse(MCP_Local.chamar_ferramenta("current_time", {})["isError"])
        self.assertFalse(MCP_Local.chamar_ferramenta("hora_atual", {})["isError"])
        self.assertTrue(MCP_Local.chamar_ferramenta("calculate", {})["isError"])
        self.assertTrue(MCP_Local.chamar_ferramenta("calcular", {"expression": "1", "expressao": "2"})["isError"])

    def test_function_call_nativo_e_json_em_texto(self):
        class Modelo:
            def __init__(self, mensagens): self.mensagens, self.kwargs, self.chamadas, self.inicial = mensagens, None, 0, None
            def create_chat_completion(self, **kwargs):
                self.kwargs = kwargs
                if self.inicial is None: self.inicial = kwargs
                mensagem = self.mensagens[min(self.chamadas, len(self.mensagens) - 1)]
                self.chamadas += 1
                return {"choices": [{"message": mensagem}]}

        modelo = Modelo([{"content": None, "tool_calls": [{"function": {
            "name": "calculate", "arguments": '{"expression":"3*3"}'
        }}]}, {"content": "Resultado nove"}])
        with patch.object(Chat, "config", {**Chat.PADROES_CONFIG}), \
             patch.object(Chat, "_contar_tokens_mensagens", return_value=1):
            texto = Chat.gerar_resposta_chat(modelo, [{"role": "user", "content": "calcule"}],
                                              historico=None)
        self.assertEqual(texto, "Resultado nove")
        self.assertIn("Result: 9", modelo.kwargs["messages"][-1]["content"])
        self.assertIn("tools", modelo.inicial)
        self.assertEqual(modelo.inicial["tool_choice"], "auto")

        modelo = Modelo([{"content": '{"name":"calcular","arguments":{"expressao":"4+1"}}'},
                         {"content": "Resultado cinco"}])
        with patch.object(Chat, "config", {**Chat.PADROES_CONFIG}), \
             patch.object(Chat, "_contar_tokens_mensagens", return_value=1):
            texto = Chat.gerar_resposta_chat(modelo, [{"role": "user", "content": "calcule"}])
        self.assertEqual(texto, "Resultado cinco")
        self.assertIn("Result: 5", modelo.kwargs["messages"][-1]["content"])

    def test_comandos_manuaise_configuracao(self):
        configuracao = {**Chat.PADROES_CONFIG, "backup_chats_habilitado": False}
        for comando, esperado in (("/calculate 6*7", "Result: 42"), ("/current_time", "Local date and time:"),
                                   ("/calcular 6*7", "Result: 42"), ("/hora_atual", "Local date and time:")):
            saidas, entradas = [], iter([comando, "sair"])
            with patch.object(Chat, "config", configuracao), patch.object(Chat.MCP, "chamar_ferramenta", wraps=MCP_Local.chamar_ferramenta) as chamar:
                Chat.chat(object(), entrada=lambda _: next(entradas), saida=saidas.append)
            self.assertTrue(any(esperado in item for item in saidas))
            chamar.assert_called_once()

        saidas, entradas = [], iter(["/hora_atual", "sair"])
        with patch.object(Chat, "config", {**configuracao, "mcp_local_habilitado": False}), \
             patch.object(Chat.MCP, "chamar_ferramenta") as chamar:
            Chat.chat(object(), entrada=lambda _: next(entradas), saida=saidas.append)
        chamar.assert_not_called()
        self.assertIn("Local MCP is disabled in settings.", saidas)


if __name__ == "__main__":
    unittest.main()
