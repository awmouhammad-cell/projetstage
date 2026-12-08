@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   JustStream Generator - Installation
echo ============================================
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version >nul 2>nul
if errorlevel 1 (
    echo [ERREUR] Python 3 est introuvable.
    echo Installez Python 3.10 ou plus recent depuis https://www.python.org/downloads/
    echo en cochant "Add python.exe to PATH", puis relancez install.bat.
    pause
    exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
    echo Creation de l'environnement virtuel .venv ...
    %PY% -m venv .venv
    if errorlevel 1 ( echo [ERREUR] Creation du venv impossible. & pause & exit /b 1 )
)
echo Installation des dependances ...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
if errorlevel 1 ( echo [ERREUR] Installation des dependances impossible. & pause & exit /b 1 )
".venv\Scripts\python.exe" main.py --check
echo.
echo Installation terminee. Lancez le logiciel avec launch.bat
pause
