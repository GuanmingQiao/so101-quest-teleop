# Architecture: how the pieces fit

How an input becomes a move of a simulated arm, how the scene gets back to the headset, and where each part lives.
Setup is in [SETUP.md](SETUP.md); test results and decisions as they were
made are in [DEVLOG.md](DEVLOG.md); the original design record is
[the archived OpenSpec design](openspec/changes/archive/2026-12-07-add-isaac-capture-so101-teleop/design.md), and
the design of the general platform in [generalize-teleop-platform](openspec/changes/generalize-teleop-platform/design.md).

## Two runtimes behind one command

```text
              teleop run --scene S --input I --view V
                               |
          catalogue (teleop_connector/catalog): valid? what does it need?
                               |
          +--------------------+---------------------+
   runtime = isaaclab                        runtime = external
   CloudXR (Isaac Lab's environment)         CloudXR (connector's environment)
   [leader-arm plugin]                       [leader-arm plugin]
   Isaac Lab's teleop script                 the scene's program (Seeed script, or hosts/isaacsim_host.py)
   (the task has its own pipeline)           teleop_connector: input -> robot -> transport
```

Isaac Lab tasks already read Isaac Capture, retarget and solve IK, so the connector is not involved. Other Isaac Sim
scenes get the connector. Sections 1 to 3 follow the Seeed scene with a Quest controller.

## 1. The whole system

Everything runs on one laptop. The headset is connected by a USB cable.

```text
 Quest 3 (headset + controllers)                      Laptop (Ubuntu, RTX 4080 12 GB)
 ┌───────────────────────────────┐   USB cable   ┌──────────────────────────────────────────────┐
 │ CloudXR web client            │<=============>│ adb reverse (TCP) + local TURN server (:3478) │
 │  - shows the VR picture       │               │            │                                 │
 │  - sends controller poses     │               │            v                                 │
 └───────────────────────────────┘               │   CloudXR runtime  (~/.cloudxr)              │
                                                 │      │ view (video)         ^ controller input │
                                                 │      │                      │                 │
                                                 │      v                      │                 │
                                                 │  Isaac Sim 6.2 running      teleop_connector   │
                                                 │  Seeed so101_teleop.py      (own headless      │
                                                 │  (--xr, VR scene)           OpenXR session)    │
                                                 │      ^                      │                 │
                                                 │      └──── UDP 127.0.0.1:5015 ────┘           │
                                                 │      │  joint commands, 60 per second         │
                                                 │      v                                        │
                                                 │  LeRobot dataset (background writer process)  │
                                                 └──────────────────────────────────────────────┘
```

There are two separate flows:

| Flow | Path | Carries |
|---|---|---|
| **Control** (hand to arm) | controller → CloudXR → connector → UDP → Isaac Sim | where your hand is, grip, trigger, buttons |
| **View** (scene to eyes) | Isaac Sim `--xr` → CloudXR → headset | the stereo picture, drawn from the saved viewpoint |

The connector draws nothing and the view never passes through it. Isaac Sim holds the headset's VR display, and
the connector opens its own headless OpenXR session next to it to read the controllers.

The headset has to be joined to some Wi-Fi network, but no teleop traffic crosses it: the web client talks to the
laptop through `adb reverse` ports and a TURN server on the laptop. Wireless mode (`--host-client` instead of
`--setup-oob --usb-local`) still works, but it needs a network on which the headset and laptop can reach each other.

## 2. Terms

| Term | What it is | In the example below |
|---|---|---|
| **Isaac Capture** | NVIDIA library that reads input devices over CloudXR and reshapes the input for a robot | Reads your hand movement and trigger |
| **CloudXR** | NVIDIA's streaming runtime between the laptop and the headset | Carries the picture to you and the controller poses back |
| **Isaac Sim** | NVIDIA's robot simulator: arm, table, vials, cameras, and the VR view | Moves the virtual SO-101 and draws the headset picture |
| **LeRobot** | Hugging Face robotics library: dataset format and tools such as a kinematics model | Gives forward kinematics, and the format episodes are saved in |
| **Retargeting** | Converting what the human did into what the robot should be asked to do | "Hand moved 10 cm" becomes "gripper should move 20 cm" |
| **Inverse kinematics (IK)** | Finding the joint angles that put the gripper at a wanted pose | "Gripper 30 cm out" becomes five joint angles |
| **Clutch** | The grip button: the arm follows your hand only while it is held | Hold grip, move, release, reposition, hold again |
| **Seeed project** | `rebot-arm-dli-isaacsim`: the SO-101 scene, teleop script and recorder, which we patch | Receives joint values and records the episode |

## 3. One example, from hand to arm

