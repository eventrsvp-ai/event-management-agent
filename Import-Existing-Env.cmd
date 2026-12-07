@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3.13 -m venv .venv || goto failed
)
.venv\Scripts\python.exe -c "import dotenv" 2>nul
if errorlevel 1 .venv\Scripts\python.exe -m pip install python-dotenv || goto failed
.venv\Scripts\python.exe -m app.web.local_config %*
pause
exit /b %errorlevel%
:failed
pause
exit /b 1
