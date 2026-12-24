@echo off
setlocal
cd /d "%~dp0"

if not exist "%~dp0.venv\Scripts\python.exe" (
    echo O Dragonic ainda nao foi instalado nesta pasta.
    echo Iniciando o instalador...
    call "%~dp0Instalar_Dragonic_Windows.cmd"
    exit /b %errorlevel%
)

"%~dp0.venv\Scripts\python.exe" "%~dp0Main.py"
if errorlevel 1 (
    echo.
    echo O Dragonic encerrou com erro.
    pause
    exit /b 1
)
