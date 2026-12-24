# Manual smoke test on a clean Windows machine with Python Launcher and network access.
[CmdletBinding()]
param(
    [ValidateSet('CPU', 'Vulkan', 'CUDA')]
    [string]$Backend = 'CPU',
    [string]$CudaVersion = 'cu124',
    [ValidateSet('3.12', '3.13')]
    [string]$PythonVersion = '3.12',
    [string]$GGUF
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$root = Split-Path -Parent $PSScriptRoot
$tempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("dragonic-clean-" + [guid]::NewGuid().ToString('N'))
$archive = Join-Path $tempRoot 'Dragonic.zip'
$extract = Join-Path $tempRoot 'package'
New-Item -ItemType Directory -Path $tempRoot | Out-Null
try {
    Push-Location $root
    try {
        py "-$PythonVersion-64" .\package_project.py --output $archive | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'Project packaging failed.' }
    }
    finally { Pop-Location }
    Expand-Archive -Path $archive -DestinationPath $extract
    $project = Join-Path $extract 'Dragonic-4456-CLI'
    $installer = Join-Path $project 'install_windows.ps1'
    $installerArgs = @('-ExecutionPolicy', 'Bypass', '-File', $installer, '-Backend', $Backend, '-PythonVersion', $PythonVersion, '-SkipMSVCDownloadOffer')
    if ($Backend -eq 'CUDA') { $installerArgs += @('-CudaVersion', $CudaVersion) }
    & powershell.exe @installerArgs
    if ($LASTEXITCODE -ne 0) { throw 'Windows installer returned an error.' }
    $python = Join-Path $project '.venv\Scripts\python.exe'
    & $python -m pip check
    if ($LASTEXITCODE -ne 0) { throw 'pip check failed.' }
    & $python -m compileall -q $project
    if ($LASTEXITCODE -ne 0) { throw 'Python module compilation failed.' }
    & $python (Join-Path $project 'Diagnostics.py') --output (Join-Path $tempRoot 'diagnostics.json')
    if ($LASTEXITCODE -ne 0) { throw 'Diagnostic report generation failed.' }
    Push-Location $project
    try {
        & $python -m unittest discover -s tests -v
        if ($LASTEXITCODE -ne 0) { throw 'Test suite failed on the clean Windows environment.' }
        $menu = @('', '5') | & $python Main.py 2>&1
        if ($LASTEXITCODE -ne 0 -or ($menu -join "`n") -notmatch 'Dragonic shut down') {
            throw 'CLI startup/exit smoke test failed.'
        }
        if ($GGUF) {
            & $python tests/gguf_path_smoke.py $GGUF
            if ($LASTEXITCODE -ne 0) { throw 'Real GGUF path test failed.' }
        } else { Write-Host 'Real GGUF test NOT EXECUTED (supply -GGUF with an absolute model path).' }
    }
    finally { Pop-Location }
    Write-Host "Windows smoke test ($Backend) complete. Temporary artifacts: $tempRoot"
}
catch {
    Write-Host "Windows smoke test failed: $_" -ForegroundColor Red
    Write-Host "Temporary files preserved for diagnostics: $tempRoot"
    exit 1
}
