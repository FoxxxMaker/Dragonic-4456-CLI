"""Platform-neutral regression tests; the backend is mocked where noted."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import Chat
import Diagnostics
import Interface_CLI
import ctypes
import Main
import Model_Loader


class ModelPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cfg = self.root / "Config.json"
        self.active = dict(Chat.DEFAULT_CONFIG)
        for target, key, value in ((Chat, "CONFIG_PATH", self.cfg),
                                   (Chat, "config", self.active),
                                   (Main, "PROJECT_ROOT", self.root)):
            p = patch.object(target, key, value)
            p.start()
            self.addCleanup(p.stop)

    def test_selection_and_saved_reload_all_paths(self):
        for index, name in enumerate(("Models", "Meus Modelos", "Meus Modelos São Paulo", "模型 🚀")):
            with self.subTest(folder=name):
                folder = self.root / name
                folder.mkdir()
                model = folder / "Modelo São.GGUF"
                model.write_bytes(b"GGUF")  # placeholder, not inference
                (folder / "directory.gguf").mkdir()
                self.active["models_directory"] = name if index % 2 == 0 else str(folder)
                self.active["last_model_path"] = ""
                messages = []
                selected = Main.load_model(input_fn=lambda _: "1", output=messages.append)
                self.assertEqual(selected, model)
                with patch.object(Main, "load_model", return_value=selected), \
                     patch.object(Main.RESOURCE_CHECKS, "check_size", return_value=True), \
                     patch.object(Model_Loader, "load_model", return_value=Mock()) as backend:
                    self.assertIsNotNone(Main.get_model())
                    self.assertEqual(backend.call_args.args[0], model)
                fresh = Chat._load_config()
                self.assertEqual(fresh["models_directory"], self.active["models_directory"])
                self.assertEqual(Main.resolve_model_path(fresh["last_model_path"]), model)
                self.active.clear()
                self.active.update(fresh)
                with tempfile.TemporaryDirectory() as outside:
                    old_cwd = Path.cwd()
                    try:
                        os.chdir(outside)
                        self.assertEqual(Main.load_model(input_fn=lambda _: "", output=messages.append), model)
                    finally:
                        os.chdir(old_cwd)

    def test_folder_menu_accepts_explorer_quoted_path(self):
        folder = self.root / "Meus Modelos São Paulo"
        folder.mkdir()
        with patch("builtins.input", return_value=f'"{folder}"'):
            Main._change_setting("models_directory", "Models folder", "path", None)
        self.assertEqual(Chat._load_config()["models_directory"], str(folder))

    def test_folder_menu_rejects_nonexistent_directory(self):
        with patch("builtins.input", side_effect=[str(self.root / "missing"), ""]), \
             patch("builtins.print"):
            Main._change_setting("models_directory", "Models folder", "path", None)
        self.assertEqual(self.active["models_directory"], "Models")
        self.assertFalse(self.cfg.exists())

    def test_legacy_and_bom_configuration(self):
        self.cfg.write_text(json.dumps({"language": "pt_BR", "diretorio_backup_chats": "Meus Chats"}),
                            encoding="utf-8-sig")
        result = Chat._load_config()
        self.assertEqual(result["models_directory"], "Models")
        self.assertEqual(result["last_model_path"], "")
        self.assertEqual(result["diretorio_backup_chats"], "Meus Chats")

    def test_invalid_saved_path_is_not_offered(self):
        folder = self.root / "Models"
        folder.mkdir()
        model = folder / "valid.gguf"
        model.touch()
        self.active["last_model_path"] = "Models/missing.gguf"
        prompts = iter(["", "1"])
        self.assertEqual(Main.load_model(input_fn=lambda _: next(prompts), output=lambda _: None), model)

    def test_missing_model_returns_to_menu(self):
        with patch.object(Main, "load_model", return_value=self.root / "missing.gguf"), \
             patch("builtins.input", return_value=""), patch("builtins.print"), \
             patch.object(Model_Loader, "load_model") as backend:
            self.assertIsNone(Main.get_model())
            backend.assert_not_called()
        self.assertEqual(self.active["last_model_path"], "")

    def test_permission_and_native_load_failure_preserve_previous_path(self):
        self.active["last_model_path"] = "Models/old.gguf"
        for error in (PermissionError("access denied"), OSError("DLL not found"), RuntimeError("GGUF load failed"),
                      UnicodeError("native path conversion failed")):
            with self.subTest(error=error), patch("builtins.input", return_value=""), \
                 patch("builtins.print"), patch.object(Main, "load_model", return_value=self.root / "new.gguf"), \
                 patch.object(Main.RESOURCE_CHECKS, "check_size", return_value=True), \
                 patch.object(Model_Loader, "load_model", side_effect=error):
                self.assertIsNone(Main.get_model())
                self.assertEqual(self.active["last_model_path"], "Models/old.gguf")
        with patch.object(Path, "iterdir", side_effect=PermissionError("folder")), \
             patch("builtins.input", return_value=""), patch("builtins.print"):
            self.assertIsNone(Main.get_model())

    def test_save_permission_failure_keeps_loaded_model(self):
        model = Mock()
        self.active["last_model_path"] = "Models/old.gguf"
        with patch.object(Main, "load_model", return_value=self.root / "new.gguf"), \
             patch.object(Main.RESOURCE_CHECKS, "check_size", return_value=True), \
             patch.object(Model_Loader, "load_model", return_value=model), \
             patch.object(Chat, "save_config", side_effect=PermissionError("config")), patch("builtins.print"):
            self.assertEqual(Main.get_model()[0], model)
        self.assertEqual(self.active["last_model_path"], "Models/old.gguf")

    def test_native_backend_receives_unmodified_unicode_path(self):
        model = self.root / "Meus Modelos São Paulo" / "模型.gguf"
        with patch.object(Model_Loader, "check_resources", return_value=False), \
             patch.object(Model_Loader, "_new_llama") as llama, patch.object(Model_Loader, "configure_template"):
            Model_Loader.load_model(model)
            self.assertEqual(llama.call_args.kwargs["model_path"], str(model))


class WindowsRuntimeTests(unittest.TestCase):
    def test_redirected_console_does_not_clear(self):
        with patch.object(Interface_CLI.sys.stdout, "isatty", return_value=False), \
             patch.object(Interface_CLI.os, "system") as clear:
            Interface_CLI.clear_screen()
        clear.assert_not_called()

    def test_runtime_probe_reports_missing_dll_without_searching_cwd(self):
        def load(name, *, winmode):
            self.assertEqual(winmode, 0x800)
            if name == "VCOMP140.dll":
                raise OSError("missing")
        with patch.object(Diagnostics.platform, "system", return_value="Windows"), \
             patch.object(ctypes, "WinDLL", side_effect=load, create=True):
            status = Diagnostics.windows_native_runtime()
        self.assertEqual(status["MSVCP140.dll"], "available")
        self.assertIn("not loadable", status["VCOMP140.dll"])

    def test_linux_skips_windows_runtime_probe(self):
        with patch.object(Diagnostics.platform, "system", return_value="Linux"):
            self.assertEqual(Diagnostics.windows_native_runtime(), {})


if __name__ == "__main__":
    unittest.main()
