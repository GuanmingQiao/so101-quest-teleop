# Design

Facts about external software below were read from its source or documentation on 2026-12-11. Nothing involving Isaac
Lab, Pico, hand tracking or the leader arm has been run on our hardware yet. The operator did not have the headset or
leader arm during implementation and asked to build first and test afterwards, so the hardware checks of task group 1
are no longer a gate before the rest: they are still open, and a failure there may send us back to these decisions.

## Context

See [proposal.md](proposal.md) for motivation and `specs/` for behaviour.

**What exists.** A connector (`teleop_connector/`) reads a Quest controller through Isaac Capture, runs SO-101 limits
and inverse kinematics, and sends joint values over UDP to a patched Seeed script. It already separates "intent" from
robot control, but:

- the Quest device builds SO-101 retargeters and compensates for the five-joint wrist (`tilt_scale`);
- `ArmCommand` is six named SO-101 joints;
- the entry point always creates the Seeed sender, and preflight branches on device and robot names;
- joint input is limited by joint range and step only, not by the table.

**What Isaac Lab `release/3.1.0` provides** (commit `04160522`):

- `--xr` (Kit XR in Isaac Sim 6.2.0) and scripts `teleop_se3_agent.py` and `record_demos.py`;
- tasks that declare a teleop pipeline: SO-101 stacking (controller task and leader-arm task), Franka and Galbot
  stacking, GR1T2 and G1 pick-and-place;
- `--external_callback`, which lets code outside Isaac Lab register tasks;
- a headset-free CloudXR profile, and `ISAACLAB_CXR_SKIP_AUTOLAUNCH=1` to use a runtime someone else started;
- HDF5 recording of actions, states and the `policy` observations, successful demonstrations only;
- SO-101 stacking steps at 20 Hz (0.01 s physics, decimation 5) and has no cameras.

It pins Isaac Capture 1.7.135 (also installed under its old name `isaacteleop`). The two runtimes keep separate Python
environments (Isaac Lab brings its own Isaac Sim) with the same Isaac Capture version.

## Goals / Non-Goals

**Goals:**

- Adding a scene is a data file; adding an input or robot is one new module.
- Use Isaac Lab and Isaac Capture as shipped. No patches to Isaac Lab.
- Parts that do not need Isaac or hardware (launcher logic, catalogue, mappings, conversion) are testable without them.
- The Seeed vial scene behaves as it does today.

**Non-Goals:**

- Making every input work with every scene.
- Changing how Isaac Lab tasks interpret input (their pipelines are theirs).
- Running two sessions at once, remote or cloud operation, real robot arms, a GUI.

## Decisions

### D1. Two runtimes behind one launcher

```
                 teleop run --scene S --input I --view V
                                   |
                 catalogue: is (S, I, V) valid? what does it need?
                                   |
             +---------------------+----------------------+
             |                                            |
      runtime = isaaclab                          runtime = external
   Isaac Lab env (1.7.135)                     connector env (1.7.135)
   CloudXR runtime                             CloudXR runtime
   [leader plugin]                             [leader plugin]
   teleop_se3_agent.py / record_demos.py       scene host (Seeed script or generic host)
     pipeline comes from the task              connector: input -> robot -> transport
```

*Why:* Isaac Lab already does retargeting, IK and display for its tasks, so wrapping it in our connector would
duplicate it. The Seeed scene is not an Isaac Lab environment and records in ways we depend on. *Alternatives:* port
the Seeed scene to Isaac Lab (one runtime, but re-creates its recording, randomisation and physics fixes); run Isaac
Lab tasks through our connector (writes the code the user wants to avoid).

### D2. Isaac Lab from the `release/3.1.0` branch

Its own checkout in the workspace folder, pinned to commit `04160522`, installed with its `teleop` and `isaacsim`
extras (Isaac Sim 6.2.0 from pip, separate from `~/isaacsim`). It pins Isaac Capture 1.7.135, so the machine runs one
Isaac Capture version, which the operator requires. The cost: it is a release branch without a tag, and it marks Kit XR
deprecated. *Alternatives:* the v3.0.0 tag (released, but pins Isaac Capture 1.4.145, a second version whose SO-101
clutch lacks what our connector uses); `main` (has removed Kit XR and shows the headset view without Isaac Sim).

### D3. Connector moves to Isaac Capture 1.7.135

The leader plugin is C++ and is not in the Python package; it has to be built from source matching the library that
reads it. 1.7.135 is a tagged release with the plugin, the USB setup (including PICO handling) and the clutch features
we use; 1.8.174a1 has no tag to build from. *Alternative:* stay on 1.8.174a1 and build the plugin from an untagged
`main` commit and hope the message formats agree.

### D4. The launcher owns CloudXR

