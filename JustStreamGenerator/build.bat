@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo ============================================
echo   JustStream Generator - Compilation .exe
echo ============================================
if not exist ".venv\Scripts\python.exe" call install.bat
".venv\Scripts\python.exe" -m pip install -r requirements-dev.txt
echo Execution des tests ...
".venv\Scripts\python.exe" -m pytest -q tests
if errorlevel 1 (
    echo [ERREUR] Des tests echouent : compilation annulee.
    pause
    exit /b 1
)
echo Compilation PyInstaller ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean JustStreamGenerator.spec
if errorlevel 1 ( echo [ERREUR] Compilation impossible. & pause & exit /b 1 )
"dist\JustStreamGenerator\JustStreamGenerator.exe" --check
echo.
echo Executable : dist\JustStreamGenerator\JustStreamGenerator.exe
echo Copiez le dossier dist\JustStreamGenerator complet pour l'installer sur un autre PC.
pause
