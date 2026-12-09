# SwarmGesture: launch the four terminals for the 19-drone demo.
# Shared launcher internals; root shortcuts select normal startup or the tools menu.
param(
    [ValidateSet('start', 'ros', 'bridge', 'markers', 'webcam', 'menu')]
    [string]$Role = 'start',
    [ValidateSet('animations', 'heart', 'static', 'snake', 'snake-player', 'hub')]
    [string]$FormationMode = 'animations',
    [ValidateSet('physics', 'preview')]
    [string]$SimulationProfile = 'preview',
    [switch]$NoRviz
)

$ErrorActionPreference = 'Stop'
$Distribution = 'SwarmGesture-Ubuntu'
$ProjectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))
$SimulationDir = Join-Path $ProjectRoot 'simulation'
$SimulationLaunchDir = Join-Path $SimulationDir 'launch'
$WindowsPython = $null

function Resolve-WindowsPython {
    $candidates = @((Join-Path $ProjectRoot '.venv\Scripts\python.exe'))
    $installed = Get-Command python -ErrorAction SilentlyContinue
    if ($installed) { $candidates += $installed.Source }
    $probe = @'
import sys
try:
    import cv2, joblib, mediapipe, numpy, sklearn
except Exception:
    sys.exit(1)
'@
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (-not (Test-Path -LiteralPath $candidate)) { continue }
        & $candidate -c $probe
        if ($LASTEXITCODE -eq 0) { return $candidate }
    }
    throw 'No Windows Python with the camera/ML dependencies was found. Install requirements.txt in your chosen Python environment, then retry.'
}

function Launch-Window([string]$WindowRole) {
    # Start-Process needs explicit double quotes around a -File path containing spaces.
    $arguments = '-NoExit -NoProfile -ExecutionPolicy Bypass -File "{0}" -Role {1} -FormationMode {2} -SimulationProfile {3}' -f $PSCommandPath, $WindowRole, $FormationMode, $SimulationProfile
    if ($NoRviz) { $arguments += ' -NoRviz' }
    Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments -WorkingDirectory $ProjectRoot | Out-Null
}

function Test-WSLg {
    # Initializing a distro alone doesn't guarantee its GUI server is healthy.
    $displayValue = & wsl.exe -d $Distribution -- printenv DISPLAY
    $displayStatus = $LASTEXITCODE
    & wsl.exe -d $Distribution -- test -S /tmp/.X11-unix/X0
    $socketStatus = $LASTEXITCODE
    if ($displayStatus -ne 0) { $displayValue = '<unset>' }
    Write-Host "WSLg: DISPLAY=$displayValue; X11 socket exit status=$socketStatus (0 means ready)"
    if (($socketStatus -ne 0) -or ($displayValue -ne ':0')) {
        throw 'WSLg display configuration is unexpected. Close the windows and use WSL recovery in SwarmGesture-Tools.cmd.'
    }
    & wsl.exe -d $Distribution -- which xdpyinfo 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw 'The WSLg diagnostic xdpyinfo is missing. Install x11-utils in SwarmGesture-Ubuntu, then retry.'
    }
    # A stale socket can exist even when WSLg cannot accept connections.
    # Give cold-start graphics time to initialize before recommending recovery.
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        & wsl.exe -d $Distribution -- timeout 8 xdpyinfo -display ':0' 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { return }
        if ($attempt -lt 3) {
            Write-Host "Waiting for WSLg display connections (attempt $attempt of 3)..." -ForegroundColor Yellow
            Start-Sleep -Seconds 2
        }
    }
    throw 'WSLg did not accept display connections after three attempts. Stop the project, then use SwarmGesture-Tools.cmd option 6 to recover graphics. Recovery stops all WSL programs, including Docker. For a run without RViz, use this launcher with -NoRviz.'
}

function Run-UbuntuScript([string]$ScriptName) {
    $windowsScript = Join-Path $SimulationLaunchDir $ScriptName
    if (-not (Test-Path -LiteralPath $windowsScript)) {
        throw "Missing file: $windowsScript"
    }

    # Convert C:\... to /mnt/c/...; handles spaces in the repo path.
    $convertedPath = & wsl.exe -d $Distribution -- wslpath -a $windowsScript
    if ($LASTEXITCODE -ne 0 -or -not $convertedPath) {
        throw "Could not convert the path to WSL: $windowsScript"
    }
    $linuxScript = ($convertedPath | Select-Object -Last 1).Trim()
    if ($ScriptName -eq 'start_bridge.sh') {
        & wsl.exe -d $Distribution -- bash $linuxScript $FormationMode
    } elseif ($ScriptName -eq 'start_ros.sh') {
        $rvizValue = if ($NoRviz) { 'False' } else { 'True' }
        $sceneValue = if ($FormationMode -in @('snake','snake-player','hub')) { $FormationMode } else { 'formations' }
        & wsl.exe -d $Distribution -- bash $linuxScript $SimulationProfile $rvizValue $sceneValue
    } elseif ($ScriptName -eq 'start_markers.sh' -and $FormationMode -eq 'hub') {
        & wsl.exe -d $Distribution -- bash $linuxScript hub
    } else {
        & wsl.exe -d $Distribution -- bash $linuxScript
    }
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Ubuntu script exited with status $LASTEXITCODE" -ForegroundColor Yellow
    }
}

