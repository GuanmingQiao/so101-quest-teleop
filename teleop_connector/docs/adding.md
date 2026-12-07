# Adding a device or a robot

```
input source ──> device profile ──> intent ──> robot control ──> sink
```

The intent is the only thing a device and a robot share ([intents.py](../src/teleop_connector/intents.py)):

| Intent | Fields | For | Robot control does |
|---|---|---|---|
| `EndEffectorIntent` | position (m) and quaternion (xyzw) in the robot base frame, gripper 0 open .. 1 closed | XR controllers, hands | workspace limit, IK, joint limits |
| `JointIntent` | named joint angles (degrees, simulator convention), gripper | leader arms | joint limits only |

Both carry `engaged` (the operator wants motion), `valid` (trustworthy sample) and `reset`.

| To add | Work |
|---|---|
| Other hand, scale, squeeze threshold | `config/connector.toml` only |
| XR hands, pedals | new device profile using Isaac Capture sources and retargeters |
| Leader arm | new device profile producing `JointIntent` |
| Hardware Isaac Capture does not support | an Isaac Capture plugin (C++), then a device profile |
| Another robot | new robot profile, and a new sink if the target differs |

## A new device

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

2. Add the module to the import line in `load_builtin_profiles()` in
   [registry.py](../src/teleop_connector/registry.py). That is the only edit to existing code.
3. Set `device = "my_device"` in the configuration.
4. Import hardware libraries inside methods, not at the top, so tests run without them.

Rules for `read()`: never block (the loop runs at 60 Hz); return None or `valid=False` when untracked. The loop
then holds the arm, and requires `engaged` to go False once before moving again. An end-effector device also
gets `home_pose` (4x4) and the `measured_pose` function in its options; use them so that engaging does not jump
(see `devices/quest.py`).

[devices/simulated.py](../src/teleop_connector/devices/simulated.py) is a complete example of both intent kinds.

## A new robot

1. Create `src/teleop_connector/robots/<name>.py` with a **control** (`step`, `hold`, `reset`, `home`,
   `home_matrix`, `measured_matrix`; see [interfaces.py](../src/teleop_connector/interfaces.py)) and a profile
   with `name` and `create_control(options)`. Register it with `register_robot` and add it to
   `load_builtin_profiles()`.
2. It must keep every command inside joint ranges, a workspace above the table, and a maximum step.
3. Robot-specific data: model file, joint names, signs and offsets, base frame, home, bounds. Check the frame
   mapping against the scene as `scripts/check_scene_mapping.py` does for the SO-101.
4. `robots/planar_ik.py` suits an arm with a base turn, three joints in one vertical plane and a wrist roll. Other
   shapes need their own solver with the same `fk` / `ik` methods.
5. `ArmCommand` currently holds six joints with the SO-101 names. A robot with a different joint count needs that
   type generalised, and a sink for its target (`sinks.py`; `main.py` creates the Seeed sink).

## Check without hardware

```bash
.venv/bin/python -m pytest -q
```

`tests/test_loop.py` shows how to run the loop with a recording sink instead of the simulator.
