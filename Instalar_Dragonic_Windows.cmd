@echo off
setlocal
cd /d "%~dp0"

echo ========================================
echo   Dragonic 4456 CLI - instalacao Windows
echo   Windows 10/11 x64 - backend CPU
echo ========================================
echo.
echo O instalador vai criar o ambiente Python e, se necessario,
echo pedir permissao do Windows para instalar o runtime oficial da Microsoft.
echo.

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_windows.ps1" -Backend CPU -PythonVersion Auto -InstallMSVCRedist -Launch
if errorlevel 1 (
    echo.
    echo A instalacao nao foi concluida. Leia a mensagem acima e tente novamente.
    echo Se o Python nao estiver instalado, use https://www.python.org/downloads/windows/
    pause
    exit /b 1
)

echo.
echo Dragonic foi instalado e iniciado.
pause
