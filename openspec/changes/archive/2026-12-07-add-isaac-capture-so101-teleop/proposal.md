# Proposal

## Why

We want to collect SO-101 demonstrations in Isaac Sim with a Meta Quest 3, on Ubuntu 22.04, keeping the Seeed project's wrist and overhead cameras and its LeRobot recording. Nothing connects the headset to that project today: the existing add-on uses a hand-written web bridge, hand-written control logic and hand-written inverse kinematics, and each would have to be maintained and rewritten for every new input device. NVIDIA Isaac Capture offers one input interface across devices.

## What Changes

- Add a standalone **connector** program that reads the Quest 3 through Isaac Capture and drives the simulated SO-101 over the Seeed project's existing UDP command protocol.
- Use out-of-the-box parts wherever they exist. The research result for the two custom parts of the old add-on:

| Old custom part | Replaced by Isaac Capture? | Plan |
|---|---|---|
| Web page and server (headset input) | Yes | Isaac Capture with CloudXR |
| Step 2: clutch and gripper | Yes (SO-101 clutch and gripper retargeters) | Use as shipped |
| Step 2: start, pause, reset | Yes (session state manager) | Use as shipped, wiring to be proven |
| Step 2: workspace and speed limits | No | LeRobot's bounds-and-step limiter, plus a small joint-step clamp |
| Step 2: smoothing | Not needed from it | The Seeed simulator already smooths commands |
| Step 2: head-direction alignment, wrist pitch-follow | No | Left out of this change |
| Step 3: inverse kinematics | **No** (none for SO-101) | Planned: LeRobot's solver. **Built:** a direct solver for the SO-101's shape, with LeRobot for forward kinematics (design D5) |

  These findings came from reading documentation and source code, so the work started with feasibility checks. Hardware testing then changed the kinematics, clutch anchoring and lost-input behaviour (design D3, D5, D8).

- Custom code is limited to: wiring, robot description and frame/joint conversion, inverse kinematics, clutch anchoring and scaling, the command sender, the main loop and configuration.
- Structure the connector so a new input device or robot is added without changing the existing control path.
- Leave the Seeed project's behaviour and protocol unchanged (three small local patches were needed to save and to record at close to 30 frames per second).

## Capabilities

### New Capabilities

- `teleop-input-pipeline`: How operator input from a selected device becomes motion commands: device selection, clutch and gripper, session controls, loss-of-input behaviour, and adding devices.
- `so101-sim-teleop`: How those commands drive the simulated SO-101: hand following, safety limits, compatibility with demonstration recording, and reset behaviour.

### Modified Capabilities

None. The project has no existing specs.

## Impact

- **New code:** a connector package and its configuration and tests in this project folder.
- **Dependencies:** `isaaccapture` (Apache-2.0; the CloudXR runtime has its own NVIDIA licence to accept) and LeRobot with its kinematics extra, in a Python environment separate from the Seeed recording environment.
- **External project:** the Seeed `rebot-arm-dli-isaacsim` checkout is used through its UDP protocol, with three local patches kept in `teleop_connector/patches/`.
- **Hardware and network:** ROG laptop (RTX 4080 Laptop, 12 GB), Ubuntu 22.04, Quest 3, and Wi-Fi that allows device-to-device traffic.
- **Not affected:** the real SO-101 arm, camera setup, Windows.