> You hold the grip button, move your hand **10 cm forward**, and pull the trigger **halfway**.

**Step A: Isaac Capture reads and retargets.** The clutch retargeter takes the pose where you squeezed as home and
scales your movement by `position_scale = 2.0`, so the target is 20 cm forward of the arm's current tip. The gripper
retargeter turns the half-pulled trigger into `0.5` (0 open, 1 closed). The result is an 8-number action:

```text
[ pos_x, pos_y, pos_z,   quat_x, quat_y, quat_z, quat_w,   gripper ]
  where the gripper      which way it should point         how closed
  should be                                                 (0.5)
```

**Step B: the gap.** The Seeed script does not accept that. It accepts **six joint values**
(`shoulder_pan, shoulder_lift, elbow_flex, wrist_flex, wrist_roll, gripper`). A position and an orientation do not
say how far to bend the elbow; inverse kinematics has to. Isaac Capture provides no IK for the SO-101.

**Step C: what the connector does**, 60 times a second:

1. **Limit the target**: keep it inside the workspace box (below), moving the aim point at most 1 cm per step.
2. **IK**: `robots/planar_ik.py` solves the arm's shape in closed form. A five-joint arm cannot match every
   orientation, so position is followed first, then tilt, then twist.
3. **Gripper**: `0.5` becomes a jaw angle (70° open, 0° closed): 35°.
4. **Convert**: match the model to the Seeed scene (joint zeros, signs, base frame) and change degrees to radians.
5. **Limit the joints**: every joint stays in the Seeed ranges and moves at most 4° per step.
6. **Send**: put the six values in Seeed's UDP message to `127.0.0.1:5015`.

```text
Quest ─> CloudXR ─> Isaac Capture ───> connector ───> Isaac Sim (Seeed) ──> LeRobot dataset
                    8-number action    6 joint values  moves the arm         saved episode
                                                       and draws the view
```

In a saved episode, `action` is the joint command the connector sent, `observation.state` is where the simulated
joints ended up, and there are two camera images (front and external). Raw controller input is not saved.

## 4. The connector

Code: [teleop_connector/src/teleop_connector/](teleop_connector/src/teleop_connector/). Each layer knows nothing
about the others, so a new one does not multiply the code:

```text
input  ──────────> intent ──────────> robot  ──────────> transport
(Isaac Capture)    (what the human    (limits, IK,       (message format
                    wants)             joint mapping)     the scene reads)
```

| Piece | File | Job |
|---|---|---|
| Input `xr_controller` | `devices/xr_controller.py` | controller pose, clutch, trigger, buttons |
| Input `xr_hand` | `devices/xr_hand.py` | tracked hands turned into the same sample as a controller, so clutch and lost-tracking behaviour are shared |
| Input `so101_leader` | `devices/so101_leader.py` | joint angles from Isaac Capture's leader-arm plugin; watches the serial port, because the plugin repeats old values after an unplug |
| Intents | `intents.py` | `EndEffectorIntent` (pose in the robot's base frame + gripper closedness) and `JointIntent` (joint angles in the robot model's degrees) |
| Robot `so101` | `robots/so101.py` | accepts both intents; limits, IK, the scene's joint signs and offsets |
| Transport `seeed-so101` | `sinks.py` | Seeed's UDP message (imports `so101_protocol.py` from the Seeed checkout) |
| Session | `session.py` | stopped / paused / running, and the B, P, R keys |
| Loop | `loop.py` | read, step, send at 60 Hz; hold when input is lost |
| Catalogue | `catalog.py`, `catalog/` | which scenes and inputs exist and which combinations work |
| Launcher | `cli.py`, `launcher.py` | what to start for a combination; order, readiness, logs, stopping |
| Prerequisites | `preflight.py` | names anything missing before anything starts |
| Tuning | `config/connector.toml` | hand, scales, thresholds; scene facts are in the scene files |

**Current limits and behaviour** (all in `robots/so101.py` unless stated):

| Rule | Value |
|---|---|
| Workspace box (robot base frame) | x 0.05 to 0.44, y ±0.30, z 0.01 to 0.40 m; the table is at z = −0.002 |
| Aim-point step | 1 cm per step (0.6 m/s) |
| Joint step | 4° per step, five arm joints scaled together; the jaw obeys the same step |
| Hand travel beyond the box | forgotten at the sides and top (reversing moves the arm at once); **kept at the floor**, so after pushing below the table the arm rises only when the hand is back above the limit |
| Lost input | the arm holds; lost for `tracking_grace_s` (1 s) or longer: with a clutch, release and squeeze again; leader arm, the session pauses |
| Reset | goes home within the step limits, ignores old input, ignores a still-held clutch until released once |
| Leader arm (joint input) | joint ranges, joint step and table height apply; the workspace box does not, because an arm at rest is often outside it |
| Headset space to robot | one fixed matrix: robot x = −headset z, y = −x, z = y; the operator faces a documented direction and recentres |

