import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import Benchmark
import MCP_Local


class LoggingTests(unittest.TestCase):
    def test_benchmark_registra_medidas(self):
        with self.assertLogs("dragonic.benchmark", level="INFO") as registros:
            resultado = Benchmark.executar(
                lambda **_: {"choices": [{"text": "ok"}], "usage": {"completion_tokens": 3}},
                {"max_tokens": 10, "stop": []},
            )
        self.assertEqual(resultado["tokens"], 3)
        self.assertIn("tokens=3", registros.output[-1])
        self.assertIn("tokens_por_segundo=", registros.output[-1])

    def test_benchmark_registra_falha_e_preserva_excecao(self):
        def modelo(**_):
            raise RuntimeError("backend indisponível")

        with self.assertLogs("dragonic.benchmark", level="ERROR") as registros:
            with self.assertRaisesRegex(RuntimeError, "backend indisponível"):
                Benchmark.executar(modelo, {"max_tokens": 10, "stop": []})
        self.assertIn("Traceback", registros.output[0])

    def test_mcp_registra_sucesso_e_erro_sem_gravar_argumentos(self):
        with self.assertLogs("dragonic.mcp", level="INFO") as registros:
            sucesso = MCP_Local.chamar_ferramenta("calcular", {"expressao": "12345+67890"})
            falha = MCP_Local.chamar_ferramenta("calcular", {"expressao": "1/0"})
        self.assertFalse(sucesso["isError"])
        self.assertTrue(falha["isError"])
        texto = "\n".join(registros.output)
        self.assertIn("Ferramenta MCP concluída: calcular", texto)
        self.assertIn("Falha na ferramenta MCP: calcular", texto)
        self.assertIn("Traceback", texto)
        self.assertNotIn("12345+67890", texto)

    def test_mcp_registra_falha_inesperada_e_propaga(self):
        with patch.object(MCP_Local, "_calcular", side_effect=RuntimeError("falha interna")):
            with self.assertLogs("dragonic.mcp", level="ERROR") as registros:
                with self.assertRaises(RuntimeError):
                    MCP_Local.chamar_ferramenta("calcular", {"expressao": "1+1"})
        self.assertIn("Falha inesperada", registros.output[0])

    def test_importacao_falha_registra_inicio_erro_e_encerramento(self):
        main = Path(__file__).resolve().parents[1] / "Main.py"
        with tempfile.TemporaryDirectory() as pasta:
            entrada = Path(pasta) / "Main.py"
            entrada.write_text(main.read_text(encoding="utf-8"), encoding="utf-8")
            script = """
import builtins
import runpy
import sys
original = builtins.__import__
def importar(nome, *args, **kwargs):
    if nome == 'colorama':
        raise ImportError('dependência indisponível no teste')
    return original(nome, *args, **kwargs)
builtins.__import__ = importar
runpy.run_path(sys.argv[1], run_name='__main__')
"""
            resultado = subprocess.run([sys.executable, "-c", script, str(entrada)],
                                       capture_output=True, text=True)
            texto = (Path(pasta) / "logs" / "dragonic.log").read_text(encoding="utf-8")
        self.assertNotEqual(resultado.returncode, 0)
        self.assertIn("Inicializando Dragonic", texto)
        self.assertIn("Falha ao importar dependências", texto)
        self.assertIn("ImportError", texto)
        self.assertIn("Dragonic encerrado", texto)
