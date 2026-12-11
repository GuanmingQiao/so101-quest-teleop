# Design

## Context

- `~/rebot-arm-dli-isaacsim` is assumed in `config/connector.toml`, `main.py`, `sinks.py`, `preflight.py`,
  `make_vr_scene.py`, `check_scene_mapping.py` and `check_vial_physics.py`.
- The Seeed recorder finds LeRobot's Python at `../rebot_lerobot/.venv`, so both folders must stay side by side.
- Isaac Sim's location is already selectable through the Seeed script's `ISAACSIM_ROOT`.
- `requirements.lock.txt` is a freeze that includes `-e file:///home/qiaoguanming/rebot_lerobot/lerobot`.

## Goals / Non-Goals

**Goals:** the fixes in proposal.md, with no change for existing installs.

**Non-Goals:** any installer; detecting Isaac Sim; upgrading packages.

## Decisions

**1. One environment variable, `SO101_WORKSPACE`, defaulting to the home folder.** It names the parent of both
folders, which keeps the recorder's relative path valid. A variable per project was rejected because they cannot
move separately. A settings file was rejected as more than manual users need; the installer can set the variable
when it starts each process.

**2. Resolve the path in one place.** The connector and `check_scene_mapping.py` share one function.
`sink_options.scripts_dir` still overrides it, and is commented out in the shipped configuration.
`check_vial_physics.py` runs under Isaac Sim's Python and reads the variable itself.

**3. Take LeRobot out of the lock file.** Install the lock file first, then the editable LeRobot from the
workspace with `--no-deps`. A relative path in the lock file was rejected: it depends on where this repository
was cloned.

## Risks / Trade-offs

- [The lock file misses a package that the loose install brought in] → Verify with a fresh environment and the
  tests before changing SETUP.md.
- [A pinned pre-release is removed from NVIDIA's index] → The install fails clearly; keeping the wheels is left to
  `add-guided-installer`.
- [A user sets the variable in one terminal only] → The missing-path message names the folder that was searched.
