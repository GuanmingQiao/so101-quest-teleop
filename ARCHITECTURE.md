# Architecture: how the pieces fit

How a hand movement on a Quest 3 controller becomes a move of the simulated SO-101, how the scene gets back to
the headset, and where each part lives. Setup is in [SETUP.md](SETUP.md); test results and decisions as they were
made are in [DEVLOG.md](DEVLOG.md); the original design record is
[the archived OpenSpec design](openspec/changes/archive/2026-12-07-add-isaac-capture-so101-teleop/design.md).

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

Code: [teleop_connector/src/teleop_connector/](teleop_connector/src/teleop_connector/). One boundary separates the
parts that know about Isaac Capture from the parts that do not, so everything to its right runs in tests with no
hardware:

```text
input source ──> device profile ──> intent ──> robot control ──> sink
(Isaac Capture)  (retargeters)                 (limits, IK,      (Seeed UDP)
                                                joint mapping)
```

| Piece | File | Job |
|---|---|---|
| Device profile `quest_controller` | `devices/quest.py` | Isaac Capture graph: controller pose, clutch, gripper, session state; one sample per `read()` |
| Intents | `intents.py` | `EndEffectorIntent` (pose + gripper) and `JointIntent` (joint angles); both carry `engaged`, `valid`, `reset` |
| Robot profile `so101` | `robots/so101.py`, `robots/planar_ik.py` | workspace limit, IK, joint limits, frame mapping |
| Loop | `loop.py` | read, step, send at 60 Hz; hold when input is lost |
| Sink | `sinks.py` | Seeed's UDP message (imports `so101_protocol.py` from the Seeed checkout) |
| Preflight | `preflight.py` | names anything missing before the connector starts |
| Locations | `paths.py` | the folder holding the Seeed project and LeRobot (`SO101_WORKSPACE`, default: home) |
| Configuration | `config/connector.toml` | device, hand, scales, port |

**Current limits and behaviour** (all in `robots/so101.py` unless stated):

| Rule | Value |
|---|---|
| Workspace box (robot base frame) | x 0.05 to 0.44, y ±0.30, z 0.01 to 0.40 m; the table is at z = −0.002 |
| Aim-point step | 1 cm per step (0.6 m/s) |
| Joint step | 4° per step, five arm joints scaled together; the jaw obeys the same step |
| Hand travel beyond the box | forgotten at the sides and top (reversing moves the arm at once); **kept at the floor**, so after pushing below the table the arm rises only when the hand is back above the limit |
| Lost input | the arm holds; lost for `tracking_grace_s` (1 s) or longer while the clutch was held, the clutch must be released and squeezed again |
| Reset | goes home within the step limits, ignores old input, ignores a still-held clutch until released once |
| Headset space to robot | one fixed matrix: robot x = −headset z, y = −x, z = y; the operator faces a documented direction and recentres |

The state buttons (A run/pause, B reset, A+B stop) belong to Isaac Capture's state manager. No controller button
records or resets the scene: that is the laptop keys.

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

## 6. Why the Seeed project and not Isaac Lab

| | Isaac Lab SO-101 task (`IK-Abs`) | Seeed project |
|---|---|---|
| What it accepts | the 8-number action | six joint values over UDP |
| Who solves IK and maps joints | the task, already written by NVIDIA | the connector |
| Cameras and LeRobot recording | no | yes |

We need camera images saved in LeRobot format to train a vision policy, which the Isaac Lab task does not
provide. So we write the connector and patch the Seeed project.

## 7. Where things live

```text
so101-quest-teleop/
├── SETUP.md  ARCHITECTURE.md  DEVLOG.md
├── openspec/                     plans, specs and the archive of finished changes
└── teleop_connector/
    ├── src/teleop_connector/     connector code (section 4)
    ├── config/connector.toml     tuning
    ├── assets/so101/             kinematics-only URDF and scene frame data
    ├── patches/                  changes to the Seeed project (section 5)
    ├── scripts/                  checks, make_vr_scene.py, check_vial_physics.py
    ├── tests/                    unit tests (no hardware)
    ├── start_connector.sh        loads the CloudXR environment and starts the connector
    └── requirements.lock.txt     pinned connector packages
```

## 8. Adding a device or a robot

| To add | Work |
|---|---|
| Other hand, scale, squeeze threshold | `config/connector.toml` only |
| XR hands, pedals | new device profile using Isaac Capture sources and retargeters |
| Leader arm | new device profile producing `JointIntent` |
| Hardware Isaac Capture does not support | an Isaac Capture plugin (C++), then a device profile |
| Another robot | new robot profile, and a new sink if the target differs |

**A new device**

1. Create `src/teleop_connector/devices/<name>.py` with a **source** and a **profile**, and register it:

```python
from ..intents import JointIntent
from ..registry import register_device


class MySource:
    connected = False

    def start(self):
        self.connected = True          # open the hardware here

    def read(self):
        # newest sample, or None when there is nothing usable
        return JointIntent({"shoulder_pan": 10.0}, gripper=0.0, engaged=True)

    def close(self):
        self.connected = False


class MyDevice:
    name = "my_device"

    def create_source(self, options):  # options: [device_options] plus "hand"
        return MySource()


register_device(MyDevice())
```

2. Add the module to the import line in `load_builtin_profiles()` in `registry.py`. That is the only edit to
   existing code.
3. Set `device = "my_device"` in the configuration.
4. Import hardware libraries inside methods, not at the top, so tests run without them.

Rules for `read()`: never block (the loop runs at 60 Hz); return None or `valid=False` when untracked. The loop
then holds the arm and requires `engaged` to go False once before moving again. An end-effector device also gets
`home_pose` (4x4) and the `measured_pose` function in its options; use them so that engaging does not jump (see
`devices/quest.py`). `devices/simulated.py` is a complete example of both intent kinds.

**A new robot**

1. Create `src/teleop_connector/robots/<name>.py` with a **control** (`step`, `hold`, `reset`, `home`,
   `home_matrix`, `measured_matrix`; see `interfaces.py`) and a profile with `name` and `create_control(options)`.
   Register it with `register_robot` and add it to `load_builtin_profiles()`.
2. It must keep every command inside joint ranges, a workspace above the table, and a maximum step.
3. Robot-specific data: model file, joint names, signs and offsets, base frame, home, bounds. Check the frame
   mapping against the scene as `scripts/check_scene_mapping.py` does for the SO-101.
4. `robots/planar_ik.py` suits an arm with a base turn, three joints in one vertical plane and a wrist roll. Other
   shapes need their own solver with the same `fk` / `ik` methods.
5. `ArmCommand` currently holds six joints with the SO-101 names. A robot with a different joint count needs that
   type generalised, and a sink for its target (`sinks.py`; `main.py` creates the Seeed sink).

Check without hardware (in `teleop_connector/`): `.venv/bin/python -m pytest -q`. `tests/test_loop.py` shows how
to run the loop with a recording sink instead of the simulator.

## Sources

- [Isaac Capture architecture](https://nvidia.github.io/IsaacCapture/main/overview/architecture.html)
- [SO-101 retargeters](https://nvidia.github.io/IsaacCapture/main/references/retargeting/so101.html)
