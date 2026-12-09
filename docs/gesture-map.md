# Gesture map and recognition milestone

Keep the existing shortcuts while adding custom poses gradually. Not every
formation needs two hands. The two-hand Heart is an additional shortcut once
its candidate has been recorded, evaluated, previewed and enabled.

## Unified hub

| Context | Pose | Action |
| --- | --- | --- |
| Ground menu | One index finger | Start Formations and take off |
| Ground menu | Peace / two fingers | Take off and start Snake |
| Ground menu | Three fingers | Open grounded Follow choice |
| Follow choice | One finger | Start Hand following and take off |
| Follow choice | Peace / two fingers | Start Body following and take off |
| Follow choice | Three fingers (after changing/releasing the selecting pose) | Start 3D RViz following demo |
| Any mode | Two fists held 1.2 seconds | Return to grid, land, open menu |
| Any mode | Open palm or single fist | No command |
| Formations | Peace | Pulsing Heart |
| Formations | Three fingers | Traveling Sine |
| Formations | OK | Rotating Spiral |
| Formations | Two peace signs | Moon phases |
| Formations | Two OK signs | Moving 3D Helix |
| Formations | Index finger pointing at the other closed hand's wrist | Clock |
| Formations, after custom model activation | Two-hand heart shape | Heart, in addition to peace |
| Snake, after completed game/grid return | Peace | Restart game |
| Snake, playing | Point index finger or thumb left/right/up/down; hold briefly | Steer by pointing direction |
| Follow, after takeoff | Move one hand in any pose | Follow horizontally/vertically |

Formations/Snake selection launches the active drones automatically; Follow first asks Hand or Body. Hands can stay visible;
there is no separate arming or takeoff pose. Normal
commands require a stable 0.7-second hold. Two fists takes priority over custom
formation recognition. Palm and single fist are ignored.
E enables sending in the normal
webcam; X requests landing; Q closes it.

A custom model replaces the built-in two-hand pose only for formations it
covers. For example, a Heart-only model keeps two peace signs for Moon and two
OK signs for Helix. Single-hand formation shortcuts remain available.

## First acceptance pass

1. Land, then close the normal webcam to free the camera.
2. Open `SwarmGesture-Tools.cmd`, option **8**, then **6 Preview current controls**.
3. Remove hands briefly, then check every formation pose and the reserved
   palm/fist/two-fist/two-index poses. Unknown and near-miss poses should produce
   no stable command. This is a camera-only formation context: menu/control labels
   appear but do not switch modes or move drones.
4. Close the preview. Use **1 Record heart + unknown** for a fresh independent
   session after changing position or lighting. The lab status counts sessions
   with at least 30 valid samples per label; extra frames in one session do not
   replace independent sessions.
5. Use **3 Train candidate**, **4 Preview candidate**, then **5 Enable candidate**
   after confirming recognition and reserved controls. Restart the normal webcam
   to load the enabled model.
6. In the simulation, verify automatic mode takeoff, all formations, ignored
   palm/single fist, two-fist landing/menu, automatic Snake start and Follow.
   Clock uses checked grid routes; the
   five looping animations use direct joined transitions.

Record confusion between poses and accidental stable commands, not just correct
predictions. A second participant and different lighting/backgrounds are the
next evaluation step. The automated checks do not replace this visual test.

For individual commands and the recording walkthrough, see
[Gesture Lab](gesture-lab.md). Body following is implemented separately from Gesture Lab; see [body following](body-follow.md).
Interlocking rings remain a future scene.
