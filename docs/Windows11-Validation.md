# Dragonic-4456-CLI — Auditoria de compatibilidade Windows 11

**Versão:** V4.0.0 BETA (rótulo preservado)
**Data:** 22/12/2026
**Base auditada:** `60908a3` (master do repositório público)
**Candidato local:** `0724bd9`, branch `fix/windows11-gguf-compat`
**Ambientes de validação:** Linux x86-64, CPython 3.12.16 e 3.13.18 (auditoria automatizada); Windows 11 x86-64, Python 3.12, Qwen 3.5 2B Q5_K_S (testes manuais relatados pelo mantenedor em 22/12/2026). A sessão da auditoria não teve acesso direto à máquina Windows. Esta atualização documenta a evidência recebida, sem afirmar que os testes manuais foram executados pela auditora.

## 1. Auditoria inicial

Antes de editar, clonei o repositório em um diretório separado, confirmei o commit e o estado limpo do Git e criei uma branch local. Os arquivos reais do repositório são:

| Arquivo | Responsabilidade e estado |
|---|---|
| `Main.py` | Menu, configuração, descoberta e seleção, fluxo de carregamento; existente. |
| `Carregar_Modelo.py` | Nome antigo, **não existe** nesta base; substituído por `Model_Loader.py` (dependência nativa, GGUF e template). |
| `Chat_Historico.py` | Nome antigo, **não existe** nesta base; substituído por `Chat_History.py` (turnos, contexto e estrutura de mensagens). |
| `Chat.py` | Configuração, perfis, prompts, histórico, geração, MCP e backups. |
| `Interface_CLI.py` | Menus, mensagens, painéis e limpeza de terminal. |
| `Config.json` | Defaults e persistência JSON; não havia chave para pasta do modelo nem para último GGUF. |
| `requirements.txt` | Pins por plataforma: llama-cpp-python 0.3.36 Windows / 0.3.38 Linux, demais dependências fixas. |
| `install_windows.ps1` | Seleção Python/backend, venv, pip e teste de importação. |
| `tests/windows_clean_install.ps1` | Teste de distribuição ZIP; não exercitava seleção, sessão e recarga real de GGUF. |
| `tests/` | 109 testes existentes de perfis, histórico, i18n, recursos, templates, logging, MCP e regressões, além dos scripts de instalação. |
| `Diagnostics.py` / `Check_Size.py` | Diagnóstico de RAM, VRAM, drivers, dependências e validação preliminar. |
| `package_project.py` | ZIP reproduzível, sem modelos, dados pessoais ou ambientes virtuais. |

## 2. Problemas, causas e evidências

| Problema | Causa / situação | Correção |
|---|---|---|
| Não era possível selecionar uma pasta diferente na interface | Confirmado: `Main.load_model` usava a pasta fixa Models por padrão. | Pasta configurável, suporte a caminhos absolutos e relativos e persistência. |
| Recarregar após reiniciar exigia nova seleção | Confirmado: não existia campo de último caminho. | Salvar somente após carregamento bem-sucedido e permitir ENTER quando o modelo ainda estiver na lista. |
| Modelo desaparecido, pasta inacessível ou falha de stat podia encerrar a CLI | Confirmado: seleção e `check_size` ocorriam antes do try/except. | Toda a seleção e carga agora ficam dentro do tratamento; mensagem completa e log. |
| Extensão GGUF maiúscula e diretório com sufixo .gguf | Confirmado: glob anterior não garantia arquivo real ou tratamento uniforme de caixa. | `Path.iterdir`, `is_file` e sufixo case-insensitive. |
| Configuração escrita por ferramentas Windows com BOM UTF-8 | Confirmado: leitura antiga usava utf-8 sem BOM. | Ler utf-8-sig, continuar escrevendo UTF-8. Configuração existente conserva as chaves válidas e recebe defaults ausentes. |
| Texto Unicode em terminal redirecionado e CLS | Risco provável em Windows: página de código legada e limpeza em pipe. | Saída UTF-8 quando redirecionada em Windows; não limpar console sem TTY. |
| DLL nativa indisponível / backend errado | O instalador misturava índices; somente importação não equivalia à inicialização. | Wheel nativa pinada pelo índice do backend escolhido, depois dependências PyPI pinadas; diagnóstico de runtime e init/free. |
| Falha de lib nativa ao consultar GPU e saída de driver indecodificável | Possível: imports/driver externos podem lançar OSError/RuntimeError/UnicodeError. | Tratamento defensivo no detector sem alterar a inferência. |
| Modelo retomado por backup podia manter recursos abertos | Confirmado: caminho de retomada não chamava close explicitamente. | Bloco finally de fechamento equivalente ao chat novo. |
| Teste Windows dependia de Bash | Confirmado: três testes específicos do instalador Linux eram coletados também no Windows. | Skip explícito apenas no Windows; continuam executados no Linux. |

