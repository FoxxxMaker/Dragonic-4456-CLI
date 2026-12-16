#requires -Version 5.1
<#
Experimental Windows x64 installation using prebuilt wheels.
This script does not claim compatibility until it passes a clean Windows smoke test.
Prevents pip from attempting to build llama-cpp-python with CMake/MSVC.
Usage: powershell -ExecutionPolicy Bypass -File .\install_windows.ps1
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
$effectiveBackend = $Backend
if ($Backend -eq 'Auto') {
    if (Get-Command 'nvidia-smi' -ErrorAction SilentlyContinue) {
        $effectiveBackend = 'CUDA'
    }
    elseif (Get-Command 'vulkaninfo' -ErrorAction SilentlyContinue) {
        $effectiveBackend = 'Vulkan'
    }
    else {
        $effectiveBackend = 'CPU'
    }
    Write-Host "Automatically detected backend: $effectiveBackend"
}

$wheelIndex = if ($effectiveBackend -eq 'Vulkan') {
    'https://abetlen.github.io/llama-cpp-python/whl/vulkan'
}
elseif ($effectiveBackend -eq 'CUDA') {
    "https://abetlen.github.io/llama-cpp-python/whl/$CudaVersion"
}
else {
    'https://abetlen.github.io/llama-cpp-python/whl/cpu'
}
$checkPython = "import sys, struct; print('Python:', sys.version.split()[0], 'architecture:', struct.calcsize('P') * 8, 'bits'); sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 13) and struct.calcsize('P') == 8 else 1)"

if ($env:OS -ne 'Windows_NT') {
    throw 'This installer is for Windows. See the README for Linux.'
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
            throw 'The py launcher could not find Python 3.12 or 3.13 x64. Install one of these versions.'
        }
    }
    elseif (Get-Command 'python' -ErrorAction SilentlyContinue) {
        $pythonCommand = 'python'
        $pythonArgs = @()
    }
    else {
        throw 'Python not found. Install Python 3.12 x64 and enable the py or python command.'
    }

    & $pythonCommand @pythonArgs -c $checkPython
    if ($LASTEXITCODE -ne 0) {
        throw 'Use 64-bit Python 3.12 or 3.13 (recommended: Python 3.12 x64).'
    }

    Write-Host 'Creating virtual environment in .venv ...'
    & $pythonCommand @pythonArgs -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        throw 'Failed to create .venv. Check that the venv module is available.'
    }
}

& $venvPython -c $checkPython
if ($LASTEXITCODE -ne 0) {
    throw 'The existing .venv uses an incompatible Python version. Remove .venv and run this script again.'
}

if ($effectiveBackend -eq 'CUDA') {
    & $venvPython -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw 'With numpy 2.5.5 and the available CUDA wheels, use Python 3.12.'
    }
}

Write-Host 'Updating pip ...'
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw 'Failed to update pip. Check the internet connection.'
}

Write-Host "Installing $effectiveBackend wheels (without compiling C/C++) ..."
& $venvPython -m pip install --only-binary=:all: --force-reinstall --extra-index-url $wheelIndex -r $requirements
if ($LASTEXITCODE -ne 0) {
    throw "No compatible $effectiveBackend wheel found or download failed. Check Python x64, network, and access to the official index. This script does not compile C++."
}

Write-Host 'Checking dependencies and native library loading ...'
& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) {
    throw 'Inconsistent dependencies in the virtual environment.'
}

& $venvPython -c "import sys; from llama_cpp import Llama, llama_supports_gpu_offload; import colorama; gpu = llama_supports_gpu_offload(); print('GPU offload:', gpu); sys.exit(0 if sys.argv[1] == 'CPU' or gpu else 1)" $effectiveBackend
if ($LASTEXITCODE -ne 0) {
    throw 'Import failed. Check Windows DLLs and the Visual C++ Redistributable; no compilation was performed.'
}

Write-Host ''
Write-Host 'Installation complete! To start:'
Write-Host '  .\.venv\Scripts\python.exe Main.py'
