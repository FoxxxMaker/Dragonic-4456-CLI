# Dragonic V4.1.0 Beta — Diagnóstico Windows 11 x64

**Data:** 23/12/2026  
**Escopo:** Python 3.12, Windows 11 x64, suíte completa e P0.2-B1-R1  
**Política:** diagnóstico somente de leitura; nenhum código, configuração, modelo ou registro foi alterado.

## Parecer executivo

As 24 ocorrências informadas são explicadas por duas causas principais:

| Grupo | Ocorrências | Causa-raiz |
|---|---:|---|
| Backend nativo | 20 erros + 3 falhas | `llama_cpp` é importado por caminhos que os mocks não interceptam. O carregamento real de `llama.dll` também falha por dependência ausente. |
| Codificação Windows | 1 falha | Um fixture é escrito com a codificação padrão do Windows e lido como UTF-8 explícito. |

O arquivo `llama.dll` existe no ambiente, mas o Windows não consegue resolver seu carregamento: o traceback informa “or one of its dependencies”. As DLLs `MSVCP140.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` e `VCOMP140.dll` não estão em `System32` nem no `.venv`. Isso torna a família Visual C++ a hipótese dominante, mas não prova qual dependência exata falhou; outra dependência transitiva ou incompatibilidade de ABI ainda é possível.

O subconjunto P0.2-B1-R1 passou isoladamente: **34 testes, OK, 1 skip**. Esse resultado é esperado: B1 é simulação e não carrega o backend nativo nem instala o Redistributable.

## Reprodução local

Foi usado o Python do `.venv`, que contém `llama-cpp-python 0.3.36`, `prompt_toolkit 3.0.53`, `Jinja2 3.1.6` e `numpy 2.5.5`.

Com UTF-8 explícito no processo:

```text
Ran 255 tests in 7.301s
FAILED (failures=3, errors=20, skipped=6)
```

Sem UTF-8 explícito, com a saída redirecionada pelo PowerShell:

```text
Ran 255 tests in 8.074s
FAILED (failures=4, errors=28, skipped=6)
```

Os oito erros adicionais são `UnicodeEncodeError` em caminhos que exibem painéis Unicode (`╔═║╝`) enquanto `stdout` está em `cp1252`. Eles são um efeito do modo de captura/terminal, não uma nova causa do conjunto de 24 ocorrências informado. A contagem de skips desta cópia é seis: quatro testes exclusivos de Linux, o fixture de link simbólico indisponível e um teste adicional do instalador Linux.

Comandos executados, todos sem instalação ou rede:

- `\.venv\Scripts\python.exe -m unittest discover -s tests -p test_msvc_assisted.py -v`: 34 OK, 1 skip.
- `\.venv\Scripts\python.exe -m unittest discover -s tests -p test*.py -v`, com `PYTHONUTF8=1`: 255 testes, 3 falhas, 20 erros, 6 skips.
- A mesma suíte sem `PYTHONUTF8`: 255 testes, 4 falhas, 28 erros, 6 skips.
- Import diagnóstico direto de `llama_cpp`: falhou em `ctypes.CDLL`, embora `llama.dll` exista e tenha 3.385.856 bytes.
- Verificação somente de leitura de `System32` e do `.venv`: os quatro runtimes VC++ esperados não foram encontrados.
- Busca estática por imports, leitura/escrita de arquivos e referências a UTF-8, BOM, code page e DLLs.

O Python do sistema, fora do `.venv`, não foi usado como resultado da suíte: faltava `prompt_toolkit`, causando 12 erros de importação e somente 151 testes coletados. Isso demonstra um ambiente incompleto, não uma falha adicional do produto.

## Causa 1 — falha do backend nativo

### Evidência comprovada

- `llama-cpp-python==0.3.36` está instalado.
- `.venv\Lib\site-packages\llama_cpp\lib\llama.dll` existe.
- `import llama_cpp` falha ao abrir essa DLL com `FileNotFoundError` do loader, seguido de `RuntimeError`, explicitamente dizendo que a DLL ou uma dependência não foi encontrada.
- As quatro DLLs VC++ procuradas em `C:\WINDOWS\System32` não existem nesta máquina.
- Não há cópias dessas quatro DLLs no ambiente virtual.
- A documentação histórica em `docs/Windows11-Validation.md` registra que a wheel Windows importa `MSVCP140.dll`, `VCRUNTIME140.dll`, `VCRUNTIME140_1.dll` e `VCOMP140.dll`, e que o backend continuou falhando após um download que não instalou o runtime.

Portanto, baixar/verificar o Redistributable não resolveria este ambiente; a instalação real não foi feita, conforme a restrição solicitada.

