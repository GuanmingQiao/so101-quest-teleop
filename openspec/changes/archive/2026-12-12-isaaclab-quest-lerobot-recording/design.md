# Design

## Context

Tests 0 to 2 (`DEVLOG.md`, 2026-12-12) established control: Isaac Lab 3.1.0, task
`IsaacContrib-Stack-Cube-SO101-IK-Abs-v0`, `--ovxr --no-auto_launch_cloudxr`, against the Isaac Capture 1.7.135 service
started with `--setup-oob --usb-local`, headset connected after Isaac Lab is running. See `proposal.md` for why the
dataset question is open. What the code and documents say, as read on 2026-12-12 (Isaac Lab `release/3.1.0` at
`~/IsaacLab`, its `uv.lock` pins Isaac Capture 1.7.135):

- `isaaclab teleop record` writes HDF5 (`--dataset_file`), steps at `--step_hz` (default 30), and under `--ovxr` at
  `--ovxr_step_hz` (default the environment step rate; this task steps at 20 Hz: 0.01 s physics, decimation 5).
- Under OVXR every camera is removed from the environment and so is every camera observation term, even for cameras
  kept for headset panels (`xr_cfg.remove_camera_configs`, called from `_ovxr_launch.py`). The docs say OVXR recordings
  are state-only. The SO-101 task defines no camera and declares no panel camera.
- Under Kit XR (`--xr`, deprecated) `record_demos.py` strips cameras only when `--disable_external_cameras` is given; by
  default external cameras render. Kit XR needs Isaac Lab's `isaacsim` extra and `physics=isaacsim_physx`. The docs list
  the SO-101 task as an OVXR task; **measured:** Kit XR runs it with the Quest, and with the extra installed (84
  packages, a 17 GB `isaacsim` package, `isaaccapture` unchanged) it records both camera streams (`DEVLOG.md`).