**Causa do caso Che Hu:** as limitações da aplicação relativas à pasta fixa e persistência foram confirmadas e sanadas. Não há evidência suficiente para atribuir a falha do beta tester especificamente aos acentos no backend Windows. O wrapper Python da wheel Windows converte o caminho para UTF-8. A análise estática de DLLs encontrou importações de APIs wide-character (`MultiByteToWideChar`, `_wfopen`, `CreateFileW`). Isso era apenas indício na auditoria inicial; a validação manual posterior confirmou o funcionamento nos três caminhos específicos testados, mas não confirmou a causa original da falha. Nenhuma cópia para destino ASCII, alteração de code page do sistema ou download avulso de DLL foi introduzido.

### Visual C++ / DLLs

Consegui baixar do índice oficial do projeto llama-cpp-python a wheel CPU `llama_cpp_python-0.3.36-py3-none-win_amd64.whl`. A inspeção estática de PE com objdump identificou `MSVCP140.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` e `VCOMP140.dll` entre as importações. O hash SHA-256 observado da wheel foi `ae5e88a2cf464e5a2dde7c8898c2d5c71cc24d03cac6396bf7509456bde0b9fb`. Os pins binários das outras dependências também foram baixáveis para win_amd64 em 3.12 e 3.13. Download **não equivale** à instalação ou execução da ABI no Windows. Na validação manual posterior, a instalação inicialmente falhou por dependências nativas Visual C++; após instalar o Microsoft Visual C++ Redistributable x64 oficial, o mantenedor confirmou instalação e inferência bem-sucedidas. A DLL específica e o traceback inicial não foram fornecidos.

