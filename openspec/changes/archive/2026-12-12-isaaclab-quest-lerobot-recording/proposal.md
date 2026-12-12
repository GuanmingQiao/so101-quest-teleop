# Proposal

## Why

Isaac Lab ships its own Isaac Capture integration, so an Isaac Lab scene needs no connector from this repository. Tests
0 to 2 (`DEVLOG.md`, 2026-12-12) showed this for the SO-101 stacking task: the arm follows the Quest 3 grip and trigger
over the USB cable. What is not known is whether such a session can be saved as a **LeRobot dataset with camera
images**, which is what training a policy needs and what the Seeed recordings already provide. Isaac Lab records HDF5,
its OVXR (headset) recordings are documented as state-only, and the SO-101 stacking task has no cameras. Whether
the documentation can claim LeRobot output depends on three checks that have not been made.

## What Changes

- **Check what an Isaac Lab recording with the Quest contains** (`isaaclab teleop record --ovxr`): fields, frame rate,
  whether any images exist.
- **Get camera images into a Quest-driven recording** on the 12 GB laptop GPU: a camera-equipped variant of the task
  under Kit XR (`--xr`, deprecated by Isaac Lab), which also records the joint targets the stock recorder omits. This
  works (`DEVLOG.md`, 2026-12-12). Recording state-only and replaying with cameras was considered and dropped.
- **Convert the recording to a LeRobot dataset** and compare it with a Seeed episode (feature names, shapes, joint
  units, frame rate, images that change), then open it with `lerobot-dataset-viz`.
- **Document only what was verified.** `SETUP.md` and `README.md` gain the Isaac Lab and Quest cable procedure (the
  four-step order from the DEVLOG). They claim LeRobot output from Isaac Lab only after the dataset check passes, and
  state the limits found if it does not.
- **Pin one Isaac Capture version** (1.7.135, the latest tagged release at the time of writing) for both Python
  environments, and record that rule.

Not in this change: the `teleop` launcher, Pico, hand tracking, the leader arm, other Isaac Lab robots, and the generic
Isaac Sim host from the unmerged `generalize-teleop-platform` branch. Pieces of that branch (its converter) may be reused where they fit; none is assumed to work,
because that branch was never run on hardware. Its camera task was adapted and has been run.

## Capabilities

### New Capabilities

- `isaaclab-quest-teleop`: running an Isaac Lab SO-101 scene with the Quest 3 controller over the USB cable, with no
  connector code, in the order that works, and with one Isaac Capture version.
- `isaaclab-lerobot-recording`: saving Quest-driven Isaac Lab demonstrations as LeRobot datasets with camera images,
  comparable to the Seeed recordings, and documenting only what has been shown to work.

### Modified Capabilities

None. The existing specs describe the Seeed pipeline (the connector, its limits and its recording) and are unchanged.

## Impact

- **Docs:** `SETUP.md` (Isaac Lab section, tested versions, pin note), `README.md`, `DEVLOG.md` (every result).
- **Code, only as needed:** the camera-equipped task (`teleop_isaaclab/`, done), and a converter with a separate SO-101 output device description
  built on LeRobot's public API (no Seeed script, no dependence on the Seeed project), kept outside the Isaac Lab
  checkout (no edits to `~/IsaacLab`), adapted from the unmerged branch.
- **Dependencies:** Isaac Lab's `isaacsim` extra for the Kit XR route (installed: 84 packages, a 17 GB `isaacsim`
  package; Isaac Capture stays 1.7.135).
- **Temporary state:** a two-line patch in `~/IsaacLab` (`record_demos.py`) lets recordings without a stacking success
  be saved as samples; it is reverted at the end.
- **Risk:** resolved for the GPU (peak 5.66 GB of 12.3 GB, about 12 steps per second); remaining risks are the
  deprecated Kit XR path and the dataset layout, checked by group 5.
- **Hardware:** every test needs the Quest 3 and the laptop; nothing here can be checked without them.