- The task's action is an end-effector pose plus gripper, not joint angles, so it is not what a LeRobot SO-101 dataset
  holds (Seeed's `action` is the joint command). The stock recorder saves, per step, the policy observations
  (`obs/joint_pos` is **relative** to the default pose, so it is not used), the post-step states
  (`states/articulation/robot/joint_position`, absolute, one step fewer than the observations) and the actions, but not
  the joint targets the inverse kinematics wrote to the robot.
- A recording of the stock task is saved only when the episode ends in a stacking success (`record_demos.py` hard-codes
  `EXPORT_SUCCEEDED_ONLY`); Reset discards the unsaved attempt and Ctrl+C saves nothing. The operator cannot pick up
  the cubes and is working on the data pipeline, so recordings for this change are inspection samples saved with a
  temporary two-line patch in `~/IsaacLab` (`EXPORT_ALL`, `export_in_close = True`), reverted at the end.
- The unmerged branch `generalize-teleop-platform` had a converter (`tools/convert_isaaclab_to_lerobot.py`, with tests
  on synthetic files) and a camera task. The camera task was adapted into `teleop_isaaclab/` here and run (D4); the
  converter is a starting point only, not yet run against a real recording, and it reads Seeed's `so101_protocol` at
  conversion time, which this change does not keep.
- A Seeed episode is the reference: joint names `<joint>.pos`, 640x480 front and external images, 30 fps, Seeed joint
  units (ranges from `so101_protocol`). A real one is at `~/rebot-arm-dli-isaacsim/datasets/so101_vials_front_side`
  (LeRobot v3.0); only its small `meta/info.json` is needed as a test fixture.
- The SO-101 joint signs and offsets in this repository are defaults in `robots/so101.py` (`sign` all +1, `offset_deg`
  differing only for wrist roll), not a data file.
- The connector environment has LeRobot (Seeed's fork, editable from `~/rebot_lerobot/lerobot`) but neither `h5py` nor
  LeRobot's dataset dependencies (`datasets`, `pyarrow`); `~/rebot_lerobot/.venv` has those; Isaac Lab's environment has
  `h5py` but no LeRobot.
- Seeed's own `dataset_writer_so101.py` builds a dataset from a private staging folder (`.npy` arrays, JPEG frames,
  `metadata.json`). It is not a published interface and it lives in a checkout we patch, so it is not used here.

## Goals / Non-Goals

**Goals:**
- Establish, with measurements, whether a Quest-driven Isaac Lab demonstration can become a LeRobot dataset with
  images, and by which route.
- Leave the documentation true: verified steps only, limits stated.

**Non-Goals:**
- A launcher, other inputs, other robots or the Seeed pipeline (unchanged).
- Rendering images afterwards by replaying a state-only recording (route B, see D2).
- Editing the Isaac Lab checkout. New code lives in this repository and is loaded with `--external_callback`.
- Merging `generalize-teleop-platform`.

## Decisions

### D1. Check first, build second
Record one session as it is (task 3) and list its contents before writing any code. The remaining tasks depend on the
answer: if images are somehow present the camera work is unnecessary. *Alternative:* start by porting the branch's
camera task; rejected because the documentation says there are no images, and the check costs a few minutes.
*Outcome:* no images under OVXR, as documented; the check also found that the joint targets are not recorded (D5).

### D2. Route A: record live under Kit XR with the cameras (chosen, verified); route B dropped
```
Quest --xr--> camera task --> HDF5 with images --> converter --> LeRobot
```
Kit XR with the camera variant runs on the 12 GB laptop GPU, keeps the Quest input and records both camera streams in
one pass, as the operator drove (about 12 steps per second after the speed-ups of D4, GPU peak 5.66 GB of 12.3 GB, the
headset smooth). The images are the real ones, so nothing needs checking against a replay. It costs a deprecated code
path (removed in Isaac Lab 3.2) and the extra install. *Route B* (record state-only under OVXR, then replay headless
with cameras) was considered and rejected by the operator: it would need headless replay of absolute-pose actions,
which is untested, and the operator does not want to compromise the video. Its tasks are removed.

### D3. Install the Kit XR dependencies without changing Isaac Capture
`uv sync --locked --extra ovxr --extra isaacsim` (both extras, so the working OVXR setup stays). Done: 84 packages were
added and none changed; `isaaccapture` is still 1.7.135 in both environments. Side effects found: the Omniverse
licence prompt now also appears on the OVXR run (accepted by the operator), and `--ovxr_desktop_mirror` no longer opens
(`omni.ui.workspace_utils` missing; cause not proven; headset view and control are unaffected). `isaacteleop` is
`1!1.7.68a1` in Isaac Lab's lock and `1!1.7.135` in the connector's; this predates the install and is left alone,
since fixing it means editing Isaac Lab's lock.

### D4. Camera variant lives here, registered with `--external_callback`
`teleop_isaaclab/` in this repository: `register.py` (imports nothing from Isaac Lab, so it can run before the
simulator starts) registers `Local-Stack-Cube-SO101-IK-Abs-Cameras-v0`, loaded with `--external_callback
teleop_isaaclab.register.register_tasks` and `PYTHONPATH` set to the repository root; `so101_cameras.py` derives from
Isaac Lab's IK-Abs SO-101 config, so the Quest control is unchanged. No file in `~/IsaacLab` is changed for it.
It adds to the `policy` observations, which the recorder saves each step: `wrist_cam` and `external_cam` (480x640, rgb),
`joint_pos_abs` and `joint_pos_target` (6, in the order shoulder_pan, shoulder_lift, elbow_flex, wrist_flex,
wrist_roll, gripper). The wrist camera is the robot asset's own `wowrobo_2MP_camera` prim (`spawn=None`), modelled on
the real mount, not a camera we place; the external camera is top-down, 1.25 m above the table at x = 0.10 m. In the
headset the cameras cannot be selected (the headset shows the XR camera), so poses are viewed and adjusted in normal
mode on the laptop.
Speed settings, none touching the recorded camera size (640x480): headset render resolution multiplier 0.5 (the Kit
setting the Seeed patch also uses, set by a startup event), `render_interval` equal to `decimation`, and post effects
off. Anti-aliasing stays **DLAA**: turning it off gave visibly grainy images (noise measure 17 to 21 against 0.3 to
1.8), so video quality takes priority over that speed-up. Measured: about 2 steps per second at first, about 12 after.
*Alternative:* patch the Isaac Lab checkout; breaks on update.

### D5. Action is the recorded joint target
For step *t* the dataset `state` is `obs/joint_pos_abs[t]` and `action` is `obs/joint_pos_target[t+1]`; the last step
of an episode is dropped. The observations are recorded before each step, so the target applied by action *t* first
appears at *t+1* (and `joint_pos_abs[t+1]` equals the post-step state, checked). The task's own action cannot be used
(an end-effector pose, see Context) and the stock recorder does not save the targets, so the camera variant records
them (D4). The measured next position as a stand-in was considered and measured: the target leads the position by 0.08
to 0.16 rad per joint (0.49 on the gripper), so the stand-in would be wrong by 0.06 to 0.13 rad per joint; the recorded
target is the real command and is used. A recording without `joint_pos_target` is refused, not patched up. Units follow
Seeed's, taken from the output device description (D8). *Alternative:* convert end-effector actions back to joints
with the connector's IK; rejected as extra code with its own error.

### D6. Frame rate follows the simulation, no resampling
The dataset frame rate is the recording's step rate, `1 / (dt x decimation)` read from `env_args.sim_args` in the file
(0.01 s and 5, so 20 Hz), not Seeed's 30. This is simulated time, not wall time: under Kit XR the simulation runs
slower than real time (about 12 steps per second against 20), so playback at the dataset frame rate is faster than the
operator experienced. The comparison lists the rate as a known difference; datasets of the two rates are not merged.
*Alternative:* resample to 30 fps; rejected because it invents frames.

### D7. Own converter in two steps, no Seeed writer
```
Isaac Lab Python (has h5py)             rebot_lerobot Python (has LeRobot)
HDF5 --unpack--> plain arrays + images ---build---> LeRobot dataset
        ^ both steps read the output device description (D9)
```
Isaac Lab's Python reads the HDF5 (`obs/joint_pos_abs`, `obs/joint_pos_target`, `obs/wrist_cam`, `obs/external_cam`,
and the step rate from `env_args.sim_args`) and writes plain arrays; the `rebot_lerobot` environment (`~/rebot_lerobot/.venv`, the only one with LeRobot's
dataset dependencies: `datasets`, `pyarrow`) builds the dataset with LeRobot's public API (`LeRobotDataset.create`,
`add_frame`, `save_episode`). The connector environment has LeRobot but not those dependencies, so it cannot build.
The arrays are our own intermediate format, not Seeed's staging folder. No environment gets a new package. The
HDF5 file is only read, so a failed conversion can be run again.

