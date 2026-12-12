# so101-quest-teleop

Teleoperate **simulated** robot arms with a VR headset, hand tracking or a real SO-101 leader arm, and record the
episodes as LeRobot datasets. One command starts everything.

```text
Quest 3 / Pico controllers or hands ─┐                  ┌─> Seeed vial scene, or any SO-101 scene  (our connector)
                                     ├─> Isaac Capture ─┤
SO-101 leader arm ───────────────────┘                  └─> Isaac Lab tasks                       (their own pipeline)
```

NVIDIA's Isaac Capture reads the inputs. Isaac Lab tasks use it directly. For Isaac Sim scenes that are not Isaac Lab
tasks, such as [Seeed's SO-101 project](https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim), the connector in
this repository adds inverse kinematics, limits and the messages the scene accepts.

> **What has been run on hardware:** only the Quest 3 controller with the Seeed scene, before the launcher and the
> move to Isaac Capture 1.7.135. Everything else is built and tested without hardware. `./teleop list` marks each
> combination, and [DEVLOG.md](DEVLOG.md) says what was checked.

## Requirements

- Ubuntu 22.04 laptop with an NVIDIA GPU. Tested on one machine: RTX 4080 Laptop (12 GB), 30 GiB RAM. NVIDIA's
  stated minimum for Isaac Sim 6.2.0 is higher (16 GB GPU memory, 32 GB RAM).
- About 60 GB of free disk, and about 30 GB more for Isaac Lab (optional).
- An input: a Meta Quest 3 (or a Pico) with developer mode on and a USB-C data cable, or an SO-101 leader arm.
- For a headset, a Wi-Fi network for it to join (teleop traffic does not cross it over the cable).

## Getting started

Follow [SETUP.md](SETUP.md) for the one-time setup. Cloning this repository alone is not enough to run it.

```bash
./teleop list                                                  # what can be run
./teleop check --scene seeed-vials --input xr_controller       # what is missing; starts nothing
./teleop run   --scene seeed-vials --input xr_controller       # Quest 3, in VR
./teleop run   --scene seeed-vials --input so101_leader --view desktop
./teleop run   --scene so101-stack --input so101_leader --view desktop     # an Isaac Lab task
```

`teleop` checks the prerequisites, starts CloudXR, the leader arm's plugin, the simulator and the connector in
order, prints any step you have to do by hand, and stops them all on Ctrl+C. It waits for an episode that is being
saved. Each process writes a log in `logs/`.

NVIDIA's licences (CloudXR, Isaac Sim) are asked once, by NVIDIA's own prompts; `teleop` never accepts them for you.

## Scenes and inputs

| Scene | Inputs | Records |
|---|---|---|
| `seeed-vials`: Seeed lab vial sorting (SO-101) | controllers, hands, leader arm | yes |
| `so101-table`: SO-101 on a plain table, in our generic Isaac Sim host | controllers, hands, leader arm | no |
| `so101-stack`: Isaac Lab cube stacking (SO-101) | controllers, leader arm | yes |
| `franka-stack`, `g1-locomanipulation`: Isaac Lab | controllers | no |
| `g1-hands`, `gr1t2-pickplace`: Isaac Lab | hands | no |

Any other Isaac Lab task with a teleop pipeline: `./teleop run --task NAME --input xr_controller`.

Views: `headset` (VR) or `desktop` (laptop screen). Controllers and hands always need the headset connected.

## Controls

**Keyboard, in the terminal running `teleop`** (Isaac Lab: in the Isaac Sim 3D view): **B** start, **P** pause,
**R** reset. A foot pedal that types these letters works as it is.

| Action | XR controller (right hand) | Hand tracking (right drives) | Leader arm |
|---|---|---|---|
| Start | press **A** twice, or B | running at once | **B** (starts paused) |
| Pause / resume | **A** | **P** / **B** | **P** / **B** |
| Move | hold **grip** and move | hold **left** thumb–index pinch, move right hand | move the leader |
| Gripper | **trigger** | right thumb–index distance | leader gripper |
| Return home | controller **B** | **left** thumb–middle pinch | **R** |
| Stop | **A** + **B** | Ctrl+C | Ctrl+C |

The controller and hand columns are for the connector's scenes. Isaac Lab tasks use their own controls.

## Recording

```bash
./teleop record --scene seeed-vials --input xr_controller --dataset-root ~/datasets/vials
./teleop record --scene so101-stack --input so101_leader --view desktop --dataset-root ~/datasets/stack
```

In the Seeed scene, **S** starts / saves, **C** cancels and **R** resets, in the Isaac Sim 3D view; see
[Recording episodes](SETUP.md#recording-episodes). In Isaac Lab only successful attempts are kept, and the dataset
is built when the session ends. Both give the same field names, joint units and image size.

## Development

The unit tests need no headset or simulator, but do need the connector environment from
[setup step 7](SETUP.md#7-connector-environment). Tests that need Isaac Lab or LeRobot environments are skipped
where those are missing.

```bash
cd teleop_connector && .venv/bin/python -m pytest -q
```

Tuning (hand, motion scale, pinch distances) is in
[config/connector.toml](teleop_connector/config/connector.toml). To add a scene, input or robot, see
[ARCHITECTURE.md](ARCHITECTURE.md#8-adding-a-scene-an-input-or-a-robot).

## Repository layout

| Path | Contents |
|---|---|
| [teleop](teleop) | the launcher |
| [teleop_connector/](teleop_connector/) | connector and launcher code, scene and input files (`catalog/`), tests |
| [teleop_connector/patches/](teleop_connector/patches/README.md) | changes to apply to the Seeed project |
| [teleop_isaaclab/](teleop_isaaclab/) | our Isaac Lab tasks (SO-101 stacking with cameras) |
| [hosts/](hosts/) | generic Isaac Sim host and the table scene's generator |
| [tools/](tools/) | leader-arm plugin build, Isaac Lab to LeRobot converter |
| [openspec/](openspec/) | specs, plans and the archive of finished changes |
| [SETUP.md](SETUP.md) | installation, sessions, tuning, troubleshooting |
| [ARCHITECTURE.md](ARCHITECTURE.md) | how the pieces fit |
| [DEVLOG.md](DEVLOG.md) | test results and decisions |

## Known limits

In VR the Seeed simulation runs slower than real time (about 80% while recording), and near full stretch the gripper
can only tilt about 22° down. The full list is in [Known limits](SETUP.md#known-limits).
