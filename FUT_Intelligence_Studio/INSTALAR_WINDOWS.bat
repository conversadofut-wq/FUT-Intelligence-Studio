@echo off
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
 py -3 -m venv .venv
) else (
 python -m venv .venv
)
if errorlevel 1 (
 echo Instale Python 3.11 ou 3.12 de python.org e tente novamente.
 pause
 exit /b 1
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Instalacao concluida. Abra INICIAR_WINDOWS.bat
pause
