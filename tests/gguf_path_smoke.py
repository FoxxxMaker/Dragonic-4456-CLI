"""Opt-in real CPU GGUF inference in fresh processes; no original files modified.

Run: python tests/gguf_path_smoke.py /absolute/path/to/small-single-file.gguf
The model is copied once per scenario into an isolated disposable project.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import package_project

CHILD = r'''
import sys
from pathlib import Path
from unittest.mock import patch
import Chat, Main
expected, reload = Path(sys.argv[1]), sys.argv[2] == "reload"
if reload:
    assert Main.resolve_model_path(Chat.config["last_model_path"]) == expected
    assert Main.resolve_model_path(Chat.config["models_directory"]) == expected.parent
select = Main.load_model
# Only inject terminal input and suppress the 10-second cosmetic animation.
# All file access, resource checks, native model loading and inference stay real.
with patch.object(Main, "load_model", side_effect=lambda: select(input_fn=lambda _: "" if reload else "1")), \
     patch.object(Main.RESOURCE_CHECKS.time, "sleep"):
    loaded = Main.get_model()
assert loaded is not None, "model was not loaded"
model, name = loaded
try:
    assert name == expected.name
    outputs = []
    questions = iter(["Once upon a time", "/exit"])
    Chat.chat(model, input_fn=lambda _: next(questions), output=outputs.append, model_name=name)
    answers = [line.removeprefix("Model: ").strip() for line in outputs if line.startswith("Model: ")]
    assert len(answers) == 1 and answers[0], f"native chat returned no answer: {outputs}"
    assert "Closing chat. See you later!" in outputs
    print("REAL_GGUF_PASS:", expected.parent.name, "reload" if reload else "first load", repr(answers[0][:80]))
finally:
    model.close()
'''

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gguf", type=Path)
    args = parser.parse_args()
    source = args.gguf.expanduser().resolve(strict=True)
    with source.open("rb") as stream:
        if stream.read(4) != b"GGUF":
            parser.error("Not a GGUF file")
    with source.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    print("Source SHA256:", digest, flush=True)
    with tempfile.TemporaryDirectory(prefix="dragonic-path-smoke-") as temp:
        work = Path(temp)
        archive = work / "source.zip"
        package_project.create_package(archive)
        shutil.unpack_archive(archive, work)
        project = work / "Dragonic-4456-CLI"
        config_path = project / "Config.json"
        base = json.loads(config_path.read_text(encoding="utf-8"))
        for index, name in enumerate(("Models", "Meus Modelos", "Meus Modelos São Paulo", "模型")):
            folder = project / name
            folder.mkdir(exist_ok=True)
            destination = folder / ("modelo São.gguf" if index == 3 else source.name)
            shutil.copyfile(source, destination)
            with destination.open("rb") as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == digest
            config = dict(base, models_directory=str(folder) if index % 2 else name,
                          last_model_path="", n_ctx=512, max_tokens=16,
                          n_gpu_layers=0, n_threads=2, backup_chats_habilitado=False,
                          mcp_local_habilitado=False, chat_format="text")
            config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            for mode in ("initial", "reload"):
                env = dict(os.environ, PYTHONUTF8="1", PYTHONPATH=str(project))
                # Keep the current directory outside the project to test anchoring.
                subprocess.run([sys.executable, "-c", CHILD, str(destination), mode],
                               cwd=work, env=env, check=True, timeout=180)
            # Only the test-created copy, after closing both subprocesses.
            destination.unlink()
    print("PASS: real GGUF path + persistence cases (4 folders, 8 independent process loads)")

if __name__ == "__main__":
    main()
