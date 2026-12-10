@echo off
cd /d "%~dp0..\..\.."
powershell.exe -NoExit -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Hardware.ps1" -Role virtual-link
