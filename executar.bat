@echo off
cd /d "%~dp0"

echo [%date% %time%] Iniciando extracao...
python main.py

if %ERRORLEVEL% NEQ 0 (
    echo [%date% %time%] ERRO na execucao. Codigo: %ERRORLEVEL%
    exit /b %ERRORLEVEL%
)

echo [%date% %time%] Execucao concluida com sucesso.