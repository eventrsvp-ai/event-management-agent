@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
 echo Run Start-EventRSVP.cmd first to install dependencies.
 pause
 exit /b 1
)
.venv\Scripts\python.exe -m app.web.check_gemini
pause
