@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.13 -m venv .venv || goto failed
)
if not exist .env copy .env.example .env >nul
 .venv\Scripts\python.exe -c "import fastapi, uvicorn, dotenv, openai, httpx, googleapiclient, google_auth_oauthlib" 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install -r requirements-web.txt || goto failed
)
.venv\Scripts\python.exe -m app.web.launch
if errorlevel 1 goto failed
exit /b 0
:failed
echo Startup failed. Review the error above.
pause
exit /b 1
