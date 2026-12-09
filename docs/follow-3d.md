# Following a movable target in 3D

This simulation exercise separates the follow controller from camera perception.
It uses a world-frame target in metres, so the drone can move in X, Y and Z.
Existing webcam Hand and Body following keep their camera-plane behavior.

## Try the RViz demo

1. Start the normal project and enable gestures.
2. From the ground menu, hold **three fingers** to open Follow.
3. Change/release the pose briefly, then hold **three fingers** again for **3D demo**.
   The selecting gesture must change before a second selection is accepted.
4. Wait for the one drone to take off. In RViz select **Interact** (shortcut I).
5. Drag the red/green/blue X/Y/Z arrows on the blue destination box.
   A solid person/block proxy moves smoothly towards that destination, and the
   drone follows it. The main panel shows the same measured drone and proxy.
6. Hold **two fists** to end, return to grid, land and reopen the menu.

The saved RViz configuration includes both the interactive destination and the
person markers. Use an angled RViz camera view to see depth movement clearly.
The main panel automatically selects its angled view when entering the demo.

## What is being tested

The desired drone point is two metres behind the proxy along **world Y**; it is
a fixed offset, independent of the person's heading or a drone-mounted camera.
Dragging sets a destination, rather than teleporting a person into the drone.
The proxy normally moves at up to 0.35 m/s, with a demo-only near-side Y clamp relative
to the drone. The destination is bounded to X=-3.5..3.5, Y=-1.5..3.5,
Z=1.8..4.8 metres. The drone target is correspondingly offset in Y.

The 3D planner preserves position/velocity/acceleration at segment joins and
checks speed and workspace bounds. It uses vector speed/acceleration limits;
the existing hand/body camera-plane planner is retained. The other eighteen
drones stay grounded. Camera steering packets cannot move the 3D demo target.

The two-metre offset is a goal, not an instantaneous separation guarantee.
Automated native tests check actual person/drone clearance and all three motion
axes while processing real interactive-marker feedback. These checks cover an
ideal simulator and the tested paths, not real-human flight clearance or general
obstacle avoidance.

## Moving from simulation to a drone camera

A drone camera can provide a person's image position, but a metric 3D target also
needs distance. [MediaPipe's pose world landmarks](https://developers.google.com/edge/mediapipe/solutions/vision/pose_landmarker)
are relative to the midpoint of the hips; their presence does not provide the
person's absolute camera-relative position. A depth/stereo sensor, known-size
marker, or calibrated range estimate is a separate perception input.

The eventual pipeline is:

```mermaid
flowchart LR
  C[Drone camera and range estimate] --> R[Person XYZ in camera frame]
  R --> T[Camera-to-drone transform and drone world pose]
  T --> F[World-frame follow target]
  S[RViz person proxy] --> F
  F --> P[Bounded follow planner]
  P --> D[Flight controller]
```

The current Python vision code runs on the computer. A practical first hardware
integration can stream the onboard camera to the computer and send control
targets back; [Bitcraze's AI-deck guide](https://www.bitcraze.io/documentation/tutorials/getting-started-with-aideck/)
describes the camera-streaming path. Onboard inference and a real position
estimator require separate hardware integration and validation. Nothing in this
demo flashes firmware or connects the simulator to the radio.

## Code and evidence

`simulation/core/follow_demo.py` owns the bounded proxy and follow offset.
`simulation/visualization/follow_target.py` hosts the RViz marker server.
`HubApp` supplies metric targets through the existing one-drone follow lifecycle.
The UDP `select_follow_demo` action selects the demo; metric target updates stay
inside the simulator rather than accepting arbitrary camera XYZ packets.

The isolated domain-92 check `python3 -m simulation.checks.check_follow_3d` tests
real ROS interactive-marker feedback, movement on all three axes, actual proxy
clearance, ignored camera inputs, parked drones and cleanup on two-fist exit.
The RViz marker server uses the installed `ros-jazzy-interactive-markers` package.
Its report is `reports/simulation/follow-3d.json`. Restart simulator, markers,
RViz and webcam after landing to load this update; no WSL shutdown is needed.
