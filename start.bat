@echo off
setlocal

cd /d "%~dp0"

:: Create virtual env if missing
if not exist venv (
    python -m venv venv
)

call venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo === Starting Mock Principia on :3000 ===
start "Mock Principia" uvicorn mock_principia.main:app --port 3000

echo === Starting Isaac Agent Service on :8083 ===
uvicorn app.main:app --reload --port 8083

endlocal
