# Tasks

## 1. VR mode and load test

- [x] 1.1 Add `--xr` (VR experience file) and `--xr-render-every` to `so101_teleop.py`, with no 30 Hz loop limit in VR; verify the arm scene starts, **Start XR** works with `--scene scenes/so101_vials_sorting_vr.usd` without a scene rebuild, and a start without `--xr` behaves as before
- [x] 1.2 Teleoperate and record in VR with the connector running (keyboard for recording); for several draw intervals note view comfort, sim speed, recorded frames per real second and GPU memory in `docs/checks.md`; verify one setting meets the "Usable while recording" requirement, otherwise stop and revisit the design
- [x] 1.3 Compare an episode recorded in VR with one recorded flat-screen; verify camera framing and image quality match and note the result in `docs/checks.md`
- [x] 1.4 Save the change as `patches/so101_teleop_vr.patch`; verify all patches apply in the documented order to a clean copy of the Seeed commit
- [x] 1.5 Turn the grasp guide off by default in VR and stop drawing the unrecorded side camera (`patches/so101_vr_speed.patch`); verify the speed gain is measured, recorded images are unchanged and all patches apply to a clean copy of the Seeed commit

## 2. Remove the dropped button code

- [x] 2.1 Remove the controller-button and scene-reset code from the connector and `so101_teleop.py`, keeping the VR patch and notes; verify the connector tests pass, `so101_teleop.py` matches what the saved patches produce, and no button sends an operator event

## 3. Grasping

- [x] 3.1 Write a headless test that reproduces a vial entering the rack and a vial slipping from the gripper; verify both faults show on the unchanged scene
- [x] 3.2 Change one setting at a time to confirm each cause; note results in `docs/checks.md` and verify the operator has approved a fix before it is applied
- [x] 3.3 Apply the approved fix as a patch in `patches/`, recreating the VR scene copy if the scene changed; verify the headless test passes and all patches apply to a clean copy of the Seeed commit
- [x] 3.4 Operator picks up, carries and places vials flat-screen and in VR; verify the "Vials do not pass through the rack", "A gripped vial stays gripped" and "Arm stays down at the table limit" scenarios
- [x] 3.5 Remember hand travel below the connector's floor; verify with a test that easing back after pushing past it does not lift the arm, and that the other limits behave as before

## 4. Wired connection

- [x] 4.1 Install `adb` and `coturn` and enable developer mode on the headset; verify `adb devices` lists the headset as authorised
- [x] 4.2 Start CloudXR with `--setup-oob --usb-local` and run a VR session with headset and laptop not sharing a network; verify connect, view, control and the connector's prerequisite check, and note the start order and cable speed in `docs/checks.md`
- [x] 4.3 Unplug the cable while engaged, then replug; verify the arm holds still, and record how the session is recovered

## 5. Documentation and full check

- [x] 5.1 Press every button, grip, trigger and stick on both controllers in VR; verify the viewpoint never moves, or disable the Isaac Sim tool that moves it and recheck
- [ ] 5.2 Update `docs/guide.md`: starting VR mode, wired start-up (replacing the wireless one), recreating the viewpoint scene, facing and recentring, safety in a hidden room, known limits; verify by following it from a fresh start
- [x] 5.3 Record three episodes in VR over the cable, using the laptop keys; verify three dataset entries are saved with changing images and non-empty actions, the "Usable while recording" requirement still holds, and note the result in `docs/checks.md`
