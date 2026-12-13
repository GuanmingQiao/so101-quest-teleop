# Development log

Test results and decisions in the order they were made. Setup is in [SETUP.md](SETUP.md); how the pieces fit is in [ARCHITECTURE.md](ARCHITECTURE.md).

Laptop: ROG Strix G634JZ, i9-13980HX, RTX 4080 Laptop (12 GB), 30 GiB RAM, no swap, Ubuntu 22.04.5, driver 580.196.07, graphics mode `on-demand`.

## 1.1 Seeed project on Ubuntu with keyboard episode: PASS (2026-12-07)

Versions: Isaac Sim 6.2.0 (zip MD5 matched the download page), Seeed `rebot-arm-dli-isaacsim` commit 6235773, Seeed LeRobot commit d490e47 (LeRobot 0.7.1), uv 0.13.12, Python 3.12.16, torch 2.15.0+cu132.

- Isaac Sim compatibility check: PASSED. Used the NVIDIA GPU and skipped the Intel one. Warnings: CPU governor is `powersave`, PCIe link x8 of x16, IOMMU on. GPU memory and RAM rated "enough, more recommended" (minimums 10 GB and 32 GB).
- LeRobot needed `build-essential` and `linux-headers-$(uname -r)` to build `evdev`.
- Dataset-writer patch applied (4 edits); saving worked.
- First launch took about 2.5 minutes before the scene appeared, and the desktop showed "not responding" during it. Choose Wait.
- Keyboard run: `--no-start-bridge --single-viewport --realtime-renderer`, press Y for keyboard mode (tap once; the status lines change from `HOLD` to `KB`), T to start and stop recording. One episode saved: 168 frames at 30 fps.
- `check_frames.py` mean change versus frame 0 (0 to 255 scale): front 17.2 to 21.8, external 4.2 to 6.4, state up to 7.6. Both cameras change.

Open observation: an earlier run ended with "Non-finite joint values detected (the arm was likely driven into the geometry)". Not reproduced in the recorded run. Watch for it in 5.1.

## 1.2 Connector environment: PASS (2026-12-07)

Environment: `teleop_connector/.venv`, Python 3.12.16, installed with `uv pip install -e ~/rebot_lerobot/lerobot[kinematics] "isaaccapture[cloudxr,retargeters-lite]~=1.8.0" --extra-index-url https://pypi.nvidia.com --prerelease=allow --index-strategy unsafe-best-match`. Full pins are in `teleop_connector/requirements.lock.txt`.

| Package | Version |
|---|---|
| isaaccapture | 1.8.174a1 (pre-release, from the NVIDIA index) |
| lerobot (Seeed fork, editable) | 0.7.1 |
| placo | 0.9.15 |
| numpy | 2.2.6 |
| torch | 2.15.0 |

- `isaaccapture` and `lerobot.model.kinematics.RobotKinematics` import without errors.
- Found in the installed code: `SO101ClutchRetargeter`, `SO101GripperRetargeter`, `DefaultTeleopStateManager` (Isaac Capture) and `EEBoundsAndSafety` (LeRobot), as the design assumes.
- The old `isaacteleop` import name still works but is deprecated and will be removed in 1.9. Use `isaaccapture`.
- The `a1` pre-release means API changes are likely. Keep the pin.
- Not yet checked: the CloudXR runtime download and licence (task 1.3), and that `EEBoundsAndSafety` can clip instead of raise (design D4).

## 1.3 CloudXR and Quest 3 controller input: PASS (2026-12-07)

- CloudXR runtime 6.4.1, started with `python -m isaaccapture.cloudxr.service start --accept-eula --host-client` (EULA accepted by the user on first run). Web client served at `https://<laptop-IP>:48322/client/`; the Quest accepts the certificate at `https://<laptop-IP>:48322/` first.
- Firewall: `ufw` was active; opened UDP 47998 and TCP 49100 and 48322.
- **Network: the school Wi-Fi (NYP) made the laptop unreachable from the Quest** (client isolation or separate segments). Both devices worked on an iPhone hotspot (laptop 172.20.10.2). The hotspot ran on 2.4 GHz; the stream was not tested for smoothness. CloudXR must be restarted after the laptop's address changes (`service stop`, then `start`).
- `scripts/check_controller.py` (with `source ~/.cloudxr/run/cloudxr.env`) printed the right controller's grip pose, trigger (0.0 to 1.0), squeeze (0.0 to 1.0 once the grip was pressed), A, B and thumbstick values. Some readings were invalid during brief tracking loss. Thumbstick click and the menu button were not pressed (menu is on the left controller).

## 1.4 What the headset shows: PASS (2026-12-07)

- With the CloudXR session connected and no renderer running, the Quest 3 shows **passthrough** (the room), and the laptop screen, including small terminal text, is readable through it. The design's intended setup works, so none of the D10 fallbacks are needed.
- Tracking while looking at the monitor and moving the controller (20 s): 72 readings, 58 valid (81%), 14 marked invalid, none reported as untracked. Brief invalid readings are expected when the controller leaves the headset cameras' view. The connector must hold position on invalid input (spec: loss-of-input behaviour), and task 5.2 should check how often this happens at the real working position.

## 1.5 Clutch, gripper and session state outside Isaac Lab: PASS (2026-12-07)

