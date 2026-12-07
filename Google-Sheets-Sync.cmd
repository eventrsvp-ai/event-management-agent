@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe goto failed
.venv\Scripts\python.exe -m app.sync_sheets
if errorlevel 1 goto failed
echo Review the preview and obtain Project Lead approval before writing.
set /p "FP=Approved 64-character fingerprint (Enter to cancel): "
if not defined FP exit /b 0
.venv\Scripts\python.exe -m app.sync_sheets --confirm-write --expected-fingerprint "%FP%"
pause
exit /b %errorlevel%
:failed
echo Run Start-EventRSVP.cmd and authorize Google Sheets first.
pause
exit /b 1
