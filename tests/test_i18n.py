import json
import io
from contextlib import redirect_stdout
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import Chat
import Interface_CLI
import Main
import MCP_Local
import i18n
import package_project


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.original_language = i18n.get_language()
        self.addCleanup(i18n.set_language, self.original_language)
        i18n.set_language("en_US")

    def test_supported_languages_and_english_fallback(self):
        self.assertEqual(set(i18n.LANGUAGES), {"en_US", "pt_BR"})
        self.assertEqual(i18n.tr("Invalid option."), "Invalid option.")
        i18n.set_language("pt_BR")
        self.assertEqual(i18n.tr("Invalid option."), "Opção inválida.")
        self.assertEqual(i18n.tr("Untranslated example"), "Untranslated example")
        self.assertEqual(i18n.set_language("invalid"), "en_US")
        self.assertEqual(i18n.tr("Invalid option."), "Invalid option.")

    def test_missing_catalog_falls_back_to_english(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(i18n, "LOCALES_DIRECTORY", Path(folder)):
            i18n.set_language("pt_BR")
            self.assertEqual(i18n.tr("Invalid option."), "Invalid option.")

    def test_config_defaults_and_language_validation(self):
        self.assertEqual(Chat.validate_config({})["language"], "en_US")
        self.assertEqual(Chat.validate_config({"language": "pt_BR"})["language"], "pt_BR")
        for invalid in ("es_ES", None, [], {}, False):
            with self.subTest(value=invalid):
                self.assertEqual(Chat.validate_config({"language": invalid})["language"], "en_US")

    def test_main_menu_and_language_menu_in_both_languages(self):
        for language, expected in (
            ("en_US", "[1] Start local chat"),
            ("pt_BR", "[1] Inicializar chat local"),
        ):
            with self.subTest(language=language):
                i18n.set_language(language)
                outputs = []
                self.assertEqual(Interface_CLI.show_main_menu(
                    input_fn=lambda _: "6", output=outputs.append, clear_fn=lambda: None), "6")
                screen = "\n".join(outputs)
                self.assertIn(expected, screen)
                self.assertIn("[6]", screen)
                outputs.clear()
                Interface_CLI.show_language_menu(
                    input_fn=lambda _: "0", output=outputs.append, clear_fn=lambda: None)
                screen = "\n".join(outputs)
                self.assertIn("English (United States)", screen)
                self.assertIn("Português (Brasil)", screen)

    def test_startup_banner_uses_release_version_in_both_languages(self):
        self.assertEqual(Main.VERSION_LABEL, "V4.0.0 BETA")
        for language, expected in (
            ("en_US", "Dragonic 4456 Console V4.0.0 BETA // BIOS MODE"),
            ("pt_BR", "Console Dragonic 4456 V4.0.0 BETA // MODO BIOS"),
        ):
            with self.subTest(language=language):
                i18n.set_language(language)
                output = io.StringIO()
                with patch.object(Main, "init"), patch.object(Main.INTERFACE, "clear_screen"), \
                     patch.object(Main.time, "sleep"), redirect_stdout(output):
                    Main.show_startup()
                self.assertIn(expected, output.getvalue())
                self.assertNotIn("V0.3", output.getvalue())

    def test_main_menu_language_option_dispatch(self):
        with patch.object(Main, "show_startup"), \
             patch.object(Interface_CLI, "show_main_menu", side_effect=["6", "5"]), \
             patch.object(Interface_CLI, "show_message"), \
             patch.object(Main, "change_language") as change, patch("builtins.input"):
            Main.main()
        change.assert_called_once_with()

    def test_language_switch_persists_and_can_switch_back(self):
        configuration = {**Chat.DEFAULT_CONFIG, "system_prompt": "Keep this custom prompt."}
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(Chat, "CONFIG_PATH", Path(folder) / "Config.json"), \
             patch.object(Chat, "config", configuration), \
             patch.object(Interface_CLI, "show_language_menu", side_effect=["2", "1", "0"]), \
             patch.object(Interface_CLI, "show_message"), patch("builtins.input"):
            Main.change_language()
            saved = json.loads(Chat.CONFIG_PATH.read_text(encoding="utf-8"))
            self.assertEqual(saved["language"], "pt_BR")
            self.assertEqual(saved["system_prompt"], "Keep this custom prompt.")
            self.assertEqual(Chat._load_config()["language"], "pt_BR")
            self.assertEqual(i18n.tr("Invalid option."), "Opção inválida.")
            Main.change_language()
            self.assertEqual(json.loads(Chat.CONFIG_PATH.read_text())["language"], "en_US")
            self.assertEqual(i18n.tr("Invalid option."), "Invalid option.")
            Main.change_language()
            self.assertEqual(configuration["language"], "en_US")

    def test_failed_config_save_keeps_previous_language(self):
        configuration = dict(Chat.DEFAULT_CONFIG)
        with patch.object(Chat, "config", configuration), \
             patch.object(Chat, "save_config", side_effect=OSError("test")), \
             patch.object(Interface_CLI, "show_language_menu", return_value="2"), \
             patch.object(Interface_CLI, "show_message"), patch("builtins.input"), \
             self.assertLogs("dragonic.main", level="ERROR"):
            Main.change_language()
        self.assertEqual(configuration["language"], "en_US")
        self.assertEqual(i18n.get_language(), "en_US")

    def test_portuguese_chat_and_manual_mcp_results(self):
        i18n.set_language("pt_BR")
        outputs, prompts = [], []
        commands = iter(["/mcp", "/calculate 6*7", "/calculate 2**101", "/exit"])

        def input_fn(prompt):
            prompts.append(prompt)
            return next(commands)

        with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG, "backup_chats_habilitado": False}):
            Chat.chat(object(), input_fn=input_fn, output=outputs.append)
        self.assertTrue(all(prompt == "Você: " for prompt in prompts))
        self.assertIn("Ferramentas MCP: current_time, calculate", outputs)
        self.assertIn("Modelo: Resultado: 42", outputs)
        self.assertIn("Modelo: Erro MCP: O expoente máximo permitido é 100.", outputs)
        # Model-facing/default tool calls and schemas do not change language.
        self.assertEqual(
            MCP_Local.call_tool("calculate", {"expression": "6*7"})["content"][0]["text"],
            "Result: 42",
        )
        self.assertEqual(MCP_Local.list_tools()[1]["name"], "calculate")

    def test_autocomplete_descriptions_are_localized(self):
        i18n.set_language("pt_BR")
        with patch.object(Chat, "config", {**Chat.DEFAULT_CONFIG, "backup_chats_habilitado": False}), \
             patch("prompt_toolkit.PromptSession", return_value=SimpleNamespace(prompt=lambda _: "/exit")) as session:
            Chat.chat(object(), output=lambda _: None)
        completer = session.call_args.kwargs["completer"]
        self.assertEqual(completer.meta_dict["/mcp"], "Listar ferramentas MCP")
        self.assertIn("/calculate", completer.words)
        self.assertIn("/calcular", completer.words)

    def test_catalogs_and_default_language_are_packaged(self):
        files = package_project._project_files()
        self.assertIn("i18n.py", files)
        for suffix in (".po", ".mo"):
            self.assertIn("locales/pt_BR/LC_MESSAGES/dragonic" + suffix, files)
        self.assertEqual(package_project.DISTRIBUTION_CONFIG["language"], "en_US")


if __name__ == "__main__":
    unittest.main()