switch ($Role) {
    'menu' {
        Write-Host 'SwarmGesture optional tools' -ForegroundColor Cyan
        Write-Host '1. Start unified gesture hub (formations / Snake / follow)'
        Write-Host '2. Start automatic Snake animation'
        Write-Host '3. Start hand-controlled Snake game'
        Write-Host '4. Start physics simulation'
        Write-Host '5. Restart only a stopped bridge'
        Write-Host '6. Recover WSL graphics (stops all WSL programs; confirmation follows)'
        Write-Host '7. Start standalone formations (previous controls)'
        Write-Host '8. Gesture lab (record / evaluate / preview custom poses)'
        Write-Host '0. Exit'
        $selection = Read-Host 'Choose an option'
        switch ($selection) {
            '1' { & $PSCommandPath -Role start -FormationMode hub }
            '2' { & $PSCommandPath -Role start -FormationMode snake }
            '3' { & $PSCommandPath -Role start -FormationMode snake-player }
            '4' { & $PSCommandPath -Role start -SimulationProfile physics }
            '5' {
                Write-Host 'Land and stop the old bridge with Ctrl+C first.'
                Write-Host '1. Formations   2. Automatic Snake   3. Hand Snake   4. Unified hub'
                $bridgeMode = Read-Host 'Bridge mode'
                switch ($bridgeMode) {
                    '1' { $FormationMode = 'animations' }
                    '2' { $FormationMode = 'snake' }
                    '3' { $FormationMode = 'snake-player' }
                    '4' { $FormationMode = 'hub' }
                    default { Write-Host 'No bridge started.'; return }
                }
                Launch-Window 'bridge'
            }
            '6' { & (Join-Path $PSScriptRoot 'Start-SwarmGesture-Clean.cmd') }
            '7' { & $PSCommandPath -Role start -FormationMode animations }
            '8' {
                Set-Location -LiteralPath $ProjectRoot
                $WindowsPython = Resolve-WindowsPython
                & $WindowsPython tools/gestures/gesture_lab.py
            }
            '0' { return }
            default { Write-Host 'No action selected.' }
        }
    }
    'start' {
        if ($FormationMode -in @('snake','snake-player','hub') -and $SimulationProfile -ne 'preview') {
            throw 'Snake and the gesture hub support only the ideal preview profile.'
        }
        $required = @(
            'simulation\config\crazyflies.yaml',
            'simulation\config\swarmgesture.rviz',
            'simulation\controllers\gesture_bridge.py',
            'simulation\controllers\heart_animation_bridge.py',
            'simulation\controllers\formation_animation_bridge.py',
            'simulation\controllers\smooth_animation_bridge.py',
            'simulation\core\continuous_trajectories.py',
            'simulation\core\formation_registry.py',
            'simulation\core\playback_controls.py',
            'simulation\formations\__init__.py',
            'simulation\formations\heart.py',
            'simulation\formations\sine.py',
            'simulation\formations\spiral.py',
            'simulation\formations\moon.py',
            'simulation\formations\helix.py',
            'simulation\formations\clock.py',
            'simulation\runtime\__init__.py',
            'simulation\runtime\playback.py',
            'simulation\runtime\joined_transitions.py',
            'simulation\core\blended_transitions.py',
            'simulation\launch\choreography_preview.launch.py',
            'simulation\servers\preview_server.py',
            'simulation\visualization\drone_markers.py',
            'simulation\visualization\formation_colors.py',
            'simulation\launch\start_ros.sh',
            'simulation\launch\start_bridge.sh',
            'simulation\launch\start_markers.sh',
            'app\gesture_sender.py',
            'app\hand_steering.py',
            'app\hand_tracking.py',
            'app\camera_capture.py',
            'app\body_tracking.py',
            'app\gesture_practice.py',
            'app\follow_selection.py',
            'app\pointing_direction.py',
            'app\gesture_features.py',
            'app\gesture_gate.py',
            'app\two_hand_gesture.py',
            'app\two_hand_features.py',
            'app\model_features.py',
            'app\control_guide.py',
            'app\hub_dashboard.py',
            'app\drone_view.py',
            'app\follow_calibration.py',
            'simulation\core\follow_status.py',
            'simulation\core\follow_demo.py',
            'simulation\visualization\follow_target.py',
            'models\hand_landmarker.task',
            'models\gesture_svm_mirrored.joblib'
        )
        if ($FormationMode -eq 'snake') {
            $required += @('simulation\controllers\snake_controller.py','simulation\servers\snake_preview_server.py',
                'simulation\visualization\snake_markers.py','simulation\launch\start_snake_markers.sh',
                'simulation\runtime\snake_scene.py','simulation\scenes\snake.py',
                'simulation\scenes\__init__.py','simulation\scenes\snake_routes.py','simulation\scenes\trajectories.py','simulation\config\snake-smooth.rviz')
        }
        if ($FormationMode -eq 'snake-player') {
            $required += @('simulation\controllers\play_snake_controller.py','simulation\servers\play_snake_server.py','simulation\visualization\play_snake_markers.py',
                'simulation\scenes\play_snake.py','simulation\runtime\play_snake.py',
                'simulation\config\snake-player.yaml','simulation\config\snake-player.rviz','simulation\launch\start_play_snake_markers.sh')
        }
        if ($FormationMode -eq 'hub') {
            $required += @('app\hub_input.py','app\hub_link.py','app\hand_commands.py',
                'simulation\controllers\hub_controller.py','simulation\controllers\hand_follow_controller.py',
                'simulation\controllers\play_snake_controller.py','simulation\servers\hub_server.py',
                'simulation\runtime\hub_snake.py','simulation\runtime\hand_follow.py',
                'simulation\runtime\hub_app.py','simulation\tools\hub_console.py',
                'simulation\scenes\hub_snake.py','simulation\core\hub_protocol.py',
                'simulation\core\preview_client.py',
                'simulation\core\follow_motion.py','simulation\core\fleet_subset.py',
                'simulation\visualization\hub_markers.py','simulation\config\hub.rviz')
        }
        foreach ($relativePath in $required) {
            $fullPath = Join-Path $ProjectRoot $relativePath
            if (-not (Test-Path -LiteralPath $fullPath)) {
                Write-Host "Missing file: $fullPath" -ForegroundColor Red
                Write-Host 'Keep the project folder layout intact and check the missing file above.'
                exit 1
            }
        }
        if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) {
            Write-Host 'wsl.exe not found on PATH.' -ForegroundColor Red
            exit 1
        }
        $WindowsPython = Resolve-WindowsPython
        Write-Host "Using Windows Python: $WindowsPython"

        $fleetCount = if ($FormationMode -eq 'snake-player') { 8 } else { 19 }
        Write-Host "Starting SwarmGesture ($fleetCount drones, formation mode=$FormationMode, profile=$SimulationProfile, simulation only)..."
        if (-not $NoRviz) { Test-WSLg }
        & wsl.exe -d $Distribution --exec pgrep -f '^(/usr/bin/python3 /opt/ros/jazzy/lib/crazyflie_sim/crazyflie_server|/usr/bin/python3 .*/(preview_server|snake_preview_server|play_snake_server|hub_server)\.py|(/usr/bin/python3|python3) -m simulation\.servers\.(preview_server|snake_preview_server|play_snake_server|hub_server))( |$)' | Out-Null
        if ($LASTEXITCODE -eq 0) {
            Write-Host 'SwarmGesture is already running. Reuse the open terminals.' -ForegroundColor Yellow
            Write-Host 'For a full restart: land, stop the bridge, then stop ROS, markers and webcam before launching again.'
            Write-Host 'For a controller-only restart: land, stop the bridge, then use bridge restart in SwarmGesture-Tools.cmd.'
            return
        }
        Launch-Window 'ros'
        Start-Sleep -Seconds 12  # Cold-start ROS and WSLg can need longer than 6 seconds.
        Launch-Window 'bridge'
        Start-Sleep -Seconds 2
        Launch-Window 'markers'
        Start-Sleep -Seconds 2
        Launch-Window 'webcam'
        Write-Host 'Opened four terminals.'
        if ($FormationMode -eq 'hub') {
            Write-Host 'Use Enable sending in the control panel (or E); 1=formations, 2=Snake, 3=follow.'
            Write-Host 'Formations/Snake start takeoff; Follow asks 1=Hand / 2=Body / 3=3D demo first. Two fists held 1.2 seconds ends the run and opens the menu. Palm/single fist do nothing.'
            return
        }
        Write-Host "1. In the BRIDGE terminal, wait for 'Listening on UDP' and enter: a"
        Write-Host '2. Click the webcam window and press E to enable gesture sending.'
        Write-Host '3. Use x + Enter in the bridge terminal to land. Ctrl+C stops each program.'
    }
    'ros' {
        $Host.UI.RawUI.WindowTitle = "SwarmGesture 1 - ROS + RViz ($SimulationProfile)"
        $fleetCount = if ($FormationMode -eq 'snake-player') { 8 } else { 19 }
        Write-Host "ROS + RViz ($fleetCount simulated drones), profile=$SimulationProfile" -ForegroundColor Cyan
        Run-UbuntuScript 'start_ros.sh'
    }
    'bridge' {
        $Host.UI.RawUI.WindowTitle = "SwarmGesture 2 - Gesture Bridge ($FormationMode)"
        if ($FormationMode -eq 'hub') { $Host.UI.RawUI.WindowTitle = 'SwarmGesture 2 - Hub Status Console' }
        Write-Host "Formation mode: $FormationMode (animations = heart + sine + spiral + moon + 3D helix; heart = heart only; static = all static)." -ForegroundColor Cyan
        Write-Host "When 'Listening on UDP' appears, type a and press Enter." -ForegroundColor Cyan
        Write-Host 'Use x + Enter to return to grid and land.' -ForegroundColor Cyan
        if ($FormationMode -eq 'animations') {
            Write-Host 'Preview: speed 0.5..1.25 while grounded; moon, helix or demo / demo off after takeoff; status.' -ForegroundColor Cyan
        }
        if ($FormationMode -eq 'snake') {
            Write-Host 'Autonomous grid Snake: one=takeoff; peace/three/OK=start; fist=grid; palm=land.' -ForegroundColor Cyan
            Write-Host 'Keyboard: snake=start; grid; count 3..15 or seed INTEGER while grounded; status.' -ForegroundColor Cyan
        }
        if ($FormationMode -eq 'snake-player') {
            Write-Host 'Hand Snake: 8 drones, one snake. Peace=start; point one finger and move hand left/right/up/down.' -ForegroundColor Cyan
            Write-Host 'Point index finger to steer. Single fist=keep heading; palm=land.' -ForegroundColor Cyan
        }
        if ($FormationMode -eq 'hub') {
            Write-Host 'Unified hub: E in webcam, then 1/2/3 to choose a mode.' -ForegroundColor Cyan
            Write-Host 'Formations/Snake take off directly; Follow asks Hand, Body or the RViz 3D demo. Two fists=end run and ground menu; palm/single fist=no command.' -ForegroundColor Cyan
        }
        Run-UbuntuScript 'start_bridge.sh'
    }
    'markers' {
        $Host.UI.RawUI.WindowTitle = 'SwarmGesture 3 - Colored Drones'
        Write-Host 'Publishing pose-synchronized animated colors to RViz.' -ForegroundColor Cyan
        if ($FormationMode -eq 'snake-player') { Run-UbuntuScript 'start_play_snake_markers.sh' }
        elseif ($FormationMode -eq 'snake') { Run-UbuntuScript 'start_snake_markers.sh' }
        else { Run-UbuntuScript 'start_markers.sh' }
    }
    'webcam' {
        $Host.UI.RawUI.WindowTitle = 'SwarmGesture 4 - Webcam'
        Set-Location -LiteralPath $ProjectRoot
        $WindowsPython = Resolve-WindowsPython
        $ipOutput = & wsl.exe -d $Distribution -- hostname -I
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not retrieve the current WSL IP address.'
        }
        $ipv4 = @(($ipOutput -split '\s+') | Where-Object { $_ -match '^\d{1,3}(\.\d{1,3}){3}$' })
        if ($ipv4.Count -eq 0) {
            throw "No IPv4 address found in WSL output: $ipOutput"
        }
        $WSL_IP = $ipv4[0]
        Write-Host "Sending to WSL at $WSL_IP" -ForegroundColor Cyan
        Write-Host 'Use Enable sending in the hub panel, or press E inside the camera window.' -ForegroundColor Cyan
        $senderArgs = @('-m','app.gesture_sender','--model','models/gesture_svm_mirrored.joblib','--send','--host',$WSL_IP)
        if ($FormationMode -eq 'hub') { $senderArgs += @('--hub','--hub-hosts') + $ipv4 }
        if ($FormationMode -eq 'animations' -and $SimulationProfile -eq 'preview') { $senderArgs += '--two-hands' }
        if ($FormationMode -eq 'snake-player') { $senderArgs += '--snake-player' }
        & $WindowsPython @senderArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Host 'Webcam exited with an error; inspect the lines above.' -ForegroundColor Yellow
        }
    }
}