It starts the CloudXR runtime from the environment of the chosen runtime, so library and runtime versions match. It passes the USB-cable flags for the headset view, and uses the headset-free
profile when neither input nor view needs a headset. For Isaac Lab it sets `ISAACLAB_CXR_SKIP_AUTOLAUNCH=1`.
*Alternative:* let Isaac Lab launch CloudXR; it cannot set up the cable connection.

### D5. Connector layers: input -> intent -> robot -> transport

| Layer | One per | Knows about | Does not know about |
|---|---|---|---|
| input | kind of input | Isaac Capture, session gestures | robots, scenes |
| robot | output device | model, IK, limits, joint conventions | inputs, protocols |
| transport | host protocol | message format | inputs, robots' maths |
| scene | scene | placement, workspace, viewpoint, how to start | (data only) |

- `EndEffectorIntent` stays: a pose in the robot base frame plus closedness.
- `JointIntent` changes to angles in the **robot model's (URDF) convention**; the robot applies the scene's signs and
  offsets. An input then needs no knowledge of a simulator's conventions.
- `ArmCommand` carries the robot's joint names instead of a fixed six-tuple.
- `tilt_scale` moves from the device into the SO-101 robot, which also supplies the clutch's re-anchoring pose with
  the compensation removed.

This gives one module per input and per robot, with no input-times-robot code. *Alternative:* a mapping module per
(input, robot) pair, which grows multiplicatively.

### D6. Three inputs

| Input | Source | Clutch | Gripper | Session controls | Intent |
|---|---|---|---|---|---|
| `xr_controller` (today's `quest_controller`) | controllers | grip | trigger | A run/pause, B reset, A+B stop; keys B P R | end effector |
| `xr_hand` | hand tracking | other hand index pinch, held | driving hand thumb-index distance | other hand middle pinch resets; keys B P R | end effector |
| `so101_leader` | joint-state tracker | none | leader gripper between its calibrated ends | keys B P R | joint |

`xr_hand` turns the tracked palm into the same "controller" sample the SO-101 clutch already consumes, so clutching,
anchoring and lost-tracking behaviour are the existing, tested code. No rotation from palm to grip pose is needed: the
clutch only uses how the pose changes since it was engaged. *Alternative:* a second clutch implementation for hands.

Hand input starts "running" because the clutch pinch already gates motion. Controller and leader input start paused.
Leader input has no clutch to gate a return, so losing it for the grace period pauses the session.

This table is the connector's behaviour. Isaac Lab tasks keep their own pipelines and controls.

### D7. The leader arm goes through Isaac Capture's plugin in both runtimes

The launcher builds nothing at run time; a script builds the `so101_leader` plugin once, from tag v1.7.135. The plugin
keeps publishing its last values when the arm is unplugged and does not reconnect, so the input also watches the serial
port and reports the loss itself.
The plugin reads a LeRobot-format calibration file, so one `lerobot-calibrate` run serves Isaac Lab, the connector and
the Seeed recorder. *Alternatives:* Seeed's own leader bridge (works for Seeed only and bypasses our limits and
session controls); reading the arm with LeRobot inside the connector (no build step, but Isaac Lab needs the plugin
anyway).

### D8. Limits for joint input

Joint range, step limit and the table height apply. The workspace box does not: a leader arm at rest is often outside
it, and freezing there would look like a fault. The table check reuses the existing "steer along the floor" step.

### D9. Session control is a small interface

Events `start`, `pause`, `reset`, with two sources now: device gestures or buttons, and keys read in the connector's
terminal, using the same letters as Isaac Lab (B, P, R). A foot pedal that types those letters works without code.
Recording keys stay in the Isaac window, so a leader session needs the terminal only once, to start.

### D10. Catalogue as TOML files

```
catalog/inputs/so101_leader.toml    kind = "joint", needs_headset = false, plugin = "so101_leader"
catalog/scenes/so101-stack.toml     runtime = "isaaclab"
                                    [tasks] xr_controller = "...SO101-IK-Abs-v0"
                                            so101_leader  = "...SO101-Joint-Teleop-v0"
                                    recording = true
catalog/scenes/seeed-vials.toml     runtime = "external", robot = "so101", transport = "seeed-so101"
                                    launch, base pose, workspace, view anchor, port
```

A scene is one thing the operator recognises; which Isaac Lab task serves it depends on the input. Each combination
carries a `verified` mark, set only after a hardware run recorded in `DEVLOG.md`. Names the operator types: `--view
headset|desktop` (Quest and Pico need no separate choice).

Validity: for Isaac Lab, the scene must have a task for the input, and XR inputs need the headset view (without `--xr`
there is no headset connection to read). For external scenes, the robot must accept the input's intent kind; both
views are allowed.

### D11. Process control

