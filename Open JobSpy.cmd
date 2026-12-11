@echo off
setlocal
if not exist "%~dp0.venv\Scripts\pythonw.exe" (
    echo JobSpy's Python environment is missing.
    echo Follow the Setup steps in README.md, then run this launcher again.
    pause
    exit /b 1
)
start "" /D "%~dp0" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0jobspy_desktop.py"
