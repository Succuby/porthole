@echo off
rem Starts Porthole in the background (no window). Log: logs\ultron-screen.log
cd /d "%~dp0"
echo Checking Porthole...
if exist stop.flag del stop.flag

set "PYW=pythonw"
where pythonw >nul 2>&1 || set "PYW=C:\Python313\pythonw.exe"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0is-running.ps1"
if errorlevel 1 (
  echo Porthole is already running.
  ping -n 5 127.0.0.1 >nul
  exit /b
)

echo Starting Porthole...
start "" "%PYW%" "%~dp0app.py" %*
ping -n 6 127.0.0.1 >nul

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0is-running.ps1"
if not errorlevel 1 (
  echo.
  echo Porthole did NOT start. Last lines of the log:
  echo ------------------------------------------------
  powershell -NoProfile -Command "Get-Content '%~dp0logs\ultron-screen.log' -Tail 15"
  echo ------------------------------------------------
  pause
  exit /b
)
echo Porthole is running.
ping -n 4 127.0.0.1 >nul
