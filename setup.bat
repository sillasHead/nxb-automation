@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
echo === NxB: instalacao ===

call :find_python
if not defined PY (
  echo Python 3.12 nao encontrado. Tentando instalar pelo winget...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  call :find_python
)
if not defined PY (
  echo.
  echo NAO consegui encontrar o Python. Instale manualmente:
  echo   https://www.python.org/downloads/release/python-31210/   ^(Windows installer 64-bit^)
  echo Marque "Add python.exe to PATH", FECHE este terminal, abra outro e rode setup.bat de novo.
  pause
  exit /b 1
)
echo Python encontrado: %PY%

if not exist .venv\Scripts\python.exe "%PY%" -m venv .venv
if not exist .venv\Scripts\python.exe ( echo Falha ao criar o ambiente .venv & pause & exit /b 1 )
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
if errorlevel 1 ( echo Falha ao instalar dependencias. & pause & exit /b 1 )

echo.
echo === Verificando o ambiente (BlueStacks precisa estar aberto com o jogo) ===
.venv\Scripts\python -m nxb doctor
echo.
echo Pronto. Para rodar:  run.bat
pause
exit /b 0

:find_python
rem Procura um Python 3.12 de varias formas (o "py" nem sempre existe e o PATH pode nao estar atualizado neste terminal).
set "PY="
for %%C in (
  "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
  "%ProgramFiles%\Python312\python.exe"
  "%ProgramFiles(x86)%\Python312\python.exe"
  "%LOCALAPPDATA%\Microsoft\WindowsApps\PythonSoftwareFoundation.Python.3.12_qbz5n2kfra8p0\python.exe"
) do (
  if not defined PY if exist %%C set "PY=%%~C"
)
if not defined PY (
  py -3.12 -c "import sys" >nul 2>nul && for /f "delims=" %%P in ('py -3.12 -c "import sys;print(sys.executable)"') do set "PY=%%P"
)
if not defined PY (
  for /f "delims=" %%P in ('where python 2^>nul') do (
    if not defined PY (
      "%%P" -c "import sys;exit(0 if sys.version_info[:2]==(3,12) else 1)" >nul 2>nul && set "PY=%%P"
    )
  )
)
exit /b 0
