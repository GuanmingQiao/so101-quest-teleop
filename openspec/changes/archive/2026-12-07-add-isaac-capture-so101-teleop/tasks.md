# Tasks

Paths are under `teleop_connector/` in the project folder unless stated. Tasks 1.x run on the ROG laptop and need the Quest 3 where noted. Group 1 is a go/no-go gate: record results in `teleop_connector/docs/checks.md` and stop to discuss any failure before group 2.

## 1. Feasibility checks (gate)

- [x] 1.1 Install the Seeed project on Ubuntu 22.04 and verify one keyboard-driven episode saves with changing images from both cameras (`check_frames.py`). Follow the [Seeed wiki](https://wiki.seeedstudio.com/soarm101_isaac_sim_dli/), with these additions. "Windows guide" means `SO-ARM101_IsaacSim_Windows11_Setup_Guide.md` in the project's Drive folder; there is no Ubuntu version.
  - Install `build-essential`, `linux-headers-$(uname -r)` (both needed to build `evdev`), `git-lfs`, `ffmpeg` and `uv`
  - Install Isaac Sim 6.2.0 (Linux; the download page no longer offers the 6.1.0 that Seeed tested) in `~/isaacsim`, run `./isaac-sim.compatibility_check.sh`, and record the result and which GPU it uses
  - Keep `rebot-arm-dli-isaacsim` and `rebot_lerobot` side by side
  - Install LeRobot with `uv pip install -e "./lerobot[dataset,viz,training,feetech,hardware]"` (Windows guide 4.2), not the wiki's extras
  - Patch `scripts/dataset_writer_so101.py` (Windows guide 4.7, redone for Linux): import `RGBEncoderConfig` from `lerobot.configs.video`, replace `vcodec="h264",` with `rgb_encoder=RGBEncoderConfig(vcodec="h264"),`, and replace `LeRobotDataset(` with `LeRobotDataset.resume(` where the script assigns `dataset`
  - Create `check_frames.py` in `rebot_lerobot` (Windows guide 8.1)
- [x] 1.2 Create the connector environment (Python 3.12, Isaac Capture, LeRobot kinematics), and verify both import and record the exact installed versions (design D9 gives the package index for Isaac Capture 1.8.x)
- [x] 1.3 Start CloudXR and connect the Quest 3 (user accepts the NVIDIA licence and certificate), and verify a throwaway script prints right-controller pose, squeeze and trigger
- [x] 1.4 With that session connected and no renderer, record what the headset shows and whether the monitor can be read; apply the design D10 fallbacks if not, and verify the chosen method on hardware
- [x] 1.5 Run the SO-101 clutch and gripper retargeters with the session state manager outside Isaac Lab, and verify engage, release, pause and reset behave as the spec says
- [x] 1.6 Run Isaac Sim recording and CloudXR together, and verify GPU memory stays within 12 GB and the recorded frame rate and images hold up (a 10-minute duration is not required; decided by the user on 2026-12-07)
- [x] 1.7 Offline, run LeRobot IK with the SO-101 URDF over straight lines and wrist twists from home, and verify no joint flips and note position and roll error; choose the D5 wrist-roll option

## 2. Connector core (no hardware needed)

- [x] 2.1 Create the package, the two intent types and the interfaces for input source, device profile, robot profile and sink, and verify a unit test runs on a machine with no GPU and without Isaac Capture installed
- [x] 2.2 Add configuration loading and the device and robot name lookup, and verify tests cover unknown names (listed, nothing sent) and left/right selection
- [x] 2.3 Add a simulated input source producing both intent kinds, and verify it drives the loop in a test with a recording sink

## 3. SO-101 robot control

- [x] 3.1 Add the SO-101 robot profile (URDF, joints, home, bounds, base transform, joint signs and offsets) and the kinematics adapter, and verify FK of IK results matches reachable targets within a stated tolerance
- [x] 3.2 Verify the frame and joint mapping against FK from the Seeed scene joint frames over at least 20 poses, and record the final transform, signs, offsets and error
- [x] 3.3 Add workspace and step limiting with LeRobot's limiter and the joint range and step clamp, and verify tests cover out-of-bounds, below-table, large-jump and unreachable targets
- [x] 3.4 Handle `JointIntent` without IK, and verify a test shows joint limits applied and IK not called

## 4. Devices, sink and main loop

- [x] 4.1 Add the Quest controller device profile (rebase transform, retargeters, state buttons), and verify with a replayed or desktop-emulated session that intents have the expected values
- [x] 4.2 Add the Seeed UDP sink using `so101_protocol.py`, and verify a test decodes its datagrams with all fields and increasing sequence numbers
- [x] 4.3 Add the 60 Hz loop with hold-on-invalid-input, re-engage after tracking loss, disconnect reporting and reset-to-home, and verify each case with the simulated source
- [x] 4.4 Add the start script with prerequisite checks, and verify each missing item is named and nothing is sent

## 5. Integration on hardware

- [x] 5.1 Drive the simulated arm from the connector with the simulated source, and verify the six directions and wrist roll move correctly on screen
- [x] 5.2 Drive with the Quest 3, and verify the scenarios in both spec files that need hardware, noting results in `docs/checks.md` (closed by the user on 2026-12-07 with one gap: left-controller selection was verified by replay tests only, not on hardware)
- [x] 5.3 Record episodes and verify non-empty action and state, changing images from both cameras, and that the dataset loads with `lerobot-dataset-viz` (closed by the user on 2026-12-07 with one usable episode instead of 3; the other two have no motion, and the between-episodes reset order was not verified in a recording)

## 6. Documentation

- [x] 6.1 Write the Ubuntu setup and operating guide (versions, network and firewall, headset steps, reset order, facing direction, troubleshooting), and verify by following it from a fresh terminal
- [x] 6.2 Write "adding a device or robot" notes matching the design D2 table, and verify by adding the simulated source using only those notes