# Tasks

**Stopped (2026-12-11):** see the decision at the top of proposal.md. 1.1 was measured; 2.1 was built and then
removed; 2.2 failed. The unticked tasks will not be done.

## 1. Baseline

- [x] 1.1 In a VR session at `--xr-resolution 0.5`, record at least 60 s with `nvidia-smi dmon -s pum -d 1 -o T` running; log median drawing step, recorded frames/s, GPU load and GPU memory in DEVLOG.md

## 2. Desktop view off

- [x] 2.1 Add `--desktop-view` / `--no-desktop-view` as `patches/so101_xr_desktop_view.patch`; verify all patches apply in file-name order to a clean copy of commit 6235773 and flat-screen mode still shows the scene
- [ ] 2.2 With the headset on, verify the view works with the desktop view off and that S, C and R still act, then switch it on and verify it returns
- [ ] 2.3 Repeat the measurement of 1.1 with the desktop view off and log both side by side in DEVLOG.md; verify a saved episode's images look as before
- [ ] 2.4 Document the switch in SETUP.md and ARCHITECTURE.md and verify the documented command runs as written

## 3. State-only recording

- [ ] 3.1 Spike: headless, with physics not running, write saved link and vial poses to the stage and capture both cameras; verify the images follow the poses and note renderer updates needed per frame in design.md. If it fails, stop and revise the design
- [ ] 3.2 Add `--save-poses` and `--record-states-only` with `poses.npy`, scene and renderer recorded, as `patches/so101_xr_state_recording.patch`; verify a short episode of each has one pose set per frame, state-only has no images, and default recording is unchanged

## 4. Render step

- [ ] 4.1 Add `--render-recordings` and verify a pending episode becomes a dataset episode with matching frame count, features, success flag and metadata, loading in `lerobot-dataset-viz`
- [ ] 4.2 Verify a mismatched renderer setting is reported and adds nothing, and that stopping the render part-way then rerunning adds each episode exactly once
- [ ] 4.3 Record one episode with live images and `--save-poses`, render it into a separate dataset, and verify arm, vial and camera positions match frame for frame with no lag; log mean pixel difference and any visible difference in DEVLOG.md
- [ ] 4.4 Document recording and rendering in SETUP.md and ARCHITECTURE.md and verify the documented commands run as written

## 5. Final check

- [ ] 5.1 Repeat the measurement of 1.1 in state-only mode, render the episode, and log drawing step, recorded frames/s, render time and operator comfort in DEVLOG.md, stating whether the drawing step is at or below 24 ms
