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
    [string]$CudaVersion = 'cu124',
    [ValidateSet('Auto', '3.12', '3.13')]
    [string]$PythonVersion = 'Auto',
    [switch]$Launch,
    [switch]$SkipMSVCDownloadOffer,
    [switch]$InstallMSVCRedist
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
$checkPython = "import sys, struct, platform; print('Python:', sys.version.split()[0], 'architecture:', platform.machine(), struct.calcsize('P') * 8, 'bits'); sys.exit(0 if sys.version_info[:2] in ((3,12),(3,13)) and struct.calcsize('P') == 8 and platform.machine().lower() in ('amd64','x86_64') and (sys.argv[1] == 'Auto' or '.'.join(map(str,sys.version_info[:2])) == sys.argv[1]) else 1)"

if ($env:OS -ne 'Windows_NT') {
    throw 'This installer is for Windows. See the README for Linux.'
}
$env:PYTHONUTF8 = '1'

if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    if (Test-Path -LiteralPath $venvDir) {
        throw 'An incomplete .venv already exists. Rename only that environment after checking its contents, then retry.'
    }
    $pythonCommand = $null
    $pythonArgs = @()
    $versions = if ($PythonVersion -eq 'Auto') { @('3.12', '3.13') } else { @($PythonVersion) }
    if (Get-Command 'py' -ErrorAction SilentlyContinue) {
        foreach ($version in $versions) {
            & py "-$version-64" -c $checkPython $version
            if ($LASTEXITCODE -eq 0) {
                $pythonCommand = 'py'
                $pythonArgs = @("-$version-64")
                break
            }
        }
    }
    if (-not $pythonCommand -and (Get-Command 'python' -ErrorAction SilentlyContinue)) {
        & python -c $checkPython $PythonVersion
        if ($LASTEXITCODE -eq 0) { $pythonCommand = 'python' }
    }
    if (-not $pythonCommand) {
        throw 'Python 3.12 or 3.13 x86-64 not found. Install CPython from https://www.python.org/downloads/windows/ and retry.'
    }
    Write-Host 'Creating virtual environment in .venv ...'
    & $pythonCommand @pythonArgs -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        throw 'Failed to create .venv. Check folder write access and that the venv module is available.'
    }
}

& $venvPython -c $checkPython $PythonVersion
if ($LASTEXITCODE -ne 0) {
    throw 'The existing .venv uses an incompatible Python. Rename only .venv after checking its contents, then retry.'
}

if ($effectiveBackend -eq 'CUDA') {
    & $venvPython -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
    if ($LASTEXITCODE -ne 0) {
        throw 'With numpy 2.5.5 and the available CUDA wheels, use Python 3.12.'
    }
}

# Standard-library-only diagnostic; run before pip or any native wheel install.
Write-Host 'Checking Microsoft Visual C++ x64 runtime (read-only) ...'
& $venvPython (Join-Path $PSScriptRoot 'Diagnostics.py') --windows-runtime-preflight
if ($LASTEXITCODE -ne 0) {
    throw 'Windows prerequisite check failed or detected an unsupported Python architecture. Review the diagnostic above. No Redistributable download or installation was attempted.'
}

Write-Host 'Updating pip ...'
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw 'Failed to update pip. Check the internet connection.'
}

# Resolve the pinned Windows native package from the chosen upstream wheel
# index only. --extra-index-url can select a wheel from the wrong backend.
$nativeLine = Get-Content -LiteralPath $requirements | Where-Object { $_ -match '^llama-cpp-python==[^;]+;.*win32' }
if (@($nativeLine).Count -ne 1) { throw 'Missing or ambiguous Windows llama-cpp-python pin.' }
$nativeRequirement = ($nativeLine -split ';')[0].Trim()
Write-Host "Installing pinned $effectiveBackend native wheel ..."
& $venvPython -m pip --isolated install --only-binary=:all: --no-deps --force-reinstall --index-url $wheelIndex $nativeRequirement
if ($LASTEXITCODE -ne 0) {
    throw "Could not install $nativeRequirement from $wheelIndex. Check the supported architecture, Python version and network. No C++ compilation was attempted."
}
Write-Host 'Installing remaining pinned dependencies ...'
& $venvPython -m pip --isolated install --only-binary=:all: --index-url https://pypi.org/simple -r $requirements
if ($LASTEXITCODE -ne 0) {
    throw 'Dependency installation failed. Review the pip error above. The environment is preserved; retry after correcting the cause.'
}

Write-Host 'Checking dependencies and native library loading ...'
& $venvPython -m pip check
if ($LASTEXITCODE -ne 0) {
    throw 'Inconsistent dependencies in the virtual environment.'
}

$diagnostics = Join-Path $PSScriptRoot 'Diagnostics.py'
$nativeArgs = @($diagnostics, '--native-backend-check', $effectiveBackend)
if (-not $SkipMSVCDownloadOffer -and -not $InstallMSVCRedist) {
    $nativeArgs += '--offer-msvc-download'
}
& $venvPython @nativeArgs
$nativeExitCode = $LASTEXITCODE

if ($nativeExitCode -ne 0 -and $InstallMSVCRedist) {
    Write-Host ''
    Write-Host 'The native backend needs a Windows runtime component. Starting the official Microsoft repair step ...' -ForegroundColor Yellow
    & $venvPython $diagnostics '--install-msvc-runtime' $effectiveBackend
    $runtimeExitCode = $LASTEXITCODE
    if ($runtimeExitCode -eq 0) {
        Write-Host 'Rechecking the native backend after the Microsoft runtime step ...'
        & $venvPython @nativeArgs
        $nativeExitCode = $LASTEXITCODE
    }
    else {
        $nativeExitCode = $runtimeExitCode
    }
}

if ($nativeExitCode -ne 0) {
    throw 'Native backend check failed. Install or repair the official x64 Visual C++ Redistributable and retry: https://aka.ms/vc14/vc_redist.x64.exe . GPU backends may also require matching drivers/runtime. Do not download individual DLLs.'
}

& $venvPython -c "import sys; sys.path.insert(0, sys.argv[1]); import Main; print('Dragonic CLI imports OK')" $PSScriptRoot
if ($LASTEXITCODE -ne 0) { throw 'Dragonic CLI initialization failed. See the traceback above.' }

Write-Host ''
Write-Host 'Installation complete! To start:'
Write-Host '  .\.venv\Scripts\python.exe Main.py'

if ($Launch) {
    & $venvPython (Join-Path $PSScriptRoot 'Main.py')
    if ($LASTEXITCODE -ne 0) { throw 'Dragonic CLI exited with an error.' }
}
