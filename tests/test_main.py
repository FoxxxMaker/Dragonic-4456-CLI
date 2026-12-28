import importlib
import os
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

import Chat
import Main


class ModelSelectionTests(unittest.TestCase):
    def test_back_cancels_even_with_a_saved_model(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Path(folder) / "saved.gguf"
            model.touch()
            with patch.dict(Chat.config, last_model_path=str(model)):
                for answer in ("0", "\x1b", ""):
                    lines = []
                    answers = iter([answer])
                    choice = Main.load_model(lambda _: next(answers), lines.append, folder)
                    self.assertEqual(choice, model if not answer else None)
                    self.assertIn("[0] Back (Esc)", lines)

    def test_list_models_ignores_auxiliary_files_and_sorts(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory)
            (folder / "zeta.gguf").touch()
            (folder / "Model.txt").touch()
            (folder / "alpha.gguf").touch()

            models = Main.list_models(folder)

        self.assertEqual([model.name for model in models], ["alpha.gguf", "zeta.gguf"])

    def test_model_selection_rejects_invalid_input_until_valid_number(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            folder = Path(temporary_directory)
            (folder / "primeiro.gguf").touch()
            (folder / "segundo.gguf").touch()
            inputs = iter(["texto", "3", "2"])
            messages = []

            model = Main.load_model(
                input_fn=lambda _: next(inputs),
                output=messages.append,
                folder=folder,
            )

        self.assertEqual(model.name, "segundo.gguf")
        self.assertIn("[1] - primeiro.gguf", messages)
        self.assertIn("[2] - segundo.gguf", messages)
        self.assertIn("Enter only the number of a listed model.", messages)
        self.assertIn("Choose a number between 1 and 2.", messages)

    def test_model_selection_returns_none_without_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            messages = []

            model = Main.load_model(
                input_fn=lambda _: self.fail("Não deveria solicitar uma escolha sem modelos."),
                output=messages.append,
                folder=temporary_directory,
            )

        self.assertIsNone(model)
        self.assertEqual(messages, ["No .gguf models were found in the Models folder."])

    def test_chat_loads_config_outside_project_folder(self):
        original_directory = Path.cwd()
        with tempfile.TemporaryDirectory() as temporary_directory:
            try:
                os.chdir(temporary_directory)
                reloaded_chat = importlib.reload(Chat)
            finally:
                os.chdir(original_directory)

        self.assertIn("system_prompt", reloaded_chat.config)

    def test_get_model_passes_gpu_config_to_loader(self):
        original_configuration = Chat.config
        original_load = Main.load_model
        original_check = Main.RESOURCE_CHECKS.check_size
        original_model_loader = Main.MODEL_LOADER.load_model
        path = Path("modelo.gguf")
        arguments = []
        Chat.config = {**original_configuration, "n_ctx": 4096, "n_gpu_layers": -1}
        Main.load_model = lambda: path
        Main.RESOURCE_CHECKS.check_size = lambda _: True
        Main.MODEL_LOADER.load_model = lambda *args: arguments.append(args) or "modelo"
        try:
            with patch.object(Chat, "save_config"):
                result = Main.get_model()
        finally:
            Chat.config = original_configuration
            Main.load_model = original_load
            Main.RESOURCE_CHECKS.check_size = original_check
            Main.MODEL_LOADER.load_model = original_model_loader

        self.assertEqual(result, ("modelo", "modelo.gguf"))
        self.assertEqual(arguments, [(path, 4096, -1)])

    def test_detect_nvidia_returns_gpu_name(self):
        result = Main.MODEL_LOADER.detect_nvidia(
            lambda *_, **__: SimpleNamespace(returncode=0, stdout="NVIDIA GeForce RTX 4060\n")
        )

        self.assertEqual(result, "NVIDIA GeForce RTX 4060")


if __name__ == "__main__":
    unittest.main()
