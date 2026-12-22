"""Settings and AI profile regression tests for Dragonic 4456."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import Chat
import Interface_CLI
import Main
import Profiles


class ProfileTests(unittest.TestCase):
    def test_presets_keep_hardware_and_custom_preserves_values(self):
        configuration = {
            **Chat.DEFAULT_CONFIG, "n_ctx": 8192, "n_gpu_layers": 8,
            "n_threads": 6, "chat_format": "auto",
        }
        Profiles.apply_profile(configuration, "coding")
        self.assertEqual(configuration["temperature"], 0.15)
        self.assertEqual(configuration["max_tokens"], 512)
        self.assertEqual(configuration["n_ctx"], 8192)
        self.assertEqual(configuration["n_gpu_layers"], 8)
        self.assertEqual(configuration["n_threads"], 6)
        before = dict(configuration)
        Profiles.apply_profile(configuration, "custom")
        self.assertEqual({k: v for k, v in configuration.items() if k != "profile"},
                         {k: v for k, v in before.items() if k != "profile"})

    def test_invalid_sampling_and_format_reset_to_defaults(self):
        invalid = {
            **Chat.DEFAULT_CONFIG, "top_p": 3, "top_k": -2,
            "min_p": "bad", "repeat_penalty": 0,
            "seed": [], "n_threads": -1,
            "chat_format": "invented", "profile": [],
        }
        fixed = Chat.validate_config(invalid)
        for key in ("top_p", "top_k", "min_p", "repeat_penalty",
                    "seed", "n_threads", "chat_format", "profile"):
            self.assertEqual(fixed[key], Chat.DEFAULT_CONFIG[key], key)

    def test_selection_is_persisted_and_rolls_back_on_save_error(self):
        active = {**Chat.DEFAULT_CONFIG, "profile": "custom"}
        with patch.object(Chat, "config", active), patch.object(Chat, "save_config") as save:
            self.assertTrue(Chat.select_profile("coding"))
            self.assertEqual(active["profile"], "coding")
            save.assert_called_once()
        original = dict(active)
        with patch.object(Chat, "config", active), \
             patch.object(Chat, "save_config", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                Chat.select_profile("productivity")
        self.assertEqual(active, original)

    def test_text_and_chat_use_same_sampling_parameters(self):
        active = {**Chat.DEFAULT_CONFIG, "top_k": 22, "top_p": 0.85,
                  "min_p": 0.02, "repeat_penalty": 1.03, "seed": 55}
        model = Mock(return_value={"choices": [{"text": "OK"}]})
        model.create_chat_completion.return_value = {
            "choices": [{"message": {"content": "OK"}}]}
        with patch.object(Chat, "config", active):
            self.assertEqual(Chat._generate(model, "Test"), "OK")
            self.assertEqual(Chat._generate_chat(model, [
                {"role": "user", "content": "Test"}]), "OK")
        for kwargs in (model.call_args.kwargs, model.create_chat_completion.call_args.kwargs):
            self.assertEqual(kwargs["top_k"], 22)
            self.assertEqual(kwargs["top_p"], 0.85)
            self.assertEqual(kwargs["min_p"], 0.02)
            self.assertEqual(kwargs["repeat_penalty"], 1.03)
            self.assertEqual(kwargs["seed"], 55)

    def test_text_chat_format_skips_embedded_template(self):
        model = SimpleNamespace(metadata={
            "tokenizer.chat_template": "{{ messages[0].content }}"
        })
        active = {**Chat.DEFAULT_CONFIG, "chat_format": "text"}
        with patch.object(Chat, "config", active):
            self.assertFalse(Chat._has_gguf_template(model))
            active["chat_format"] = "auto"
            self.assertTrue(Chat._has_gguf_template(model))

    def test_prompt_toolkit_command_changes_following_generation(self):
        active = {**Chat.DEFAULT_CONFIG, "backup_chats_habilitado": False,
                  "mcp_local_habilitado": False, "chat_format": "text"}
        inputs = iter(["/profile coding", "Write a loop", "/profile custom", "/exit"])
        kwargs_received = []
        def model(**kwargs):
            kwargs_received.append(kwargs)
            return {"choices": [{"text": "Use a for loop."}]}
        outputs = []
        with patch.object(Chat, "config", active), patch.object(Chat, "save_config"):
            Chat.chat(model, input_fn=lambda _: next(inputs), output=outputs.append)
        self.assertEqual(active["profile"], "custom")
        self.assertEqual(kwargs_received[0]["temperature"], 0.15)
        self.assertIn("careful coding assistant", kwargs_received[0]["prompt"])
        self.assertTrue(any("Coding" in item for item in outputs))


class SettingsMenuTests(unittest.TestCase):
    def test_category_screen_is_short(self):
        output = []
        Interface_CLI.show_settings_categories("Coding", output=output.append)
        visible = "\n".join(output)
        self.assertIn("[1] AI profile", visible)
        self.assertIn("[2] Sampling", visible)
        self.assertIn("[4] Model and performance", visible)
        self.assertNotIn("Repeat penalty", visible)

    def test_menu_profile_and_sampling_edits_set_custom(self):
        active = {**Chat.DEFAULT_CONFIG}
        values = iter(["1", "1", "", "0", "2", "2", "0.8", "0", "0"])
        with patch.object(Chat, "config", active), \
             patch.object(Chat, "save_config"), \
             patch.object(Main.INTERFACE, "clear_screen"), \
             patch("builtins.input", side_effect=lambda _="": next(values)):
            Main.configure_system()
        self.assertEqual(active["profile"], "custom")
        self.assertEqual(active["top_p"], 0.8)

    def test_model_loader_gets_threads_only_if_requested(self):
        active = {**Chat.DEFAULT_CONFIG, "n_threads": 6}
        with patch.object(Chat, "config", active), \
             patch.object(Chat, "save_config"), \
             patch.object(Main, "load_model", return_value=Path("model.gguf")), \
             patch.object(Main.RESOURCE_CHECKS, "check_size", return_value=True), \
             patch.object(Main.MODEL_LOADER, "load_model", return_value="loaded") as load:
            self.assertEqual(Main.get_model(), ("loaded", "model.gguf"))
        self.assertEqual(load.call_args.kwargs, {"n_threads": 6})


if __name__ == "__main__":
    unittest.main()
