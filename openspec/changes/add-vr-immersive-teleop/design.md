# Design

## Context

See proposal.md for motivation and the spec deltas for behaviour. The existing system is described in the archived change `2026-12-07-add-isaac-capture-so101-teleop`.

Facts checked on 2026-12-07:

- `isaacsim.exp.base.xr.vr.kit` shows the Seeed scene smoothly in the Quest 3 when the scene is static.
- With Isaac Sim holding the VR view, the unchanged connector, in its own process with a headless OpenXR session, received controller input, reached `running`, engaged the clutch and changed its joint commands. The view stayed up. Input dropped briefly twice and once for about 80 s while the headset was being put on; the existing hold behaviour applied.
- A viewpoint anchor (`/World/ViewAnchor`, translate 0, 0.8, -0.8, rotate Z 180, "Custom USD Anchor") gives a good starting position and is saved in `scenes/so101_vials_sorting_vr.usd`.

Constraints found in `so101_teleop.py`:

- In GUI mode it limits the app loop to 30 Hz and, with the local patch, draws every 4th physics step. In VR both would set the headset frame rate.
- It draws three recording cameras; the grasp guide is hidden while recording.

Wired mode, from the installed `isaaccapture` code:

- `cloudxr.service start` has `--usb-local`, which requires `--setup-oob`, `adb` and `coturn`. It forwards the TCP ports with `adb reverse` and relays media through a local TURN server.
- The headset must stay joined to a Wi-Fi network, although no teleop traffic crosses it.
- The headset is currently linked at 480 Mbps (USB 2). `adb` and `coturn` are not installed.

## Goals / Non-Goals

**Goals:**

- Keep the connector's input and motion path as it is.
- Keep each Seeed change a small patch.
- Fix the vial faults from confirmed causes, not guesses.

**Non-Goals:**

- A stereo screen panel or a separate digital twin.
- Moving controller reading inside Isaac Sim.
- Controller buttons for recording or reset, and an in-headset recording indicator.
- Wired networking through a USB Ethernet adapter or third-party tethering tools.
- Realistic contact modelling beyond what the sorting task needs.
- Showing the scene larger than life, haptics, starting VR automatically, driving a real arm.

## Decisions

### D1. Isaac Sim's VR mode, gated on a load test

`so101_teleop.py` gets an `--xr` option that starts `SimulationApp` with the VR experience file. The operator clicks **Start XR** as already tested. The load test passed (task 1).

*Alternatives:* stereo cameras shown on a panel (keeps head motion smooth but no looking around, and needs frame transport between processes); a twin drawn by the connector (not the Seeed scene).

### D2. Rendering in VR mode

In `--xr` mode only: remove the 30 Hz app-loop limit and make the draw interval an option (`--xr-render-every`, physics steps per drawn frame). The defaults come from the measurements in `docs/checks.md`. Flat-screen settings stay untouched.

### D3. Viewpoint from the saved scene copy

Launch with `--scene scenes/so101_vials_sorting_vr.usd`. Found in task 1: opening the stage from the script does not apply the anchor path saved in the file, so the patch selects `/World/ViewAnchor` (as the custom anchor) after loading, and warns if the scene has none. `scripts/make_vr_scene.py` recreates the copy, because it is a snapshot that does not follow Seeed's updates.

*Alternative:* create the anchor from code at start-up. Better reproducibility, but depends on XR setting paths not yet verified.

### D4. Wired mode through CloudXR's USB-local option

Start CloudXR with `--accept-eula --setup-oob --usb-local`. Nothing else in the chain changes: Isaac Sim and the connector run on the laptop as before. `--setup-oob` also opens the client page on the headset and connects; whether that works when Isaac Sim starts after CloudXR, or needs `--defer-oob-connect`, is settled in task 4. The guide describes only the wired start-up (operator decision, 2026-12-09). CloudXR's wireless mode is unchanged and still usable.

*Alternatives:* a USB Ethernet adapter on the headset (more hardware); third-party reverse tethering (extra app and relay, unsupported by NVIDIA).

### D5. Vial physics: reproduce, confirm, then fix

A headless test reproduces both faults, then settings are changed one at a time to confirm each cause. The operator approves the fix before it is applied. The test is kept so the fix can be rechecked.

Candidates from reading the code, none confirmed:

- The grasp assist sets an attached vial's pose from the gripper every physics step, so the rack cannot stop it.
- The assist attaches only when the vial's origin, near its base, is close to the gripper, so a high grip may rely on contact alone.
- The cap on the vial's contact force may let the jaw motor overpower it.
- The vial collider is a convex hull, and the gripper's SDF colliders may not be honoured.

### D6. Hand travel below the floor is remembered

The connector discards hand travel beyond its workspace box, so that reversing moves the arm at once. At the floor this lifted the arm off a vial whenever the hand, having pushed past the limit, eased back. The floor is now the exception: travel below it is kept, and the arm rises only when the hand is back above the limit. Releasing the clutch forgets it. The other faces of the box are unchanged.

*Alternative:* lower the floor. Rejected: the arm would press into the table and the ratchet would remain.

### D7. Drop work that VR does not need

The grasp guide is off by default with `--xr`: updating it every physics step held the simulation to 62% of real time when not recording (`docs/checks.md`), and the headset gives depth without it. The side camera's sensor image is never recorded, so it is not drawn in either mode. Options restore both. Flat-screen mode keeps the guide.

## Risks / Trade-offs

- [12 GB GPU cannot draw the headset view and three cameras] → Load test passed; recheck after the physics fix and over the cable.
- [VR mode changes recording images] → Compared in task 1; no visible difference.
- [Isaac Sim's own VR controller tools move the viewpoint when buttons are pressed] → Test every button; disable those tools if so.
- [The physics fix costs simulation speed] → Check the recording rate limit after the fix.
- [Removing or changing the grasp assist makes grasping harder] → Operator tries it before it is accepted.
- [After pushing far below the table the operator must lift that far before the arm rises] → Release and squeeze the clutch again; note it in the guide.
- [USB 2 link cannot carry the video] → Try a USB 3 cable and port.
- [Wired mode fails on this headset or release] → NVIDIA's wireless mode still works; record what failed.
- [Operator sees more than the policy's cameras do] → Accepted for demonstrations; note it in the guide.
- [Nausea if the view judders] → Stop the session; spec limit and operator report.
- [Saved scene copy goes stale] → Documented recreate steps; recreate it if the scene changes.
- [Patches lost on `git pull`] → Reapply from `patches/` in the documented order.

## Migration Plan

VR behaviour is behind `--xr` and wired mode behind the CloudXR start options. Rollback: start without them, or reverse the patches. The physics fix is rolled back by reversing its patch and rebuilding the scene.
