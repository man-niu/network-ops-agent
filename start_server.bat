@echo off
setlocal
cd /d %~dp0

if not exist ".venv\Scripts\python.exe" (
  echo Project virtual environment not found.
  echo Run: python -m venv .venv
  echo Then install requirements.txt.
  exit /b 1
)

for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":8002 .*LISTENING"') do (
  echo Port 8002 is already in use by PID %%P.
  echo Stop that process or change PORT in .env.
  exit /b 2
)

.venv\Scripts\python.exe run_server.py
endlocal
