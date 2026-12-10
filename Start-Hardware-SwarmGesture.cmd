@echo off
cd /d "%~dp0"
echo Checking Crazyflie telemetry before starting the project...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\Launch\Hardware\Start-Hardware.ps1" -Role connection
if errorlevel 1 (
    echo Crazyflie telemetry test failed. ROS, webcam and hardware bridge will not start.
    pause
    exit /b 1
)
echo Telemetry test passed.
echo Starting ROS/Gazebo SwarmGesture for hardware-in-the-loop...
call "%~dp0Start-SwarmGesture.cmd"
if errorlevel 1 (
    echo ROS/Gazebo could not be started. Hardware bridge will not be launched.
    pause
    exit /b 1
)
echo Starting the ROS to Crazyflie bridge...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Tools\Launch\Hardware\Start-Hardware.ps1" -Role start
if errorlevel 1 pause