Script: `scripts/check_clutch.py` (Isaac Capture's `SO101ClutchRetargeter`, `SO101GripperRetargeter` and `DefaultTeleopStateManager` wired through `TeleopSession`, with a placeholder home pose at (0.20, 0.0, 0.15) m and no rebase to the robot frame, so only changes in pose matter here).

| Behaviour | Result |
|---|---|
| Session starts `stopped` and the arm does not move | Verified |
| A toggles stopped, paused, running, paused | Verified |
| Engaging the clutch (right grip) does not jump | Verified: pose unchanged on the engage frame |
| Hand motion moves the pose while gripped | Verified |
| Releasing holds the pose; re-gripping after moving the hand continues from the held pose | Verified |
| B resets the pose to home | Verified |
| Trigger sets jaw closedness continuously (0.0 to 1.0) | Verified |
| Grip while `paused` does not engage | Verified (29 readings, never engaged); the operator reported gripping |
| Stop | Verified with **A and B pressed together** |

- **Right thumbstick click is not received** (0.0 in every run, while stick movement works), so the web client apparently does not pass that button on. The default state manager treats a missing kill input as `stopped`, so a kill button mapped to an untracked controller keeps the session stopped permanently. The first run did exactly that with kill on the left X button.
- Button map for the connector: right grip = clutch, right trigger = jaw, right A = run/pause, right B = reset, right A+B = stop. Single controller only.
- `kill` also emits a reset pulse, so a stop sends the arm home.
- Not tested: left controller buttons, the `--position-scale` option, and pose output in the robot frame (tasks 3.x and 4.1).

## 1.6 Isaac Sim recording with a CloudXR session: PASS (2026-12-07)

The 10-minute duration was dropped from the task by the user. What was measured:

- **GPU memory:** peak 3.77 GB of 12 GB with Isaac Sim recording and a live Quest controller session (11-minute log, 326 samples; Isaac Sim ran for about the first three minutes of it). Free RAM stayed above 18.6 GB. Encoder use at most 6%.
- **Recording speed was the problem, not memory.** Captured frames per real second (the dataset assumes 30): 10.0 originally, measured with the headset session running. Profile (per recorded frame, 33 ms of simulated time): 3 paced physics steps 25 ms, drawing about 23 ms, saving images and statistics about 17 ms, all in series.
- **Fixes (local patches to Seeed's project, kept in `teleop_connector/patches/`):** draw the window at about 30 Hz and pace the loop against a running clock (`so101_teleop.py`), and write images on background threads (`episode_recorder.py`). Results: 14.5 after the drawing change, 18.7 after threaded writes, **27.3** after pacing. The operator reported the arm felt smoother. The patched recorder produced byte-identical image files and identical statistics to the original on synthetic frames.
- **Images hold up:** on the final episode (521 frames), mean change versus frame 0 was 15.6 to 26.9 (front) and 4.5 to 5.5 (overhead), with joint state changing by up to 80.
- The CPU `powersave` warning was not the cause: the Intel driver still boosts to 4.6 GHz, the laptop was on AC power and the GPU was not throttled.
- Not done: a sustained 10-minute run, and a run with the final connector sending commands (task 5.3).
- Seeed's own keyboard mode ignores key-repeat events, so holding a key does not move the arm continuously. Irrelevant once the Quest drives the arm.

## 1.7 Offline IK check (2026-12-06)

- Model: `so101_new_calib.urdf` from TheRobotStudio/SO-ARM100 (`Simulation/SO101/`), saved in `assets/so101/`. Its joint origins match the table in the Windows Quest guide. LeRobot's solver (placo) refuses to load without the mesh files, so the check uses `so101_kinematics_only.urdf`, the same file with the visual and collision parts removed. No meshes were downloaded.
- Scripts: `scripts/check_ik.py` (lines and twists), `scripts/check_ik_tilt.py` (hand tilt plus twist). Home for the test: shoulder_pan 0, shoulder_lift -30, elbow_flex 60, wrist_flex 40, wrist_roll 0 (URDF degrees; tip at 0.204, 0, 0.013 m). Lines are 5 cm and 10 cm in six directions, 5 mm per waypoint, each solve seeded from the last result.
- **orientation weight 0.01 (design start): no joint flips.** Largest joint change between waypoints 6.3 deg. Position error: 0 mm along x and z, up to 2.6 mm sideways (y), 6.9 mm at the far end of the 10 cm pull-back (-x, near the reach limit). The tool tilts up to 9.7 deg on 10 cm sideways moves, because the arm has five joints.
- Wrist twists of +-45 and +-90 deg with position held: roll error 0.01 deg or less, position error 0.2-0.3 mm, largest joint change 5 deg.
- Hand tilt (0-20 deg) plus twist (+-60 deg), 200 random cases, target ramped over 4 ticks: at weight 0.01 position error mean 2.3 mm, max 8.5 mm; at weight 0.003 mean 0.6 mm, max 2.4 mm. Roll error about the tool axis is mean 0.4 deg, max 2.3 deg at both weights. A single 4-tick ramp can move a joint up to about 30 deg, so the joint-step clamp (task 3.3) is required.
- Position only (weight 0): **flips and fails**. Joint changes up to 44.5 deg between waypoints, and the wrist roll stays at 0 so twists are not followed. Do not use weight 0.
- Weight 0.1 trades position for orientation: position error up to 22 mm on lines. Too high.
- **D5 choice:** keep wrist roll in the IK goal (LeRobot solver, no direct roll override). Start at orientation weight 0.003. The direct-roll fallback is not needed.

## Groups 2 and 3: connector core and SO-101 robot control (2026-12-06)

Code is in `src/teleop_connector/`, tests in `tests/` (`.venv/bin/python -m pytest`: 21 pass in about 5 s). The core (intents, interfaces, config, loop, simulated source, recording sink) imports without Isaac Capture or LeRobot; a test proves it by blocking both. Tests that need LeRobot skip themselves where it is absent.

### 3.1 FK of IK results
200 random targets within 8 deg of a seed pose: FK of the IK result reaches the target within **2 mm** (the stated tolerance; the test asserts it). Orientation is a soft goal (weight 0.003), so only position is asserted.

### 3.2 Frame and joint mapping against the Seeed scene
Scene joint frames were read from `scenes/so101_vials_sorting.usda` (`/World/Robot/joints/*`, saved in `assets/so101/scene_frames.json`) and run through Seeed's own FK chain. Compared with LeRobot FK of the `gripper_link` frame over 30 random poses, then checked on 20 held-out poses and 40 more in the test:
- **Signs: all +1.** Joint axes are all Z in the scene.
- **Offsets (sim = urdf + offset): 0 for pan, lift, elbow, wrist flex; -2.789 deg for wrist roll** (the URDF roll range is shifted by about 2.8 deg relative to the scene's). A shoulder_pan offset and a base yaw cannot be told apart, so the pan offset is fixed at 0 and the yaw takes the difference.
- **URDF base_link in the scene frame:** translation (0.0000, 0.46576, 0.00238) m, rotation -90.000 deg about z. So robot forward (+x) is world -Y, as the Windows guide inferred (it guessed -90 deg; this confirms it, plus the roll offset it did not have).
- **Error: 0.000 mm position and 0.0000 deg rotation** over all poses (the fit is exact to numerical precision). The test asserts 0.5 mm and 0.05 deg.
- Scene joint limits equal Seeed's `SO101_JOINT_RANGES_DEG` exactly; a test compares the connector's copy with the checkout's file.
- Home (sim zero pose) tip at (0.391, 0, 0.227) m in the base frame. Table top is world z = 0, i.e. z = -0.0024 m in the base frame. Workspace box (base frame): x 0.05-0.42, y +-0.30, z 0.01-0.40.
- Not yet checked on screen: the direction of wrist roll and the six move directions (task 5.1).

### 3.3 Limits
`EEBoundsAndSafety` from LeRobot (box clip, 5 mm per step, set to rate-limit instead of raising) plus a joint clamp (4 deg per step, Seeed joint ranges). The step limit is measured from the FK of the last *sent* command, so an unreachable target cannot build up. Tests with the real solver: a target 3 m away stays at the box edge; a target below the table stays above it; a 15 cm jump is approached at under 8 mm per step; a target 1.2 m out of reach gives finite commands, no joint step over 4 deg, all joints in range, and a tip that moves toward it. LeRobot logs a warning on every rate-limited step, so its logger is set to errors only.

### 3.4 Joint intents
`JointIntent` skips FK, IK and the end-effector limiter (tested with solvers that fail if called); joint ranges and the 4 deg step clamp still apply, and unknown joint names are rejected.

### Behaviour decided for later tasks
- Reset: robot control returns home at the joint step rate, ignores input from before the reset, and ignores a still-held clutch until it has been released once.
- The gripper follows `intent.gripper` whenever the sample is valid. Whether it should freeze while the session is paused is for the Quest device profile (task 4.1).

## Group 4: devices, sink and main loop (2026-12-06)

47 tests pass in about 5 s (`.venv/bin/python -m pytest`).

### 4.1 Quest controller profile
`devices/quest.py` wires Isaac Capture's `ControllersSource`, a rebase of the headset frame to the robot base frame (`XR_TO_ROBOT`: robot x = headset -z, y = -x, z = y), `SO101ClutchRetargeter`, `SO101GripperRetargeter` and `DefaultTeleopStateManager` (A run/pause, B reset, A+B stop). The clutch's measured-pose input is fed with FK of the last *sent* command (design D3).
- **Verified by replay:** the same nodes are called directly on synthetic controller samples (`QuestChain`, `tests/test_quest.py`, 14 tests). Engaging anywhere gives exactly the home pose (no jump). Hand forward/right/left/up gives robot +x/-y/+y/+z by the same distance. A 30 deg turn about the headset's up axis gives a 30 deg turn about robot z. Release, reposition and re-engage continues from the held position. Paused and stopped sessions do not engage. A half trigger gives closedness 0.5 and the jaw is frozen while paused. Reset is one pulse per B press. Untracked or invalid samples give an invalid intent.
- **Live graph smoke test** (`scripts/smoke_quest_source.py`, CloudXR running, no headset connected): the session starts, the external inputs are accepted and 15 reads return invalid intents at the home pose with no errors. **Not yet verified with the headset** (task 5.2); the headset-frame direction mapping is checked only by the replay until then.
- Decided: the gripper follows the trigger only while the session is RUNNING (spec: "while the session is running"); it returns to open on reset.
- The running/paused state is read from the session's `_last_execution_state` (a private field); if a future Isaac Capture version removes it, the gripper simply follows the trigger at all times.

### 4.2 Seeed UDP sink
`SeeedUdpSink` imports `so101_protocol.py` from the Seeed checkout and builds each datagram with its `leader_action_to_payload` (the leader values are recovered with its `rad_to_raw`), then sets `source` to `so101_connector`. The test decodes five datagrams with Seeed's own `decode_payload`: sequence 1-5, six joint positions equal to the commands, six `leader_positions` (the recorded action), the gripper openness, the timestamp. A missing checkout is reported by name.

### 4.3 Loop
`Controller.tick()` sends one command every tick, whatever the input does. Tested with the simulated source: missing or invalid input holds; after input was lost while the clutch was held, the arm stays held through recovery and a still-held clutch until the clutch is released once, then moves on the next engage; a disconnect is reported once and the arm holds; loss and recovery are each reported once; reset goes home at no more than 4 deg per step and ignores a still-held clutch and old motion; `run_forever` paces 120 ticks in 2.0 s on a fake clock and does not try to catch up after a stall longer than 0.25 s.

### 4.4 Start script
`./start_connector.sh [--config file] [--check-only]` loads `~/.cloudxr/run/cloudxr.env` and runs the connector. Before creating the sink or source it checks, and names each failure: configuration names, the Seeed project file, the SO-101 model file, `placo`/`lerobot`, `isaaccapture`, the CloudXR environment variable, CloudXR listening on TCP 48322/49100, and that Isaac Sim is listening on UDP 5015 (by trying to bind the port). Tested by removing each item in turn; with a failure, no sink is built. Live run on this laptop with CloudXR up and Isaac Sim closed: `--check-only` reported only "Isaac Sim is not listening on UDP 5015" and exited with code 2.

## 5.1 Simulated arm driven from the connector: PASS (2026-12-06)

`scripts/run_axis_test.py` drives Isaac Sim (`run_so101.sh --no-start-bridge --single-viewport --realtime-renderer`) through the real stack (simulated source, SO-101 control, Seeed UDP sink at 60 Hz): six directions of 5 cm, wrist roll +-45 deg, gripper half and fully closed, each away from home and back.
- **Numbers:** tip movement 4.9-5.0 cm in each intended direction (robot forward = world -Y, left = +X, up = +Z). The simulator's own log showed the joints following, returning to 0 after every phase, wrist roll -44.9 / +44.9 deg for twists of +45 / -45, and the jaw at 35 and 0 deg.
- **On screen (user, 2026-12-06):** forward, back, left, right, up, down and both wrist rolls moved as labelled; a positive twist (clockwise seen from behind the arm) rolls the wrist clockwise. All matched.
- **Fixed on the way:** the forward workspace limit was 0.42 m, only 3 cm beyond home, so a 5 cm forward move stopped at 2.9 cm. The arm reaches 0.43-0.47 m forward at mid heights, so the limit is now 0.44 m.
- The Isaac Sim terminal prints `[watchdog] Leader data timed out` only while the test script pauses sending between phases; the connector itself sends continuously.


## 5.2 Driving with the Quest 3 (2026-12-07, closed with one gap)

### Changes made from hardware testing
- `position_scale` 2.0 (1:1 needed too much hand movement and lost tracking); `tilt_scale` 2.0 (a wrist rarely tilts more than about 25 deg down).
- **Inverse kinematics replaced** by a direct solution (`robots/planar_ik.py`, design D5). LeRobot's one-step solver stuck in poses that blocked tilt and oscillated near the edge of reach. An added "accept only improving steps" rule made this worse by shifting the target; removed. Offline: 0.01 mm median error, 2.7 ms worst solve, no movement on 144 held targets.
- The step limit runs from the previous aim point (design D4); anti-windup only for travel beyond the workspace box.
- **Squeezing could jump the arm** (up to 62 deg in a log): the clutch kept a commanded tilt the arm had not reached. The released clutch's home now follows the arm (`anchor_clutch`). Offline test reproduces a 38 deg jump without the fix.
- The jaw now obeys the 4 deg step limit (it did not). A swing between poses could cut below the workspace floor (to 2 mm above the table); steps are now steered along the floor.

### Scenarios (hardware evidence: user reports and a 7.5-minute command log)
| Scenario | Result |
|---|---|
| Moving forward and other directions; wrist twist | Verified by the user |
| Starting up: no motion before the first squeeze | Verified (log) |
| Repositioning the hand: arm holds while released | Verified (log: only reset moved a released arm) |
| Partial trigger | Verified (user; log) |
| Reset returns home | Verified (user; log) |
| Controller loses tracking: holds, needs re-squeeze | Verified (log, 4 losses while squeezed) |
| Joint ranges and arm step limit | Verified (log: 0 range violations, 4.00 deg max) |
| Target outside workspace / below table | Box held (log); floor fix needs no separate hardware run |
| Operator can see the arm | Verified (passthrough and monitor; small screen noted as a difficulty) |
| Engaging does not jump | Failed in the first log, fixed; verified on hardware (log, 4 squeezes: at most 0.08 deg on the squeeze tick) |
| Paused session | Verified (log: grip fully squeezed while paused, never engaged) |
| Headset disconnects | Verified (log: input lost, arm held for over a minute, loss reported, session went to stopped) |
| Left controller selection | Not tried on hardware; replay tests only |

Known difficulty (user): grasping vials is hard. Not fixed; see the guide's known limits.

Observed (user): "stuck" while holding a vial. Log: tracking dropped for 0.1 s while the grip was squeezed, and the connector then ignored the still-held grip (13 s and 0.9 s) until it was released, as the spec requires. Releasing and squeezing again resumes; the vial stays held while the trigger is held.

Changed (user decision): losses shorter than 1 s (`tracking_grace_s`) now carry on without a re-squeeze; spec and design updated. Tested offline (resumes after 0.1 s and 0.98 s, not after 1 s or more). Verified with the headset: 6 dropouts of 17 to 233 ms while squeezing, and the grip was never ignored afterwards.

## 5.3 Recording (2026-12-07, closed with gaps)
Dataset `so101_vials_front_side`: episode 0 (3539 frames) has changing action and state (range 200), changing images from both cameras (front 40 to 55, external 5.6 to 7.6 mean change) and loads with `lerobot-dataset-viz` (saved to a .rrd file). Episodes 1 and 2 (457 and 166 frames) are unusable: the headset was disconnected, so action and state never change. The user closed the task with one usable episode instead of three; the reset order between episodes was not verified in a recording.

## 6.1 and 6.2 Documentation (2026-12-07)
- 6.1: [SETUP.md](SETUP.md). The user started CloudXR, Isaac Sim and the connector from fresh terminals with its commands. A fresh shell passed `--check-only` and the tests, and the patches match the Seeed checkout. One-time installation was not repeated from scratch.
- 6.2: [ARCHITECTURE.md](ARCHITECTURE.md) (section 8). A new device built only from the example in the notes drove the arm through the loop.

## Open gaps when the change was archived (2026-12-07)
- No further episodes were recorded after the three listed under 5.3 (one usable).
- The left controller was not tried on hardware; left-hand selection is covered by the replay tests only.

# VR immersive view (change add-vr-immersive-teleop)

## 1.2 Load test (2026-12-07, RTX 4080 Laptop 12 GB, AC power)
Teleoperated with the connector, recording from the keyboard. Medians while recording.

| Run | Draw every | Headset image | Sim speed | Recorded frames/s | GPU memory | Comfort (user) |
|---|---|---|---|---|---|---|
| VR 1 | 2 steps | 2048x1792 | 38% | 11.7 | not read | not noted |
| VR A (131 s) | 4 steps | 1024x896 | 78% | 23.1 | about 4.3 GB | no judder, felt fine |
| Flat B (67 s) | 4 steps | none | 82% | 24.8 | 3.9 GB | monitor |

- Run A records 7% fewer frames per second than flat-screen (limit 10%), so it meets "Usable while recording". `--xr` now defaults to its settings (`--xr-render-every 4 --xr-resolution 0.5`).
- The margin is small and the rate varies within a run (flat: 13 to 28 frames/s). Each mode was measured once.
- Neither mode runs the simulation at real time while recording.
- Draw interval and image size changed together between runs 1 and A, so their separate effects are not known.

## 1.3 Recorded images, VR and flat-screen (2026-12-07)
Datasets `so101_vr_loadtest_r05` and `so101_vr_loadtest_flat`. Both record front and external at 640x480 h264, 30 fps. Frames 0 and 800 viewed side by side: the external view has the same framing, lighting and detail; the wrist (front) view shows the finger at the same place (arm poses differ, so scenes are not pixel-matched). No headset-related object in either.

## Observed during the load test: grasp physics
User, in both flat and VR: a vial sometimes passes into the rack, and the gripper sometimes cannot lift a vial.

## 3.1 and 3.2 Vial physics (2026-12-08, headless, scripted grasps)
Test: `scripts/check_vial_physics.py` (Isaac Sim's Python, no other simulator open; about 7 minutes per variant). One setting changed at a time, in memory.

| Setup | Lying vial lifted and kept, of 48 | Released into a slot, of 9 | Into rack: side / top / shove (mm) |
|---|---|---|---|
| Unchanged | 41 (7 of 12 near the cap) | 9 | 34.7 / 33.7 / 59.6 |
| Grasp assist off | 34 | 9 | 0.6 / 9.1 / 3.5 |
| Jaw limit 0.3 N·m, assist on | 47 | 9 | 36.3 / 34.0 / 59.7 |
| Assist off, jaw 0.3 N·m | 42 | 9 | 0.6 / 1.7 / 7.6 |
| **Assist off, jaw 0.3 N·m, no vial contact cap (proposed)** | **46 (11 of 12 near the cap)** | **9** | **1.0 / 0.2 / 4.6** |
| Joint-based assist, jaw 0.3 N·m, no cap | 48 | 7 | 1.3 / 0.6 / 2.2 |

Causes:
- Rack: the grasp assist sets a held vial's pose every step, so the rack cannot stop it.
- Lifting: the assist attaches only when the vial's origin, near its tip, is within 45 mm of the gripper line; without it the 10 N·m jaw drives through the vial.
- The vials' contact impulse cap (0.05) costs lifts once the two above are fixed.

Limits:
- Scripted simulation only; not yet tried by the operator.
- The test's lifting pass mark is 80%, so the unchanged scene passes it despite the fault.
- Jaw 0.2 N·m also works (44 of 48); 0.5 N·m does not (34). This is a simulator setting, not the real servo's torque.
- With the fix the jaw stops near 13° on a vial instead of closing to 0°, so recorded actions and states differ from earlier episodes.

The operator approved the proposed fix on 2026-12-08.

## 3.3 Fix applied (2026-12-08)
`patches/so101_vial_physics.patch` applied to the Seeed checkout and the VR scene copy updated. The check passes on a copy matching both: 46/48 lifts, 9/9 slot releases, 1.0 / 0.2 / 4.6 mm into the rack (normal and VR scene). All five patches apply to a clean copy of commit 6235773.

## First hand trial in VR (2026-12-08)
User: the arm cannot really get to the bottom, and it moves up on its own while closing the gripper. Simulation speed was about 45 to 55% of real time (78% in the 1.2 load test); cause not known.

Offline replay of the connector (no simulator):
- A still target while closing the gripper: tool point moves 0.00 mm (162 targets).
- The tool point reaches the 1 cm floor from 10 to 44 cm out.
- Hand travel below the floor is discarded: after dipping 5 cm under it and returning to where the arm first touched, the arm is 5 cm up. This matches both reports; not yet confirmed with recorded controller data.

## 3.5 Floor fix (2026-12-08)
Travel below the floor is now kept (`robots/so101.py`). The same replay stays at 1 cm after the dip and return; 56 tests pass. Not yet tried by the user.

## First episode with both fixes (2026-12-08, VR over Wi-Fi)
Dataset `so101_physics_fix`: 3233 frames, success (all three vials in the rack), front and external videos 640x480 at 30 fps with all frames, action and state finite and moving.
- Recorded 22.2 frames per real second over 146 s (simulation about 74% of real time). The 1.2 flat-screen figure was 24.8; not re-measured with the new physics.
- Not recording, the simulation ran at about 45 to 55%: physics steps take about 9 ms against 3 ms while recording. Likely cause, not yet tested: the grasp guide is updated every physics step except while recording.
- The grasp guide line is visible in the external video's first frames (gone by frame 60).

## Speed: grasp guide and side camera (2026-12-08)
Runs with `--xr` and the VR scene but **Start XR not clicked** (no headset view drawn), `SO101_REPORT_RATES=1`, medians; recording runs are 8 scripted episodes (`--auto-record 8`).

| Variant | Not recording: sim speed, step / drawing step | Recording: sim speed, step / drawing step |
|---|---|---|
| Before (guide on, side camera drawn) | 62%, 7.6 / 22.5 ms | 98%, 2.4 / 17.1 ms |
| Guide off | 100%, 3.0 / 19.6 ms | 100%, 2.4 / 16.6 ms |
| Guide off, side camera not drawn | 100%, 3.2 / 18.3 ms | 100%, 2.5 / 15.4 ms |

- The guide was the cause of the slowness when not recording. It is hidden, and not updated, while recording, so it matters little there.
- The side camera saves about 1.2 ms per drawn step. Recorded front and external frames look the same as before.
- 100% is the cap, and these runs have no headset view, so a real VR session will be slower (74% recording in the episode above, before this change). Not yet re-measured with the headset.
- Applied as `patches/so101_vr_speed.patch`. The guide is now off by default with `--xr` and unchanged flat-screen; `--grasp-guide`, `--no-grasp-guide` and `--draw-side-camera` override.
- Hand session in VR over Wi-Fi after the change (15:16, no recording): median 89% of real time (one in ten samples at 71% or below), step 3.1 ms, drawing step 23.9 ms. Before: about 45 to 55%, step about 9 ms. The errors at exit followed an app shutdown request, during teardown.

## 4.1 and 4.2 Wired connection (2026-12-09)
- After a factory reset (so the user is the headset owner) and developer mode. Ubuntu needed a udev rule for Meta's USB vendor ID: `/etc/udev/rules.d/51-meta-quest.rules` with `SUBSYSTEM=="usb", ATTR{idVendor}=="2833", MODE="0660", GROUP="plugdev", TAG+="uaccess"`.
- The `coturn` package enables a system service that holds port 3478; `sudo systemctl disable --now coturn` first.
- Start order that worked: `cloudxr.service start --accept-eula --setup-oob --usb-local` (headset on, awake, joined to any Wi-Fi) opens the page and connects by itself, about a minute; then the simulator and **Start XR**; then the connector. `--defer-oob-connect` was not needed.
- Headset on a phone hotspot, laptop on a different network: connected, streamed (client address 127.0.0.1), connector passed its prerequisite check and drove the arm, and one episode was recorded in VR.
- USB link negotiated at 480 Mb/s (USB 2); CloudXR reports a faster USB root is available. Its pre-connect throughput probe was unsupported, so it flags the link health as degraded.
- Episode over the cable: 1507 frames, success, 25.4 recorded frames per real second over 59 s (median sim speed 82%, step 2.9 ms, drawing step 23.8 ms). The 1.2 flat-screen figure was 24.8; over Wi-Fi before the speed change it was 22.2.
- An episode recorded 2026-12-08 15:27 (1316 frames, marked unsuccessful) is not in the dataset: that simulator run ended while the background save was still going. Wait for `[dataset] Episode saved` before closing the simulator.

## 3.4, 4.3 and 5.3 (2026-12-09)
- 3.4 (grasping by hand, flat-screen and VR) and 4.3 (cable unplugged while engaged): reported passed by the operator. How the session was recovered after replugging was not recorded; the guide's recovery steps are untested advice.
- 5.3: three successful VR episodes over the cable with the arm moving: episodes 1 (1507 frames), 5 (1314) and 6 (1601) of `so101_physics_fix`. Images change, actions move, videos have all frames. Median recorded rate for the morning's simulator run 26.6 frames per real second (flat-screen figure 24.8).
- Also in the dataset: 2 (641 frames) and 7 (11788) marked unsuccessful; 3 (40) and 4 (383) have constant actions, and 4 is marked successful because the vials were already in the rack. Leave 3 and 4 out of training.
- 11:36: Isaac Sim reported non-finite joint values once, 17 minutes after the last recording ended.
- 5.1 (every button, grip, trigger and stick in VR leaves the viewpoint in place): reported passed by the operator; no log kept.

# VR recording frame time (change reduce-vr-recording-frame-time)

## 1.1 Baseline, desktop view on (2026-12-11, RTX 4080 Laptop 12 GB, cable)
VR session at `--xr-resolution 0.5`, one hand-driven episode (1748 frames, successful), `SO101_REPORT_RATES=1`,
`nvidia-smi dmon` once a second. Values while recording (69 s), median and 10th to 90th percentile.

| Drawing step | Plain step | Recorded frames/s | Sim speed | GPU load | GPU memory | NVENC | Power |
|---|---|---|---|---|---|---|---|
| 22.4 ms (20.3-25.3) | 3.1 ms | 25.7 (20.9-28.9) | 85% (71-97) | 55% (p90 63, max 71) | 4.3 GB | 15% | 83 W of 150 |

- The GPU was not the limit.
- Three plain steps and one drawing step add up to about 32 ms of the 33 ms budget, yet the simulation ran at 85%:
  some time is spent in the loop outside `world.step`. So a drawing step under 24 ms is not enough by itself.

## 2.2 Desktop view off in VR: FAIL (2026-12-11)
- With `--xr --no-desktop-view` and the headset session running, the dataset cameras returned no image on any step:
  1826 skipped frames, none recorded. Not seen with the view off flat-screen, or in VR mode before Start XR.
- Cameras warming up is ruled out only for the seconds the recording ran; the cause is not known.
- Seeed's recorder crashed on a missing image (it checks the size, and `None` has size 1). A fix was tried in the
  patch and removed with it, so Seeed's check is unchanged.
- Cause not proven: the renderer logged `invalid input resource for renderVar LdrColorSD` for a dataset camera.
- Without the headset, view off saved about 2.4 ms per drawing step (17.6 to 15.2, one run each), images unchanged.

## Decision (2026-12-11)
Not proceeding with either approach: turning the desktop view off breaks recording in VR, and rendering images after
the session has its own drawbacks (possible image differences, no images until rendered, an extra step). The desktop
view patch was removed, including its fix for the crash on a missing camera image.

## Headset resolution 0.5, 0.75 and 1.0 (2026-12-11)
One hand-driven VR recording each, desktop view on, values while recording (medians).

| `--xr-resolution` | Drawing step | Recorded frames/s | Sim speed | GPU load | GPU memory | Recorded for |
|---|---|---|---|---|---|---|
| 0.5 | 22.4 ms | 25.7 | 85% | 55% | 4.3 GB | 69 s |
| 0.75 | 26.3 ms | 23.5 | 78% | 69% (max 91%) | 4.8 GB | 132 s |
| 1.0 | 29.7 ms | 22.0 | 72% | 78% (max 100%) | 5.2 GB | 40 s |

- 0.75 and 1.0 both cost frame rate, although median GPU load stays below 100%. The default stays 0.5.
- The headset buffers are 2048x1792 per eye at both settings; the setting changes the GPU load, not the buffer size.

## Outcome (2026-12-11)
- No code or setting changed. `--xr-resolution` stays at 0.5 (operator's decision).
- The OpenSpec change `reduce-vr-recording-frame-time` is archived without syncing its spec deltas.
- Still open: recording in VR at 0.5 runs at about 85% of real time with about 26 frames per second.

## Isaac Lab SO-101 with Quest 3 over the cable: tests 0 to 2 (2026-12-12)
Part of exploring Isaac Lab scenes with the Quest 3 as the input device (Isaac Lab 3.1.0, task
`IsaacContrib-Stack-Cube-SO101-IK-Abs-v0`). Isaac Capture is 1.7.135 in `SETUP.md` and `requirements.lock.txt` (the
1.8.174a1 entries above are the earlier measurements). Pin to the latest tagged release.

**Test 0, prerequisites: PASS.** With the Quest plugged in and **Allow USB debugging** accepted, `adb devices` lists it as
`device`. The Isaac Capture import check also passed but is not needed: test 1 covers it.

**Test 1, Isaac Lab starts: PASS (headset not connected in that run).**
- Steps: `source ~/IsaacLab/.venv/bin/activate`, `uv sync --frozen --extra ovxr` (installs the packages), then
  `isaaclab teleop run --task IsaacContrib-Stack-Cube-SO101-IK-Abs-v0 --device cpu physics=ovphysx --ovxr`.
- It starts: `OVXR renderer ready after 240 s` (first start, later starts about 0 s), `WSS proxy listening on port
  48322`, `Isaac Capture teleoperation started`. OVXR opens no Isaac Sim window; `--ovxr_desktop_mirror` shows the
  scene on the laptop. The run over Wi-Fi was ended before a headset connected, so it did not test control. The cable
  run (test 2) was used instead, and Wi-Fi was not tried again.

**Test 2, control over the USB cable: PASS.** The arm followed the right grip (clutch) and the trigger closed the jaw.
The operator rated the frame rate satisfactory; no figures were taken during motion. With the scene idle the mirror
showed about 20 FPS main and 18 to 22 FPS render.

Working order (four steps, three environments):

1. In `teleop_connector/` (its venv): `python -m isaaccapture.cloudxr.service start --accept-eula --setup-oob --usb-local`.
   Wear the headset, close old browser tabs and accept any certificate warning, or the automation cannot find the page
   and `service status` stays `degraded`.
2. In the Isaac Lab venv: `source ~/.cloudxr/run/cloudxr.env`.
3. In the same terminal: `isaaclab teleop run --task IsaacContrib-Stack-Cube-SO101-IK-Abs-v0 --device cpu physics=ovphysx --ovxr --no-auto_launch_cloudxr --ovxr_desktop_mirror`.
4. In the headset browser open `https://127.0.0.1:48322/client/`, accept the certificate, **connect**, then press
   **Play**. The terminal prints `Teleoperation activated`.

Findings:
- **Use the flag, not the variable.** `--no-auto_launch_cloudxr` skips Isaac Lab's own CloudXR under `--ovxr`.
  `ISAACLAB_CXR_SKIP_AUTOLAUNCH=1` is only read by the non-OVXR code path and is ignored. Without the flag Isaac Lab
  fails with "A CloudXR runtime is already serving ... run_embedded cannot own one".
- **Order matters.** Pressing Play when the client had connected before Isaac Lab was ready did nothing: no
  `Teleoperation activated`, no error, and the physics rate stayed at 0.0/100 Hz. The client reports success even when
  the control channel is missing (it falls back to an older call). Connecting the client after Isaac Lab is running
  fixed it. This is consistent with the channel being created by Isaac Lab's session, but the cause is not proven.
- **No controller button starts the session** in Isaac Lab (unlike this connector, where A starts it). Start, stop and
  reset come from the client page. `B`, `P` and `R` keys are read from Isaac Sim visualizer windows; the OVXR mirror
  window is not one, so pressing `B` there did nothing.
- **Cable setup is not documented by Isaac Lab.** Its guides describe the network path only. The cable mode belongs to
  Isaac Capture's service, and Isaac Lab always starts its own CloudXR unless told not to, so this combination is ours.
- **Isaac Lab's venv also holds the Isaac Capture service** (same 1.7.135), so step 1 could run from it. Not tried.
- USB link negotiated 480 Mb/s (USB 2) with a `slow_link` warning; it did not stop the session.

Not yet done: recording (HDF5 and whether it has images), conversion to LeRobot format and a comparison with a Seeed
episode. OVXR recordings are state-only according to Isaac Lab's docs, and the SO-101 task has no cameras; both are
unchecked here.

## Isaac Lab and Quest docs, versions (2026-12-12)
- `SETUP.md` has the Isaac Lab and Quest cable procedure and `README.md` links to it, both saying recording is not yet
  confirmed as LeRobot output.
- Isaac Capture reports 1.7.135 in both `~/IsaacLab/.venv` and `teleop_connector/.venv`. Isaac Lab is `release/3.1.0`
  at commit 0416052. NVIDIA's repository lists v1.7.135 as its newest tag (after v1.6.152), so the pin is the latest
  tagged release as of today.
- Still to do for the procedure: follow `SETUP.md` from a stopped state on the headset (task 1.1).

## Isaac Lab recording with the Quest, what the HDF5 holds (2026-12-12)
Command: `isaaclab teleop record --task IsaacContrib-Stack-Cube-SO101-IK-Abs-v0 --device cpu physics=ovphysx --ovxr
--no-auto_launch_cloudxr --ovxr_desktop_mirror --dataset_file ... --num_demos 1`, same four-step order as above.

**Saving needs a success.** `record_demos.py` hard-codes `EXPORT_SUCCEEDED_ONLY`, `Reset` clears the unsaved buffer
before the environment resets, and Ctrl+C does not export (`export_in_close` is false). Two runs ended with a 96-byte
or empty file (`/data total 0`). The success test (`cubes_stacked`) needs blue, red and green stacked within 4 cm
sideways and 4.68 cm apart (5 mm tolerance), the gripper open to within 1e-4, and the cubes nearly still, for 10 steps.
The operator could not pick the cubes up, so no real success was reached.

**Sample for inspection only.** To see the fields, `record_demos.py` was patched temporarily (`EXPORT_ALL` and
`export_in_close = True`, two lines) and reverted afterwards; `~/IsaacLab` is clean again. The sample is an
unsuccessful 772-step episode of arm motion (`~/so101_datasets/isaaclab/inspect_sample.hdf5`). It is not a demonstration.

| Path under `data/demo_0` | Shape | Notes |
|---|---|---|
| `actions`, `obs/actions` | (772, 8) | end-effector pose `[xyz, quat xyzw]` plus gripper closedness (0 = open) |
| `processed_actions` | (772, 8) | same pose; last column is the gripper joint target (1.745 = open) |
| `obs/joint_pos`, `obs/joint_vel` | (772, 6) | `joint_pos` is relative to the default pose (0 at the start) |
| `states/articulation/robot/joint_position` | (772, 6) | absolute joint angles, radians, five arm joints and the gripper |
| `obs/eef_pos`, `eef_quat`, `gripper_pos` | (772, 3), (772, 4), (772, 1) | |
| `obs/cube_positions`, `cube_orientations`, `object` | (772, 9), (772, 12), (772, 39) | |
| `states/rigid_object/cube_{1,2,3}/root_pose` | (772, 7) each | |
| `initial_state/...` | (1, ...) | robot and cubes at reset |

- **Step rate:** `dt` 0.01 s, decimation 5, so 20 Hz; 772 steps is 38.6 s.
- **Images: none.** No image, rgb or camera field, as expected under `--ovxr`.
- **No joint target for the arm.** The IK result is not stored; `actions` and `processed_actions` are end-effector
  poses. The only joint data are the measured positions. This differs from design D5 (action is the next joint target):
  the next measured `joint_position` is the available stand-in, and a recorder term would be needed for the true target.
- **Cubes:** cube_1 moved from x 0.155 to 0.316 during the run, so the operator pushed it.

### Temporary patch in `~/IsaacLab` stays until this change is finished (2026-12-12)
Decision by the operator: re-applied the two-line patch in `source/isaaclab_teleop/isaaclab_teleop/entrypoints/record_demos.py`
(`EXPORT_ALL`, `export_in_close = True`) so a recording can be saved without stacking the cubes; the work here is the
data pipeline, so arm movement is enough. Revert with `git checkout` on that file when the change is done. Recordings
made with it are inspection samples, not demonstrations. The decision on design D5 (joint target) and task 5.1 waits for
the group 3 results.

## Isaac Lab `isaacsim` extra installed (2026-12-12)
`uv sync --locked --extra ovxr --extra isaacsim` in `~/IsaacLab`: 84 packages added, none removed or changed (a dry run
said the same first). Isaac Sim 6.2.0.0 is now in the Isaac Lab environment, disk 134 GB free afterwards.
- `isaaccapture` is still 1.7.135 in both environments.
- `isaacteleop` differs: Isaac Lab's lock pins `1!1.7.68a1`, the connector's lock `1!1.7.135`. This was already so
  before the install (it is in Isaac Lab's lock file). Isaac Lab's own file is not edited here.
- `import isaacsim` stops at NVIDIA's licence prompt; the operator has to accept it.
- Still to check: the OVXR run from group 1 still works after the install (hardware).
- OVXR control run after the install (13:36 to 13:37): `Teleoperation activated` printed, the arm followed the
  controller (operator: "follows steps and seems alright"). `isaaccapture` still 1.7.135. Two changes from before:
  1. NVIDIA's Omniverse licence prompt now appears on the first start of the OVXR run too; the operator accepted it.
  2. **The desktop mirror no longer opens**: `window_opened=False, error="No module named 'omni.ui.workspace_utils'",
     presented_frames=0` (before the install it opened and ran at about 20 FPS). Likely cause: the installed Isaac Sim
     package now provides `omni.ui` and shadows the standalone one; not proven. The headset view and control are not
     affected; only `--ovxr_desktop_mirror` is lost.

## Kit XR baseline with the Quest, no cameras (2026-12-12, task 3.2)
Command: `isaaclab teleop record --task IsaacContrib-Stack-Cube-SO101-IK-Abs-v0 --visualizer kit --xr
--no-auto_launch_cloudxr physics=isaacsim_physx --dataset_file ... --num_demos 1`, CloudXR service as before. In the Isaac
Sim window: XR panel set to OpenXR / System OpenXR Runtime, Start XR, then the headset connected, Play.
- **It runs and the arm follows.** `Teleoperation activated`; the saved joint positions span nearly the full range of the
  arm. The scene needs a while to appear in the Isaac Sim window and the headset after Start XR (first look at the
  empty view was only slow loading, not a fault).
- **Reset discards the attempt** (first run: `Recording instance reset requested`, `Recording paused`, then an empty
  `demo_0` with 0 samples). Record, then Ctrl+C only.
- **Recording contents:** 506 and 456 steps in two runs, the same fields as the OVXR sample, **no images** (the task has no
  cameras). The second file overwrote the first because the file name was reused.
- **Speed:** 456 to 506 steps in roughly 50 to 60 s of wall time (timestamps from the log and the file), so about 8 to 9
  steps per second, around 0.4 to 0.5 times real time (20 Hz is real time). OVXR ran at 20 Hz. These are estimates, not
  an in-app frame counter.
- **GPU memory** (nvidia-smi every 2 s): 1.9 GB with nothing running; about 5.8 GB during the run, peak 5.97 GB of 12.3 GB.
  GPU utilisation averaged 61% while running, peaking at 100%. About 6 GB is left for cameras.
- One `[XR] waitFrameDone timeout exceeded (frame 1031)` warning at start in the first run; it did not repeat.
- Warnings at start: `isaacsim_physx` is deprecated in Isaac Lab 3.1 (removed in 3.2); library version notes
  `carb::ujitso::IFactory v0.3 against v0.2` and `omni::fabric::IStageReaderWriter v0.16 against v0.14` (no visible effect).

## Camera variant of the SO-101 task (2026-12-12, task 3.3)
New package `teleop_isaaclab/` in this repository (adapted from the unmerged branch's `so101_cameras.py`; the
branch is not merged): `register.py` registers `Local-Stack-Cube-SO101-IK-Abs-Cameras-v0` (it imports nothing from
Isaac Lab, so the callback can run before the simulator starts) and `so101_cameras.py` holds the configuration. Use:
`PYTHONPATH=<repo root> isaaclab teleop record --external_callback teleop_isaaclab.register.register_tasks --task
Local-Stack-Cube-SO101-IK-Abs-Cameras-v0 ...`. It derives from Isaac Lab's IK-Abs SO-101 config, so the Quest control is
unchanged.
- Adds to the `policy` observations (which the recorder saves each step): `wrist_cam` and `external_cam`
  (480, 640, 3), `joint_pos_abs` (6, absolute, fixed joint order) and `joint_pos_target` (6, the joint targets the
  inverse kinematics wrote to the robot). This is the missing joint target found in the first recording.
- Start without a headset (`physics=isaacsim_physx`, no `--xr`, 200 s): the observation table lists all four terms
  with those shapes, `Completed setting up the environment`, `Isaac Capture session started`, no error until the
  timeout. The first step's values (images, `joint_pos_target`) were not looked at; that is the next task.
- No file in `~/IsaacLab` was changed for this; its only modification is the temporary recorder patch noted above.
- Camera poses are guesses (wrist: 7 cm beside the gripper tilted to the jaws; external: 0.74 m in front, 0.33 m high,
  30 degrees down). Images at 640x480 uint8 are 0.9 MB each, so a 500-step episode with two cameras is about 0.9 GB
  before compression.

## Camera variant under Kit XR with the Quest (2026-12-12, tasks 3.4 and 3.5)
Run: `isaaclab teleop record --task Local-Stack-Cube-SO101-IK-Abs-Cameras-v0 --external_callback
teleop_isaaclab.register.register_tasks --visualizer kit --xr --no-auto_launch_cloudxr physics=isaacsim_physx
--dataset_file ~/so101_datasets/isaaclab/xr_cameras_test.hdf5 --num_demos 1` (PYTHONPATH = repository root). The
recording is an unsuccessful episode saved with the temporary recorder patch (an inspection sample).

**Camera poses (final).** Wrist: the robot asset's own `wowrobo_2MP_camera` (the first guess, a camera spawned 7 cm
from the gripper, was rejected by the operator as wrong). External: top-down, 1.25 m above the table at x = 0.10 m,
straight down (ROS convention, rotation x y z w = 0.70711, -0.70711, 0, 0), image up is world +X; the first version
(0.6 m high, 0.52 x 0.39 m view) was raised so that the view holds the arm's whole reach. In the headset the cameras
cannot be selected (the headset shows the XR camera); they are viewed and adjusted in normal mode on the laptop.
Frames read from the file: the external view shows the whole table, the arm base at the bottom, the arm and all three
cubes; the wrist view shows both jaw tips and the cubes in front of them (frame 0), and a close view of a cube later.

**The recording holds both image streams.** 288 steps; `obs/wrist_cam` and `obs/external_cam` are (288, 480, 640, 3)
uint8, none empty, and the pixels change with the motion (mean absolute change against the first frame: wrist 73 to 96,
external 5 to 8 grey levels). Other fields as in the OVXR sample plus `obs/joint_pos_abs` (288, 6) and
`obs/joint_pos_target` (288, 6). File size 201 MB for 288 steps (about 0.7 MB per step compressed); a 60 s episode at
20 Hz would be about 0.8 GB.

**Joint target recorded.** `obs` is recorded before each step, so `joint_pos_abs[t+1]` equals the state after step t
(checked, equal), and the target applied by action t appears as `joint_pos_target[t+1]`. Against the measured position
the target leads by a lot: mean |target(t) - position(t)| per joint 0.08, 0.16, 0.10, 0.12, 0.12 rad and 0.49 rad for the
gripper, while the position moves only 0.02 to 0.04 rad per step. The arm lags the command by several steps, so using
the next measured position as `action` (the stand-in considered for D5) would differ from the real command by about
0.06 to 0.13 rad per joint on average; the recorded target is the real command.

**Speed and GPU memory against the baseline** (same method: wall time from the log, GPU by `nvidia-smi` every 2 s):
| | baseline (no cameras) | with both cameras |
|---|---|---|
| steps per second | 8 to 9 (about 0.4 to 0.5 x real time) | about 2 (288 steps in about 133 s, about 0.1 x real time) |
| GPU memory, peak | 5.97 GB | 9.13 GB |
| GPU utilisation, mean while running | 61% | 87% |
The wall time includes any time between `Recording started` and the first motion, so the step rate is a rough
estimate. How usable the headset view was has not been reported yet.

## Speeding up Kit XR with cameras (2026-12-12, in `teleop_isaaclab/so101_cameras.py`)
The camera recording ran at about 2 steps per second and the operator found the headset laggy. Changes, none touching the
recorded cameras (still 640x480): (1) headset render resolution multiplier 0.5 (`/persistent/xr/profile/{ar,vr}/render/resolutionMultiplier`,
the lever the Seeed project's patch uses, set from a startup event so it is in place before XR starts); (2) `render_interval`
= `decimation` (5), so one render per environment step instead of about two; (3) anti-aliasing off on the cameras
(was DLAA, copied from Isaac Lab's Franka example) and bloom, depth of field, motion blur and chromatic aberration off
(as the Seeed patch). Headless start check: the event ran and printed `multiplier 0.5 | render_interval 5 | decimation
5`, no error. Untested with the headset yet. Further options: omit `--visualizer kit` (no laptop window; the XR
session then starts when the client connects), and the CPU governor (`powersave` now; Isaac Lab's check recommends
`performance`, needs sudo).
- **Result of the three changes (recording of 408 steps, headset "still great" per the operator):** about 9 steps per second
  (408 steps in about 44 s), against about 2 before and 8 to 9 without cameras; GPU memory peak 5.27 GB (was 9.13 GB),
  mean utilisation 39% (was 87%). **But the recorded images were badly grainy** (wrist and external views, visible
  speckle noise on the table and cubes) where the earlier DLAA recording was clean. Cause not isolated: anti-aliasing
  off removes DLAA's denoising, and one render per step gives less temporal accumulation. Anti-aliasing is set back to
  DLAA (the video quality has priority); the resolution multiplier and render interval stay. Needs one more recording
  to check noise and speed together.
- **Re-recorded with DLAA restored (676 steps, headset smooth per the operator):** clean images again. A simple noise measure
  (mean absolute difference from a 3x3 blur, grey levels) gives wrist 0.6 and external 1.7, against 0.3 to 1.8 for the
  earlier clean DLAA frames and 17 to 21 for the anti-aliasing-off frames. Speed about 12 steps per second (676 steps in
  about 54 s of wall time from the log), faster than the earlier no-camera baseline (8 to 9), because the render
  interval is now one per step. Wall time again includes any idle seconds, so this is an estimate.
  Kept: headset resolution multiplier 0.5, `render_interval` 5, DLAA, camera size 640x480. Route B (state-only record,
  replay with cameras) is not needed and the operator rejected it.

## Isaac Lab recording converted to a LeRobot dataset (2026-12-12, tasks 5.1 to 5.4)
Converter: `teleop_isaaclab/convert.py` (generic) with the SO-101 description `teleop_isaaclab/devices/so101.toml`; two
steps: `unpack` in Isaac Lab's Python (h5py), `build` in `~/rebot_lerobot/.venv` (the connector venv has LeRobot but not
its dataset dependencies `datasets` and `pyarrow`, so it cannot build; found when the first build test failed). No Seeed
script or checkout is used. Tests: `teleop_connector/tests/test_isaaclab_convert.py`, 15 pass (units, action shift,
frame rate, description-driven names, a made-up two-joint device, refusal without `joint_pos_target`, unchanged input on
failure, mismatched fps refused, signs/offsets equal `robots/so101.py`, ranges equal Seeed's, Seeed layout).

Sample converted: `~/so101_datasets/isaaclab/xr_cameras_test.hdf5` (the last Kit XR camera recording, 676 steps, not a
stacking success, so a sample) to `~/so101_datasets/isaaclab_lerobot/xr_cameras_sample`: 1 episode, 675 frames (the last
step is dropped), 20 fps, 4.2 MB, no value clamped, HDF5 byte-identical after (checked by hash).

| | Seeed (`so101_vials_front_side`, fixture `tests/fixtures/seeed_so101_info.json`) | Isaac Lab sample |
|---|---|---|
| codebase_version, robot_type | v3.0, so101_follower | same |
| `observation.state`, `action` | float32 (6), `<joint>.pos` x6 in the same order | identical |
| `observation.images.front`, `.external` | video (480,640,3), h264 yuv420p, crf 30, g 2 | identical (the settings are the same) |
| fps | 30 | **20** (simulation step 0.01 s x 5; known difference, not resampled) |
| joint units | -100..100, gripper 0..100 over Seeed's ranges | same (the description copies the ranges) |
| task text | "Put the three vials into the vial rack" | "SO-101 stack cubes (Isaac Lab sample)" |
| episodes, frames | 3, 4162 | 1, 675 |

Feature names, dtypes, shapes and video settings match exactly; the comparison test fails on any change (checked with a
renamed joint and a resized image). Which camera is "front": the description maps Seeed's `front` to the wrist camera
and `external` to the top-down camera (taken from the unmerged branch, not confirmed against Seeed's rig).
Values: state and action vary over the episode and stay in range; the gripper reaches the upper end (100). Duration:
last timestamp 33.70 s = 675 / 20, so playback lasts the simulated time. `lerobot-dataset-viz` (`--mode local --save 1`)
loaded the episode and logged all frames without error; decoded frames from the dataset keep the quality of the
recording (noise measure 0.4 to 1.2) and differ between first and last frame. The live Rerun window was not watched by
the assistant: open it with `PATH=~/rebot_lerobot/.venv/bin:$PATH lerobot-dataset-viz --repo-id local/isaaclab_so101_sample
--root ~/so101_datasets/isaaclab_lerobot/xr_cameras_sample --episode-index 0` (the `PATH` part matters: from the Isaac Lab
shell the viewer executable `rerun` is not found, error "Failed to find Rerun Viewer executable in PATH").
- Live viewer run by the operator with `PATH=~/rebot_lerobot/.venv/bin:$PATH lerobot-dataset-viz ...`: started the Rerun
  viewer, logged all 22 batches (675 frames) and exited 0. What the window showed was not reported back.

## Two open items looked at (2026-12-12): isaacteleop version and the desktop mirror
- **`isaacteleop` mismatch is harmless.** In both environments `isaacteleop` is only a transition package ("Transition
  package for the rename to isaaccapture", it requires `isaaccapture>=1.6,<1.9`). The code that runs is `isaaccapture`,
  1.7.135 in both. The two `isaacteleop` versions (1.7.68a1 in Isaac Lab's lock, 1.7.135 in the connector's) differ only in
  that shim. Nothing to fix; the isaaccapture version is what must stay at 1.7.135.
- **Desktop mirror failure, cause found (read from the installed code, mirror not re-run).** The mirror (`isaaccapture`
  `owned_mirror.py`) imports the standalone `omni.ui` from the `ovui` 0.3.0 package. Its `omni/ui/_compat.py` sets
  `_IN_KIT = find_spec("carb") and find_spec("omni.kit.app")`; when true, `omni/ui/__init__.py` imports
  `workspace_utils`, which the standalone wheel does not ship. Plain Python in the Isaac Lab environment has no `carb`
  (checked: `_IN_KIT` false, `import omni.ui` works). `import isaacsim` puts the Kit paths on `sys.path` and imports `carb`,
  so once the `isaacsim` extra is installed and something in the run imports it (the licence prompt on the OVXR run shows
  it does), the standalone `omni.ui` believes it is inside Kit and fails with the error seen. Not tested: which import
  triggers it, and a fix. Options: leave it (the headset view and control are unaffected, and recording uses Kit XR, which
  has its own window); or run OVXR from an environment without the `isaacsim` extra. Not patching the installed `ovui`.

## OVXR gripper weak on CPU physics (2026-12-13)
- **Symptom (operator, SO-101 stacking under OVXR):** the gripper barely held a cube; under Kit XR it gripped firmly.
- **Read from the source:** robot and gripper drive are identical in both modes (stiffness 17.8, effort limit 10). The
  differences were the backend (`ovphysx` vs `isaacsim_physx`), the device (OVXR run `--device cpu`; Kit XR runs on the
  default GPU) and the solver (`OvPhysxCfg` leaves solver type and iterations at the stage value).
- **Tests by the operator:** setting the solver type through a Hydra override did not fix it. `--device cuda:0` fixed it:
  the grip became good. The frame rate then dropped a lot (not measured).
- **Conclusion:** CPU PhysX under ovphysx grips too weakly here; GPU physics is needed. Why it is slower was not
  investigated (guess: GPU physics and the OVXR renderer share the 12 GB GPU; not tested). Kit XR stays the better
  choice for stacking. SETUP.md now uses `--device cuda:0` for OVXR.