Controller buttons (A run/pause, B reset, A+B stop) and the keys B, P, R drive the same session. No controller button
records or resets the scene: that is the laptop keys in the Isaac Sim view.

## 5. Isaac Sim and the Seeed project

The Seeed script `so101_teleop.py` listens on UDP 5015 and uses the newest packet. It smooths commands, holds the
arm when packets stop for 0.5 s and refuses to record on stale input. **The link is one-way**: the connector is
not told about joint state or a scene reset, which is why the guide says to press B and wait before pressing R.

We change the Seeed checkout with six patches in [teleop_connector/patches/](teleop_connector/patches/), applied in
file-name order to commit 6235773. [What each one changes and why](teleop_connector/patches/README.md).

| Patch | What it does |
|---|---|
| `dataset_writer_lerobot_0_7_1` | makes the episode writer work with LeRobot 0.7.1 |
| `episode_recorder_async_write` | saves images on background threads |
| `so101_teleop_render_rate_and_pacing` | flat-screen: draws every 4th physics step and paces the loop |
| `so101_teleop_vr` | adds `--xr` (VR experience, draws every 4 steps at half resolution) and selects the `/World/ViewAnchor` viewpoint |
| `so101_vial_physics` | vials behave as solid objects (see below) |
| `so101_vr_speed` | with `--xr`, grasp guide off and the unrecorded side camera not drawn |

**View.** `scripts/make_vr_scene.py` makes `scenes/so101_vials_sorting_vr.usd`: the sorting scene plus an anchor
behind the robot (0, 0.8, −0.8 m, turned 180°). Isaac Sim starts the operator there; the headset's recentre aligns
the operator with the arm.

**Vial physics.** Three causes were confirmed by changing one setting at a time (details in the log): the grasp
assist set a held vial's pose every step so the rack could not stop it; it attached only near the vial's tip; and a
contact-impulse cap on the vials. The fix removes the assist, limits the jaw's drive to 0.3 N·m (it stops on the
vial instead of driving through it) and removes the cap. The jaw therefore stops near 13° on a vial, so recorded
actions and states differ from episodes recorded before the patch.

**Recording.** Keys S, C and R in the Isaac viewport (laptop keyboard) start/save, cancel and reset. Episodes are
queued and written by a background process (`dataset_writer_so101.py`, run by the Python in `~/rebot_lerobot/.venv`)
in LeRobot format at 30 fps. A save takes a while; closing Isaac Sim before `[dataset] Episode saved` loses it.

## 6. Isaac Lab, and recording from it

`teleop` runs Isaac Lab's own `teleop run` / `teleop record` with the task for the chosen input, with CloudXR started
by us (`ISAACLAB_CXR_SKIP_AUTOLAUNCH=1`) so that the USB cable setup works. Nothing in the Isaac Lab checkout is
patched. [teleop_isaaclab/](teleop_isaaclab/) registers our own tasks through `--external_callback`: SO-101 stacking
with a wrist and an external camera, which also records joint positions and targets.

```text
record (Isaac Lab, HDF5 with images)  ->  unpack (Isaac Lab Python)  ->  build (LeRobot Python)  ->  dataset
```

The converter (`tools/convert_isaaclab_to_lerobot.py`) writes the same features as Seeed's writer. State is the joint
position at step t, action is the joint target one step later, both in Seeed's units; the frame rate (20) is read
from the recording.

The Seeed scene stays outside Isaac Lab because its recording, randomisation and physics fixes depend on it.

## 7. Where things live

```text
so101-quest-teleop/
├── teleop                        the launcher
├── SETUP.md  ARCHITECTURE.md  DEVLOG.md
├── openspec/                     plans, specs and the archive of finished changes
├── teleop_isaaclab/              our Isaac Lab tasks
├── hosts/                        generic Isaac Sim host, table scene generator
├── tools/                        leader plugin build, recording converter
└── teleop_connector/
    ├── src/teleop_connector/     connector and launcher (section 4)
    ├── catalog/                  scenes/*.toml and inputs/*.toml
    ├── config/                   connector.toml, cloudxr-standalone.env
    ├── assets/so101/             kinematics-only URDF and scene frame data
    ├── patches/                  changes to the Seeed project (section 5)
    ├── scripts/                  checks, make_vr_scene.py, check_vial_physics.py
    ├── tests/                    unit tests (no hardware)
    └── requirements.lock.txt     pinned connector packages
```

## 8. Adding a scene, an input or a robot

