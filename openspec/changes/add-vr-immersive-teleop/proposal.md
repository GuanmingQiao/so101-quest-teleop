# Proposal

## Why

The operator teleoperates the simulated SO-101 while watching a flat monitor, so judging the gap between gripper and vial is hard (a known risk of the first release). Seeing the Seeed scene in the headset gives depth and removes the need to look at the screen.

Depth alone does not make the workflow usable. In both flat-screen and VR runs, vials sometimes pass into the rack and the gripper sometimes cannot hold a vial up. The wireless link also depends on a network where the headset and laptop can reach each other, which school Wi-Fi blocks.

## What Changes

- The Seeed SO-101 teleoperation can run with an immersive 3D view of the live scene in the Quest 3, through Isaac Sim's own VR mode.
- The operator starts at a saved viewpoint behind the robot, with the table at a comfortable height and hand directions matching the view.
- Vials in the sorting scene behave as solid objects: they do not pass into the rack, and a gripped vial can be lifted and carried.
- The arm stays down when the operator's hand goes past the lowest height the arm is allowed, instead of lifting as soon as the hand eases back.
- The headset can be connected to the laptop by USB cable. The guide describes the cable; wireless mode itself is not removed.
- Recording and scene reset stay on the laptop keys. No controller buttons or in-headset recording indicator are added.
- The existing flat-screen mode, keyboard keys and dataset format stay as they are.

**Checked** (hardware): Isaac Sim's VR view is smooth, the saved viewpoint works, the connector reads the controller while Isaac Sim holds the VR view, and VR recording stays within the frame-rate limit (`docs/checks.md`). The vial faults are traced to their causes and fixed in scripted tests. **Not yet checked:** the fixes by hand, and the wired connection.

## Capabilities

### New Capabilities

- `vr-immersive-view`: The operator's in-headset view of the simulation: what it shows, where the operator stands in it, and what it must not change.

### Modified Capabilities

- `so101-sim-teleop`: The operator may see the arm through the immersive view, where the room is not visible; vials behave as solid objects; the arm stays down at the table limit; the headset may be connected by cable.

## Impact

- **Seeed checkout:** local patches kept in `teleop_connector/patches/`: VR launch in `so101_teleop.py`, and the vial physics fix (files depend on the cause). A saved copy of the scene with the viewpoint, `scenes/so101_vials_sorting_vr.usd`, which already exists; the physics fix may require recreating it.
- **Connector:** one change, to how hand movement below the table limit is treated. Button handling written for an earlier version of this plan is removed.
- **Dependencies:** `adb` and `coturn` on the laptop for the wired mode; developer mode on the headset.
- **Hardware:** same laptop (12 GB GPU) and Quest 3, plus a USB cable. The headset must still be joined to some Wi-Fi network.
- **Recorded data:** the physics fix changes how vials behave, so datasets recorded before and after it should not be mixed.
- **Not affected:** the real SO-101 arm, cameras, task and dataset format.
