@echo off
setlocal
cd /d "%~dp0"
echo Google Gmail + Sheets authorization. Two separate Google consent screens.
call Gmail-Authorize.cmd
if errorlevel 1 echo Gmail was not connected. You can retry separately.
call Google-Sheets-Authorize.cmd
if errorlevel 1 echo Sheets was not connected. You can retry separately.
echo Restart the app and check the two connections in Settings.
pause
