import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Benchmark
import MCP_Local


class LoggingTests(unittest.TestCase):
    def test_benchmark_logs_metrics(self):
        with self.assertLogs("dragonic.benchmark", level="INFO") as records:
            result = Benchmark.run(
                lambda **_: {"choices": [{"text": "ok"}], "usage": {"completion_tokens": 3}},
                {"max_tokens": 10, "stop": []},
            )
        self.assertEqual(result["tokens"], 3)
        self.assertIn("tokens=3", records.output[-1])
        self.assertIn("tokens_per_second=", records.output[-1])

    def test_benchmark_logs_failure_and_preserves_exception(self):
        def model(**_):
            raise RuntimeError("backend indisponível")

        with self.assertLogs("dragonic.benchmark", level="ERROR") as records:
            with self.assertRaisesRegex(RuntimeError, "backend indisponível"):
                Benchmark.run(model, {"max_tokens": 10, "stop": []})
        self.assertIn("Traceback", records.output[0])

    def test_mcp_logs_success_and_failure_without_arguments(self):
        with self.assertLogs("dragonic.mcp", level="INFO") as records:
            success = MCP_Local.call_tool("calcular", {"expressao": "12345+67890"})
            failure = MCP_Local.call_tool("calcular", {"expressao": "1/0"})
        self.assertFalse(success["isError"])
        self.assertTrue(failure["isError"])
        text = "\n".join(records.output)
        self.assertIn("MCP tool completed: calcular", text)
        self.assertIn("MCP tool failed: calcular", text)
        self.assertIn("Traceback", text)
        self.assertNotIn("12345+67890", text)

    def test_mcp_logs_and_propagates_unexpected_failure(self):
        with patch.object(MCP_Local, "_calculate", side_effect=RuntimeError("falha interna")):
            with self.assertLogs("dragonic.mcp", level="ERROR") as records:
                with self.assertRaises(RuntimeError):
                    MCP_Local.call_tool("calcular", {"expressao": "1+1"})
        self.assertIn("Unexpected MCP tool failure", records.output[0])

    def test_import_failure_logs_startup_error_and_shutdown(self):
        main = Path(__file__).resolve().parents[1] / "Main.py"
        with tempfile.TemporaryDirectory() as folder:
            input_fn = Path(folder) / "Main.py"
            input_fn.write_text(main.read_text(encoding="utf-8"), encoding="utf-8")
            script = """
import builtins
import runpy
import sys
original = builtins.__import__
def import_hook(name, *args, **kwargs):
    if name == 'colorama':
        raise ImportError('dependência indisponível no teste')
    return original(name, *args, **kwargs)
builtins.__import__ = import_hook
runpy.run_path(sys.argv[1], run_name='__main__')
"""
            result = subprocess.run([sys.executable, "-c", script, str(input_fn)],
                                       capture_output=True, text=True)
            text = (Path(folder) / "logs" / "dragonic.log").read_text(encoding="utf-8")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Starting Dragonic", text)
        self.assertIn("Failed to import Dragonic dependencies", text)
        self.assertIn("ImportError", text)
        self.assertIn("Dragonic shut down", text)
