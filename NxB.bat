@echo off
rem Abre a interface do NxB (sem janela de terminal). O farm continua rodando mesmo se a interface for fechada.
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe ( echo Rode setup.bat primeiro. & pause & exit /b 1 )
start "" .venv\Scripts\pythonw.exe -m nxb gui
