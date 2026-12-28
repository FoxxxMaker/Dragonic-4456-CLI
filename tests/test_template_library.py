"""Offline catalog tests. Native formatting uses fake weights and a byte tokenizer."""
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

import Chat
import Main
import Model_Loader as Loader
import Template_Manager as T
import i18n
import package_project
from formatter_fixture import FormatterFixtureMixin
from test_resources_and_templates import Model

MESSAGES = [{"role": role, "content": content} for role, content in
            zip(("system", "user", "assistant", "user"), ("SYS", "ONE", "TWO", "THREE"))]
SIMPLE = "{% for m in messages %}{{ m.content }}{% endfor %}"


class CatalogTests(unittest.TestCase):
    def test_official_names_and_quantizations(self):
        entries = T.catalog()
        for key, row in entries.items():
            for name in T._variants(row):
                with self.subTest(name=name):
                    arch = {"general.architecture": row["architectures"][0]}
                    self.assertEqual(T.identify(arch, name + "-Q4_K_M.gguf", entries), key)
                    self.assertEqual(T.identify({"general.name": name}, "renamed.gguf", entries), key)
        for name, expected in [("gemma-4-E2B_q4_0-it", "gemma4"), ("Qwen3.5-4B-UD-Q8_K_XL", "qwen3.5")]:
            self.assertEqual(T.identify({}, name + ".gguf", entries), expected)
        meta = {"general.basename": "Qwen2.5 Coder 3B", "general.finetune": "Instruct-AWQ"}
        self.assertEqual(T.identify(meta, "model.gguf", entries), "qwen2.5-coder")

    def test_ambiguous_or_unsupported_models_fall_back(self):
        entries = T.catalog()
        for name in ("Qwen3-8B-Base", "Qwen3-8B-Thinking", "Qwen3-8B-Non-Thinking", "Qwen3.5-Coder",
                     "Phi-4-Mini-Base", "Gemma-3-E2B-it", "DeepSeek-R1-Distill-Qwen-8B",
                     "Qwen2.5-7B", "custom-Qwen3-8B", "unknown"):
            with self.subTest(name=name):
                self.assertIsNone(T.identify({}, name + ".gguf", entries))
        for meta in ({"general.name": "Qwen3.5-4B"}, {"general.finetune": "my-tune"},
                     {"general.architecture": "llama"}, {"general.basename": "DeepSeek-R1-Distill"}):
            self.assertIsNone(T.identify(meta, "Qwen3-8B.gguf", entries))
        self.assertIsNone(T.identify({"general.architecture": "qwen3"}, "model.gguf", entries))
        self.assertIsNone(T.identify({}, "Qwen3-8B.gguf", {**entries, "dup": entries["qwen3"]}))

    def test_zip_catalog_is_the_only_jinja_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "São 模型"
            folder = root / "Templates"
            (folder / "Custom").mkdir(parents=True)
            for name in ["registry.json", "LICENSES.txt", *{r["path"] for r in T.catalog().values()}]:
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(T.ROOT / name, folder / name)
            for name in ("private.jinja", "Custom/private.jinja", "Phi/4/private.jinja"):
                (folder / name).write_text("private")
            with patch.object(package_project, "ROOT", root):
                archive, _ = package_project.create_package("out.zip")
                with zipfile.ZipFile(archive) as z:
                    self.assertIsNone(z.testzip())
                    z.extractall(tmp)
                extracted = Path(tmp) / "Dragonic-4456-CLI/Templates"
                entries = T.catalog(extracted)
                self.assertEqual({p.relative_to(extracted).as_posix() for p in extracted.rglob("*.jinja")},
                                 {v["path"] for v in entries.values()})
                for row in entries.values():
                    self.assertTrue(T.builtin(extracted, row))
                self.assertTrue((extracted / "Custom").is_dir())
                (folder / entries["qwen3"]["path"]).write_text("altered")
                with self.assertRaises(ValueError):
                    package_project.create_package("bad.zip")

    def test_invalid_catalog_and_cross_platform_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / "registry.json"
            row = T.catalog()["phi4-mini"]
            for path in ("/bad/chat_template.jinja", "C:/bad/chat_template.jinja", "../chat_template.jinja",
                         r"..\chat_template.jinja", "Custom/chat_template.jinja", "x/private.txt"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    file.write_text(json.dumps({"bad": dict(row, path=path)}))
                    T.catalog(root)
            for data in ("", "[]", '{"id":{}, "id":{}}', '{"id":{"path":42}}'):
                with self.assertRaises(ValueError):
                    file.write_text(data)
                    T.catalog(root)
            self.assertEqual(T.catalog()["phi4-mini"]["path"], "Phi/4 Mini/chat_template.jinja")

    def test_link_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Templates"
            root.mkdir()
            try:
                (root / "Custom").symlink_to(root.parent, target_is_directory=True)
            except OSError as error:
                self.skipTest(str(error))
            with self.assertRaises(ValueError):
                T.select(Model(), "private.gguf", root=root)


class PreferenceTests(FormatterFixtureMixin, unittest.TestCase):
    def setUp(self):
        super().setUp()
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(folder)
        self.path = self.root / "á 模型.gguf"
        self.enterContext(patch.object(Chat, "CONFIG_PATH", self.root / "config.json"))
        self.enterContext(patch.object(Chat, "config", dict(Chat.DEFAULT_CONFIG, backup_chats_habilitado=False)))
        self.addCleanup(i18n.set_language, i18n.get_language())
        self.model = Model({"tokenizer.chat_template.default": SIMPLE})
        Loader.configure_template(self.model, self.path)

    def test_priority_and_unicode(self):
        (self.root / "Custom").mkdir()
        name = self.path.stem + ".jinja"
        for prefix in ("", "Custom/"):
            (self.root / (prefix + name)).write_text(prefix + SIMPLE, encoding="utf-8-sig")
        self.assertEqual(T.select(self.model, self.path, root=self.root)[0].key, "GGUF")
        self.assertEqual(T.select(self.model, self.path, "local:á 模型", self.root)[1], SIMPLE)
        self.assertEqual(T.select(Model(), self.path, root=self.root)[0].key, "custom:á 模型")
        self.assertIn("custom:á 模型", T.custom(self.root))
        self.assertEqual(T.select(Model(), "Qwen3-8B.gguf")[0].key, "qwen3")

    def test_failed_save_unsafe_and_invalid_templates_leave_handler_intact(self):
        old = self.model.chat_handler
        with patch.object(Chat, "save_config", side_effect=PermissionError), self.assertRaises(PermissionError):
            Chat.change_template(self.model, self.path, "text")
        with patch.object(Loader, "TEMPLATES", self.root):
            for text in (" ", "{{", "x" * (T.MAX_BYTES + 1), "{{ messages[1].content }}",
                         "{{ messages.__class__.__mro__ }}", "{% include 'secret' %}"):
                (self.root / "broken.jinja").write_text(text)
                with self.assertRaises(ValueError):
                    Chat.change_template(self.model, self.path, "local:broken")
        for key in ("custom:../missing", "local:/etc/passwd", "absent"):
            with self.assertRaises(ValueError):
                Chat.change_template(self.model, self.path, key)
        self.assertIs(old, self.model.chat_handler)
        self.assertFalse(Chat.config["template_overrides"])
        self.assertFalse(Chat.CONFIG_PATH.exists())

    def test_persist_switch_and_reset_without_inference(self):
        self.model.create_chat_completion = Mock()
        def run(*commands):
            inputs = iter([*commands, "/exit"])
            lines = []
            Chat.chat(self.model, input_fn=lambda _: next(inputs), output=lines.append)
            return "\n".join(lines)
        self.assertIn("MIT", run("/templates", "/template set phi4-mini", "/template info"))
        self.assertIn("phi4-mini", Chat._load_config()["template_overrides"].values())
        self.assertEqual(Chat.template_choice(self.root / "other" / self.path.name), "auto")
        self.assertIn("THREE<|end|>", self.model._dragonic_formatter(messages=MESSAGES).prompt)
        run("/molde texto", "/molde", "/moldes")
        self.assertFalse(Chat._has_gguf_template(self.model))
        self.assertEqual(Chat.template_choice(self.path), "text")
        run("/template auto")
        self.assertTrue(Chat._has_gguf_template(self.model))
        self.assertFalse(Chat._load_config()["template_overrides"])
        with patch.object(T, "available", return_value={"phi4-mini": "Phi-4 Mini"}):
            self.assertIn("[1] phi4-mini", run("/moldes", "/molde definir 1"))
            self.assertIn("Invalid option.", run("/template set 0"))
            self.assertEqual(Chat.template_choice(self.path), "phi4-mini")
        self.model.create_chat_completion.assert_not_called()

    def test_invalid_preference_preserves_other_models(self):
        key = T.model_key(self.path)
        with patch("builtins.print"):
            cfg = Chat.validate_config({"template_overrides": {key: "text", "bad": []}})
        self.assertEqual(cfg["template_overrides"], {key: "text"})

    def settings(self, *answers):
        with patch("builtins.input", side_effect=answers), patch("builtins.print"), \
             patch.object(Main, "list_models", return_value=[self.path]), \
             patch.object(Main.INTERFACE, "clear_screen"), patch.object(Main.INTERFACE, "panel") as panel:
            Main.configure_system()
        return [call.args[0] for call in panel.call_args_list]

    def test_numbered_format_default_and_override(self):
        with patch.object(T, "available", side_effect=AssertionError("Unexpected template list")):
            self.settings("4", "3", "3", "0", "0")
            self.assertEqual(Chat.config["chat_format"], "text")
            self.settings("7", "1", "invalid", "1", "", "0")
            self.assertEqual(Chat.template_choice(self.path), "auto")
            self.assertEqual(Chat.template_choice("other.gguf"), "text")

    def test_numbered_back_and_invalid_input(self):
        titles = self.settings("7", "1", "2", "999", "0", "0", "0", "0")
        self.assertEqual(titles[1:-1], ["Choose a model", "Chat format", "Choose a template",
                                       "Chat format", "Choose a model"])
        self.assertFalse(Chat.CONFIG_PATH.exists())

    def test_manual_from_default_keeps_default(self):
        with patch.object(T, "available", return_value={"phi4-mini": "Phi-4 Mini"}):
            self.settings("4", "3", "2", "1", "1", "", "0", "0")
        self.assertEqual(Chat.template_choice(self.path), "phi4-mini")
        self.assertEqual(Chat.template_choice("other.gguf"), "auto")

    def test_settings_and_legacy_text_default(self):
        self.assertFalse(Chat.validate_config({"chat_format": "text"})["template_overrides"])
        number = str(list(T.available()).index("phi4-mini") + 1)
        self.settings("7", "1", "2", number, "", "0")
        self.assertEqual(Chat.template_choice(self.path), "phi4-mini")
        Chat.config["chat_format"] = "text"
        Chat.change_template(self.model, self.path, "auto")
        self.assertTrue(Chat._has_gguf_template(self.model))
        self.assertEqual(Chat.template_choice("other.gguf"), "text")

    def test_wrong_architecture_and_variant_reset_only_this_model(self):
        Chat.config.update(chat_format="text", disable_thinking=True)
        self.model.metadata["general.architecture"] = "phi3"
        self.model.metadata["general.name"] = "Phi-4-mini-instruct"
        notices = []
        for key in ("qwen3", "phi4"):
            Chat.change_template(self.model, self.path, "phi4-mini")
            Chat.change_template(self.model, self.path, key, output=notices.append)
            self.assertEqual(T.current(self.model).key, "GGUF")
            self.assertEqual(Chat.template_choice(self.path), "auto")
            self.assertEqual(Chat.template_choice("other.gguf"), "text")
            self.assertTrue(Chat.config["disable_thinking"])
        self.assertEqual(len(notices), 2)

    def test_saved_incompatible_choice_recovers_on_load_without_reloading_weights(self):
        Chat.change_template(None, self.path, "phi4-mini")
        self.model.metadata["general.architecture"] = "qwen3"
        with patch.object(Main, "load_model", return_value=self.path), \
             patch.object(Main.RESOURCE_CHECKS, "check_size", return_value=True), \
             patch.object(Loader, "check_resources", return_value=False), \
             patch.object(Loader, "_new_llama", return_value=self.model) as load, patch.object(Main.INTERFACE, "panel"):
            model, _ = Main.get_model()
        load.assert_called_once()
        self.assertEqual(T.current(model).key, "GGUF")
        self.assertFalse(Chat._load_config()["template_overrides"])

    def test_bad_auto_candidates_are_skipped_once(self):
        (self.root / "Custom").mkdir()
        (self.root / "Custom" / "model.jinja").write_text(" ")
        legacy = self.root / "model.jinja"
        legacy.write_text(SIMPLE)
        notices = []
        model = Model({"tokenizer.chat_template": "{{"})
        with patch.object(Loader, "TEMPLATES", self.root):
            Loader.configure_template(model, "model.gguf", "removed", probe=True, output=notices.append)
            self.assertEqual(T.current(model).key, "local:model")
            self.assertEqual(len(notices), 3)
            legacy.write_text("{{")
            Loader.configure_template(model, "model.gguf", probe=True, output=notices.append)
            self.assertEqual(T.current(model).choice, "auto")
            self.assertFalse(Chat._has_gguf_template(model))
            self.assertIsNone(model.chat_handler)

    def test_late_render_failure_recovers_without_replaying_mcp(self):
        (self.root / "manual.jinja").write_text(SIMPLE + "{% if messages|length > 2 %}{{ missing.content }}{% endif %}")
        with patch.object(Loader, "TEMPLATES", self.root):
            Chat.change_template(self.model, self.path, "local:manual")
        self.model.create_chat_completion = Mock(side_effect=[
            {"choices": [{"message": {"content": '<mcp>{"name":"calculate","arguments":{"expression":"2+3"}}</mcp>'}}]},
            {"choices": [{"message": {"content": "5"}}]},
        ])
        with patch.object(Chat.MCP, "call_tool", wraps=Chat.MCP.call_tool) as call:
            inputs = iter(["2+3", "/exit"])
            lines = []
            Chat.chat(self.model, input_fn=lambda _: next(inputs), output=lines.append)
        call.assert_called_once()
        self.assertIn("Model: 5", lines)
        self.assertEqual(T.current(self.model).key, "GGUF")
        self.assertEqual(Chat.template_choice(self.path), "auto")

    def test_context_or_tokenizer_error_does_not_change_template(self):
        Chat.change_template(self.model, self.path, "phi4-mini")
        Chat.config.update(n_ctx=128, max_tokens=100)
        self.model.create_chat_completion = Mock()
        for tokenizer in (lambda *a, **kw: range(300), Mock(side_effect=RuntimeError("tokenizer"))):
            self.model.tokenize = tokenizer
            with self.assertRaises(ValueError):
                Chat._prepare_turn(self.model, [], "system", "question", False, self.fail)
            self.assertEqual(Chat.template_choice(self.path), "phi4-mini")
        self.model.create_chat_completion.assert_not_called()

    def test_thinking_settings_load_switch_and_restore(self):
        self.assertFalse(Chat.validate_config({})["disable_thinking"])
        with patch("builtins.print"):
            self.assertFalse(Chat.validate_config({"disable_thinking": "false"})["disable_thinking"])
        self.settings("8", "0", "0")
        self.assertFalse(Chat.CONFIG_PATH.exists())
        self.settings("8", "2", "0")
        self.assertTrue(Chat._load_config()["disable_thinking"])
        self.model.metadata["tokenizer.chat_template"] = SIMPLE + "{% if enable_thinking|default(true) %}THINK{% endif %}"
        with patch.object(Main, "load_model", return_value=self.path), \
             patch.object(Main.RESOURCE_CHECKS, "check_size", return_value=True), \
             patch.object(Loader, "check_resources", return_value=False), \
             patch.object(Loader, "_new_llama", return_value=self.model), patch.object(Main.INTERFACE, "panel"):
            model, _ = Main.get_model()
        self.assertEqual(model._dragonic_formatter(messages=MESSAGES).prompt, "SYSONETWOTHREE")
        Chat.change_template(model, self.path, "text")
        self.assertFalse(model._dragonic_thinking_disabled)
        Chat.change_template(model, self.path, "auto")
        self.assertTrue(model._dragonic_thinking_disabled)
        self.settings("8", "1", "0")
        self.assertFalse(Chat._load_config()["disable_thinking"])
        Chat.change_template(model, self.path, "auto")
        self.assertTrue(model._dragonic_formatter(messages=MESSAGES).prompt.endswith("THINK"))

    def test_unsupported_templates_keep_original_prompt(self):
        for suffix in ("<think>", "{# enable_thinking #}", "{% if enable_thinking is defined %}{{ missing }}{% endif %}"):
            with self.subTest(suffix=suffix):
                model = Model({"tokenizer.chat_template": SIMPLE + suffix})
                Loader.configure_template(model, self.path, probe=True)
                before = model._dragonic_formatter(messages=MESSAGES).prompt
                Loader.configure_template(model, self.path, probe=True, disable_thinking=True)
                self.assertFalse(model._dragonic_thinking_disabled)
                self.assertEqual(model._dragonic_formatter(messages=MESSAGES).prompt, before)

    def test_library_context_mcp_and_stops(self):
        Chat.change_template(self.model, self.path, "phi4-mini")
        Chat.config.update(n_ctx=350, max_tokens=20, stop=["STOP"])
        history = [{"papel": role, "conteudo": "x" * 200} for role in ("usuario", "assistente")]
        texts = iter(['<mcp>{"name":"calculate","arguments":{"expression":"2+3"}}</mcp>', "5"])
        self.model.create_chat_completion = Mock(side_effect=lambda **kw: {
            "choices": [{"message": {"content": next(texts)}}]})
        messages = Chat._fit_chat_context(self.model, history, "SYS", "question")
        self.assertFalse(history)
        self.assertEqual(Chat.generate_chat_response(self.model, messages), "5")
        first, last = self.model.create_chat_completion.call_args_list
        self.assertNotIn("tools", first.kwargs)
        self.assertIn("Result: 5", last.kwargs["messages"][-1]["content"])
        self.assertEqual(last.kwargs["stop"], ["STOP", "<|end|>"])
        self.assertEqual(Chat.config["stop"], ["STOP"])

    def test_localized_autocomplete(self):
        i18n.set_language("pt_BR")
        with patch("prompt_toolkit.PromptSession") as session:
            session.return_value.prompt.return_value = "/exit"
            Chat.chat(self.model, output=lambda _: None)
            meta = session.call_args.kwargs["completer"].meta_dict
            self.assertEqual(meta["/molde definir"], "Selecionar um template de chat por número ou ID")
            self.assertEqual(meta["/template set"], meta["/molde definir"])
        self.assertIn("Embutido", T.select(self.model, self.path)[0].source)


@unittest.skipUnless(os.environ.get("DRAGONIC_TEST_NATIVE_FORMATTER") == "1", "Opt-in llama_cpp formatter")
class NativeTests(unittest.TestCase):
    def test_manual_template_rejecting_system_role_returns_to_auto(self):
        model = Model({"tokenizer.chat_template": SIMPLE})
        with tempfile.TemporaryDirectory() as folder, patch.object(Loader, "TEMPLATES", Path(folder)):
            Path(folder, "manual.jinja").write_text("{{ raise_exception('Unsupported system role') }}")
            save = Mock()
            Loader.configure_template(model, "model.gguf", "local:manual", save=save, output=Mock())
            save.assert_called_once_with("auto")
            self.assertEqual(T.current(model).key, "GGUF")

    def test_every_template_multiturn_and_token_parity(self):
        for key in T.catalog():
            with self.subTest(key=key):
                model = Model()
                Loader.configure_template(model, "model.gguf", key, probe=True)
                result = model._dragonic_formatter(messages=MESSAGES)
                for content in ("SYS", "ONE", "TWO", "THREE"):
                    self.assertEqual(result.prompt.count(content), 1)
                self.assertTrue(result.added_special)
                self.assertEqual(result.stop, ["</s>"])
                self.assertLessEqual(result.prompt.count("<s>"), 1)
                total = Chat._count_message_tokens(model, MESSAGES)
                model.chat_handler(llama=model, messages=MESSAGES, max_tokens=2)
                self.assertEqual(model.tokenizations[0], model.tokenizations[1])
                self.assertEqual(total, len(model.inference_prompt))

    def test_thinking_switch_and_token_counts(self):
        supported = {"qwen3", "qwen3.5", "qwen3.5-small", "smollm3", "gemma4"}
        for key in T.catalog():
            with self.subTest(key=key):
                model = Model()
                Loader.configure_template(model, "model.gguf", key)
                expected = model._dragonic_formatter(messages=MESSAGES, enable_thinking=False).prompt
                Loader.configure_template(model, "model.gguf", key, disable_thinking=True, probe=True)
                self.assertEqual(model._dragonic_thinking_disabled, key in supported)
                self.assertEqual(model._dragonic_formatter(messages=MESSAGES).prompt, expected)
                if key in supported:
                    if key == "gemma4":
                        self.assertNotIn("<|think|>", expected)
                    else:
                        self.assertTrue(expected.rstrip().endswith("<think>\n\n</think>"))
                    options = Chat._tool_options(True)
                    total = Chat._count_message_tokens(model, MESSAGES, **options)
                    model.chat_handler(llama=model, messages=MESSAGES, max_tokens=2, **options)
                    self.assertEqual(model.tokenizations[0], model.tokenizations[1])
                    self.assertEqual(total, len(model.inference_prompt))

    def test_reference_prompts_thinking_and_tools(self):
        model = Model()
        # Pinned tokenizer_config.json variants differ in spaces around INST.
        for key, expected in (("mistral-v0.3", "<s>[INST] ONE[/INST] TWO</s>[INST] SYS\n\nTHREE[/INST]"),
                              ("mistral-nemo", "<s>[INST]ONE[/INST]TWO</s>[INST]SYS\n\nTHREE[/INST]")):
            Loader.configure_template(model, "model.gguf", key)
            self.assertEqual(model._dragonic_formatter(messages=MESSAGES).prompt, expected)
        for key, ending in (("qwen3.5", "<think>\n"), ("qwen3.5-small", "<think>\n\n</think>\n\n")):
            Loader.configure_template(model, "model.gguf", key)
            self.assertTrue(model._dragonic_formatter(messages=MESSAGES).prompt.endswith(ending))
        Loader.configure_template(model, "model.gguf", "qwen3")
        call = {"name": "calculate", "arguments": {"expression": "6*7"}}
        messages = MESSAGES + [{"role": "assistant", "content": "", "tool_calls": [{"function": call}]},
                               {"role": "tool", "content": "42"}]
        prompt = model._dragonic_formatter(messages=messages, **Chat._tool_options(True)).prompt
        self.assertIn('"arguments": {"expression": "6*7"}', prompt)
        self.assertIn("<tool_response>\n42\n</tool_response>", prompt)