Seeed's `dataset_writer_so101.py` is not called and its staging folder is not used. The Isaac Lab path then needs no
Seeed project, patches or private format, and an upstream change to that script cannot break it. The Seeed dataset
layout is an interface we reproduce; reading their script to learn it is fine, importing it is not. *Alternative:*
call the patched Seeed writer, which guarantees the same layout with less code; rejected as a dependency on a private
interface of a third-party checkout. *Alternative:* install `h5py` in the connector environment and convert in one
step; kept as an option if the two steps prove awkward, since it changes the lock file.

### D8. Output device description kept separate from conversion
Everything that belongs to the SO-101 as an output device sits in one small data file next to the converter: joint
names and order, signs, offsets, joint ranges, the unit convention, and the camera names and sizes. The conversion code
is generic and reads those from the file; it names no joint, unit or camera itself. A new arm is then a new
description plus a task that exposes joint positions, joint targets and camera images, with no change to the
conversion code. Only the SO-101 is described now, and nothing is discovered automatically from a recording.

The description also holds the **input mapping**: which HDF5 field feeds which dataset feature (`obs/joint_pos_abs` to
the state, `obs/joint_pos_target` shifted by one step to the action, `obs/wrist_cam` and `obs/external_cam` to the two
image features) and the unit conversion from radians to Seeed's units. Isaac Lab's field names therefore live in the
description, not in the conversion code, so a different task or robot only changes the description.

The values come from existing sources and are copied, each with a test that fails if the copy drifts: signs and
offsets equal the defaults in `robots/so101.py`, and ranges equal Seeed's (checked only where the Seeed checkout is
present). *Alternative:* import the connector robot profile; rejected because it pulls the kinematics libraries into
the conversion. *Alternative:* hard-code the SO-101 in the converter; rejected because each new arm would mean editing
the conversion code.

### D9. Documentation follows the checks
`SETUP.md` and `README.md` get the verified Isaac Lab and Quest procedure (the four-step order, and the Kit XR with
cameras start procedure with the speed settings) as it is verified. They say that a stock Isaac Lab recording is saved
only after a stacking success, and that a recording without one needs a local patch (samples only). They claim LeRobot
output from Isaac Lab only after the dataset checks of group 5 pass; if something does not work the limit is written
instead, so the claim in the documentation is always the one the log supports.

## Risks / Trade-offs

- [The temporary recorder patch in `~/IsaacLab` is forgotten] -> the final tasks revert it with `git checkout` and
  check that `git status` of `~/IsaacLab` is clean; the development log records that it is applied.
- [Recordings made without a stacking success are samples, not demonstrations] -> the documents and the log say so; a
  dataset converted from one is for checking the pipeline, not for training.
- [Our copy of the Seeed layout drifts from Seeed's] -> a test compares a dataset our converter wrote with the real
  Seeed `info.json` fixture (feature names, shapes and dtypes) and fails on any difference.
- [The description copies values that live elsewhere (`robots/so101.py`, Seeed's ranges)] -> a test per source fails
  when they differ.
- [The 20 Hz dataset is not directly mixable with Seeed's 30 Hz, and Kit XR runs slower than real time] -> stated as a
  limit, not hidden (D6).
- [Kit XR is deprecated and removed in Isaac Lab 3.2; `isaacsim_physx` too] -> the route is recorded with the date and
  versions, so it can be revisited; OVXR cannot record cameras today.
- [Image quality drops when render settings are tuned for speed] -> anti-aliasing stays DLAA after the grain finding;
  any change to render settings is checked with a noise measure on recorded frames before it is kept.
- [The `--ovxr_desktop_mirror` window no longer opens after the `isaacsim` install] -> recorded as a regression with
  its likely cause; control and the headset view work; revisit if the mirror is needed.
- [`isaacteleop` differs between the two environments (`1!1.7.68a1` and `1!1.7.135`)] -> recorded; both sessions
  worked; not changed because the fix is an edit to Isaac Lab's lock file.

## Open Questions

- Whether to keep the Isaac Lab recorder patch as a documented option for samples, or only describe it: decide when the
  documents are written (group 6). The headset-panel question is answered: the headset shows the XR camera only, and
  the cameras are checked on the laptop.
