import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import Chat
import Chat_Historico
import Diagnostico
import empacotar


class ConfiguracaoTests(unittest.TestCase):
    def test_valores_invalidos_revertem_apenas_para_padrao(self):
        configuracao = Chat.validar_configuracao({
            "max_tokens": True,
            "temperature": "muito",
            "stop": [None],
            "echo": "sim",
            "n_ctx": 128,
        })
        self.assertEqual(configuracao["max_tokens"], Chat.PADROES_CONFIG["max_tokens"])
        self.assertEqual(configuracao["temperature"], Chat.PADROES_CONFIG["temperature"])
        self.assertEqual(configuracao["stop"], Chat.PADROES_CONFIG["stop"])
        self.assertIs(configuracao["echo"], False)

    def test_chaves_desconhecidas_nao_sao_aplicadas(self):
        self.assertNotIn("segredo", Chat.validar_configuracao({"segredo": "x"}))

    def test_configuracao_json_invalida_retorna_padrao(self):
        original = Chat.CAMINHO_CONFIGURACAO
        with tempfile.TemporaryDirectory() as pasta:
            Chat.CAMINHO_CONFIGURACAO = Path(pasta) / "Config.json"
            Chat.CAMINHO_CONFIGURACAO.write_text("[inválido]", encoding="utf-8")
            try:
                configuracao = Chat._carregar_configuracao()
            finally:
                Chat.CAMINHO_CONFIGURACAO = original
        self.assertEqual(configuracao, Chat.PADROES_CONFIG)


class ChatTemplateTests(unittest.TestCase):
    def test_prefere_template_do_metadado_gguf_e_refaz_resposta_mcp(self):
        class Modelo:
            metadata = {"tokenizer.chat_template": "{{ messages }}"}

            def __init__(self):
                self.chamadas = []

            def create_chat_completion(self, **kwargs):
                self.chamadas.append(kwargs["messages"])
                texto = '<mcp>{"name":"calcular","arguments":{"expressao":"2+2"}}</mcp>' if len(self.chamadas) == 1 else "Resultado 4"
                return {"choices": [{"message": {"content": texto}}]}

        modelo = Modelo()
        original = Chat.config
        Chat.config = {**original, "max_tokens": 20, "temperature": 0.0}
        try:
            resultado = Chat.gerar_resposta_chat(
                modelo, [{"role": "user", "content": "calcule"}], True
            )
        finally:
            Chat.config = original
        self.assertEqual(resultado, "Resultado 4")
        self.assertIn("Resultado da ferramenta MCP calcular", modelo.chamadas[1][-1]["content"])
        self.assertEqual(modelo.chamadas[1][-1]["role"], "user")

    def test_chat_usa_template_metadado_e_persiste_resposta(self):
        class Modelo:
            metadata = {"tokenizer.chat_template": "template gguf"}

            def __init__(self):
                self.mensagens = []

            def tokenize(self, texto, add_bos=False, special=False):
                return list(texto)

            def create_chat_completion(self, **kwargs):
                self.mensagens.append(kwargs["messages"])
                return {"choices": [{"message": {"content": "Resposta do template"}}]}

        modelo = Modelo()
        original = Chat.config
        Chat.config = {**original, "backup_chats_habilitado": False, "mcp_local_habilitado": False}
        entrada = iter(["pergunta", "sair"])
        saidas = []
        try:
            Chat.chat(modelo, entrada=lambda _: next(entrada), saida=saidas.append)
        finally:
            Chat.config = original
        self.assertEqual(modelo.mensagens[0][-1], {"role": "user", "content": "pergunta"})
        self.assertIn("Model: Resposta do template", saidas)

    def test_contagem_real_de_tokens_e_usada_quando_disponivel(self):
        class Modelo:
            def tokenize(self, texto, add_bos=False):
                return [1] * 50

        self.assertEqual(Chat._contar_tokens(Modelo(), "curto"), 50)


class HistoricoTurnoTests(unittest.TestCase):
    def test_limite_descarta_turnos_inteiros(self):
        historico = [
            {"papel": "usuario", "conteudo": "q1"},
            {"papel": "assistente", "conteudo": "a1"},
            {"papel": "usuario", "conteudo": "q2"},
            {"papel": "assistente", "conteudo": "a2"},
            {"papel": "usuario", "conteudo": "q3"},
            {"papel": "assistente", "conteudo": "a3"},
        ]
        Chat_Historico.VerificadorLimiteTurnos(historico, 2)
        self.assertEqual([m["conteudo"] for m in historico], ["q2", "a2", "q3", "a3"])


class DiagnosticoTests(unittest.TestCase):
    def test_relatorio_nao_contem_conversas_ou_credenciais(self):
        with patch.object(Diagnostico, "_gpu_nvidia", return_value=[]):
            relatorio = Diagnostico.gerar_relatorio()
        serializado = json.dumps(relatorio)
        for campo in ("conversa", "credential", "senha", "token"):
            self.assertNotIn(campo, serializado.lower())
        self.assertIn("ram_total_bytes", relatorio)

    def test_exportacao_escreve_json_valido(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "relatorio.json"
            with patch.object(Diagnostico, "gerar_relatorio", return_value={"ok": True}):
                Diagnostico.main(["--output", str(destino)])
            self.assertEqual(json.loads(destino.read_text(encoding="utf-8")), {"ok": True})


class EmpacotamentoTests(unittest.TestCase):
    def test_pacote_exclui_dados_locais_e_e_reproduzivel(self):
        with tempfile.TemporaryDirectory() as pasta:
            primeiro = Path(pasta) / "primeiro.zip"
            segundo = Path(pasta) / "segundo.zip"
            empacotar.criar_pacote(primeiro)
            empacotar.criar_pacote(segundo)
            self.assertEqual(primeiro.read_bytes(), segundo.read_bytes())
            with zipfile.ZipFile(primeiro) as pacote:
                nomes = pacote.namelist()
            self.assertIn("Dragonic-4456-CLI/install_linux.sh", nomes)
            self.assertIn("Dragonic-4456-CLI/install_windows.ps1", nomes)
            self.assertIn("Dragonic-4456-CLI/tests/test_beta_readiness.py", nomes)
            self.assertFalse(any(".git/" in nome or "backups_chats/" in nome for nome in nomes))
            self.assertFalse(any(nome.endswith(".gguf") for nome in nomes))
            self.assertFalse(any(nome.endswith("servidores.json") or "/.aws/" in nome for nome in nomes))
            with zipfile.ZipFile(primeiro) as pacote:
                config = json.loads(pacote.read("Dragonic-4456-CLI/Config.json"))
            self.assertEqual(config["system_prompt"], empacotar.CONFIG_DISTRIBUICAO["system_prompt"])


class InstaladorLinuxTests(unittest.TestCase):
    def test_ajuda_nao_instala_nem_modifica_ambiente(self):
        instalador = Path(__file__).resolve().parents[1] / "install_linux.sh"
        resultado = subprocess.run(["bash", str(instalador), "--help"], capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 0)
        self.assertIn("cpu|vulkan|cuda", resultado.stdout)

    def test_backend_desconhecido_e_rejeitado(self):
        instalador = Path(__file__).resolve().parents[1] / "install_linux.sh"
        resultado = subprocess.run(
            ["bash", str(instalador), "--backend", "other"], capture_output=True, text=True
        )
        self.assertEqual(resultado.returncode, 2)
        self.assertIn("Backend inválido", resultado.stderr)


if __name__ == "__main__":
    unittest.main()
