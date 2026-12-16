# 🐉 Dragonic 4456 Console — V0.3

Dragonic 4456 é um protótipo de chat local em Python. Ele carrega modelos `.gguf` da pasta `Models/` e permite conversar com eles pelo terminal usando `llama-cpp-python`.

> Esta documentação descreve a V0.3. A V0.4 está em desenvolvimento.

## Funcionalidades

- Interface de terminal inspirada em BIOS, com menu de inicialização e status.
- Chat local com histórico em memória e backup automático da sessão em JSON.
- Configuração em `Config.json`.

## Fluxo de instalação Windows (ainda não validado)

O instalador e o smoke test estão preparados, mas este projeto ainda não declara compatibilidade com Windows. Só considere esse sistema validado depois de concluir `tests/windows_clean_install.ps1` em uma máquina Windows limpa para o backend que pretende distribuir.

Requisitos: **Windows x64 e Python 3.12 ou 3.13 de 64 bits** (recomendado Python 3.12 x64), com acesso à internet.

No PowerShell, dentro da pasta clonada ou extraída do projeto:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
```

O instalador cria `.venv`, instala a dependência nativa usando **wheels pré-compilados de CPU**, bloqueia builds C++ locais e valida o carregamento de `llama_cpp`. Não é necessário instalar Visual Studio Build Tools para compilar o pacote. Alguns computadores podem precisar do **Microsoft Visual C++ Redistributable x64** para executar as DLLs já compiladas.

Depois, coloque um modelo `.gguf` em `Models/` e execute:

```powershell
.\.venv\Scripts\python.exe Main.py
```

O modo padrão utiliza CPU. Para instalar GPU AMD/Intel/Vulkan, execute `powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend Vulkan`; para uma NVIDIA, use `powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CUDA -CudaVersion cu124`. `-Backend Auto` detecta NVIDIA primeiro e Vulkan em seguida. Depois, no console, abra `2` e ajuste `Camadas na GPU (Vulkan/CUDA)` para `-1` (todas) ou para a quantidade que couber na VRAM. Consulte [Instalação](docs/Installation.md) para diagnóstico de erros.

## Linux

O instalador cria `.venv`, valida Python 3.12–3.15 e instala o backend CPU por padrão usando wheels binários. Em Fedora 45 com Python 3.15.2, a importação e uma inferência curta em CPU foram verificadas. Se não houver wheel compatível, ele falha com uma mensagem clara em vez de compilar silenciosamente.

```bash
chmod +x install_linux.sh
./install_linux.sh
.venv/bin/python Main.py
```

Opções disponíveis: `./install_linux.sh --backend vulkan` e `./install_linux.sh --backend cuda --cuda-version cu121`. A disponibilidade de wheels depende da versão do Python, arquitetura e backend.

## Diagnóstico e pacote de distribuição

Para exportar um relatório local de sistema e dependências, execute `python Diagnostics.py --output diagnostics.json`. O relatório não inclui conversas, credenciais nem telemetria.

Ao iniciar `Main.py`, o aplicativo grava eventos e erros em `logs/dragonic.log`. O arquivo gira ao atingir 1 MB e mantém até três cópias anteriores. Se a pasta não puder ser criada, os erros aparecem no terminal. Para relatar uma falha no Beta, envie o trecho relevante do log e o diagnóstico. Revise o log antes de compartilhar: mensagens de exceção produzidas por dependências podem conter dados sensíveis. O aplicativo não registra perguntas nem respostas deliberadamente.

O log inclui inicialização e encerramento do processo, falhas de importação de dependências, medidas e falhas do benchmark e execução e falhas das ferramentas MCP locais. O encerramento é registrado também quando uma exceção termina o programa; interrupções forçadas do processo podem impedir esse registro.

Para gerar um ZIP reproduzível com código, documentação, licença, instaladores e testes, use `python package_project.py`. Ambientes, caches, modelos GGUF e backups locais são excluídos.

## Configuração

O idioma da interface pode ser alterado pela opção **6 — Language / Idioma** no menu principal. A preferência (`en_US` ou `pt_BR`) é salva automaticamente em `Config.json`, sem alterar o prompt do modelo. Consulte [traduções](locales/README.md) para contribuir com outros idiomas.

O arquivo [Config.json](Config.json) reúne:

- `system_prompt`: instruções iniciais do modelo.
- `max_tokens`: máximo de tokens por resposta.
- `n_ctx`: tamanho do contexto enviado ao modelo ao carregá-lo.
- `temperature`: variação de resposta.
- `stop`: sequências de parada.
- `echo`: se inclui o prompt na saída.
- `historico_max_mensagens`: quantidade máxima de mensagens em memória.
- `backup_chats_habilitado`: ativa ou desativa o backup ao encerrar um chat.
- `diretorio_backup_chats`: pasta local que recebe os arquivos JSON de backup.
- `n_gpu_layers`: camadas transferidas para a GPU (`0` mantém CPU; `-1` tenta transferir todas via Vulkan ou CUDA).

Os backups preservam a conversa completa, mesmo quando o limite do histórico de contexto reduz as mensagens enviadas ao modelo. Por privacidade, a pasta `backups_chats/` não é enviada ao Git.

No console BIOS, a opção `2` permite alterar e salvar essas configurações; a opção `3` mostra os chats salvos e permite retomá-los com um modelo selecionado. O benchmark é curto, usa uma pergunta fixa e informa duração e tokens por segundo.

## MCP local inicial

O chat inclui uma base MCP local, com as ferramentas `hora_atual` e `calcular`. O modelo pode solicitá-las no formato `<mcp>{"name":"calcular","arguments":{"expressao":"2+2"}}</mcp>`; o Dragonic executa a ferramenta e pede a resposta final ao modelo. Digite `/mcp` durante o chat para listar as ferramentas disponíveis.

A opção `4` do console abre a tela de MCP: nela é possível ativar/desativar o MCP local e cadastrar servidores externos por `stdio`. Os cadastros ficam em `MCP_Servers/servidores.json`; a pasta traz um README com um exemplo de comando `npx`.

## Documentação

- [Instalação](docs/Installation.md)
- [Uso](docs/Usage.md)
- [Modelos GGUF](docs/Models.md)
- [Configuração](docs/Configuration.md)
- [Roadmap](docs/roadmap.md)

## Tecnologias e licença

Python, [llama-cpp-python](https://github.com/abetlen/llama-cpp-python), Colorama. Licença [MIT](LICENSE).
