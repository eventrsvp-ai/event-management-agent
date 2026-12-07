@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (py -3.13 -m venv .venv || goto failed)
.venv\Scripts\python.exe -c "import google_auth_oauthlib, googleapiclient, dotenv" 2>nul
if errorlevel 1 .venv\Scripts\python.exe -m pip install -r requirements-web.txt || goto failed
if not exist credentials\credentials.json (
  echo Put your Desktop OAuth client in credentials\credentials.json.
  goto failed
)
.venv\Scripts\python.exe -m app.web.google_authorize sheets
if errorlevel 1 goto failed
echo Restart the application and check the connection in Settings.
pause
exit /b 0
:failed
pause
exit /b 1
