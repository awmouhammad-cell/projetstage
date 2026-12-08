@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo L'environnement n'est pas installe : lancement de install.bat ...
    call install.bat
)
start "" ".venv\Scripts\pythonw.exe" main.py %*
