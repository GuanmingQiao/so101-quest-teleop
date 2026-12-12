# Tasks

Group 1 was planned as a go/no-go gate before group 2. The headset and leader arm were not available, and the operator
asked to build first and test afterwards, so groups 2 to 10 were built before it. Record every result in `DEVLOG.md`
and stop to discuss any failure. A box is ticked only when the task's own check has been made; much of the code for
unticked tasks exists (see `DEVLOG.md`, 2026-12-11).
"(hardware)" marks tasks that need the headset or leader arm. Commands needing `sudo`, licence acceptance and arm
calibration are run by the user.

## 1. Feasibility gate

- [ ] 1.1 Install Isaac Lab `release/3.1.0` (`teleop` and `isaacsim` extras) beside the existing setup and run `IsaacContrib-Stack-Cube-SO101-IK-Abs-v0` with `--xr` on the Quest 3 (hardware); verify the arm follows and record frame rate and GPU memory
- [ ] 1.2 Start CloudXR ourselves with the cable flags from the Isaac Lab environment and run the same task with `ISAACLAB_CXR_SKIP_AUTOLAUNCH=1` (hardware); verify view and control work over USB with Wi-Fi unable to reach the laptop
- [ ] 1.3 Add two 640x480 cameras to that task in a throwaway copy and record one 60 s demonstration with `record_demos.py` (hardware); record frame rate, simulation speed, GPU and host memory, HDF5 size, and whether images are present and change
- [ ] 1.4 Build the `so101_leader` plugin from tag `v1.7.135`, add the user to `dialout` (user) and calibrate the leader with `lerobot-calibrate` (hardware); verify the plugin reads that calibration file and the connector reports changing joint angles
- [ ] 1.5 Run the Isaac Lab joint-teleop task with the leader arm, once with `--xr` and once without a headset (hardware); verify the simulated arm mirrors the leader in both
- [ ] 1.6 Connect the Pico over USB with CloudXR from each environment (hardware); verify view and controller input, and record the model and OS version
- [ ] 1.7 With the connector environment moved in place to Isaac Capture 1.7.135 (the operator wants one version on the machine), run the connector tests and one Quest session of the Seeed scene (hardware); verify all tests pass and control behaves as before
- [ ] 1.8 On Quest 3 and Pico, print hand-tracking palm pose and pinch distances from Isaac Capture while the other controller is down (hardware); verify both hands are reported and note the axes

## 2. Move the connector to Isaac Capture 1.7.135

- [ ] 2.1 Pin 1.7.135 in `requirements.lock.txt` and update `SETUP.md` and the tested-versions table; verify a fresh environment installs from the lock file and `pytest` passes
- [ ] 2.2 Repeat the hardware checks for hand directions, clutch, reset, lost tracking and one recorded episode (hardware); verify each and record in `DEVLOG.md`

## 3. Split the connector into input, robot and transport

- [x] 3.1 Make `ArmCommand` carry the robot's joint names and move the Seeed message code behind a transport interface; verify existing sink tests pass and a test sends a robot with a different joint count through a recording transport
- [x] 3.2 Change `JointIntent` to model-convention angles, applied by the robot with its signs and offsets; verify tests cover the wrist-roll offset
- [x] 3.3 Move `tilt_scale` and the clutch re-anchoring pose into the SO-101 robot and rename the device to `xr_controller`; verify the Quest tests pass with unchanged expected values
- [x] 3.4 Apply the table limit to joint input; verify a test commands a below-table pose and the tip stays above the floor, and that a pose outside the box but above the table is followed
- [x] 3.5 Add the session-control interface with controller and terminal-key (B, P, R) sources; verify tests for paused-by-default, start, pause and reset with a simulated input
- [x] 3.6 Update `ARCHITECTURE.md` (layers, adding a robot, adding an input, which Isaac Capture devices are supported, checked or unsupported); verify by adding a throwaway robot following only the document

## 4. Catalogue and launcher, external scenes

- [x] 4.1 Define the scene and input files and add `seeed-vials`, `xr_controller` and their loader; verify tests for unknown names, missing fields and listing the available names
- [x] 4.2 Implement `teleop list` and the combination rules; verify tests for each refusal with its message and that nothing is started
- [x] 4.3 Implement `teleop check` from today's preflight, per combination; verify tests where each prerequisite is missing, including that a Seeed run passes without Isaac Lab installed
- [x] 4.4 Implement process start with readiness checks, per-process logs, failure handling and ordered stop that waits for a dataset save; verify with fake processes, including a crash and a stop during a save
- [ ] 4.5 Implement `teleop run` for `seeed-vials` with headset and desktop views (hardware); verify one session with each view, record an episode, stop during its save and confirm the episode loads
- [ ] 4.6 Replace the three-terminal instructions in `README.md` and `SETUP.md`, and remove `device` and `robot` from `connector.toml`; verify by following the new text from a fresh terminal

