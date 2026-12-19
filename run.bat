@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
)
if not exist .venv\Scripts\python.exe goto error
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
.venv\Scripts\python.exe download_dataset.py
if errorlevel 1 goto error
echo.
echo RestoreFirst AI 4.0 - open http://127.0.0.1:8003
echo For phone QR reporting use your laptop IPv4 address on the same Wi-Fi.
echo Demo only - use a trusted private network.
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8003
if errorlevel 1 goto error
goto end
:error
echo Setup failed. Check Python, internet access, and port 8003.
pause
:end
