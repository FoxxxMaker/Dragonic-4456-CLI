#requires -Version 5.1
<#
Fluxo candidato de instalacao no Windows x64 usando wheels precompilados.
Este script nao declara compatibilidade ate passar por smoke test em Windows limpo.
Evita que o pip tente compilar llama-cpp-python com CMake/MSVC.
Uso: powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
#>
[CmdletBinding()]
param(
    [ValidateSet('CPU', 'Vulkan', 'CUDA', 'Auto')]
    [string]$Backend = 'CPU',
    [ValidateSet('cu118', 'cu121', 'cu122', 'cu123', 'cu124', 'cu125', 'cu130', 'cu132')]
    [string]$CudaVersion = 'cu124'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$venvDir = Join-Path $PSScriptRoot '.venv'
$venvPython = Join-Path $venvDir 'Scripts\python.exe'
$requirements = Join-Path $PSScriptRoot 'requirements.txt'
$backendEfetivo = $Backend
if ($Backend -eq 'Auto') {
    if (Get-Command 'nvidia-smi' -ErrorAction SilentlyContinue) {
        $backendEfetivo = 'CUDA'
    }
    elseif (Get-Command 'vulkaninfo' -ErrorAction SilentlyContinue) {
        $backendEfetivo = 'Vulkan'
    }
    else {
        $backendEfetivo = 'CPU'
    }
    Write-Host "Backend detectado automaticamente: $backendEfetivo"
}

$wheelIndex = if ($backendEfetivo -eq 'Vulkan') {
    'https://abetlen.github.io/llama-cpp-python/whl/vulkan'
}
elseif ($backendEfetivo -eq 'CUDA') {
    "https://abetlen.github.io/llama-cpp-python/whl/$CudaVersion"
}
else {
    'https://abetlen.github.io/llama-cpp-python/whl/cpu'
}
$checkPython = "import sys, struct; print('Python:', sys.version.split()[0], 'arquitetura:', struct.calcsize('P') * 8, 'bits'); sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 13) and struct.calcsize('P') == 8 else 1)"

if ($env:OS -ne 'Windows_NT') {
    throw 'Este instalador foi feito para Windows. Consulte o README para Linux.'
}

if (-not (Test-Path $venvPython)) {
    if (Get-Command 'py' -ErrorAction SilentlyContinue) {
        $pythonCommand = 'py'
        $pythonArgs = @('-3.12')
        & $pythonCommand @pythonArgs -c $checkPython
        if ($LASTEXITCODE -ne 0) {
            $pythonArgs = @('-3.13')
            & $pythonCommand @pythonArgs -c $checkPython
        }
        if ($LASTEXITCODE -ne 0) {
            throw 'Python 3.12 ou 3.13 x64 não encontrado pelo launcher py. Instale uma dessas versões.'
        }
    }
    elseif (Get-Command 'python' -ErrorAction SilentlyContinue) {
        $pythonCommand = 'python'
        $pythonArgs = @()
    }
    else {
        throw 'Python nao encontrado. Instale Python 3.12 x64 e habilite o comando py ou python.'
    }

    & $pythonCommand @pythonArgs -c $checkPython
    if ($LASTEXITCODE -ne 0) {
        throw 'Use Python 3.12 ou 3.13 de 64 bits (recomendado: Python 3.12 x64).'
    }

    Write-Host 'Criando ambiente virtual em .venv ...'
    & $pythonCommand @pythonArgs -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        throw 'Falha ao criar .venv. Verifique se o modulo venv esta disponivel.'
    }
}

& $venvPython -c $checkPython
if ($LASTEXITCODE -ne 0) {
    throw 'O ambiente .venv existente usa Python incompatível. Remova .venv e execute este script novamente.'
}

if ($backendEfetivo -eq 'CUDA') {
    & $venvPython -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw 'Com numpy 2.5.5 e os wheels CUDA disponíveis, use Python 3.12.'
    }
}

Write-Host 'Atualizando pip ...'
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw 'Falha ao atualizar pip. Verifique a conexao com a internet.'
}

Write-Host "Instalando wheels $backendEfetivo (sem compilar C/C++) ..."
& $venvPython -m pip install --only-binary=:all: --force-reinstall --extra-index-url $wheelIndex -r $requirements
if ($LASTEXITCODE -ne 0) {
    throw "Nenhum wheel $backendEfetivo compativel ou download falhou. Verifique Python x64, rede e acesso ao indice oficial. O script nao compila C++."
}

Write-Host 'Verificando dependencias e carregamento da biblioteca nativa ...'
& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) {
    throw 'Dependencias inconsistentes no ambiente virtual.'
}

& $venvPython -c "import sys; from llama_cpp import Llama, llama_supports_gpu_offload; import colorama; gpu = llama_supports_gpu_offload(); print('GPU offload:', gpu); sys.exit(0 if sys.argv[1] == 'CPU' or gpu else 1)" $backendEfetivo
if ($LASTEXITCODE -ne 0) {
    throw 'A importacao falhou. Verifique DLLs/Visual C++ Redistributable do Windows; nenhuma compilacao foi realizada.'
}

Write-Host ''
Write-Host 'Instalacao concluida! Para iniciar:'
Write-Host '  .\.venv\Scripts\python.exe Main.py'