### Imports indiretos que escapam dos mocks

1. `Model_Loader.load_model()` faz `from llama_cpp import Llama` dentro da função (`Model_Loader.py:76`). Os testes usam `patch('llama_cpp.Llama')` em `tests/test_confirmation_and_context.py:20,28,35,40,48` e em `tests/test_windows_paths.py:128`. Para resolver o alvo textual do `patch`, o Python precisa importar `llama_cpp` antes de instalar o mock; a DLL falha antes do mock existir.
2. `Model_Loader.create_formatter()` faz `from llama_cpp.llama_chat_format import Jinja2ChatFormatter` (`Model_Loader.py:45`). Esse import também inicializa `llama_cpp.__init__` e carrega a DLL.
3. `Chat._count_message_tokens()` chama `create_formatter()` quando o modelo tem metadata GGUF, mas ainda não possui `_dragonic_formatter` (`Chat.py:311-325`). Assim, modelos fake que fornecem `metadata['tokenizer.chat_template']` ainda dependem do pacote nativo.
4. `Chat._fit_chat_context()` usa `_count_message_tokens()` antes da inferência (`Chat.py:328-335`). A falha nativa é convertida em `ValueError`; `Chat.chat()` captura esse erro e continua o loop (`Chat.py:539-558`). Isso explica erros secundários como `model.calls[0]` vazio e falhas que esperavam “context window”.
5. `Diagnostics.py` não importa `llama_cpp` no topo. O código nativo está em `_NATIVE_PROBE` e é executado em processo filho (`Diagnostics.py:260-280`), portanto não é a origem dos 20 erros unitários; ele é o teste apropriado para revelar a falha real do runtime.

### Distribuição das 20 falhas de teste

- **8 ocorrências** em `test_confirmation_and_context.py`: o alvo `patch('llama_cpp.Llama')` importa a biblioteca real antes do mock; quatro são subcasos de confirmação negativa.
- **6 ocorrências** em `test_resources_and_templates.py`: `configure_template()` e `_count_message_tokens()` alcançam `Jinja2ChatFormatter` sem substituir `create_formatter()`.
- **2 ocorrências** em `test_beta_readiness.py`: uma falha direta na contagem/formatação e uma falha de chat que acaba com `model.messages` vazio porque o erro foi tratado dentro do loop.
- **2 ocorrências** em `test_confirmation_and_context.py` de contexto: o chat não registra chamadas porque a preparação do contexto aborta antes da inferência.
- **1 ocorrência** em `test_technical_review.py`: a contagem de prompt GGUF tenta importar a formatter nativa.
- **1 ocorrência** em `test_windows_paths.py`: o mock textual de `llama_cpp.Llama` falha durante a resolução do alvo.

As três falhas funcionais restantes na execução UTF-8 são efeitos do mesmo acoplamento:

- `test_context_overflow_without_history_allows_new_question`: a mensagem não contém “context window” porque a contagem aborta antes da verificação de limite.
- `test_oversized_mcp_result_prevents_second_inference`: recebe a mensagem de falha da DLL em vez de “context window”.
- `test_revalidates_mcp_and_preserves_backup_turns`: nenhuma inferência é registrada (`model.calls == 0`) porque o chat captura o `ValueError` nativo e continua.

Essas três falhas não comprovam um defeito independente na lógica de contexto; primeiro é necessário remover a dependência nativa indevida dos fixtures.

## Causa 2 — codificação e UTF-8 no Windows

No modo padrão observado do Python 3.12:

```text
utf8_mode = 0
preferred encoding = cp1252
stdout/stderr = cp1252
filesystem encoding = utf-8
```

O código de produção lê templates com `encoding="utf-8-sig"` (`Model_Loader.py:62`), o que é correto para aceitar UTF-8 com ou sem BOM. Porém, `tests/test_resources_and_templates.py:52,78,84` usa `Path.write_text()` sem `encoding`. Em Windows/Python 3.12, um fixture que contém `á` pode ser gravado em `cp1252`; a leitura posterior como UTF-8 produz `UnicodeDecodeError` antes de chegar ao `ValueError` esperado. Essa é a quarta falha da execução padrão e desaparece quando `PYTHONUTF8=1` é definido.

Há também um segundo problema de terminal, que explica os oito erros extras fora das 24 ocorrências informadas. `Interface_CLI.py:19-34` sempre escreve bordas com caracteres Unicode. `Main.py:35-36` reconfigura `stdout` para UTF-8 apenas quando é executado como script e a saída não é TTY. Em testes que importam `Main` e capturam a saída diretamente, essa reconfiguração não ocorre; `cp1252` não codifica os caracteres de desenho de caixa. O comportamento de não executar `cls` quando `stdout` não é TTY já está coberto e passou.

