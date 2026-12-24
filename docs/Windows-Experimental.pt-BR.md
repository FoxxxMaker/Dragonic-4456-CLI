# Dragonic-4456-CLI V4.1.0-EXP — Guia Windows 10 e 11 (PT-BR)

**Pré-release experimental.** Não é uma versão estável, nem certificada para Windows. Use uma VM ou máquina de testes e faça backup de arquivos importantes. O fluxo de reparo com elevação UAC foi testado com mocks; a execução real continua pendente de validação. Não substitua uma instalação estável por esta candidata.

[English (US)](Windows-Experimental.en-US.md) | [Instalação técnica](Installation.md)

## 1. Requisitos

- Windows 10/11 x64 (Intel/AMD); x86 e ARM64 não são alvos desta candidata.
- [Python oficial 3.12 ou 3.13 para Windows, 64 bits](https://www.python.org/downloads/windows/). Recomendamos 3.12 nos primeiros testes; 3.13 ainda requer validação real no Windows.
- Internet para instalar as dependências, pasta gravável e espaço para o ambiente virtual e modelo GGUF. Não coloque o projeto em Program Files. Não precisa executar o Dragonic como administrador.
- Microsoft Visual C++ Redistributable x64 oficial, quando necessário: [Microsoft Learn](https://learn.microsoft.com/pt-br/cpp/windows/latest-supported-vc-redist).

O backend primário desta pré-release é CPU. Não assuma suporte Vulkan/CUDA apenas por detectar uma GPU.

## 2. Instalação recomendada para teste

1. Na página da pré-release, baixe o código-fonte ZIP e extraia tudo em pasta nova.
2. Abra PowerShell **na pasta que contém Main.py**.
3. Execute a instalação sem reparo elevado automático:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -SkipMSVCDownloadOffer -Launch
```

O script usa um ambiente local `.venv`, wheels fixadas, verifica dependências e inicializa o backend. Se faltar o runtime VC++, consulte o link oficial acima, instale manualmente o x64 e execute o comando novamente. Não baixe DLL avulsa, não desative antivírus e não use um instalador de origem desconhecida.

## 3. Instalador assistido experimental (opcional)

Somente em ambiente de teste: dê duplo clique em `Instalar_Dragonic_Windows.cmd` ou execute:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install_windows.ps1 -Backend CPU -PythonVersion 3.12 -InstallMSVCRedist -Launch
```

O script verifica o backend e, quando há indícios coerentes de runtime ausente, oferece download do endereço oficial da Microsoft e solicita confirmação. Autentica a assinatura, o editor Microsoft e a integridade do arquivo; solicita confirmação separada antes da execução elevada, revalida o arquivo e solicita UAC. Leia os avisos; recuse se o editor ou a origem forem inesperados. Em caso de reinício necessário, salve seu trabalho e reinicie manualmente. Não existe reinício automático intencional.

**Limitação:** a revalidação reduz a janela de substituição do arquivo, mas não elimina a corrida entre a última checagem e a execução por caminho. A instalação elevada, UAC, recuperação real do backend, códigos de saída e cenários adversos ainda precisam de ensaios Windows. Para uso normal, prefira a instalação manual da seção 2. Mesmo o código 0/1638 não certifica instalação ou compatibilidade por si só; é necessário passar no probe posterior.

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

## 6. Estado da validação

- Linux x64, Python 3.12/3.13: 268 testes aprovados, 1 skip (integração nativa opcional) na candidata revisada; também testada com import nativo bloqueado e CP1252.
- Windows 11 x64 / Python 3.12: 15/15 verificações manuais de caminhos GGUF em versão anterior, após instalação manual do VC++; 33 testes específicos B1-R1 aprovados e 1 skip. Não são validação da instalação elevada atual.
- V4.1.0-EXP: instalação assistida real, suíte completa Windows, Windows 10 e Python 3.13 Windows **pendentes**. Relate problemas em [Issues](https://github.com/FoxxxMaker/Dragonic-4456-CLI/issues).

Não inclua `.venv`, DLLs, logs, GGUF, históricos ou dados pessoais em issues/commits. Esta pré-release é destinada a feedback e teste controlado.
