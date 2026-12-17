@echo off
cd /d "%~dp0"
rem Hardware-only settings: allow slow simulation speeds (speed 0.13) and follow the virtual drone scaled
rem into a 1.5 x 1.5 m box. The normal Start-SwarmGesture.cmd is not affected.
set SWARMGESTURE_HARDWARE=1
set WSLENV=SWARMGESTURE_HARDWARE;%WSLENV%
echo Checking the integrated Flow Deck before starting the project...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\Launch\Hardware\Start-Hardware.ps1" -Role flow-deck
if errorlevel 1 (
    echo Flow Deck test failed. ROS, webcam and hardware bridge will not start.
    pause
    exit /b 1
)
echo Flow Deck test passed.
echo Starting ROS/Gazebo SwarmGesture for hardware-in-the-loop...
call "%~dp0Start-SwarmGesture.cmd"
if errorlevel 1 (
    echo ROS/Gazebo could not be started. Hardware bridge will not be launched.
    pause
    exit /b 1
)
echo Starting the ROS to Crazyflie bridge...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\Launch\Hardware\Start-Hardware.ps1" -Role start -Scale 0.25
if errorlevel 1 pause