`teleop` is a Python program in the connector environment. Start order: CloudXR, plugin, simulator, connector, each
waited for by a readiness check (port or log line) before the next. Output goes to one log file per process. Stop
order: connector, plugin, then wait for any dataset save, then simulator, then CloudXR. "Start XR" in the Isaac window
stays a printed manual step. The connector keeps the launcher's terminal, for its keys and its messages. A save in
progress is detected from the scene program's log, with the "queued" and "done" patterns given in the scene file.

### D12. Isaac Lab additions live outside Isaac Lab

`teleop_isaaclab/` is a package that registers derived tasks (for example SO-101 stacking with cameras) and is loaded
with `--external_callback`. *Alternative:* patches to the Isaac Lab checkout, which break on update.

### D13. LeRobot recording: Isaac Lab records, a converter builds the dataset

```
record (Isaac Lab env)                     unpack (Isaac Lab env)     build (LeRobot env)
derived task: wrist + external cameras,  --> HDF5 --> plain arrays  --> LeRobot dataset
images and joint targets in "policy"
```

The converter has two steps because Isaac Lab's environment can read HDF5 and LeRobot's can write the dataset; neither
needs a package added.

- Action at step *t* is the joint target observed at step *t+1*; the last frame is dropped. The task's own action is
  not usable because the controller task's action is an end-effector pose.
- Units match Seeed: SO-101 signs and offsets, then Seeed's `rad_to_raw`; fields and 640x480 images as in the Seeed
  writer.
- Frame rate is read from the recording's own settings (20 Hz), and recording is run with `--step_hz` set to the scene's
  rate so one step is one step of wall time. Seeed datasets are 30 Hz; the two are not merged.
- The launcher runs the converter after a recording session and keeps the HDF5.

*Alternatives:* save states only and render images afterwards (we rejected this for the Seeed path in
`reduce-vr-recording-frame-time`; it stays the fallback if live cameras are too slow); write LeRobot inside the
simulation loop (puts LeRobot in Isaac Lab's environment and means forking `record_demos.py`).

### D14. A generic host for other Isaac Sim scenes

`hosts/isaacsim_host.py`, run with Isaac Sim's Python: open the scene file, find the robot prim named in the scene
description, optionally start VR and select the viewpoint anchor, apply the newest SO-101 command message (Seeed's
format, so the connector needs nothing new), and hold when messages stop. No recording, randomisation or task logic.
The proof scene is an SO-101 on a table, generated by a script. It references the arm model in the Seeed checkout on
disk; no Seeed assets are copied into this repository.
*Alternative:* require every custom scene to be an Isaac Lab task, which leaves plain Isaac Sim scenes unsupported.

### D15. Layout

```
teleop                      start script for the launcher
teleop_connector/           connector and launcher package, catalog/, tests, Seeed patches
teleop_isaaclab/            derived Isaac Lab tasks
hosts/                      generic Isaac Sim host
tools/                      plugin build script, LeRobot converter
```

The `teleop_connector` folder keeps its name to avoid moving every documented path.

## Risks / Trade-offs

- [Isaac Lab in VR with two cameras does not fit or run acceptably on a 12 GB GPU] -> gate in group 1. Fallbacks, in
  order: smaller images, no desktop view, render afterwards (D13). Stop and re-plan if none works.
- [Isaac Lab's recorder holds episode images in GPU memory; a 60 s episode is about 2 GB at these sizes] -> measure in
  group 1; move the buffer to CPU memory or cap episode length.
- [Plugin data does not arrive, for example because of CloudXR's push-device setting] -> gate in group 1.
- [Isaac Lab with the cable connection or a Pico behaves differently from our scene] -> hardware tasks 1.2 and 1.6.
- [`release/3.1.0` is not a tagged release] -> pinned by commit.
- [Moving to 1.7.135 changes controller behaviour] -> run the tests and the hardware checks before anything else
  builds on it; keep the old lock file until they pass.
- [Leader zero pose does not equal the model's zero] -> check with a few known poses; add offsets in the input's
  configuration.
- [Isaac Lab SO-101 joint limits differ from Seeed's, so converted values clamp] -> converter reports clamped samples.
- [Hand tracking behaves differently on Quest and Pico] -> pinch distances are configuration, checked on both.
- [This is a large change] -> each task group leaves the repository usable; stop after any group.

## Migration Plan

1. The connector environment was moved in place to 1.7.135 (the operator does not want two versions on the machine).
2. `start_connector.sh` and the old per-terminal commands still run the Seeed scene without the launcher.
3. `config/connector.toml` keeps tuning values; `device` and `robot` move to the catalogue.
4. Rollback: revert the commits and recreate the connector environment from the old lock file. The Seeed checkout is
   unchanged by this work.

## Open Questions

- Which Pico model is used. NVIDIA lists PICO 4 Ultra and PICO Space Pro; it affects only the setup text and the
  `verified` mark.
- Pinch thresholds, tuned on hardware.
- Camera poses of the Isaac Lab recording task: estimates until seen in the simulator.
