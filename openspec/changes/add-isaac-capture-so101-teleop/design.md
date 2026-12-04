# Design

## Context

See proposal.md (Why) for motivation, and the two spec files for behaviour.

**How the Seeed project takes commands** (read from its source; not yet run on Ubuntu):

- `so101_teleop.py` listens on UDP `127.0.0.1:5015` and uses the newest packet. `--no-start-bridge` lets an outside program send.
- `so101_protocol.py` defines one JSON datagram: `sequence`, `timestamp`, `joint_positions` (6 joints, radians), and optionally `leader_positions` (recorded as the dataset action), `gripper_position` and `source`.
- It smooths commands itself, holds the arm when packets stop for 0.5 s, and refuses to record on stale input.
- Recording is controlled by keys S, C and R in the Isaac viewport. **The link is one-way: a sender is not told about joint state or a scene reset.**

**What Isaac Capture provides** (documentation and source, 1.8.x; not run): Quest controller input over CloudXR; SO-101 clutch and gripper retargeters; a start/pause/reset state manager; a base class for custom retargeters. It provides no SO-101 inverse kinematics, no motion limiter and no output to a simulator. The inverse kinematics in NVIDIA's teleop documentation come from Isaac Lab, which this setup does not use.

**Hardware:** RTX 4080 Laptop with 12 GB, 31 GB RAM. Development of the pure logic can happen on a machine with no GPU.

## Goals / Non-Goals

**Goals:**

- Off-the-shelf components for input, clutch, gripper, session state, limiting and kinematics.
- Custom code small, separately testable, and each piece justified below.
- Adding a device or robot means adding a module and a configuration entry.

**Non-Goals:**

- Driving a real arm.
- Showing the simulation inside the headset in 3D, or changing the Seeed cameras, task or recorder.
- Windows support, two-arm or whole-body control.
- Head-direction alignment, wrist pitch-follow and haptics.
- Implementing a second device now. The extension point is proven with a test source only.

## Decisions

### D1. A standalone connector process, talking to Seeed over its UDP protocol

Isaac Sim keeps running the unmodified Seeed script. *Alternatives:* embed Isaac Capture inside `so101_teleop.py` (forks the Seeed project and mixes Python environments); move to the Isaac Lab SO-101 task (no cameras, no LeRobot recording).

### D2. Layers with one intent boundary

```
input source ──> device profile ──> Intent ──> robot control ──> sink
(Isaac Capture)  (retargeters)                 (limits, IK,      (Seeed UDP)
                                                joint mapping)
```

An `Intent` is one of two plain data types, each carrying `engaged` and `valid` flags:

| Intent | Fields | Produced by | Robot control does |
|---|---|---|---|
| `EndEffectorIntent` | pose in the robot base frame (metres, quaternion), gripper closedness 0..1 | XR controllers; hands later | workspace limit, IK, joint limit |
| `JointIntent` | named joint angles in degrees, gripper | leader arms later | joint limit only |

Everything to the right of the boundary is free of Isaac Capture imports, so it runs in tests without hardware. Device profiles and robot profiles are looked up by name in a plain dictionary and configured from one file.

| To add | Work |
|---|---|
| Other hand, scale, squeeze threshold | Configuration only |
| XR hands, pedals | New device profile using Isaac Capture sources and retargeters; a custom retargeter only if none fits |
| Leader arm | New device profile producing `JointIntent` |
| Hardware Isaac Capture does not support | Isaac Capture plugin (C++), then a device profile |
| Another robot | New robot profile (model, joints, home, frame, bounds) and, if the target differs, a new sink |

