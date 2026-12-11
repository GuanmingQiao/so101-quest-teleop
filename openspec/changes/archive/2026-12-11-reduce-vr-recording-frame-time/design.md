# Design

**Not implemented:** see the decision at the top of proposal.md.

## Context

- All work is in Seeed's checkout, kept as patches applied in file-name order to commit 6235773.
- While recording, each drawing step draws the headset eyes, the desktop viewport and the front and external camera
  render products. The side camera product is already disabled.
- `EpisodeRecorder` stages images, `actions.npy`, `states.npy` and `metadata.json`; `dataset_writer_so101.py` turns a
  staged episode into LeRobot format and then deletes the staging folder.
- Per-reset randomization (light levels and colors, wrist camera pose and focal length, vial starting poses) is
  already stored in episode metadata.
- Keyboard input is subscribed on the application window, not on the viewport.
- Cost of each drawn item is not known. Without the headset view the drawing step was about 15-18 ms (DEVLOG,
  2026-12-08, a separate run).

## Goals / Non-Goals

**Goals:** drawing step while recording at about 24 ms or less, measured; recorded frame rate no worse than live
recording.

**Non-Goals:** more than 30 drawn frames per second, higher headset resolution, cheaper renderer settings, converting
existing datasets, rendering while a session is running.

## Decisions

**1. Disable the desktop viewport's updates, keep the window.** `--desktop-view` / `--no-desktop-view`, default off
with `--xr`, following `--grasp-guide`. Running fully headless was rejected: `--xr` needs the GUI and the keys need the
window. If disabling the viewport also stops the headset view, record that and keep the view on.

**2. State-only recording is a flag, `--record-states-only`.** It disables the front and external render products for
the whole session and skips image capture; frames are counted and staged as before, with `poses.npy` added.

**3. Save world poses of everything that moves, per frame.** Robot links and vials, stored with their prim paths.
Replaying joint angles was rejected: setting them without stepping physics may not move the links in the renderer.
Replaying actions through physics was rejected: it is not repeatable, so vials could end up elsewhere.

**4. Render with a mode of the same script, `--render-recordings`, headless.** It reuses the scene loading, camera
setup and randomization code, so images are produced the same way. For each frame it writes the saved poses with
physics not running, updates the renderer until the image reflects them, and writes the JPEGs into the staging folder;
the existing writer then builds the dataset. Isaac Sim's episode recorder (HDF5 state replay) was considered; it would
add a second recording format and a conversion step. Revisit it if writing poses here does not work.

**5. Staged state records scene file and renderer mode.** The render step compares them before writing anything. It
renders into a temporary images folder and marks it complete only when every frame is written, so a rerun is safe.

**6. A `--save-poses` flag adds `poses.npy` to a normal live recording.** Rendering such an episode into a separate
dataset gives a frame-by-frame comparison with the live images.

## Risks / Trade-offs

- [Posing the scene without physics does not update what is drawn] -> spike first (task 3.1), before building around it.
- [Renderer needs several updates per frame, from camera latency or temporal accumulation] -> measure in the spike;
  affects render time only.
- [Rendered images differ in noise or sharpness from live ones, giving a training set with two looks] -> compare
  (task 4.3) before mixing; otherwise keep one dataset per method.
- [The desktop view and cameras together may not account for enough time] -> measurements are recorded either way;
  render settings or headset resolution become a later change.
- [Operator cannot check images until after rendering] -> render and spot-check after each session.
- [An unsaved or crashed session loses state as it does today] -> unchanged behaviour.

## Migration Plan

Apply the two new patches after the existing ones. To roll back, reverse them with `git apply -R`, or run with
`--desktop-view` and without `--record-states-only`.
