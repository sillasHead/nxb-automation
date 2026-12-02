@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === NxB: instalacao ===

py -3.12 --version >nul 2>nul
if errorlevel 1 (
  echo Python 3.12 nao encontrado. Tentando instalar pelo winget...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  py -3.12 --version >nul 2>nul
  if errorlevel 1 (
    echo.
    echo NAO consegui instalar o Python sozinho. Instale manualmente:
    echo   https://www.python.org/downloads/release/python-31210/   ^(Windows installer 64-bit^)
    echo Marque "Add python.exe to PATH" e rode este setup.bat de novo.
    pause
    exit /b 1
  )
)

if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 ( echo Falha ao instalar dependencias. & pause & exit /b 1 )

echo.
echo === Verificando o ambiente (BlueStacks precisa estar aberto com o jogo) ===
.venv\Scripts\python -m nxb doctor
echo.
echo Pronto. Para rodar:  run.bat start
pause
