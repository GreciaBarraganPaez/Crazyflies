param(
    [ValidateSet('start', 'connection', 'flow-deck', 'bridge', 'telemetry', 'virtual-link', 'enable', 'takeoff', 'land', 'emergency-stop', 'clean')]
    [string]$Role = 'connection',
    [string]$Uri = 'radio://0/80/2M/E7E7E7E7E7',
    [string]$DroneName = 'cf231',
    [string]$TelemetryHost = '127.0.0.1',
    [double]$Scale = 0
)

$ErrorActionPreference = 'Stop'
$ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..\..'))
Set-Location -LiteralPath $ProjectRoot
$Distribution = $null
if ($Role -in @('start', 'bridge', 'virtual-link')) {
    $installedDistributions = @(wsl.exe -l -q 2>$null | ForEach-Object { ($_ -replace "`0", '').Trim() } | Where-Object { $_ })
    foreach ($candidate in @('SwarmGesture-Ubuntu', 'Ubuntu-24.04', 'Ubuntu-22.04')) {
        if ($installedDistributions -notcontains $candidate) { continue }
        & wsl.exe -d $candidate -- test -f /opt/ros/jazzy/setup.bash 2>$null
        if ($LASTEXITCODE -eq 0) { $Distribution = $candidate; break }
    }
    if (-not $Distribution) { throw 'No WSL distribution with ROS 2 Jazzy was found.' }
    Write-Host "Using WSL distribution: $Distribution" -ForegroundColor Cyan
}

$Python = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$Bridge = 'Hardware_Implementation.radio_bridge'
$Supervisor = Join-Path $ProjectRoot 'Hardware_Implementation\diagnostics\test_supervisor.py'
$Telemetry = 'Hardware_Implementation.telemetry.telemetry_sender'

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python virtual environment not found: $Python"
}

Write-Host "Project: $ProjectRoot" -ForegroundColor DarkGray
Write-Host "Crazyflie URI: $Uri" -ForegroundColor Cyan

function Launch-HardwareWindow([string]$WindowRole) {
    $keepOpen = if ($WindowRole -eq 'connection') { '' } else { '-NoExit ' }
    $arguments = '{0}-NoProfile -ExecutionPolicy Bypass -File "{1}" -Role {2} -Uri "{3}" -DroneName "{4}" -TelemetryHost "{5}"' -f $keepOpen, $PSCommandPath, $WindowRole, $Uri, $DroneName, $TelemetryHost
    if ($Scale -gt 0) { $arguments += " -Scale $Scale" }
    Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments -WorkingDirectory $ProjectRoot | Out-Null
}

switch ($Role) {
    'start' {
        Write-Host 'Starting Hardware SwarmGesture.' -ForegroundColor Cyan
        Write-Host 'The radio bridge performs the connection check directly.' -ForegroundColor Yellow
        Write-Host 'Use Test-Hardware-Connection.cmd only for a separate diagnostic.' -ForegroundColor Yellow
        Launch-HardwareWindow 'bridge'
        Write-Host 'Radio bridge opened. Use Ctrl+C in that window after landing.' -ForegroundColor Green
    }
    'connection' {
        Write-Host 'Testing Crazyradio/Crazyflie connection. No flight commands are sent.' -ForegroundColor Cyan
        & $Python $Supervisor --uri $Uri
        exit $LASTEXITCODE
    }
    'flow-deck' {
        Write-Host 'Reading Flow Deck telemetry. No flight commands are sent.' -ForegroundColor Cyan
        & $Python (Join-Path $ProjectRoot 'Hardware_Implementation\diagnostics\flow_deck_test.py') --uri $Uri
        exit $LASTEXITCODE
    }
    'bridge' {
        $Host.UI.RawUI.WindowTitle = 'SwarmGesture - Crazyflie fisico'
        $bridgeArgs = @('-m', $Bridge, '--uri', $Uri, '--distro', $Distribution)
        if ($Scale -gt 0) { $bridgeArgs += @('--scale', $Scale) }
        & $Python @bridgeArgs
        if ($LASTEXITCODE -ne 0) { throw "Crazyflie radio bridge exited with status $LASTEXITCODE." }
    }
    'telemetry' {
        Write-Host "Starting read-only telemetry for $DroneName -> ${TelemetryHost}:5056." -ForegroundColor Cyan
        & $Python -m $Telemetry --uri $Uri --drone-name $DroneName --host $TelemetryHost
    }
    'virtual-link' {
        $windowsScript = [IO.Path]::GetFullPath((Join-Path $ProjectRoot 'simulation\launch\start_hardware_link.sh'))
        if ($windowsScript -notmatch '^(?<drive>[A-Za-z]):(?<path>.*)$') { throw "Project path is not on a mounted Windows drive: $windowsScript" }
        $linuxScript = "/mnt/$($Matches.drive.ToLower())$($Matches.path -replace '\\','/')"
        Write-Host 'Starting virtual TF -> hardware Twist adapter in ROS 2.' -ForegroundColor Cyan
        & wsl.exe -d $Distribution -- bash $linuxScript
        if ($LASTEXITCODE -ne 0) { throw "WSL virtual hardware link exited with status $LASTEXITCODE." }
    }
    'enable' { & $Python -m Hardware_Implementation.send_radio_command enable }
    'takeoff' { & $Python -m Hardware_Implementation.send_radio_command takeoff }
    'land' { & $Python -m Hardware_Implementation.send_radio_command land }
    'emergency-stop' { & $Python -m Hardware_Implementation.send_radio_command emergency }
    'clean' {
        Write-Host 'Hardware cleanup: stop only launcher-owned Python processes if present.' -ForegroundColor Cyan
        $processes = Get-CimInstance Win32_Process | Where-Object {
            $_.Name -match '^python(\.exe)?$' -and $_.CommandLine -match 'Hardware_Implementation\.crazyflie_ros_bridge|Hardware_Implementation\.telemetry\.telemetry_sender|Hardware_Implementation.*test_supervisor\.py'
        }
        foreach ($process in $processes) {
            Write-Host "Stopping PID $($process.ProcessId): $($process.CommandLine)"
            Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
        }
        if (-not $processes) { Write-Host 'No hardware launcher process found.' }
    }
}
