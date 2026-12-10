@echo off
cd /d "%~dp0..\..\.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Hardware.ps1" -Role connection
if errorlevel 1 pause
