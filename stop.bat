@echo off
rem Stops Porthole cleanly (it finishes the picture it is sending first).
cd /d "%~dp0"
echo Stopping Porthole...
type nul > stop.flag
set /a T=0
:wait
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0is-running.ps1"
if not errorlevel 1 goto done
set /a T+=1
if %T% geq 10 goto done
ping -n 2 127.0.0.1 >nul
goto wait
:done
if exist stop.flag del stop.flag
echo Done.