A leitura da configuração principal já usa `utf-8-sig` (`Chat.py:145`) e a gravação usa UTF-8 (`Chat.py:162`). O risco restante é a consistência dos fixtures e de alguns `read_text()`/`write_text()` de teste que deixam a codificação implícita.

## Testes que dependem indevidamente de bibliotecas nativas

Os seguintes testes são unitários de confirmação, template, contexto, caminho ou persistência, mas dependem hoje do carregamento de `llama.dll`:

- `tests/test_confirmation_and_context.py`: cinco métodos com `patch('llama_cpp.Llama')` e os dois métodos de contexto que chamam o formatter implicitamente.
- `tests/test_resources_and_templates.py`: testes de template externo/integrado, tokenização, rendering, contagem de ferramentas e fechamento após erro.
- `tests/test_beta_readiness.py`: chat com metadata GGUF e fluxo de follow-up MCP.
- `tests/test_technical_review.py`: contagem de prompt GGUF e os dois testes de revalidação/limite de contexto.
- `tests/test_windows_paths.py`: preservação de caminho Unicode no backend.

O teste de caminho Unicode deve validar que a string chega intacta ao ponto de injeção do loader, não carregar a DLL. O teste nativo real deve permanecer separado, em processo próprio, com uma fixture Windows explicitamente marcada como integração.

## Comparação com a base anterior

Não foi possível criar a cópia Git isolada solicitada: o diretório entregue não contém `.git`, o diretório pai contém apenas esta cópia e não foi fornecido um arquivo/ZIP da base anterior. Nenhuma branch, master ou histórico foi acessado ou modificado.

A comparação documental disponível em `docs/Windows11-Validation.md` registra:

- base histórica `60908a3`, com 109 testes originais;
- suíte final histórica com 121 testes, incluindo 12 novos, aprovada em Linux;
- melhorias anteriores para `utf-8-sig`, saída Unicode redirecionada, caminhos Unicode e separação do diagnóstico nativo;
- a wheel Windows 0.3.36 e a falha de inicialização por `llama.dll`/dependência após download sem instalação;
- P0.2-B1 como simulação-only, sem instalação real.

O salto para 255 testes é uma expansão posterior da suíte. O resultado atual é consistente com a documentação histórica: os testes simulados passam, enquanto o runtime nativo Windows ainda requer uma validação real independente.

## Hipóteses não comprovadas

- A dependência ausente mais provável é o runtime Visual C++ x64, devido à ausência das quatro DLLs em `System32` e ao inventário histórico da wheel. Não foi possível atribuir a falha a uma DLL específica sem rastreamento do loader/inspeção PE adicional.
- Uma incompatibilidade de arquitetura, política de busca de DLL ou outra dependência transitiva ainda pode produzir a mesma mensagem genérica. O traceback sozinho não diferencia esses casos.
- A falha lógica de contexto pode conter defeitos próprios, mas não é diagnosticável enquanto `_count_message_tokens()` puder abortar por import nativo nos modelos fake.

## Recomendações para aprovação posterior

1. Criar uma seam de injeção para `Llama` e para o formatter; os testes devem substituir essa seam ou `sys.modules`, nunca resolver `patch('llama_cpp.Llama')` em uma máquina sem backend carregável.
2. Fazer os testes de template/contexto fornecerem um formatter fake ou patcharem `Model_Loader.create_formatter()`, mantendo apenas um teste de integração que importa `llama_cpp`.
3. Tornar explícito `encoding="utf-8"` nos fixtures e leituras de teste que contêm Unicode; executar a suíte Windows em UTF-8 e manter um teste específico para saída redirecionada.
4. Manter a validação nativa em processo isolado, registrando a DLL faltante e a arquitetura, sem converter “arquivo presente” em “backend funcional”.
5. Quando uma base anterior real for disponibilizada, repetir a comparação em diretório isolado e registrar a diferença de coleta por arquivo, sem tocar na branch de desenvolvimento.
6. Não instalar Redistributable, não copiar DLL avulsa, não alterar Registro e não iniciar P0.2-B2 nesta etapa.

## Integridade e limites

Não foram modificados arquivos de código, configuração, modelos, histórico, Registro, branch, master ou dependências. Os únicos artefatos gerados foram logs temporários em `%TEMP%` pelas execuções da suíte; os testes usaram diretórios temporários próprios. Nenhuma instalação, download, execução do Redistributable, commit, merge, push ou release foi realizado.

