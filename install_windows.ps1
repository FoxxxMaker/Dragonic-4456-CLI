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
    [ValidateSet('3.12')]
    [string]$PythonVersion = '3.12',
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

function Test-PythonCandidate {
    param(
        [Parameter(Mandatory)] [string]$Command,
        [string[]]$Arguments = @(),
        [Parameter(Mandatory)] [string]$RequestedVersion
    )

    $checkPython = "import sys, struct, platform; print('Python:', sys.version.split()[0], 'architecture:', platform.machine(), struct.calcsize('P') * 8, 'bits'); sys.exit(0 if sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8 and platform.machine().lower() in ('amd64','x86_64') else 1)"
    try {
        $output = & $Command @Arguments -c $checkPython $RequestedVersion 2>&1
        $exitCode = $LASTEXITCODE
        $output | ForEach-Object { Write-Host $_ }
        return ($exitCode -eq 0)
    }
    catch {
        Write-Host "Python candidate could not be checked: $Command."
        return $false
    }
}

function Get-CompatiblePython {
    param([string]$RequestedVersion)

    $versions = @('3.12')
    if (Get-Command 'py' -ErrorAction SilentlyContinue) {
        foreach ($version in $versions) {
            if (Test-PythonCandidate -Command 'py' -Arguments @("-$version-64") -RequestedVersion $version) {
                return [pscustomobject]@{ Command = 'py'; Arguments = @("-$version-64"); Version = $version }
            }
        }
    }

    $pythonCommands = @('python')
    foreach ($version in $versions) { $pythonCommands += "python$version" }
    foreach ($command in $pythonCommands) {
        if (Get-Command $command -ErrorAction SilentlyContinue) {
            if (Test-PythonCandidate -Command $command -RequestedVersion '3.12') {
                return [pscustomobject]@{ Command = $command; Arguments = @(); Version = '3.12' }
            }
        }
    }
    $localPython = Join-Path $env:LocalAppData 'Programs\Python\Python312\python.exe'
    if ((Test-Path -LiteralPath $localPython -PathType Leaf) -and (Test-PythonCandidate -Command $localPython -RequestedVersion '3.12')) {
        return [pscustomobject]@{ Command = $localPython; Arguments = @(); Version = '3.12' }
    }
    return $null
}

function Install-CompatiblePython {
    param([string]$RequestedVersion)

    $version = '3.12'
    # These are official CPython installers. Authenticode is checked before execution.
    $installers = @{
        '3.12' = @{ Release = '3.12.10'; Url = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' }
    }
    $package = $installers[$version]
    if (-not $package) { throw "No official CPython installer is configured for Python $version." }

    Write-Host ''
    Write-Host 'Python 3.12 não foi encontrado.'
    Write-Host 'O Dragonic precisa do Python 3.12 x64 para funcionar corretamente.'
    Write-Host 'O instalador oficial sera baixado de python.org e instalado apenas para o usuario atual, sem alterar o PATH; normalmente nao precisa de administrador.'
    $answer = Read-Host 'Deseja baixar e instalar automaticamente o Python 3.12? [S/N]'
    if (($null -eq $answer) -or ($answer.Trim() -notmatch '^(s|sim|y|yes)$')) {
        Write-Host 'Instalação automática recusada. Instale o Python 3.12 x64 manualmente em https://www.python.org/downloads/release/python-31210/ e execute o instalador novamente.'
        throw 'Python installation was cancelled by the user.'
    }

    $targetDir = Join-Path $env:LocalAppData 'Programs\Python\Python312'
    if (Test-Path -LiteralPath $targetDir) {
        throw 'The default Python 3.12 folder already exists but no compatible interpreter was detected. Inspect it and install Python manually; no existing files were changed.'
    }
    $tempDir = Join-Path ([IO.Path]::GetTempPath()) ([IO.Path]::GetRandomFileName())
    $download = Join-Path $tempDir ("python-$($package.Release)-amd64.exe")
    $tempCreated = $false
    try {
        New-Item -ItemType Directory -Path $tempDir -ErrorAction Stop | Out-Null
        $tempCreated = $true
        Write-Host "Downloading the official Python installer ..."
        $webClient = New-Object System.Net.WebClient
        try {
            $webClient.DownloadFile($package.Url, $download)
        }
        finally {
            $webClient.Dispose()
        }
        $signature = Get-AuthenticodeSignature -FilePath $download
        if ($signature.Status -ne 'Valid' -or -not $signature.SignerCertificate -or $signature.SignerCertificate.GetNameInfo([System.Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false) -cne 'Python Software Foundation') {
            throw 'The Python installer signature could not be verified as belonging to Python Software Foundation.'
        }
        Write-Host 'Starting the Python installer for the current user (no system-wide change is requested) ...'
        $installerArgs = @('/passive', 'InstallAllUsers=0', 'PrependPath=0', 'Include_launcher=0', 'Include_pip=1', 'Include_test=0')
        Write-Host 'Aguardando o término da instalação do Python...'
        $installer = Start-Process -FilePath $download -ArgumentList $installerArgs -Wait -PassThru -ErrorAction Stop
        $installerExitCode = $installer.ExitCode
        if ($installerExitCode -eq 3010) { throw 'Python installation requires a restart. Restart Windows and run this installer again.' }
        if ($installerExitCode -ne 0) { throw "Python installer failed or was cancelled (exit code $installerExitCode)." }
    }
    catch {
        throw "Could not prepare Python automatically: $($_.Exception.Message)"
    }
    finally {
        if ($tempCreated -and (Test-Path -LiteralPath $tempDir)) { Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue }
    }

    # The current PowerShell process does not refresh PATH automatically.
    $localPython = Join-Path $env:LocalAppData "Programs\Python\Python$($version.Replace('.', ''))\python.exe"
    if ((Test-Path -LiteralPath $localPython -PathType Leaf) -and (Test-PythonCandidate -Command $localPython -RequestedVersion $version)) {
        return [pscustomobject]@{ Command = $localPython; Arguments = @(); Version = $version }
    }
    $candidate = Get-CompatiblePython -RequestedVersion $RequestedVersion
    if ($candidate) { return $candidate }
    throw 'Python was installed, but a compatible x64 interpreter could not be located. Restart the terminal and retry.'
}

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
if ($env:OS -ne 'Windows_NT') {
    throw 'This installer is for Windows. See the README for Linux.'
}
$env:PYTHONUTF8 = '1'

if (-not (Test-Path -LiteralPath $venvPython -PathType Leaf)) {
    if (Test-Path -LiteralPath $venvDir) {
        throw 'An incomplete .venv already exists. Rename only that environment after checking its contents, then retry.'
    }
    $python = Get-CompatiblePython -RequestedVersion $PythonVersion
    if (-not $python) { $python = Install-CompatiblePython -RequestedVersion $PythonVersion }
    $pythonCommand = $python.Command
    $pythonArgs = $python.Arguments
    Write-Host "Using compatible Python $($python.Version)."
    Write-Host 'Creating virtual environment in .venv ...'
    & $pythonCommand @pythonArgs -m venv $venvDir
    if ($LASTEXITCODE -ne 0) {
        throw 'Failed to create .venv. Check folder write access and that the venv module is available.'
    }
}

& $venvPython -c "import sys, struct; sys.exit(0 if sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8 else 1)"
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
