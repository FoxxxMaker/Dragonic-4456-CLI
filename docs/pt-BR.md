# Dragonic 4456 CLI v4.1.0-WindowsExperimental

**BETA · Windows 10/11 x64 · CPU · Python 3.12 x64**

[Baixar a prévia](https://github.com/FoxxxMaker/Dragonic-4456-CLI/releases/tag/v4.1.0-WindowsExperimental) · [Guia do Windows](Windows-Experimental.pt-BR.md) · [English (US)](../README.md)

O Dragonic permite conversar com modelos GGUF no terminal do seu computador. Depois de instalar as dependências e baixar um modelo, você pode conversar sem internet.

> [!WARNING]
> **Computadores antigos, incluindo os com chipset Intel H61, podem apresentar problemas de compatibilidade com drivers.** Confira nos sites dos fabricantes da placa-mãe e da GPU se há drivers para o seu hardware e sua versão do Windows. Comece em modo CPU (`n_gpu_layers=0`). Se Vulkan ou CUDA falhar, teste novamente com o instalador para CPU. A compatibilidade varia de máquina para máquina.

## Instalação

### Windows 10/11 x64

1. Extraia o ZIP inteiro em uma pasta nova com permissão de escrita. Guarde uma cópia da instalação anterior e dos backups.
2. Dê dois cliques em `Instalar_Dragonic_Windows.cmd`. Ele reutiliza o Python 3.12 x64 ou pede autorização para instalar o CPython 3.12.10 assinado na sua conta. O reparo opcional do Visual C++ pode pedir permissão de administrador.
3. Coloque um modelo de chat `.gguf` confiável em `Models/`. Confira a licença e os requisitos de memória. O pacote não inclui modelos.
4. Abra `Abrir_Dragonic_Windows.cmd`. Pressione Enter e escolha **1** para selecionar um modelo ou **6** para mudar o idioma da interface.

A instalação assistida e o fluxo de elevação pelo UAC ainda precisam de validação completa no Windows. Consulte o [guia com alternativas e diagnóstico](Windows-Experimental.pt-BR.md).

### Linux x86-64

Instale Python 3.12 ou 3.13 com `venv` e pip, mantenha acesso à internet durante a instalação e deixe memória e espaço em disco suficientes para os modelos. Clone o repositório (ou extraia o ZIP da distribuição):

```bash
git clone --branch v4.1.0-WindowsExperimental https://github.com/FoxxxMaker/Dragonic-4456-CLI.git
cd Dragonic-4456-CLI
./run_linux
```

Na primeira abertura, o `run_linux` cria a `.venv` e instala as dependências para CPU. Depois, ele usa o mesmo ambiente automaticamente. Se o ZIP perder a permissão de execução, use `bash run_linux`. De outra pasta, basta executar o caminho completo do arquivo.

O instalador prioriza Python 3.13, depois 3.12. Para escolher a versão, use `PYTHON=python3.12 ./run_linux` na primeira abertura. Para usar GPU, execute `bash install_linux.sh --backend vulkan` ou `PYTHON=python3.12 bash install_linux.sh --backend cuda` antes de abrir o Dragonic.

Baixe de uma fonte confiável um modelo GGUF de chat/instruções (comece por um modelo pequeno quantizado, por exemplo Q4_K_M). Confira a licença dele e coloque o arquivo em `Models/`. Nenhum modelo é incluído no pacote.

Como ponto de partida, 8 GiB de RAM ou mais pode ser útil para modelos pequenos, mas não é um mínimo universal. A estimativa mostrada antes do carregamento não garante memória suficiente. Se houver aviso, cancele ou use um modelo/contexto menor. Não tente provocar falta de memória deliberadamente.

## Uso

Pressione Enter após a tela inicial e selecione 1 para carregar um modelo. Digite mensagens de uma única linha; digite `/` ou Tab para descobrir comandos. A entrada multilinha ainda não existe.

Durante a geração, pressione **Esc** para cancelar a resposta e continuar no mesmo chat. O Dragonic verifica a tecla antes de cada token. A pergunta cancelada e a resposta parcial ficam fora do histórico e do backup. Na escolha de modelo e nos demais submenus numerados, use **Esc** ou **0** para voltar.

| Menu | Opção |
|---|---|
| 1 | Inicializar chat local |
| 2 | Configurações e benchmark (`B`) |
| 3 | Visualizar ou retomar chats salvos |
| 4 | MCP local e cadastros de integrações |
| 5 | Desligar |
| 6 | Idioma (Português Brasil / English US) |

| Comando | Função |
|---|---|
| `/mcp` | Lista ferramentas locais |
| `/current_time` ou `/hora_atual` | Data e hora do computador diretamente |
| `/calculate 1537 * 293` ou `/calcular 1537 * 293` | Cálculo direto (450341) |
| `/benchmark` | Mede uma geração curta de até 32 tokens |
| `/chats` | Lista nomes dos backups sem chamar o modelo |
| `/exit` | Encerra o chat (salva backup se habilitado) |

Os comandos diretos de hora e cálculo não exigem inferência. O modelo pode tentar executar a ferramenta automaticamente numa pergunta natural; confirme os eventos de execução no `logs/dragonic.log`. A calculadora faz aritmética, não álgebra simbólica: use `*`, `**`, ponto decimal e `%` para resto da divisão (não porcentagem). Expoentes acima de 100 e outras expressões inválidas são rejeitados. Chamadas com JSON/argumentos malformados são tratadas como erro; pequenas variações de espaços e maiúsculas nas tags MCP são aceitas, sem ignorar argumentos inválidos. Cadastros externos MCP ainda não executam ferramentas de servidores.

## Configuração e idioma

Use o menu 2 ou edite `Config.json` com o Dragonic fechado. O menu 6 salva `language` como `en_US` ou `pt_BR`; não muda o prompt do modelo. Para respostas em português, configure separadamente `system_prompt`, por exemplo: `Você é um assistente útil. Responda em português do Brasil com clareza.`

- `n_ctx`: janela de contexto do modelo (instruções, histórico, ferramentas e resposta).
- `max_tokens`: limite de geração, menor que `n_ctx`; não representa o contexto inteiro.
- `temperature`: aleatoriedade da amostragem.
- `historico_max_mensagens`: limite de mensagens do contexto; turnos antigos podem ser removidos para caber no orçamento de tokens.
- `backup_chats_habilitado` / `diretorio_backup_chats`: backup e pasta de conversas.
- `stop`: deixe `[]` salvo necessidade de parada específica; `echo`: normalmente `false`.
- `n_gpu_layers`: mantenha `0` para CPU nesta Beta.
- `mcp_local_habilitado`: ferramentas locais e tentativa de tool calling.
- `system_prompt_erro_mcp`: instruções para explicar erros de execução reconhecidos.

Sugestão inicial: contexto 2048, saída 256, temperatura 0,2, histórico de 10 mensagens. Em máquinas adequadas, teste 4096/512. A configuração do pacote e do clone pode diferir no limite inicial de geração; ajuste o mesmo perfil para comparar benchmarks. Quanto maior o contexto, maior pode ser o uso de memória. O benchmark curto mede geração e avaliação do prompt, não inteligência.

## Modelos e templates

Em **Configurações → 7**, escolha o modelo pelo número. Use **1** para detectar o template, **2** para escolher um template pela lista numerada ou **3** para texto simples. **0** volta. Em **Modelo e desempenho → 3**, automático e texto simples definem o padrão. A escolha manual vale só para o modelo selecionado.

No chat, use `/molde` para ver o atual, `/moldes` para listar, `/molde info` para ver detalhes, `/molde definir 1` ou `/molde definir qwen3` para escolher pelo número ou ID, `/molde texto` para usar texto simples e `/molde auto` para restaurar a detecção. A troca vale no próximo turno sem recarregar os pesos. O caminho do GGUF identifica a preferência em `template_overrides`. Os perfis a preservam.

A escolha por modelo tem prioridade sobre o padrão `chat_format`. Em `auto`, o Dragonic procura o template embutido, depois `Templates/Custom/exemplo.jinja` e `Templates/exemplo.jinja` para `exemplo.gguf`. Esses arquivos aparecem como `custom:exemplo` e `local:exemplo`. Por fim, cruza metadados e nome do arquivo com o catálogo. Sem identificação segura, avisa e usa texto.

Use Jinja UTF-8 confiável de até 128 KiB. A sandbox não limita todo o consumo de CPU e RAM. Se detectar um template incompatível na escolha, no carregamento ou durante a conversa, o Dragonic avisa e salva `auto` só para aquele modelo. Ele pula os templates que falharam e usa texto simples se nenhum funcionar. Digitar um ID inválido ou indicar um arquivo inseguro mantém a preferência anterior. O backend pode rejeitar o GGUF antes de entregar os metadados. Contagem e inferência usam o mesmo formatador. A biblioteca usa MCP por texto. Templates pessoais e embutidos mantêm o fluxo de ferramentas anterior.

Consulte [variantes e limites](../Templates/README.md) e [licenças](../Templates/LICENSES.txt). Para adicionar um formato autorizado, coloque `chat_template.jinja` na pasta da família e versão. No [catálogo](../Templates/registry.json), registre ID, arquitetura, repositórios do Hugging Face com revisões, arquivo original, licença e SHA-256 do texto UTF-8 com quebras LF. Reutilize arquivos idênticos, preserve os avisos e teste com `DRAGONIC_TEST_NATIVE_FORMATTER=1 python -m unittest discover -s tests` no Linux. O ZIP confere os hashes e exclui templates pessoais.

### Modo de raciocínio (thinking)

Em **Configurações → 8**, escolha **1** para manter o padrão do template ou **2** para desativar o raciocínio nos modelos compatíveis. A preferência vale para todos os modelos. Consulte `/molde info` para conferir o formato em uso. O Dragonic aplica `enable_thinking=false` antes de gerar e contar os tokens. O texto da resposta fica intacto.

Na biblioteca, Qwen 3, Qwen 3.5, SmolLM3 e Gemma 4 aceitam a opção. Gemma 4 e Qwen 3.5 de 0.8B e 2B já vêm com o raciocínio desligado. O template do GGUF pode ter outro padrão. No SmolLM3, um `/think` explícito na instrução de sistema tem prioridade. O DeepSeek R1 Distill usa raciocínio sem esse controle. Texto simples e formatos incompatíveis mantêm o comportamento original.

## Backups, privacidade e diagnóstico

Ao terminar o chat normalmente, o Dragonic grava um JSON com as mensagens completas e o system prompt em `backups_chats/` (por padrão), independentemente da redução do histórico de inferência. O menu 3 retoma o chat com um modelo escolhido. O arquivo não guarda todos os parâmetros de geração nem a identidade do modelo original. Uma interrupção forçada pode impedir o salvamento.

O log fica em `logs/dragonic.log`; não há telemetria ou envio automático de conversas implementados. Para gerar um diagnóstico local sem conversas, use `.venv/bin/python Diagnostics.py --output diagnostics.json`. Revise arquivos antes de compartilhar: exceções, caminhos ou conversas podem conter dados pessoais.

## Limitações e testes da Beta

- Modelos podem errar, repetir texto ou inventar resultados. O MCP direto é determinístico para cálculos suportados; o texto gerado pela IA não é.
- Tool calling automático depende do modelo e do template; há apenas uma chamada de ferramenta por turno. SmolLM3 apresentou tags malformadas na revisão anterior; Phi-4 Mini executou o relógio automaticamente, confirmado no log.
- RAM/VRAM são estimativas preventivas; não garantem ausência de travamentos. Não há suporte oficial a GPU, Windows nem entrada multilinha nesta Beta.
- Tags de raciocínio, Markdown e LaTeX podem aparecer literalmente no terminal. O idioma da interface não muda o idioma do modelo. Logs, instaladores e scripts independentes permanecem essencialmente em inglês.
- A instalação em Python 3.12.16 foi validada a partir de ZIP extraído em um ambiente novo com wheels locais, passando testes, inicialização nativa, diagnóstico e encerramento pelo menu; Python 3.12 e 3.13 também passaram na matriz de instalação limpa do GitHub Actions em Ubuntu 24.04. Consulte [Beta.md](Beta.md) para o status detalhado, limites, e checklist de testes.

Execute `.venv/bin/python -m unittest discover -s tests -v` para a suíte automatizada; `PYTHON=python3.12 bash tests/linux_clean_install.sh` (e depois `python3.13`) para o teste de instalação limpa a partir do ZIP. Gere seu pacote com `.venv/bin/python package_project.py`.

Para reportar bugs, envie a versão/commit, distribuição e Python, modelo e quantização, parâmetros, passos reproduzíveis, comportamento esperado/observado e trecho do log. Remova dados pessoais antes de anexar. Não envie seus backups completos sem necessidade.

O Dragonic usa licença [MIT](../LICENSE). Os modelos baixados têm licenças próprias.
