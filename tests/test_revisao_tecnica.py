import tempfile
import subprocess
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import Backup_Chat
import Chat
import Diagnostico
import empacotar


class ModeloChat:
    metadata = {"tokenizer.chat_template": "{{ bos_token }}{% for m in messages %}[{{ m.role }}]{{ m.content }}{% endfor %}[assistant]"}

    def __init__(self):
        self.chamadas = []
        self.tokenizacoes = []
        self._model = self

    def token_bos(self):
        return 1

    def token_eos(self):
        return 2

    def token_get_text(self, token):
        return {1: "<s>", 2: "</s>"}[token]

    def tokenize(self, texto, add_bos=False, special=False):
        self.tokenizacoes.append((texto, add_bos, special))
        return list(texto)

    def create_chat_completion(self, **kwargs):
        self.chamadas.append(kwargs)
        conteudo = "chamada" if len(self.chamadas) == 1 else "resposta"
        return {"choices": [{"message": {"content": conteudo}}]}


class ContextoEstruturadoTests(unittest.TestCase):
    def test_conta_prompt_gguf_renderizado_com_tokens_especiais(self):
        modelo = ModeloChat()
        mensagens = [{"role": "user", "content": "oi"}]
        total = Chat._contar_tokens_mensagens(modelo, mensagens)
        self.assertEqual(total, len(b"<s>[user]oi[assistant]"))
        self.assertEqual(modelo.tokenizacoes[-1], (b"<s>[user]oi[assistant]", False, True))

    def test_revalida_mcp_e_preserva_turnos_no_backup(self):
        modelo = ModeloChat()
        historico = [
            {"papel": "usuario", "conteudo": "pergunta antiga 1"},
            {"papel": "assistente", "conteudo": "resposta antiga 1"},
            {"papel": "usuario", "conteudo": "pergunta antiga 2"},
            {"papel": "assistente", "conteudo": "resposta antiga 2"},
        ]
        with tempfile.TemporaryDirectory() as pasta:
            configuracao = {**Chat.PADROES_CONFIG, "n_ctx": 260, "max_tokens": 20,
                            "diretorio_backup_chats": pasta}
            with patch.object(Chat, "config", configuracao), patch.object(Chat.MCP, "instrucao_para_modelo", return_value=""), \
                 patch.object(Chat.MCP, "extrair_chamada", side_effect=[("calcular", {}), None]), \
                 patch.object(Chat.MCP, "chamar_ferramenta", return_value={"content": [{"text": "x" * 50}]}):
                entradas = iter(["nova pergunta", "sair"])
                Chat.chat(modelo, entrada=lambda _: next(entradas), saida=lambda _: None,
                          historico_inicial=historico, system_prompt="Sistema")
            backup = Backup_Chat.carregar_backup(next(Path(pasta).glob("*.json")))

        self.assertEqual(len(modelo.chamadas), 2)
        self.assertEqual(modelo.chamadas[0]["stop"], [])
        primeira = modelo.chamadas[0]["messages"]
        segunda = modelo.chamadas[1]["messages"]
        self.assertGreater(len(primeira), len(segunda))
        self.assertEqual([m["role"] for m in segunda[:2]], ["system", "user"])
        self.assertEqual(backup["mensagens"][:4], historico)
        self.assertEqual(backup["mensagens"][-2:], [
            {"papel": "usuario", "conteudo": "nova pergunta"},
            {"papel": "assistente", "conteudo": "resposta"},
        ])

    def test_resultado_mcp_excessivo_impede_segunda_inferencia(self):
        modelo = ModeloChat()
        configuracao = {**Chat.PADROES_CONFIG, "n_ctx": 128, "max_tokens": 20}
        with patch.object(Chat, "config", configuracao), \
             patch.object(Chat.MCP, "extrair_chamada", return_value=("calcular", {})), \
             patch.object(Chat.MCP, "chamar_ferramenta", return_value={"content": [{"text": "x" * 300}]}):
            with self.assertRaisesRegex(ValueError, "janela de contexto"):
                Chat.gerar_resposta_chat(modelo, [{"role": "user", "content": "oi"}])
        self.assertEqual(len(modelo.chamadas), 1)

    def test_prompt_tradicional_tambem_revalida_resultado_mcp(self):
        chamadas = []
        def modelo(**kwargs):
            chamadas.append(kwargs)
            return {"choices": [{"text": "chamada"}]}

        configuracao = {**Chat.PADROES_CONFIG, "n_ctx": 128, "max_tokens": 20}
        with patch.object(Chat, "config", configuracao), \
             patch.object(Chat.MCP, "extrair_chamada", return_value=("calcular", {})), \
             patch.object(Chat.MCP, "chamar_ferramenta", return_value={"content": [{"text": "x" * 300}]}):
            with self.assertRaisesRegex(ValueError, "janela de contexto"):
                Chat.gerar_resposta(modelo, "Usuário: oi\nAssistente:")
        self.assertEqual(len(chamadas), 1)

    def test_stop_personalizado_chega_ao_backend(self):
        modelo = ModeloChat()
        with patch.object(Chat, "config", {**Chat.PADROES_CONFIG, "stop": ["FIM"]}):
            Chat._gerar_chat(modelo, [{"role": "user", "content": "oi"}])
        self.assertEqual(modelo.chamadas[0]["stop"], ["FIM"])


class PacoteEDiagnosticoTests(unittest.TestCase):
    def test_instalador_linux_rejeita_cuda_sem_indice(self):
        instalador = Path(__file__).resolve().parents[1] / "install_linux.sh"
        resultado = subprocess.run(["bash", str(instalador), "--backend", "cuda", "--cuda-version", "cu126"],
                                   capture_output=True, text=True)
        self.assertEqual(resultado.returncode, 2)
        self.assertIn("Versão CUDA inválida", resultado.stderr)

    def test_zip_contem_pasta_models_sem_gguf(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / "pacote.zip"
            empacotar.criar_pacote(destino)
            with zipfile.ZipFile(destino) as pacote:
                nomes = pacote.namelist()
        self.assertIn("Dragonic-4456-CLI/Models/README.md", nomes)
        self.assertFalse(any(nome.endswith(".gguf") for nome in nomes))

    def test_linux_usa_cpuinfo_e_fallback(self):
        with patch.object(Diagnostico.platform, "system", return_value="Linux"), \
             patch.object(Diagnostico.Path, "read_text", return_value="processor : 0\nmodel name : CPU de teste\n"):
            self.assertEqual(Diagnostico._nome_processador(), "CPU de teste")
        with patch.object(Diagnostico.platform, "system", return_value="Linux"), \
             patch.object(Diagnostico.Path, "read_text", side_effect=OSError), \
             patch.object(Diagnostico.platform, "processor", return_value=""), \
             patch.object(Diagnostico.platform, "machine", return_value="x86_64"):
            self.assertEqual(Diagnostico._nome_processador(), "x86_64")


if __name__ == "__main__":
    unittest.main()