O instalador imprime um diagnóstico de presença do runtime em System32 sem procurar DLLs arbitrárias no diretório atual. A presença em System32 é informativa, porque uma distribuição legítima pode fornecer runtime app-local. Se o teste nativo falhar, siga o [Visual C++ Redistributable x64 oficial](https://learn.microsoft.com/pt-br/cpp/windows/latest-supported-vc-redist) e registre o traceback; não instale DLLs de sites desconhecidos. Fonte do backend: [abetlen/llama-cpp-python](https://github.com/abetlen/llama-cpp-python).

## 3. Arquivos modificados

- `Main.py`: resolver/selecionar caminhos, persistência, tratamento de erros e encerramento.
- `Chat.py`, `Config.json`, `package_project.py`: dois campos novos com defaults compatíveis, leitura de BOM e distribuição sem caminho pessoal.
- `Interface_CLI.py`, `Check_Size.py`: comportamento de terminal redirecionado.
- `Model_Loader.py`, `Diagnostics.py`: detecção defensiva, diagnóstico da família MSVC.
- `install_windows.ps1`: seleção x64 e Python 3.12/3.13, fallback do launcher, venv, origem da wheel, pip check, teste real da inicialização nativa, importação da CLI, opção -Launch.
- `tests/windows_clean_install.ps1`: seleção de Python, diretório correto para unittest, startup/exit e teste opcional com GGUF real.
- `tests/test_windows_paths.py` (novo): regressão unitária de caminhos/configuração, exceções, permissão, Unicode, DLLs e terminal.
- `tests/gguf_path_smoke.py` (novo): inferência CPU real em processos independentes, usando uma cópia do mesmo GGUF, com seleção, chat, encerramento e recarga.
- `tests/test_main.py`, `tests/test_ai_profiles.py`: isolam persistência dos mocks para não escrever Config.json.
- `tests/test_beta_readiness.py`, `tests/test_technical_review.py`: skip específico para Bash no Windows.
- `locales/pt_BR/LC_MESSAGES/dragonic.po`, `dragonic.mo`: novas mensagens traduzidas.
- `docs/Configuration.md`, `docs/Installation.md`, `docs/Models.md`: instruções atualizadas.

`requirements.txt`, `install_linux.sh`, `Chat_History.py`, templates, perfis e módulos MCP mantiveram a implementação original.

## 4. Resultados de validação

| Verificação | Resultado | Evidência |
|---|---|---|
| Baseline Linux Python 3.12 | PASSOU | 109 testes do commit original. |
| Suíte final Linux Python 3.12 | PASSOU | 121 testes, incluindo 12 novos; mocks identificados no código. |
| Instalação limpa Linux 3.12 e 3.13 | PASSOU (121 testes por versão) | ZIP isolado, venv, pip check, init/free, compileall, testes, diagnóstico e entrada/saída da CLI. |
| Caminhos no nível Python (Linux, backend mockado) | PASSOU | Seleção, Unicode, espaços, maiúsculas, diretórios, persistência, permissões/erros e menu. |
| Arquivo inexistente, permissão negada e falha do loader | PASSOU | Arquivo inexistente real e falhas por mock; estado anterior preservado. |
| Baixar wheels Windows CPU (3.12/3.13) | PASSOU | Download cross-platform; sem execução Windows. |
| Runtime MSVC/DLL Windows real (3.12) | FALHOU inicialmente; PASSOU após correção | Relato do mantenedor: instalador funcionou após instalar o Visual C++ Redistributable x64 oficial. |
| Instalação manual Windows 11 (3.12) | PASSOU após correção | Relato do mantenedor; detalhes do comando e logs não fornecidos. |
| Script automatizado de instalação limpa Windows 11 (3.12/3.13) | NÃO EXECUTADO | Não foi confirmado o uso de tests/windows_clean_install.ps1 nem a execução da suíte no Windows. |
| Casos de GGUF do Che Hu no Windows (3.12) | PASSOU | 15/15 verificações manuais relatadas pelo mantenedor com Qwen 3.5 2B Q5_K_S. |
| Fluxo interativo da CLI Windows | PASSOU no fluxo relatado | Descoberta, carga, inferência, persistência e recarga; testes específicos de Prompt Toolkit e terminais não documentados. |
| GPU/Vulkan/CUDA, UNC, caminhos >260 caracteres | NÃO EXECUTADO | Fora do primeiro teste CPU / não validados. |
| Patch aplicável e integridade do ZIP | PASSOU | git apply --check na base original; ZIP verificado sem GGUF, venv ou backups. |

### Validação manual real no Windows 11 (mantenedor, 22/12/2026)

**Ambiente:** Windows 11 x86-64; Python 3.12; modelo Qwen 3.5 2B Q5_K_S.

| Verificação | Models | Meus Modelos | Meus Modelos São Paulo |
|---|---|---|---|
| Descoberta/listagem | PASSOU | PASSOU | PASSOU |
| Carregamento GGUF | PASSOU | PASSOU | PASSOU |
| Inferência com prompt curto | PASSOU | PASSOU | PASSOU |
| Persistência do caminho após reiniciar | PASSOU | PASSOU | PASSOU |
| Recarregamento do modelo | PASSOU | PASSOU | PASSOU |

**Total: 15/15 PASSOU.** O resultado é de execução manual real informada pelo mantenedor; não é um teste simulado nem uma execução independente pela auditora. Não foram informados os logs completos, versão patch do Python, SHA-256 do modelo, backend específico ou se o roteiro automatizado de instalação limpa foi usado. A dependência MSVC foi corrigida com o redistributable x64 oficial; a falha inicial é mantida no registro. A causa específica da falha anterior do beta tester não foi isolada.

### Inferência real no Linux (não é mock de modelo)

Modelo: [ggml-org-dev/stories15M Q4_0](https://huggingface.co/ggml-org-dev/stories15M), fixture de teste do llama.cpp, SHA-256 `66967fbece6dbe97886593fdbb73589584927e29119ec31f08090732d1861739`. CPU, Python 3.12.16, llama-cpp-python 0.3.38, contexto 512, saída 16 tokens, duas threads. O script faz cópias idênticas, injeta somente a entrada do terminal e suprime a animação cosmética. Usa as funções reais de seleção, checagem de recursos, carregamento, geração pelo chat, fechamento e recarga. O conteúdo gerado não é avaliado por qualidade; o objetivo é verificar resposta não vazia e o ciclo de vida do modelo.

| Pasta | Carga e resposta | Reinício/recarga | Windows 11 |
|---|---|---|---|
| Models | PASSOU | PASSOU | PASSOU (manual 3.12) |
| Meus Modelos | PASSOU | PASSOU | PASSOU (manual 3.12) |
| Meus Modelos São Paulo | PASSOU | PASSOU | PASSOU (manual 3.12) |
| 模型 (arquivo modelo São.gguf) | PASSOU | PASSOU | NÃO EXECUTADO |

Oito cargas reais, em oito processos independentes; pasta absoluta e relativa alternadas e CWD fora do projeto. A CLI real também foi iniciada e encerrada nos testes separados de instalação limpa. O script de inferência não simula teclado físico ou Prompt Toolkit.

## 5. Como reproduzir os testes no Windows 11

Use primeiro uma **cópia separada e gravável** do ZIP (pode extrair em uma pasta de teste no Desktop). Não sobrescreva sua instalação atual. Use um modelo GGUF compacto de arquivo único, de fonte confiável, com RAM suficiente. O ZIP não inclui pesos nem um ambiente virtual.

1. Instale Python x86-64 3.12 e 3.13 de [python.org](https://www.python.org/downloads/windows/), caso estejam ausentes. Se necessário, instale o runtime Microsoft x64 oficial. Não é preciso iniciar o PowerShell como administrador.
2. Abra o PowerShell na pasta extraída que contém `Main.py`.
3. Execute o teste limpo isolado (substitua o caminho abaixo pelo caminho do **seu** GGUF):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\windows_clean_install.ps1 -PythonVersion 3.12 -GGUF "C:\Modelos\pequeno.gguf"
powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\windows_clean_install.ps1 -PythonVersion 3.13 -GGUF "C:\Modelos\pequeno.gguf"
```

O uso de Bypass aqui é limitado ao novo processo, não muda permanentemente a política do Windows. O script preserva seus artefatos temporários de diagnóstico. Se não passar -GGUF, o script não testa inferência.

4. Teste manual interativo em outra cópia de validação:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -Launch
```

- Mantenha GPU layers em 0 e contexto moderado. Copie o mesmo GGUF para `Models`, `Meus Modelos` e `Meus Modelos São Paulo` dentro do projeto de teste; não mova nem apague seus modelos originais.
- Menu principal → [2] System settings → [4] Model and performance → [4] Models folder. Informe o caminho da pasta; use caminho relativo em uma rodada e absoluto (pode ser copiado do Explorer, com aspas) em outra.
- Volte ao menu e escolha [1] Start local chat. Selecione o GGUF, envie um prompt curto, verifique a resposta, digite /exit e encerre com [5].
- Reinicie com `.\.venv\Scripts\python.exe Main.py`; para testar a partir de outra pasta, use os caminhos absolutos do Python da venv e de Main.py. Confirme que a pasta e o último caminho continuam corretos em Config.json e que ENTER recarrega o modelo.
- Repita com o nome acentuado, caminho Unicode, idioma PT/EN, backup e retomada. Registre PASSOU, FALHOU, NÃO EXECUTADO ou BLOQUEADO por combinação.
- Para falhas de arquivo inexistente, use apenas uma cópia de teste renomeada entre sessões. Para permissão, use um diretório descartável de teste com ACL de leitura negada ao usuário de teste, não altere permissões de seus modelos pessoais.
- Durante erro nativo, copie o traceback e gere um relatório:

```powershell
.\.venv\Scripts\python.exe Diagnostics.py --output diagnostics.json
```

Não compartilhe histórico ou caminho pessoal sem revisão. Não basta que a biblioteca seja importada: é necessário obter uma resposta real e recarregar o GGUF.

### Aplicar somente a alteração ao checkout de desenvolvimento

O patch inclui o binário compilado do catálogo de traduções. Para revisar sem aplicar:

```powershell
git status --short --branch
git apply --stat C:\caminho\Dragonic-Windows11-compat.patch
git apply --check C:\caminho\Dragonic-Windows11-compat.patch
```

Aplique somente a uma branch de trabalho limpa, baseada em `60908a3` ou após revisar conflitos com alterações mais recentes. Não substitua configurações pessoais pelo Config.json de distribuição. Se git apply --check falhar, preserve as alterações existentes e faça resolução manual.

## 6. Riscos de regressão e limitações

- Não alterei o instalador Linux, os pins, a arquitetura do carregador, o formato do histórico ou a implementação MCP. A suíte existente, instalação limpa e inferência real dão suporte à preservação do funcionamento Linux CPU; não provam todas as distribuições, GPUs e modelos.
- Salvamento de último caminho depende de permissão para escrever Config.json; se negada, a carga permanece utilizável, mas o caminho anterior permanece persistido. Caminhos absolutos específicos de uma máquina não se tornam portáveis para outro SO automaticamente.
- Windows 11 x86-64/Python 3.12 passou no cenário manual informado; ainda pendentes: Python 3.13 Windows, instalação limpa automatizada e suíte Windows, permissões NTFS, caminhos absolutos/relativos explicitamente diferenciados, Unicode além do acento testado, comportamento específico de Prompt Toolkit/terminais, GPU, modelos grandes, redes UNC e paths longos. Não se garante ausência de crash do backend nativo ou OOM.
- O smoke GGUF usa um modelo de teste pequeno, não certifica a qualidade de modelos de produção.
- O primeiro teste Linux 3.13 com o Python do sistema falhou por ausência de ensurepip/venv; foi contornado usando CPython 3.13.18 isolado, sem modificar o Python do sistema. Isso é uma limitação do ambiente inicial, não uma aprovação daquele interpretador.

## 7. Parecer

**Compatibilidade funcional demonstrada nos cenários manuais informados em Windows 11 x86-64 com Python 3.12 e Qwen 3.5 2B Q5_K_S: 15/15. Pronto para revisão da branch e ampliação da validação. Não equivale a certificação geral de Windows, Python 3.13 ou GPU, nem a aprovação de release.**

O commit de código original foi preservado localmente. A segunda alteração é exclusivamente documental. O alvo autorizado para publicação é somente a branch fix/windows11-gguf-compat; não há autorização para merge na master, tags ou release.

## 8. Revisão para publicação

O diff de código contém 21 arquivos de código, configuração de distribuição, testes, documentação e tradução. O único binário modificado é o catálogo gettext compilado `dragonic.mo`; não é um modelo, DLL ou executável. `Config.json` contém defaults, com `models_directory: "Models"` e `last_model_path: ""`. Nenhum modelo GGUF, ambiente virtual, histórico, log, arquivo pessoal ou credencial foi identificado entre os arquivos rastreados e as mudanças revisadas. Esta revisão é do conteúdo a publicar, não uma auditoria completa de toda a história do repositório.


## 9. Validação real P0.2-A-R2 — Dragonic V4.1.0 Beta

**Data:** 22/12/2026 (horário de Brasília). **Branch de desenvolvimento:** `feature/v4.1.0-windows-dependencies`. **Base:** `85cc0e98789e8805171347637ee83ddaf2dd3b95`. Esta seção é uma evidência adicional da V4.1.0 Beta, distinta da auditoria histórica V4.0.0 acima; não altera o resultado de 15/15 daquela versão. O teste foi realizado e informado pelo mantenedor em Windows 11 x64 com Python 3.12, usando o ZIP candidato P0.2-A-R2 (sem commit R2 na ocasião). Não foi repetido diretamente pela revisora.

### Falha anterior e correção

No teste P0.2-A-R1, o download autorizado terminava com `failed`, `installed: false` e `DownloadError: Windows did not confirm the selected embedded signature index.`. A comparação de `dwVerifiedSigIndex` com zero ocorria depois de WinVerifyTrust retornar zero e antes da recuperação da identidade do editor. A captura anterior não mostrou o valor bruto retornado (sentinela ou índice diferente), portanto a causa exata do comportamento do provedor na chamada R1 não foi isolada.

A R2 mantém seleção da assinatura primária (`dwIndex=0`, `WSS_VERIFY_SPECIFIC`) e solicita também a contagem (`WSS_GET_SECONDARY_SIG_COUNT`). As saídas são inicializadas com sentinelas. Um índice reportado diferente de zero é recusado. Se o índice não for reportado, somente se aceita a seleção inequívoca quando a contagem retornada de secundárias é exatamente zero e o estado de confiança único contém exatamente um signatário sem erro, não timestamp, com cadeia de certificados e identidade Microsoft verificadas. O índice não reportado continua `null`, com evidência `single_signature`. Não há retry de assinatura secundária. Em arquivos com secundárias e índice primário explicitamente confirmado, apenas a assinatura primária selecionada foi validada, não todas as secundárias. O status WinVerifyTrust deve ser zero; cadeia, revogação, editor Microsoft, hash antes/depois e fechamento/limpeza continuam exigidos.

### Resultado do reteste do mantenedor

Trecho da saída informado pelo mantenedor (sem caminhos ou dados pessoais):

```json
{
  "status": "verified",
  "bytes": 18863152,
  "sha256": "7aca0477c32519e54d888102ecf02495c8c05f83d61858a73bf75958ddc29835",
  "signature": {
    "status": "Valid",
    "type": "Authenticode",
    "publisher": "Microsoft Corporation",
    "chain_valid": true,
    "trust_policy": "WinVerifyTrust/Authenticode",
    "signature_requested_index": 0,
    "signature_index": null,
    "secondary_signature_count": 0,
    "provider_signer_count": 1,
    "signature_index_evidence": "single_signature"
  },
  "installed": false
}
```

A transcrição recebida não inclui todos os campos da saída completa (por exemplo, o thumbprint); o código continua a exigir o thumbprint válido observado do certificado. Não foi reconstruída nem inventada evidência omitida. O resultado `verified` relatado é consistente com a rota R2 de contagem explícita zero e signatário único, e resolve o problema observado naquele fluxo positivo. A ausência de índice informado na R2 é confirmada por `null`; isso não comprova retroativamente o valor bruto da R1.

A URL x64 oficial `https://aka.ms/vc14/vc_redist.x64.exe` é móvel, conforme a [documentação Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist/). O SHA-256 acima identifica os bytes observados neste teste, não é hash oficial publicado, não é pin para futuras versões e não é prova de autenticidade por si só. Não houve novo download pela revisora nesta etapa.

### Separação entre download e instalação

| Verificação | Estado |
|---|---|
| Windows 11 x64 / Python 3.12: download autorizado e Authenticode | **PASSOU** no cenário real relatado: 18.863.152 bytes, `Valid`, editor Microsoft, cadeia válida e evidência `single_signature`. |
| Instalação/execução do Redistributable | **NÃO EXECUTADO**, por design e restrição da fase. `installed: false`. |
| Inicialização do backend após esse download | **FALHOU**, conforme relatado, ao carregar `llama.dll` ou alguma dependência. Não foi identificado qual componente causou a falha; baixar/verificar não instala MSVC, e MSVC não é necessariamente a única dependência possível. |
| Limpeza da pasta temporária | O código só retorna `verified` depois de finalizar o contexto de limpeza sem erro. Sucesso relatado é consistente com isso. A ausência física do arquivo na máquina do mantenedor não foi examinada separadamente. |
| Casos negativos reais Windows: assinatura inválida/ambígua/múltipla, editor diferente, revogação, manipulação, timeout e falha de limpeza | **NÃO EXECUTADO** nesta fase; cobertos por mocks/ensaios locais de regressão, não por certificados reais. |
| Windows 10, Windows 11 Python 3.13, outros backends, instalação assistida e inferência real nesta revisão | **NÃO EXECUTADO**. |

Não se considera um único sucesso suficiente para certificar todos os cenários. Uma versão diferente do Redistributable pode ter outro hash, cadeia e multiplicidade de assinaturas. Ausência de índice com contagem desconhecida/não zero é falha fechada, não uma seleção alternativa. Os testes automatizados Linux da revisão final são independentes do teste real acima; o novo código testado no Windows permanece inalterado, e os testes adicionais exercitam casos negativos e limites da evidência. P0.2-B (instalação assistida) não foi iniciada.
