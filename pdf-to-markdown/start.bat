@echo off
rem Starts PDF to Markdown. The first run sets up a private Python environment.
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Setting up for the first run. This takes a minute or two...
  python -m venv .venv || goto :fail
  ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
  ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto :fail
)

".venv\Scripts\python.exe" app.py %*
goto :eof

:fail
echo.
echo Setup failed. Make sure Python 3.10 or newer is installed and on PATH.
pause
