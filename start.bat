@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
start "" http://localhost:8765
python -m uvicorn app:app --host 127.0.0.1 --port 8765
pause
