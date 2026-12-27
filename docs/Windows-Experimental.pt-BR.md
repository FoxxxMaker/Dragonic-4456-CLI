# Dragonic 4456 CLI v4.1.0-WindowsExperimental — Guia do Windows

**BETA para Windows 10/11 x64** · [English (US)](Windows-Experimental.en-US.md) · [Baixar](https://github.com/FoxxxMaker/Dragonic-4456-CLI/releases/tag/v4.1.0-WindowsExperimental)

> [!WARNING]
> **Computadores antigos, incluindo os com chipset Intel H61, podem apresentar problemas de compatibilidade com drivers.** Confira nos sites dos fabricantes da placa-mãe e da GPU se há drivers para o seu hardware e sua versão do Windows. Comece em modo CPU (`n_gpu_layers=0`). Se Vulkan ou CUDA falhar, teste novamente com o instalador para CPU. A compatibilidade varia de máquina para máquina.

## 1. Antes de instalar

Use uma máquina de testes Intel ou AMD x64, conexão à internet e uma pasta gravável fora de Arquivos de Programas. Guarde uma cópia de `Config.json`, `Models/` e `backups_chats/` antes de atualizar. Extraia o ZIP inteiro em uma pasta nova e mantenha os arquivos juntos.

O instalador exige **Python 3.12 x64**. Primeiro, verifica a `.venv` do projeto. Para criar um ambiente novo, procura uma versão compatível pelo launcher do Python, pelo PATH e na pasta padrão do usuário. Esta versão para Windows não aceita Python 3.13.

Se faltar o Python, digite **S** para aceitar a instalação ou **N** para interromper. O script baixa o CPython 3.12.10 de python.org, verifica a assinatura da Python Software Foundation e instala na sua conta, sem alterar o PATH nem adicionar o launcher. Você também pode [instalar o Python 3.12 x64 manualmente](https://www.python.org/downloads/release/python-31210/) e tentar de novo. Se a `.venv` estiver incompleta ou incompatível, confira o conteúdo e renomeie apenas essa pasta antes de repetir a instalação.

Escolha **uma** das opções de instalação, seção 2 ou 3. Ambas instalam o backend CPU. Quando a instalação terminar com sucesso, vá para a seção 4.

## 2. Instalação sem reparo elevado

Abra o PowerShell na pasta extraída que contém `Main.py`. Para pular a oferta de download do Visual C++, execute o comando abaixo. O instalador ainda poderá perguntar se você quer instalar o Python.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -SkipMSVCDownloadOffer
```

O script cria o ambiente local `.venv`, instala versões fixas dos pacotes binários, verifica as dependências e testa a inicialização do backend. Se faltar o runtime VC++, consulte a [página da Microsoft](https://learn.microsoft.com/pt-br/cpp/windows/latest-supported-vc-redist/), instale manualmente o x64 e execute o comando novamente. Não baixe DLL avulsa, não desative antivírus e não use um instalador de origem desconhecida.

## 3. Instalação assistida pelo atalho do Windows

Somente em ambiente de teste: dê duplo clique em `Instalar_Dragonic_Windows.cmd` ou execute:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -InstallMSVCRedist
```

O script verifica o backend e, quando há indícios coerentes de runtime ausente, oferece download do endereço oficial da Microsoft e solicita confirmação. Autentica a assinatura, o editor Microsoft e a integridade do arquivo; solicita confirmação separada antes da execução elevada, revalida o arquivo e solicita UAC. Leia os avisos; recuse se o editor ou a origem forem inesperados. Em caso de reinício necessário, salve seu trabalho e reinicie manualmente. O instalador não solicita reinício automático.

**Limitação:** a revalidação reduz a janela de substituição do arquivo, mas não elimina a corrida entre a última checagem e a execução por caminho. A instalação elevada, UAC, recuperação real do backend, códigos de saída e cenários adversos ainda precisam de ensaios Windows. Para instalar o runtime manualmente, siga a seção 2. Mesmo o código 0/1638 não certifica instalação ou compatibilidade por si só; é necessário passar no probe posterior.

## 4. Carregar e usar um GGUF

1. Obtenha um GGUF de origem confiável, verificando licença e requisitos de RAM, e copie para `Models`. Nenhum modelo vem no projeto.
2. Após instalação, abra `Abrir_Dragonic_Windows.cmd` ou execute `.\.venv\Scripts\python.exe Main.py`.
3. No menu, escolha iniciar chat local, selecione o arquivo listado e responda aos avisos de recursos. Comece com um modelo pequeno quantizado.
4. Digite uma pergunta curta, confirme que há resposta, encerre e reabra. O último caminho válido deve permanecer na configuração; teste também pastas com espaços e acentos.
5. Use as opções do menu para idioma, configurações, contexto, perfis e histórico. Preserve seus modelos e `Config.json`/backups antes de atualizar.

## 5. Diagnóstico e testes

```powershell
.\.venv\Scripts\python.exe Diagnostics.py --windows-runtime-preflight
.\.venv\Scripts\python.exe Diagnostics.py --native-backend-check CPU
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

A mensagem de DLL ausente não identifica, por si só, qual dependência falhou. O probe nativo não carrega GGUF. A suíte unitária pode passar mesmo sem o runtime funcional; isso é intencional e não prova inferência. A verificação de formatter real é opt-in (veja Installation.md). Se falhar, envie nome do teste, versão Python/Windows, código de saída e erro, omitindo senhas, caminhos pessoais e conteúdo dos chats.

## 6. O que ainda precisa de testes

Os [testes anteriores no Windows 11](Windows11-Validation.md) cobriram caminhos de arquivos GGUF após a instalação manual do runtime. Um [diagnóstico posterior](Windows11-Diagnostico-P0.2-B1-R1.md) registrou falha ao carregar a biblioteca nativa. Ainda falta validar a instalação e a inferência desta BETA no Windows 10/11, incluindo o UAC e máquinas antigas.

[Ao relatar um problema](https://github.com/FoxxxMaker/Dragonic-4456-CLI/issues), informe a versão do Windows, CPU, placa-mãe, GPU, versão do driver, backend escolhido e erro exato. Remova caminhos pessoais e mensagens do chat.
