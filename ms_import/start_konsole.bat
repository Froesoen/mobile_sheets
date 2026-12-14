@echo off
rem Fehlersuche: Server mit sichtbarer Konsole, Browser normal.
rem Einstellungen: %APPDATA%\MobileSheets-Import, Arbeitsdateien: %LOCALAPPDATA%\MobileSheets-Import
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
start "" cmd /c "timeout /t 4 >nul & start http://localhost:8765"
python -m uvicorn app:app --host 127.0.0.1 --port 8765
pause
