"""Cria um ZIP reproduzível com fontes, documentação e testes do Dragonic."""

import argparse
import json
import zipfile
from pathlib import Path


RAIZ = Path(__file__).resolve().parent
EXCLUIR_COMPONENTES = {
    ".git", ".venv", "venv", "env", "__pycache__", ".pytest_cache", ".mypy_cache",
    "backups_chats", "dist", "build", ".aws", ".codex", ".agents",
}
EXCLUIR_NOMES = {"servidores.json", ".env", ".env.local", "Config.local.json"}
EXCLUIR_SUFIXOS = {".gguf", ".bin", ".pyc", ".pyo", ".log", ".tmp", ".pem", ".key"}
ARQUIVOS_RAIZ = {
    "Backup_Chat.py", "Benchmark.py", "Carregar_Modelo.py", "Chat.py", "Chat_Historico.py",
    "Checar_Tamanho.py", "Config.json", "Diagnostico.py", "empacotar.py", "Interface_CLI.py",
    "LICENSE", "Main.py", "MCP_Integracoes.py", "MCP_Local.py", "README.md",
    "install_linux.sh", "install_windows.ps1", "requirements.txt", "Comandos.json"
}
CONFIG_DISTRIBUICAO = {
    "system_prompt": "System: Você é uma assistente útil, educada e inteligente. Responda em português de forma natural. Não repita frases desnecessariamente. Não gere símbolos aleatórios. Seja clara e amigável.",
    "system_prompt_erro_mcp": "Explique o erro, sua causa e solução de forma objetiva.",
    "max_tokens": 80,
    "n_ctx": 2048,
    "historico_max_mensagens": 10,
    "backup_chats_habilitado": True,
    "diretorio_backup_chats": "backups_chats",
    "temperature": 0.2,
    "stop": [],
    "echo": False,
}


def _arquivos_do_projeto():
    caminhos = []
    for caminho in RAIZ.rglob("*"):
        if not caminho.is_file():
            continue
        relativo = caminho.relative_to(RAIZ)
        if (
            (len(relativo.parts) == 1 and relativo.name in ARQUIVOS_RAIZ)
            or (relativo.parts[0] in {"docs", "tests"} and len(relativo.parts) > 1)
            or relativo.as_posix() in {"MCP_Servers/README.md", "Models/README.md", "Templates/README.md"}
        ) and _permitido(relativo):
            caminhos.append(relativo.as_posix())
    return sorted(caminhos)


def _permitido(caminho):
    if any(parte in EXCLUIR_COMPONENTES for parte in caminho.parts):
        return False
    if caminho.name in EXCLUIR_NOMES or caminho.suffix.lower() in EXCLUIR_SUFIXOS:
        return False
    if caminho.name.startswith("id_") or caminho.name.endswith((".token", ".secret")):
        return False
    return True


def criar_pacote(destino):
    destino = Path(destino)
    if not destino.is_absolute():
        destino = RAIZ / destino
    destino.parent.mkdir(parents=True, exist_ok=True)
    arquivos = _arquivos_do_projeto()
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as pacote:
        for nome in arquivos:
            entrada = zipfile.ZipInfo(f"Dragonic-4456-CLI/{nome}", date_time=(2020, 1, 1, 0, 0, 0))
            entrada.compress_type = zipfile.ZIP_DEFLATED
            entrada.external_attr = 0o100644 << 16
            conteudo = (
                json.dumps(CONFIG_DISTRIBUICAO, ensure_ascii=False, indent=2).encode("utf-8") + b"\n"
                if nome == "Config.json"
                else (RAIZ / nome).read_bytes()
            )
            pacote.writestr(entrada, conteudo)
    return destino, arquivos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="dist/Dragonic-4456-CLI.zip")
    args = parser.parse_args()
    destino, arquivos = criar_pacote(args.output)
    print(f"Pacote criado: {destino} ({len(arquivos)} arquivos)")


if __name__ == "__main__":
    main()
