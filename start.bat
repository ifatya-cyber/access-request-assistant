@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting Access Request Assistant...
if not exist server.py (
  echo.
  echo ERROR: server.py not found. Extract the ZIP first: right-click the ZIP - "Extract All", then run start.bat from the extracted folder.
  pause
  exit /b 1
)
set "ANTHROPIC_API_KEY="
set "OPENAI_API_KEY="
set "ARA_KEY="
if exist api_key.txt (
  set /p ARA_KEY=<api_key.txt
)
if defined ARA_KEY (
  echo %ARA_KEY% | findstr /b "sk-ant-" >nul && (set "ANTHROPIC_API_KEY=%ARA_KEY%") || (set "OPENAI_API_KEY=%ARA_KEY%")
  echo API key loaded from api_key.txt
) else (
  echo No API key in api_key.txt - the system will run in rule-based mode.
)
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY ( python --version >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo.
  echo Python is NOT installed. Install it from python.org/downloads ^(check "Add python.exe to PATH"^) and run start.bat again.
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)
%PY% server.py
pause
