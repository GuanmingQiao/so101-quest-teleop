# Tasks

"(hardware)" marks tasks that need the Quest 3 and the laptop. Record every result in `DEVLOG.md`, including failures,
and stop to discuss a failure before moving on. Commands needing `sudo` are run by the user. The control procedure for
every Isaac Lab run is the four-step order in `DEVLOG.md` ("tests 0 to 2").

## 1. Docs for what is already verified

- [x] 1.1 Add the Isaac Lab and Quest cable procedure to `SETUP.md` (one-time Isaac Lab environment, the start order, `--no-auto_launch_cloudxr`, connect the headset after Isaac Lab is running, certificate and tab notes) and the one-Isaac-Capture-version pin rule. The procedure goes straight to recording (no separate control-only run: `SETUP.md` is for students who want to record); verify by following the text from a stopped state on the Quest and getting `Teleoperation activated` (hardware, done together with 6.3)
- [x] 1.2 Add a short Isaac Lab paragraph and link to `README.md`, saying recordings are not yet confirmed as LeRobot datasets; verify the link resolves and the text makes no dataset claim
- [x] 1.3 Check `isaaccapture --version` in both environments (`~/IsaacLab/.venv` and `teleop_connector/.venv`) and name it in the tested-versions table; verify both print the same tagged release

## 2. What a Quest-driven Isaac Lab recording contains

- [x] 2.1 Record a demonstration with `isaaclab teleop record --task IsaacContrib-Stack-Cube-SO101-IK-Abs-v0 --device cpu physics=ovphysx --ovxr --no-auto_launch_cloudxr --dataset_file <path> --num_demos 1` (hardware); verify an HDF5 file is written and note whether a success is needed to save it
- [x] 2.2 Open the file and list its datasets, shapes, step rate and the environment step count; verify the listing is in `DEVLOG.md` with a clear statement of whether any camera images are present and which fields exist (`actions`, `joint_pos`, `policy` terms)

## 3. Camera images with Quest input (route A, Kit XR)

- [x] 3.1 Check disk and the lock file, then install the `isaacsim` extra with `uv sync --locked` and confirm `isaaccapture` is still 1.7.135 and the OVXR run from group 1 still works (hardware); verify the version output, and stop if it changed
- [x] 3.2 Run the SO-101 task with `--xr` and Quest input without cameras (hardware); verify the arm follows and record frame rate and GPU memory as a baseline, or record why it does not run
- [x] 3.3 Add a camera variant of the task (wrist and external, 640x480, image and joint-target observations in `policy`) in this repository, registered with `--external_callback`; verify the task builds (a test or a start without a headset) and that no file in `~/IsaacLab` changed
- [x] 3.4 Run the camera variant with `--xr` and Quest input, adjust the camera poses on screen (hardware); verify both cameras show the table and gripper, record frame rate and GPU memory against the baseline, and record the final poses
- [x] 3.5 Record one demonstration with the camera variant (hardware); verify the HDF5 holds both image streams for every step and that the pixels change as the arm moves

## 4. Dropped: replay route (route B)

Not done and not planned: the operator rejected recording state-only and replaying with cameras (`design.md`, D2).
Numbering is kept so references stay valid.

## 5. Conversion to a LeRobot dataset

- [x] 5.1 Write the converter in this repository (starting from branch `generalize-teleop-platform`, copy and adapt, do not merge, and do not import Seeed's `so101_protocol` or writer) with the SO-101 output device description as a separate small data file that also holds the input mapping (`obs/joint_pos_abs` to state, `obs/joint_pos_target` at t+1 to action with the last step dropped, `obs/wrist_cam` and `obs/external_cam` to the two images, radians to Seeed units) and takes the step rate from `env_args.sim_args` (`dt` times `decimation`); a recording without `joint_pos_target` is refused; verify tests on synthetic HDF5 files pass: conversion takes joint names, units and cameras only from the description (renaming a joint in the description changes the dataset), a made-up two-joint device converts with only a new description, a mismatched frame rate is refused, a failed conversion leaves the input unchanged, and the description's signs and offsets equal the defaults in `robots/so101.py` (and its ranges equal Seeed's where the checkout exists, skipped otherwise)
- [x] 5.2 Convert a recording from group 3 (an HDF5 in `~/so101_datasets/isaaclab/`, a sample without stacking success): `unpack` with Isaac Lab's Python, then `build` with `~/rebot_lerobot/.venv/bin/python` (the connector venv lacks LeRobot's dataset dependencies) (LeRobot public API, no Seeed writer); verify a LeRobot dataset is written and that the HDF5 is unchanged
- [x] 5.3 Add a test that compares the dataset's feature names, shapes and dtypes with a copy of the Seeed `meta/info.json` kept as a fixture (from `~/rebot-arm-dli-isaacsim/datasets/so101_vials_front_side`), and write the full comparison (including joint units, frame rate, task text) into `DEVLOG.md`; verify the test passes, that it fails when a feature name is changed, and that differences in frame rate and video settings are listed as known differences, not failures
- [x] 5.4 Open the dataset with `lerobot-dataset-viz`, and play an episode back at its frame rate; verify it loads, images and joint values change, and the duration equals the simulated time

## 6. Final documents and integration

- [x] 6.1 Update `SETUP.md` and `README.md` with the Kit XR with cameras procedure (extra install, task registration, start order, the speed settings and that DLAA stays, headset shows no camera views) and the saving rule (stock recorder saves only after a stacking success; a patch gives samples); verify every claim has a `DEVLOG.md` entry and nothing says LeRobot unless group 5 passed
- [x] 6.2 Revert the temporary recorder patch: `git checkout` of `source/isaaclab_teleop/isaaclab_teleop/entrypoints/record_demos.py` in `~/IsaacLab`; verify `git status` there shows no change to that file (and note any other change it shows)
- [x] 6.3 From a stopped state, follow `SETUP.md` once, from the one-time setup through recording, conversion and the viewer (hardware); verify each step works as written and fix the text where it does not (this also closes 1.1)
- [x] 6.4 Run the connector tests (`cd teleop_connector && .venv/bin/python -m pytest -q`); verify they still pass, since the Isaac Capture version and docs changed

## Workflow follow-up

- Archive the change after review. A passing group 5 decides whether the LeRobot claim stays in the documentation.