*Alternatives:* one script per device (the old add-on's shape, duplicates control and sending); building everything inside the Isaac Capture retargeting graph (ties robot control and tests to that library). No plugin discovery framework: a dictionary is enough until there are several devices.

### D3. Step 2: use Isaac Capture where it has the part

| Function | Choice | Alternative rejected |
|---|---|---|
| Clutch | `SO101ClutchRetargeter`, home pose = FK of the robot home | Own clutch, as in the add-on or LeRobot's `isaac_teleop_to_so101` example |
| Gripper | `SO101GripperRetargeter`; map closedness 0..1 to jaw 70°..0° | Own trigger mapping |
| Start/pause/reset | `DefaultTeleopStateManager`, buttons configurable | Own state machine; keyboard only |
| Rebase headset space to robot base | The source's built-in transform with one fixed matrix | Per-sample conversion code |

The clutch's optional measured pose is fed with the FK of the last **sent** command, so a target the arm could not reach does not accumulate. This covers position only.

The add-on aligned "forward" to where the operator looked. Isaac Capture does not provide that. The operator instead faces a documented direction and uses the headset's recentre function.

### D4. Limits: LeRobot's limiter plus a joint-step clamp

Use `EEBoundsAndSafety` from LeRobot for the workspace box and end-effector step, set to clip rather than raise (to be confirmed in the pinned version). The box floor is the table height. After IK, clamp each joint to the Seeed ranges and to a maximum step (default 4° at 60 Hz). Smoothing is left to the Seeed simulator. *Alternative:* the add-on's limits (radial reach, smoothing), which are more code and double-smooth.

### D5. Step 3: LeRobot kinematics behind a thin adapter

Use `lerobot.model.kinematics.RobotKinematics` (placo) with the published `so101_new_calib.urdf`, position weight 1.0 and orientation weight 0.01 as a starting point, seeded from the last commanded joints. The adapter exposes only `fk(joints)` and `ik(joints, pose)`, so the solver can be replaced.

*Alternatives:* the add-on's damped least squares (custom code to maintain; the fallback if LeRobot fails the check in task 1); Isaac Lab or cuRobo IK (heavy, and tied to the Isaac environment).

The arm has five joints and cannot meet every orientation. If wrist roll does not follow the controller well enough, the SO-101 robot profile sets `wrist_roll` directly from controller twist and leaves it out of the pose goal. This is a decision made from the offline check, before integration.

### D6. Frames and joint mapping are robot-profile data, verified by agreement

The URDF base and joint zeros need not match the Seeed scene. The profile holds a base transform and a per-joint sign and offset. They are verified by comparing LeRobot FK, after mapping, with FK computed from the joint frames in the Seeed scene across a set of poses. *Alternative:* assume they match (the add-on's inferred −90° base yaw shows this is unsafe).

### D7. Sink reuses Seeed's protocol code

Import `so101_protocol.py` from the Seeed checkout (path in configuration) for encoding, ranges and unit conversion. Send `joint_positions`, `leader_positions` (needed for the recorded action) and `gripper_position` at 60 Hz **at all times**, repeating the held command when not engaged. *Alternative:* copying the format, which can drift from the simulator.

### D8. Reset order, because the link is one-way

The connector starts at the same home pose as the scene. Between episodes: (1) release the clutch and press controller reset, so the command goes home; (2) press **R** in the viewport. Reversing the order would drive the reset arm back to its old position. *Alternatives:* add a feedback channel to the Seeed script (modifies it; reconsider if operators get the order wrong); send keystrokes from the connector (fragile).

### D9. Separate Python environment

The connector gets its own environment (Python 3.12) with `isaaccapture[cloudxr,retargeters-lite]` and LeRobot with `kinematics`, with exact versions pinned once the checks pass. The Seeed recording environment is left alone. *Alternative:* one shared environment, which risks breaking a working recorder.

### D10. Operator view: monitor through the headset

The connector renders nothing. The intended setup is passthrough, with the operator watching the monitor. What the headset shows when only input is used is **not documented**, so task 1 checks it first. Fallbacks, in order: a transparent view layer from `isaaccapture.viz`; operating with the headset resting on the forehead if tracking still works; stop and revisit the input choice with the user.

## Risks / Trade-offs

- [Headset shows an opaque or blank view] → Gating check before any connector code; fallbacks in D10.
- [12 GB GPU cannot run Isaac Sim with cameras and CloudXR together] → Measure early; use `--single-viewport --realtime-renderer`; record episode frame rate and image changes.
- [The clutch retargeter or session state does not work outside Isaac Lab, or the wiring differs from the documentation] → Prove it with a minimal script first; the state can be supplied directly to the session step.
- [LeRobot IK jumps or tracks orientation poorly on five joints] → Offline check on recorded paths; D5 fallbacks.
- [LeRobot or Isaac Capture APIs change] → Pin versions; both are behind small adapters.
- [No headset-direction alignment feels unintuitive] → Documented stance; add a custom retargeter later if needed.
- [Wi-Fi blocks device-to-device traffic] → Dedicated Wi-Fi 6 router.
- [Secure Boot is off on the laptop] → Not needed by this design; revisit separately.
- [Nothing here has run on hardware] → Task 1 is a go/no-go gate.

## Migration Plan

All additions are new files. Rollback is stopping the connector; the Seeed project still works with a leader arm or keyboard.

## Open Questions

- Which controller buttons feel best for start, stop and reset (configurable; defaults follow the Isaac Capture example).
- Default position scale for students (starts at 1.0).
