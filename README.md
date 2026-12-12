# so101-quest-teleop

Teleoperate a **simulated** SO-101 arm in VR with a Meta Quest 3 controller, and record the episodes as LeRobot
datasets. The headset connects to the laptop by USB cable.

```text
Quest 3 controller -> CloudXR (USB) -> Isaac Capture -> teleop_connector -> Isaac Sim (Seeed SO-101) -> LeRobot dataset
        ^                                                                          |
        +----------------------------- stereo VR view -----------------------------+
```

NVIDIA's Isaac Capture reads and retargets the controller input. The connector in this repository adds what is
missing for this arm: inverse kinematics, workspace and joint limits, and the UDP messages that
[Seeed's SO-101 project](https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim) accepts. Patches to that project
add the VR view, speed up recording and fix the vial physics.

## Requirements

- Ubuntu 22.04 laptop with an NVIDIA GPU. Tested on one machine: RTX 4080 Laptop (12 GB), 30 GiB RAM. NVIDIA's
  stated minimum for Isaac Sim 6.2.0 is higher (16 GB GPU memory, 32 GB RAM).
- About 60 GB of free disk.
- Meta Quest 3 with developer mode on, and a USB-C data cable.
- A Wi-Fi network for the headset (teleop traffic does not cross it).
- Isaac Sim 6.2.0 and the Seeed repositories at pinned commits. See
  [tested versions](SETUP.md#tested-versions).

## Getting started

Follow [SETUP.md](SETUP.md) for the one-time setup. Cloning this repository alone is not enough to run it.

Once set up, a session uses three terminals, started in this order:

```bash
# 1. CloudXR
cd ~/so101-quest-teleop/teleop_connector
.venv/bin/python -m isaaccapture.cloudxr.service start --accept-eula --setup-oob --usb-local

# 2. Isaac Sim (then click Start XR)
cd "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim
source ~/.cloudxr/run/cloudxr.env
./run_so101.sh --xr --scene scenes/so101_vials_sorting_vr.usd --no-start-bridge --single-viewport --realtime-renderer --dataset-root datasets/so101_physics_fix

# 3. Connector
cd ~/so101-quest-teleop/teleop_connector
./start_connector.sh
```

`--accept-eula` accepts NVIDIA's CloudXR licence. Change each `cd` line to where that software is on your workstation.

**Where episodes are saved:** the folder after `--dataset-root`. `so101_physics_fix` is only an example; a relative
path is inside the Seeed project. See [Where episodes are saved](SETUP.md#where-episodes-are-saved).

**Speed:** keep `--single-viewport` and `--realtime-renderer`. `--xr` already uses `--xr-resolution 0.5` and
`--xr-render-every 4`; raising the resolution costs frame rate. See
[Simulation speed settings](SETUP.md#simulation-speed-settings).

## Isaac Lab scenes

NVIDIA's Isaac Lab SO-101 stacking task also runs with the Quest 3 over the cable, and a camera variant of it (kept in
[`teleop_isaaclab/`](teleop_isaaclab/)) records Quest-driven episodes with wrist and external camera images, which convert to a LeRobot
dataset laid out like the Seeed recordings (20 fps instead of 30). Isaac Lab saves an episode only after the cubes are
stacked, and the recordings made so far are samples that do not stack them, so they check the pipeline but are not
demonstrations to train on. It uses Isaac Lab's deprecated Kit XR mode. Steps, start order and the conversion are in
[SETUP.md](SETUP.md#recording-isaac-lab-scenes-with-the-quest-so-101-stacking-task).

## Controls

Right-hand controller by default.

| Action | Control |
|---|---|
| Start moving | press **A** twice |
| Pause / resume | **A** |
| Move the arm | hold **grip** and move |
| Close the gripper | **trigger** |
| Return home | **B** |
| Stop | **A** + **B** |

Recording uses the laptop keyboard in the Isaac Sim 3D view: **S** start / save, **C** cancel, **R** reset the scene.
Read [Recording episodes](SETUP.md#recording-episodes) first: resetting in the wrong order, or closing Isaac Sim
before a save finishes, spoils or loses episodes.

## Development

The unit tests need no headset or simulator, but do need the connector environment from
[setup step 7](SETUP.md#7-connector-environment):

```bash
cd teleop_connector
.venv/bin/python -m pytest -q
```

Settings such as hand, motion scale and port are in
[config/connector.toml](teleop_connector/config/connector.toml). To add an input device or a robot, see
[ARCHITECTURE.md](ARCHITECTURE.md#8-adding-a-device-or-a-robot).

## Repository layout

| Path | Contents |
|---|---|
| [teleop_connector/](teleop_connector/) | connector code, config, tests and check scripts |
| [teleop_connector/patches/](teleop_connector/patches/README.md) | changes to apply to the Seeed project |
| [teleop_isaaclab/](teleop_isaaclab/) | Isaac Lab camera variant of the SO-101 stacking task and the HDF5-to-LeRobot converter |
| [openspec/](openspec/) | specs, plans and the archive of finished changes |
| [SETUP.md](SETUP.md) | installation, sessions, tuning, troubleshooting |
| [ARCHITECTURE.md](ARCHITECTURE.md) | how the pieces fit |
| [DEVLOG.md](DEVLOG.md) | test results and decisions |

## Known limits

In VR the simulation runs slower than real time (about 80% while recording), and near full stretch the gripper can
only tilt about 22° down. The full list is in [Known limits](SETUP.md#known-limits).
