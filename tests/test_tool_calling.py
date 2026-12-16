import unittest
from unittest.mock import patch

import Chat
import MCP_Local


class ToolCallingTests(unittest.TestCase):
    def test_plain_json_mcp_calls_and_invalid_calls(self):
        self.assertEqual(MCP_Local.extract_call('{"name":"calcular","arguments":{"expressao":"2+2"}}'),
                         ("calcular", {"expressao": "2+2"}))
        self.assertEqual(MCP_Local.extract_call('<mcp>{"name":"hora_atual"}</mcp>'), ("hora_atual", {}))
        self.assertIsNone(MCP_Local.extract_call('{"name":"calcular","arguments":[]}'))
        self.assertIsNone(MCP_Local.extract_call("texto normal"))

    def test_argument_and_tool_validation(self):
        self.assertFalse(MCP_Local.call_tool("calcular", {"expressao": "2+2"})["isError"])
        for name, arguments in (("calcular", {}), ("calcular", {"expressao": "2+2", "extra": 1}),
                                 ("ausente", {}), ("hora_atual", {"x": 1})):
            self.assertTrue(MCP_Local.call_tool(name, arguments)["isError"])

    def test_english_mcp_schema_and_legacy_aliases(self):
        tools = {tool["name"]: tool for tool in MCP_Local.list_tools()}
        self.assertEqual(set(tools), {"calculate", "current_time"})
        self.assertEqual(tools["calculate"]["inputSchema"]["required"], ["expression"])
        arguments = {"expressao": "6*7"}
        legacy = MCP_Local.call_tool("calcular", arguments)
        english = MCP_Local.call_tool("calculate", {"expression": "6*7"})
        self.assertEqual(legacy, english)
        self.assertEqual(arguments, {"expressao": "6*7"})
        self.assertEqual(english["content"][0]["text"], "Result: 42")
        self.assertFalse(MCP_Local.call_tool("current_time", {})["isError"])
        self.assertFalse(MCP_Local.call_tool("hora_atual", {})["isError"])
        self.assertTrue(MCP_Local.call_tool("calculate", {})["isError"])
        self.assertTrue(MCP_Local.call_tool("calcular", {"expression": "1", "expressao": "2"})["isError"])

    def test_native_function_call_and_json_in_text(self):
        class Model:
            def __init__(self, messages): self.messages, self.kwargs, self.calls, self.initial = messages, None, 0, None
            def create_chat_completion(self, **kwargs):
                self.kwargs = kwargs
                if self.initial is None: self.initial = kwargs
                message = self.messages[min(self.calls, len(self.messages) - 1)]
                self.calls += 1
                return {"choices": [{"message": message}]}

        model = Model([{"content": None, "tool_calls": [{"function": {
            "name": "calculate", "arguments": '{"expression":"3*3"}'
        }}]}, {"content": "Resultado nove"}])
        with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG}), \
             patch.object(Chat, "_count_message_tokens", return_value=1):
            text = Chat.generate_chat_response(model, [{"role": "user", "content": "calcule"}],
                                              history=None)
        self.assertEqual(text, "Resultado nove")
        self.assertIn("Result: 9", model.kwargs["messages"][-1]["content"])
        self.assertIn("tools", model.initial)
        self.assertEqual(model.initial["tool_choice"], "auto")

        model = Model([{"content": '{"name":"calcular","arguments":{"expressao":"4+1"}}'},
                         {"content": "Resultado cinco"}])
        with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG}), \
             patch.object(Chat, "_count_message_tokens", return_value=1):
            text = Chat.generate_chat_response(model, [{"role": "user", "content": "calcule"}])
        self.assertEqual(text, "Resultado cinco")
        self.assertIn("Result: 5", model.kwargs["messages"][-1]["content"])

    def test_manual_commands_and_configuration(self):
        configuration = {**Chat.DEFAULT_CONFIG, "backup_chats_habilitado": False}
        for command, expected in (("/calculate 6*7", "Result: 42"), ("/current_time", "Local date and time:"),
                                   ("/calcular 6*7", "Result: 42"), ("/hora_atual", "Local date and time:")):
            outputs, inputs = [], iter([command, "sair"])
            with patch.object(Chat, "config", configuration), patch.object(Chat.MCP, "call_tool", wraps=MCP_Local.call_tool) as invoke:
                Chat.chat(object(), input_fn=lambda _: next(inputs), output=outputs.append)
            self.assertTrue(any(expected in item for item in outputs))
            invoke.assert_called_once()

        outputs, inputs = [], iter(["/hora_atual", "sair"])
        with patch.object(Chat, "config", {**configuration, "mcp_local_habilitado": False}), \
             patch.object(Chat.MCP, "call_tool") as invoke:
            Chat.chat(object(), input_fn=lambda _: next(inputs), output=outputs.append)
        invoke.assert_not_called()
        self.assertIn("Local MCP is disabled in settings.", outputs)


if __name__ == "__main__":
    unittest.main()
