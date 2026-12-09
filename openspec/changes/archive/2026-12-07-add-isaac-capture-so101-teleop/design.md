# Design

Updated 2026-12-07 to describe the system as built and run on hardware. Test results are in `teleop_connector/docs/checks.md`; setup and operation in `teleop_connector/docs/guide.md`.

## Context

See proposal.md (Why) for motivation, and the two spec files for behaviour.

**How the Seeed project takes commands:**

- `so101_teleop.py` listens on UDP `127.0.0.1:5015` and uses the newest packet. `--no-start-bridge` lets an outside program send.
- `so101_protocol.py` defines one JSON datagram: `sequence`, `timestamp`, `joint_positions` (6 joints, radians), and optionally `leader_positions` (recorded as the dataset action), `gripper_position` and `source`.
- It smooths commands itself, holds the arm when packets stop for 0.5 s, and refuses to record on stale input.
- Recording is controlled by keys S, C and R in the Isaac viewport. **The link is one-way: a sender is not told about joint state or a scene reset.**

**What Isaac Capture provides:** Quest controller input over CloudXR; SO-101 clutch and gripper retargeters; a start/pause/reset state manager. It provides no SO-101 inverse kinematics, no motion limiter and no output to a simulator.

**Hardware used:** ROG laptop, RTX 4080 Laptop (12 GB), 30 GiB usable RAM, i9-13980HX, Ubuntu 22.04.5, NVIDIA driver 580.196.07. Isaac Sim 6.2.0 (the 6.1.0 that Seeed tested is no longer offered). Isaac Sim with CloudXR peaked at 3.8 GB of GPU memory.

## Goals / Non-Goals

**Goals:**

- Off-the-shelf components for input, clutch, gripper, session state, workspace limiting and forward kinematics.
- Custom code small, separately testable, and each piece justified below.
- Adding a device or robot means adding a module and a configuration entry.

**Non-Goals:**

- Driving a real arm.
- Showing the simulation inside the headset in 3D, or changing the Seeed cameras or task.
- Windows support, two-arm or whole-body control.
- Head-direction alignment and haptics.
- Implementing a second device now. The extension point is proven with a test source only.

## Decisions

### D1. A standalone connector process, talking to Seeed over its UDP protocol

Isaac Sim keeps running the Seeed script, with **three local patches** to Seeed's checkout (saved in `teleop_connector/patches/`, to be reapplied after a `git pull`): (1) `dataset_writer_so101.py`, required for LeRobot 0.7.1; (2) `so101_teleop.py`, which draws the window at about 30 Hz instead of on every 120 Hz physics step and paces the loop against a running clock; (3) `episode_recorder.py`, which saves images on background threads. Patches 2 and 3 raised recording from 10 to 27 frames per real second. The protocol and the keyboard, leader and recording controls are unchanged. *Alternatives:* embed Isaac Capture inside `so101_teleop.py` (forks the Seeed project and mixes Python environments); move to the Isaac Lab SO-101 task (no cameras, no LeRobot recording).

### D2. Layers with one intent boundary

```
input source ──> device profile ──> Intent ──> robot control ──> sink
(Isaac Capture)  (retargeters)                 (limits, IK,      (Seeed UDP)
                                                joint mapping)
```

An `Intent` is one of two plain data types, each carrying `engaged`, `valid` and `reset` flags:

| Intent | Fields | Produced by | Robot control does |
|---|---|---|---|
| `EndEffectorIntent` | pose in the robot base frame (metres, quaternion), gripper closedness 0..1 | XR controllers; hands later | workspace limit, IK, joint limit |
| `JointIntent` | named joint angles in degrees, gripper | leader arms later | joint limit only |

Everything to the right of the boundary is free of Isaac Capture imports, so it runs in tests without hardware. Device and robot profiles are looked up by name in a plain dictionary and configured from one file (`config/connector.toml`).

| To add | Work |
|---|---|
| Other hand, scales, squeeze threshold | Configuration only |
| XR hands, pedals | New device profile using Isaac Capture sources and retargeters; a custom retargeter only if none fits |
| Leader arm | New device profile producing `JointIntent` |
| Hardware Isaac Capture does not support | Isaac Capture plugin (C++), then a device profile |
| Another robot | New robot profile and, if the target differs, a new sink. `ArmCommand` is fixed to the six SO-101 joints and would need generalising for another joint count |

*Alternatives:* one script per device (duplicates control and sending); building everything inside the Isaac Capture retargeting graph (ties robot control and tests to that library).

### D3. Clutch, gripper and session state from Isaac Capture

| Function | Choice |
|---|---|
| Clutch | `SO101ClutchRetargeter`; grip squeeze above 0.5 |
| Gripper | `SO101GripperRetargeter`; closedness 0..1 maps to jaw 70°..0°, only while running |
| Start/pause/reset/stop | `DefaultTeleopStateManager`: A run/pause, B reset, A+B stop (X/Y on the left hand) |
| Headset space to robot base | One fixed matrix: robot x = headset −z, y = −x, z = y |

Two things are added around the clutch:

- **Anchoring (`anchor_clutch`).** The clutch takes position from the measured pose (FK of the last sent command) but keeps the orientation it last commanded, which a five-joint arm often cannot reach. On hardware, squeezing could swing the joints 62° with the hand still. While released, the clutch home is now set to the arm's actual pose on every frame, as Isaac Capture's `set_home_base_T_ee` supports.
- **Scaling.** `position_scale = 2.0` (at 1.0 the hand moved so far that tracking was lost). `tilt_scale = 2.0` multiplies up/down gripper tilt, because the clutch maps rotation 1:1 and a wrist rarely bends more than about 25° down.

Forward is not aligned to where the operator looks; the operator faces a documented direction and uses the headset's recentre function.

### D4. Limits

- Workspace box in the base frame: x 0.05–0.44, y ±0.30, z 0.01–0.40 m (the table is at z = −0.002).
- LeRobot's `EEBoundsAndSafety` limits the aim point to 1 cm per step (clipping, not raising). The step runs from the **previous aim point**; running it from the achieved pose made out-of-reach targets oscillate.
- Hand travel beyond the box is forgotten (anti-windup), so reversing the hand moves the arm at once.
- Every joint, jaw included, is limited to 4° per step at 60 Hz and to the Seeed ranges. The five arm joints are scaled together so a step keeps its direction.
- If moving between two poses would cut below the floor, the step is steered along the floor.

Smoothing is left to the Seeed simulator.

### D5. Direct inverse kinematics; LeRobot for forward kinematics

`robots/planar_ik.py` solves the SO-101's shape (base turn, three joints in one vertical plane, wrist roll) in closed form, with link lengths fitted at start-up from LeRobot's model of the published `so101_new_calib.urdf`. Priority when a pose cannot be met: position, then tilt, then twist; heading follows position. It keeps the current elbow shape unless the other is better by more than 30° of tilt. Offline: 0.01 mm median position error, 2.7 ms worst solve.

**Replaced:** LeRobot's iterative solver (placo). It passed the offline check on lines and twists, but on hardware its one step per tick stuck in poses that blocked gripper tilt and oscillated near the edge of reach. A rule added to accept only improving steps made this worse by shifting the target. *Cost of the replacement:* about 150 lines of custom code that only fits arms of this shape; other robots need their own solver behind the same `fk`/`ik` methods.

### D6. Frames and joint mapping are robot-profile data, verified by agreement

Signs are all +1, offsets 0 except wrist roll −2.789°, and the URDF base is at world (0, 0.46576, 0.00238) m rotated −90° about z. Verified against FK computed from the joint frames in the Seeed scene: 0.000 mm error over 50 poses.

### D7. Sink reuses Seeed's protocol code

Import `so101_protocol.py` from the Seeed checkout. Send `joint_positions`, `leader_positions` (the recorded action) and `gripper_position` at 60 Hz **at all times**, repeating the held command when not engaged. *Alternative:* copying the format, which can drift from the simulator.

### D8. Lost input

Missing or invalid input holds the arm. If it was lost while the clutch was held for `tracking_grace_s` (1 s) or longer, the clutch must be released and squeezed again. Shorter dropouts carry on: the clutch re-latches on recovery, so there is no jump.

This was relaxed from "always re-squeeze" (user decision): 0.1 s dropouts left the arm ignoring a held grip, which looked like it was stuck. The accepted risk is that the arm resumes after up to 1 s without a fresh squeeze. **Set it to 0 before driving a real arm.**

### D9. Reset order, because the link is one-way

The connector starts at the same home pose as the scene. Between episodes: (1) release the clutch and press controller reset, so the command goes home; (2) press **R** in the viewport. Reversing the order drives the reset arm back to its old position. *Alternatives:* add a feedback channel to the Seeed script (reconsider if operators get the order wrong); send keystrokes from the connector (fragile).

### D10. Separate Python environment

Python 3.12 with `isaaccapture[cloudxr,retargeters-lite]` 1.8.174a1 (pre-release, from the NVIDIA index) and LeRobot with `kinematics`, pinned in `requirements.lock.txt`. The Seeed recording environment is left alone.

### D11. Operator view and network

The connector renders nothing. The headset shows passthrough and the operator watches the monitor (checked on hardware). Open UDP 47998 and TCP 49100 and 48322. The school Wi-Fi blocked device-to-device traffic; a phone hotspot worked.

## Risks / Trade-offs

- [Grasping vials is hard: flat monitor, no depth, 2× scale] → Not solved. Lower `position_scale` for fine work; showing the scene in the headset would be a separate change.
- [Near full stretch the gripper tilts only about 22° down; the elbow can switch shape] → Documented.
- [Isaac Capture is a pre-release and the session state is read from a private field] → Keep the pin; without the field the gripper follows the trigger at all times.
- [Isaac Sim froze once during a session; a laptop suspend left the GPU unusable until reboot] → Restart the simulator; disable auto-suspend.
- [Seeed patches are lost on `git pull`] → Reapply from `patches/`.

## Migration Plan

All additions are new files apart from the three Seeed patches. Rollback is stopping the connector; the Seeed project still works with a leader arm or keyboard.

## Open Questions

- Default position scale for students: 2.0 suits reaching, a lower value may suit grasping.
- Whether to add a second view or in-headset display to help with depth.
