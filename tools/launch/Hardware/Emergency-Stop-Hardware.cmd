@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Hardware.ps1" -Role emergency-stop
pause
