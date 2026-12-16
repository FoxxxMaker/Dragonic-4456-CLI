# Instalação do Dragonic 4456

## Windows x64 — fluxo candidato, validação pendente

O instalador abaixo está preparado para instalar wheels binários, mas não há execução real em Windows registrada nesta etapa. Não declare compatibilidade até o smoke test de máquina limpa descrito ao final passar no backend distribuído.

1. Instale **Python 3.12 de 64 bits** (também aceita 3.13; `numpy==2.5.5` exige Python 3.12+).
2. Abra o PowerShell na raiz deste projeto (pasta que contém `Main.py`).
3. Execute:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
   ```

4. Coloque seu modelo `.gguf` na pasta `Models/`.
5. Inicie:

   ```powershell
   .\.venv\Scripts\python.exe Main.py
   ```

O script usa `pip --only-binary=:all:` e o [índice de wheels de CPU do llama-cpp-python](https://abetlen.github.io/llama-cpp-python/whl/cpu). Se não houver wheel para seu Python/Windows, a instalação **falha de forma explícita**, sem tentar baixar o código e compilar com CMake/MSVC.

### GPU via Vulkan ou NVIDIA CUDA

Se o `vulkaninfo --summary` listar sua placa, instale o wheel Vulkan oficial sem compilar C++:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend Vulkan
```

Em seguida, execute o Dragonic, abra `2. Configurações do sistema`, selecione `10` e informe `-1` para tentar transferir todas as camadas do modelo para a GPU. Use `0` para voltar imediatamente ao modo CPU ou um valor positivo quando a VRAM não suportar o modelo inteiro. O programa impede a inicialização com GPU caso o wheel instalado ainda seja somente CPU.

Para NVIDIA, instale o wheel CUDA oficial. Escolha a versão CUDA que seu driver suporta; `cu124` é o padrão do instalador Windows por oferecer wheel Windows na versão 0.3.37. As opções disponíveis são `cu118`, `cu121`, `cu122`, `cu123`, `cu124`, `cu125`, `cu130` e `cu132`; a disponibilidade varia por sistema e versão:

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CUDA -CudaVersion cu124
```

Também existe o atalho abaixo: ele prioriza CUDA quando `nvidia-smi` está disponível, tenta Vulkan em seguida e mantém CPU se não detectar nenhum dos dois.

```powershell
powershell -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend Auto
```

### Solução de problemas

- **`No matching distribution found for llama-cpp-python`**: confira `python --version`, arquitetura de 64 bits e conexão com o índice. Instale Python 3.12 x64, exclua somente a pasta `.venv` e execute o instalador novamente.
- **`DLL load failed`, `ImportError` ou erro de runtime**: instale ou repare o [Microsoft Visual C++ Redistributable x64](https://aka.ms/vs/17/release/vc_redist.x64.exe) e execute o instalador novamente. Isso não equivale a instalar o compilador C++.
- **`CMake Error`, `nmake`, `cl.exe`**: normalmente indicam tentativa de instalação manual a partir do código-fonte. Use o script PowerShell e não apenas `pip install -r requirements.txt`.
- **Ambiente virtual incompatível**: remova `.venv`, nunca `Models/`, e rode o instalador novamente.
- **GPU AMD, NVIDIA ou Vulkan**: para AMD/Intel use `-Backend Vulkan`; para NVIDIA use `-Backend CUDA -CudaVersion cu124`; ou use `-Backend Auto`. O instalador exige `GPU offload: True` no backend GPU. Com as dependências atuais, CUDA requer Python 3.12; se não houver wheel, o script falha sem compilar C++.

## Linux

```bash
chmod +x install_linux.sh
./install_linux.sh
.venv/bin/python Main.py
```

CPU é o padrão. Também há opções `--backend vulkan` e `--backend cuda --cuda-version cu121`. O instalador aceita Python 3.12–3.15 e exige wheels binários compatíveis; CUDA requer Python 3.12 com estas dependências. Em Fedora 45/Python 3.15.2, o ambiente local passou em `pip check`, carregou `llama-cpp-python 0.3.38` e gerou uma resposta curta com um GGUF real em CPU. A instalação limpa e os backends GPU ainda dependem de teste nas respectivas máquinas. Se um wheel não estiver disponível, use Python 3.12 em ambiente virtual.

## Diagnóstico local

Exporte informações de sistema e versões de dependências, sem conversas, credenciais ou envio automático:

```bash
python Diagnostics.py --output diagnostics.json
```

## Empacotamento

Gere um ZIP reproduzível para distribuição com `python package_project.py`. O arquivo aparece em `dist/Dragonic-4456-CLI.zip`. A pasta `Models/` é incluída com instruções, sem modelos GGUF. Ambientes virtuais, `.git`, caches, backups e configurações locais de servidores MCP são excluídos.

## Validação do instalador Windows

Em uma máquina Windows limpa com rede e Python Launcher instalado, execute `tests/windows_clean_install.ps1` a partir de um clone ou checkout do projeto. O script empacota o código, extrai em pasta temporária, instala em `.venv` isolado e verifica dependências, compilação dos módulos, diagnóstico e testes. Também pode ser executado com `-Backend Vulkan` ou `-Backend CUDA -CudaVersion cu124` em máquinas compatíveis. Ainda não há evidência de execução Windows neste ambiente Linux; trate a compatibilidade Windows como não validada até o smoke test terminar com sucesso em cada backend declarado.

## Instalação a partir de ZIP

Baixe o ZIP do GitHub, extraia, abra um terminal na pasta extraída e siga os passos Windows ou Linux acima.
