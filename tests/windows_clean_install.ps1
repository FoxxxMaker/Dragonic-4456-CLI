# Smoke test manual em uma máquina Windows limpa com Python Launcher e acesso à rede.
[CmdletBinding()]
param(
    [ValidateSet('CPU', 'Vulkan', 'CUDA')]
    [string]$Backend = 'CPU',
    [string]$CudaVersion = 'cu124'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("dragonic-clean-" + [guid]::NewGuid().ToString('N'))
$archive = Join-Path $tempRoot 'Dragonic.zip'
$extract = Join-Path $tempRoot 'package'
New-Item -ItemType Directory -Path $tempRoot | Out-Null
try {
    Push-Location $root
    try {
        py -3 .\empacotar.py --output $archive | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'Empacotamento do projeto falhou.' }
    }
    finally { Pop-Location }
    Expand-Archive -Path $archive -DestinationPath $extract
    $project = Join-Path $extract 'Dragonic-4456-CLI'
    $installer = Join-Path $project 'install_windows.ps1'
    $installerArgs = @('-ExecutionPolicy', 'Bypass', '-File', $installer, '-Backend', $Backend)
    if ($Backend -eq 'CUDA') { $installerArgs += @('-CudaVersion', $CudaVersion) }
    & powershell.exe @installerArgs
    if ($LASTEXITCODE -ne 0) { throw 'Instalador Windows retornou erro.' }
    $python = Join-Path $project '.venv\Scripts\python.exe'
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'pip check falhou.' }
    & $python -m compileall -q $project
    if ($LASTEXITCODE -ne 0) { throw 'Compilação dos módulos Python falhou.' }
    & $python (Join-Path $project 'Diagnostico.py') --output (Join-Path $tempRoot 'diagnostico.json')
    if ($LASTEXITCODE -ne 0) { throw 'Geração do relatório de diagnóstico falhou.' }
    & $python -m unittest discover -s (Join-Path $project 'tests') -v
    if ($LASTEXITCODE -ne 0) { throw 'Suíte de testes falhou no ambiente Windows limpo.' }
    Write-Host "Smoke test Windows ($Backend) concluído. Artefatos temporários: $tempRoot"
}
catch {
    Write-Host "Smoke test Windows falhou: $_" -ForegroundColor Red
    Write-Host "Arquivos temporários preservados para diagnóstico: $tempRoot"
    exit 1
}
