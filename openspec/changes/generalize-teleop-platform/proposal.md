# Proposal

## Why

The repository does one thing: a Quest 3 controller drives a simulated SO-101 in one Seeed scene. It should instead be
a code base where the operator picks an input, a view and a scene, runs that combination with one command, and where
developers can add inputs, robots and scenes without rewriting the others.

## What Changes

- **One command to run a combination.** `teleop list` shows the scenes and what each accepts; `teleop run` and
  `teleop record` take a scene, an input and a view, refuse combinations that cannot work, and start and stop every
  process.
- **Input and view are chosen separately.** The headset can be only the display (for example with a leader arm) or
  both display and input.
- **Inputs:** XR controllers (Quest 3 and Pico), hand tracking on those headsets, and an SO-101 leader arm. These are
  the inputs that can be tested. Other Isaac Capture devices get a documented extension point, not an adapter.
- **Isaac Lab scenes without connector code.** Isaac Lab tasks that declare a teleop pipeline run as they are, with the
  scene visible in the headset. This is also how robots other than the SO-101 are supported.
- **LeRobot datasets from Isaac Lab scenes**, with camera images, for the SO-101 stacking scene, in the same layout as
  Seeed recordings.
- **One connector per robot for other scenes.** A scene is described by a data file. Every SO-101 scene uses the same
  SO-101 code, shown with the Seeed vial scene and a second scene run by a small generic Isaac Sim host.
- **Connector split into input, robot and transport**, so that adding one does not change the others.
- **BREAKING:** the three-terminal start-up and `config/connector.toml` keys `device` and `robot` are replaced by the
  `teleop` command and its scene files.
- **BREAKING:** the connector moves from Isaac Capture 1.8.174a1 to the tagged release 1.7.135, so that the leader-arm
  plugin can be built from matching source.

Not in this change: gamepad, SpaceMouse, keyboard-as-motion-input, gloves, pedals, body trackers; a second robot in the
connector path (no reBot); real robot arms; the graphical installer.

## Capabilities

### New Capabilities

- `teleop-launcher`: choosing, checking, starting and stopping a combination of scene, input and view.
- `isaaclab-teleop`: running Isaac Lab scenes with the supported inputs without connector code, and adding such scenes.
- `isaaclab-lerobot-recording`: saving demonstrations from Isaac Lab scenes as LeRobot datasets with camera images.
- `external-scene-teleop`: driving scenes outside Isaac Lab through one connector per robot.

### Modified Capabilities

- `teleop-input-pipeline`: adds hand tracking and the leader arm, session controls for devices without buttons, and
  adding robots without changing input code.
- `vr-immersive-view`: the view works with any supported input and on Pico.
- `so101-sim-teleop`: limits and reset behaviour for joint-style input; the cable connection covers Pico.
- `portable-setup`: several pinned environments instead of one connector environment.

## Impact

- **Code:** `teleop_connector/` is restructured; new launcher, scene files, Isaac Lab task package, dataset converter
  and generic scene host.
- **New dependencies:** Isaac Lab `release/3.1.0` with its own Python environment (including its own Isaac Sim 6.2.0
  from pip and the same Isaac Capture 1.7.135), and CMake (already in the connector environment) to build the leader-arm
  plugin from Isaac Capture's source.
- **Disk and GPU:** tens of GB more disk. Isaac Lab in VR with cameras on a 12 GB GPU is unproven and is checked first.
- **System:** the user joins the `dialout` group for the leader arm.
- **Seeed project:** the existing patches stay; no new behaviour is required from it.
- **Docs:** `README.md`, `SETUP.md`, `ARCHITECTURE.md`, `DEVLOG.md`.
- **Related:** the installer draft on branch `add-guided-installer` assumes Quest 3, SO-101 and three terminals, and
  will need updating after this change.
