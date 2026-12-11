# Proposal

## Decision: not proceeding (2026-12-11)

Both approaches have drawbacks, so neither change is being made. Do not implement the tasks, and do not sync the spec
deltas into the main specs. The rest of this change records what was planned.

- **Desktop view off:** with the headset session running, the dataset cameras stopped being drawn and nothing was
  recorded. Without the headset it saved only about 2.4 ms per drawing step.
- **State-only recording:** images would be rendered later and could differ from live ones in noise, smearing or
  timing (not tested); they cannot be checked until rendered; and it adds a processing step after each session.

The patch for the desktop view switch was removed. Measurements are in `DEVLOG.md`.

**Headset resolution** was tried separately: `--xr-resolution` 0.75 and 1.0 both lowered the recorded frame rate, so
it stays at the default 0.5.

## Why

While recording in VR a drawn frame takes about 25-35 ms, so the headset gets about 20-30 frames per second and the
simulation usually runs below real time; the operator sees choppiness and glitches. Staying at real time with 30 drawn
frames per second needs a drawing step of about 24 ms or less, and the dataset cameras and the desktop view are drawn
in that same step.

## What Changes

In this order, measuring after each step:

1. Immersive mode stops drawing the desktop window view, with a switch to bring it back. The keyboard recording
   controls keep working.
2. Measure drawing step, recorded frame rate and GPU load in a VR recording session, with the desktop view on and off.
3. Add an opt-in recording mode that saves the simulator state per frame and does not draw the dataset cameras during
   the session.
4. Add a step run after the session that renders the camera images from the saved state and produces the same LeRobot
   dataset layout as live recording.
5. Measure again, and compare rendered images with live-recorded images of the same motion.

Recording with live images stays the default. Raising headset resolution is not part of this change.

## Capabilities

### New Capabilities

- `deferred-image-rendering`: recording demonstrations as simulator state and rendering their camera images afterwards
  into the same dataset format.

### Modified Capabilities

- `vr-immersive-view`: adds that immersive mode does not draw the desktop window view unless asked.

## Impact

- The Seeed checkout (`so101_teleop.py`, `episode_recorder.py`), changed through two new files in
  `teleop_connector/patches/`.
- In state-only mode no images exist until the render step has run, and that step takes extra time after each session.
- The laptop screen no longer shows the scene in immersive mode by default, so a helper cannot watch there.
- `SETUP.md`, `ARCHITECTURE.md` and `DEVLOG.md`.
- No change to the connector.