## 5. Pico

- [ ] 5.1 Make headset checks and USB setup work for a Pico (hardware); verify buttons, grip, trigger and the six directions match the Quest in the Seeed scene
- [ ] 5.2 Add Pico preparation steps to `SETUP.md` and set `verified` for the Pico combinations that passed; verify the steps on the headset from developer mode onwards

## 6. Leader arm on external scenes

- [x] 6.1 Add the plugin build script and the `so101_leader` input (calibration lookup, joint and gripper conversion, starts paused); verify tests with recorded joint samples, including no calibration, and that unplugging pauses the session
- [ ] 6.2 Let the launcher check the serial port, start the plugin and run `seeed-vials` with `--input so101_leader` (hardware); verify each joint's direction and zero with headset and desktop views, the ramp on start, and a recorded episode
- [ ] 6.3 Document wiring, permissions, calibration and the reset procedure for the leader; verify by following it after unplugging the arm and rebooting

## 7. Hand tracking

- [x] 7.1 Add the `xr_hand` input (palm to clutch sample, pinch clutch, pinch gripper, reset pinch); verify tests with synthetic hand samples for engage, release, gripper, reset and lost tracking
- [ ] 7.2 Tune thresholds and palm rotation and run `seeed-vials` with hands on Quest 3 and Pico (hardware); verify the six directions, wrist twist and a lift of one vial
- [ ] 7.3 Document the gestures; verify by a first-time run following only the text

## 8. Isaac Lab scenes

- [x] 8.1 Add the `isaaclab` runtime to the launcher (environment, CloudXR from that environment, plugin, script and flags), and scene files for SO-101 stacking and the other tasks with pipelines, marked unverified; verify the command lines in tests
- [ ] 8.2 Run SO-101 stacking with controllers on Quest 3 and Pico and with the leader arm on both views (hardware); verify and set `verified`
- [ ] 8.3 Run one non-SO-101 scene with controllers and one that accepts hand tracking with hands (hardware); verify the robot follows, set `verified`, and record any scene that does not run on this GPU
- [ ] 8.4 Add running an unlisted task by name and `teleop_isaaclab/` registration through `--external_callback`; verify a derived task added there appears in the list and runs
- [ ] 8.5 Document the Isaac Lab install and how to add an Isaac Lab scene; verify the install steps on a clean folder

## 9. LeRobot recording from Isaac Lab

- [ ] 9.1 Add the SO-101 stacking task variant with wrist and external cameras and image and joint-target observations; verify one recorded HDF5 contains them
- [x] 9.2 Write the converter (HDF5 to LeRobot, one-step action shift, Seeed units, frame rate from the task, clamp report); verify tests on synthetic HDF5 files, including a refused mismatched dataset
- [x] 9.3 Implement `teleop record` for scenes with cameras, with `--step_hz` from the task, conversion after the session and re-conversion of a kept HDF5; verify refusal for a scene without cameras
- [ ] 9.4 Record successful demonstrations with controller and leader (hardware); verify the dataset loads with `lerobot-dataset-viz`, matches a Seeed dataset's feature names and shapes, and plays back at the right speed
- [ ] 9.5 Document recording, including that only successful attempts are kept; verify by following it

## 10. Generic host and a second SO-101 scene

- [ ] 10.1 Write `hosts/isaacsim_host.py` (open scene, view anchor, VR, apply commands, hold on silence); verify with the simulated input on screen and by stopping the commands
- [ ] 10.2 Add a script that generates an SO-101 table scene and its scene file, with no connector code; verify controller, hand and leader inputs drive it and the view starts behind the robot (hardware)
- [x] 10.3 Document the host's command messages and how to add an external scene; verify by adding a copy of the table scene with a moved robot using only the document

## 11. Integration

- [ ] 11.1 Run every combination marked `verified` once from a fresh boot with `teleop` (hardware); verify each starts, drives and stops with no process left running
- [ ] 11.2 Check `teleop list`, `ARCHITECTURE.md` and the scenarios in `specs/` against the results; verify no combination is marked `verified` without a `DEVLOG.md` entry