### A scene

An Isaac Lab task with a teleop pipeline needs one file, `catalog/scenes/<name>.toml`:

```toml
description = "What it is"
runtime = "isaaclab"
args = ["physics=isaacsim_physx"]
verified = []

[tasks]                       # input -> Isaac Lab task. List an input only if the pipeline moves the robot with it
xr_controller = "IsaacContrib-..."
```

Read the task's pipeline first: some tasks read both controllers and hands but take the arm's pose from only one.

For an Isaac Sim scene with an SO-101, copy `catalog/scenes/so101-table.toml` and change the `--scene` path in its
commands and in `needs`, and the arm's placement in `[robot_options]`: if the arm in your scene stands somewhere else
than in the table scene, move `base_position_world` by the same amount (and `base_yaw_deg` by the same turn). The host takes `--robot-prim` and `--joints` for other arm
models, and its `--view-anchor` prim is where a headset view starts. The host does no recording, randomisation or
task logic.

Messages to the host are JSON over UDP with `joint_positions`: six angles in radians, in the order of `--joints`.
It applies the newest and holds when they stop.

Add `"input:view"` to `verified` only after a hardware run recorded in `DEVLOG.md`.

### Inputs

| Input | Status |
|---|---|
| XR controllers (Quest 3) | supported; run on hardware before the move to Isaac Capture 1.7.135 |
| XR controllers (Pico) | supported by the same code; not run on hardware |
| Hand tracking (Quest 3, Pico) | supported; not run on hardware |
| SO-101 leader arm | supported; run only with the plugin's synthetic arm |
| Other Isaac Capture devices (gamepad, pedals, Manus gloves, OAK-D, exoskeletons, ...) | not supported |

To add one:

1. Create `src/teleop_connector/devices/<name>.py` with a **source** and a **device profile**, and register it. Every
   module in `devices/` is loaded automatically; no existing code changes.

```python
from dataclasses import dataclass

from ..intents import JointIntent
from ..registry import register_device


class MySource:
    has_clutch = False             # True if the operator holds something to move the arm
    connected = False

    def start(self):
        self.connected = True      # open the device here; import hardware libraries inside methods

    def read(self):
        # the newest sample, or None when there is nothing usable. Never block: the loop runs at 60 Hz.
        return JointIntent({"shoulder_pan": 10.0}, gripper=0.0)

    def close(self):
        self.connected = False


@dataclass
class MyDevice:
    name: str = "my_device"
    kind: str = "joint"            # or "end_effector"
    initial_state: str = "paused"  # "running" only if the input has its own clutch

    def create_source(self, options):
        # options: [inputs.my_device] from connector.toml, plus hand, session, home_pose, anchor_pose
        return MySource()


register_device(MyDevice())
```

2. Describe it in `catalog/inputs/my_device.toml` (`description`, `needs_headset`; optionally `needs_cloudxr`,
   `needs_port`, `plugin`).

`devices/simulated.py` is a complete example of both intent kinds. An end-effector device should use `home_pose` and
`anchor_pose` so that engaging does not jump; `devices/xr_hand.py` shows how to reuse the controller's clutch.

### A robot

1. Create `src/teleop_connector/robots/<name>.py` with a **control** (`home`, `step`, `hold`, `reset`, `home_matrix`,
   `anchor_matrix`; see `interfaces.py`) and a **profile** (`name`, `accepts`, `create_control(options)`), registered
   with `register_robot`. It may have any number of joints: `ArmCommand` carries their names.
2. `step(intent)` must return the held command when `intent.engaged` or `intent.valid` is False. The loop does not do
   this for you: it is how a paused session and a released clutch reach the robot. The one exception is a reset:
   `reset()` starts going home, and later `step` calls carry on whether or not anything is engaged.
3. It must keep every command inside joint ranges, a workspace above the table, and a maximum step.
4. Add a **transport** with `register_transport` for what its scene reads (`sinks.py` has Seeed's).
5. Robot data: model file, joint names, signs and offsets, base frame, home, bounds. Check the frame mapping against
   the scene as `scripts/check_scene_mapping.py` does for the SO-101.
6. `robots/planar_ik.py` suits an arm with a base turn, three joints in one vertical plane and a wrist roll. Other
   shapes need their own solver with the same `fk` / `ik` methods.

Check without hardware (in `teleop_connector/`): `.venv/bin/python -m pytest -q`. `tests/test_session.py` shows a
robot with two joints driven through the loop.

## Sources

- [Isaac Capture architecture](https://nvidia.github.io/IsaacCapture/main/overview/architecture.html)
- [SO-101 retargeters](https://nvidia.github.io/IsaacCapture/main/references/retargeting/so101.html)
