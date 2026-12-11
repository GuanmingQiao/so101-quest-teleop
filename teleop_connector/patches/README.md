# Patches to Seeed Lab's project

These are our changes to [Seeed-Projects/rebot-arm-dli-isaacsim](https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim),
the SO-101 scene, teleoperation script and recorder. They apply to commit `6235773`. Changed code is marked
`LOCAL PATCH (so101-quest-teleop)` in most places.

The measurements quoted here come from [DEVLOG.md](../../DEVLOG.md), taken on one laptop (RTX 4080 Laptop, 12 GB).

## Applying them

Run from `teleop_connector/`, on a clean checkout of `6235773`:

```bash
for p in "$PWD"/patches/*.patch; do git -C "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim apply "$p" || break; done
```

The order is the file-name order and it matters: the four patches that change `so101_teleop.py` build on each other.
If you made the VR scene copy before applying the physics patch, create it again with `scripts/make_vr_scene.py`
(see [SETUP.md](../../SETUP.md)).

## Overview

| Patch (in apply order) | Files it changes | Why |
|---|---|---|
| `dataset_writer_lerobot_0_7_1` | `dataset_writer_so101.py` | Saving episodes with LeRobot 0.7.1 |
| `episode_recorder_async_write` | `episode_recorder.py` | Recording speed |
| `so101_teleop_render_rate_and_pacing` | `so101_teleop.py` | Recording and simulation speed |
| `so101_teleop_vr` | `so101_teleop.py` | Viewing the scene in a headset |
| `so101_vial_physics` | scene `.usda`, `build_scene_so101.py`, `so101_teleop.py` | Vials passed into the rack and slipped from the gripper |
| `so101_vr_speed` | `so101_teleop.py` | Slow simulation with `--xr` |

## 1. `dataset_writer_lerobot_0_7_1`

The writer calls LeRobot in a way that version 0.7.1 does not use. The patch:

- opens an existing dataset with `LeRobotDataset.resume(...)` instead of the constructor;
- passes the codec as `rgb_encoder=RGBEncoderConfig(vcodec="h264")` instead of `vcodec="h264"`.

## 2. `episode_recorder_async_write`

Writing JPEGs and computing image statistics took about 17 ms per recorded frame, inside the simulation loop.

- The loop now only copies the camera frames. Two worker threads write the files and compute the statistics.
- At most 8 frames wait in the queue, so a slow disk slows the loop instead of using up memory.
- Stopping an episode waits for every queued frame. A failed write is reported then or at a later frame.

The image files and statistics were byte-identical to the original recorder's on synthetic frames.

## 3. `so101_teleop_render_rate_and_pacing`

With a window open, recording drew every 120 Hz physics step. The patch:

- draws every 4th step (about 30 Hz), plus every step where a frame is due for recording;
- paces the loop against a running clock instead of sleeping a full step after each cheap one. Stalls over 0.25 s
  are not caught up.

Recorded frames per real second (the dataset assumes 30), applying patches 3 and 2 one step at a time:

| Step | Frames per second |
|---|---|
| Original | 10.0 |
| Draw about 30 Hz | 14.5 |
| Plus threaded writes | 18.7 |
| Plus clock pacing | 27.3 |

## 4. `so101_teleop_vr`

Adds an immersive headset view. Without `--xr` the view behaves as before.

| Flag | Default | Meaning |
|---|---|---|
| `--xr` | off | Start Isaac Sim's VR experience (then click **Start XR**) |
| `--xr-render-every` | 4 | Physics steps per drawn frame |
| `--xr-resolution` | 0.5 | Headset image size multiplier, 0.1 to 2.0 |

- Needs CloudXR's environment loaded (`source ~/.cloudxr/run/cloudxr.env`). It cannot be combined with
  `--headless` or `--test`.
- Turns off the 30 Hz loop limit, which would cap the headset view.
- Selects the `/World/ViewAnchor` viewpoint from the VR scene copy, so you start behind the robot.
- Prints simulation speed and step times once a second, also without `--xr` if `SO101_REPORT_RATES` is set.

## 5. `so101_vial_physics`

Before this patch a vial could pass into the rack, and the gripper sometimes could not lift one.

| Problem | Cause | Change |
|---|---|---|
| Held vial goes through the rack | The grasp assist wrote the vial's pose every step, ignoring collisions | `ASSIST_ENABLED = False` |
| Gripper drives into the vial | The jaw drive could apply 10 N·m | Limit it to 0.3 N·m, about 4 N at the fingers |
| Lifts still fail | Each vial capped contact impulse at 0.05 | Remove `maxContactImpulse` |

The jaw limit and cap removal are in both the scene file and `build_scene_so101.py`, so rebuilding the scene keeps
them.

Measured with [check_vial_physics.py](../scripts/check_vial_physics.py), which runs scripted grasps:

| | Before | After |
|---|---|---|
| Lying vial lifted and kept, of 48 | 41 | 46 |
| Released into a slot, of 9 | 9 | 9 |
| Depth into the rack: side / top / shove (mm) | 34.7 / 33.7 / 59.6 | 1.0 / 0.2 / 4.6 |

Choosing the jaw limit (assist off in every run):

| Jaw limit | Contact cap | Lifted and kept, of 48 |
|---|---|---|
| 10 N·m (original) | in place | 34 |
| 0.5 N·m | in place | 34 |
| 0.3 N·m | in place | 42 |
| 0.2 N·m | in place | 44 |
| **0.3 N·m (used)** | **removed** | **46** |

Things to know:

- The jaw now stops near 13° on a vial instead of closing to 0°. **Do not mix** these episodes with ones recorded
  before the patch.
- 0.3 N·m is a simulator setting, not the real servo's torque.
- The test's lifting pass mark is 80%, so the unpatched scene passes that check despite the fault.

## 6. `so101_vr_speed`

When not recording, updating the grasp guide line made physics steps slow.

- With `--xr` the guide is now off. `--grasp-guide` or `--no-grasp-guide` overrides the default in either mode.
- The side camera is never recorded, so its sensor image is no longer drawn. `--draw-side-camera` restores it.

With `--xr` but **Start XR** not clicked, simulation speed when not recording went from 62% to 100% of real time.
In a real headset session over Wi-Fi it went from about 45–55% to a median of 89%.
