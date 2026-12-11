# Tasks

## 1. Selectable workspace folder

- [x] 1.1 Add one function that resolves the workspace from `SO101_WORKSPACE` or the home folder, with unit tests for both
- [x] 1.2 Use it in `main.py`, `sinks.py` and `preflight.py`, keep `scripts_dir` as an override and comment it out in `connector.toml`; verify with tests for default, chosen and missing folders
- [x] 1.3 Use the same location in `make_vr_scene.py`, `check_scene_mapping.py` and `check_vial_physics.py`; verify each finds a Seeed project in another folder
- [x] 1.4 Describe the variable in the SETUP.md folder layout and make its commands work with it; verify by reading each command with the variable set and unset

## 2. Reproducible environment

- [x] 2.1 Remove the author's path from `requirements.lock.txt`; verify that a fresh environment installed from it plus the editable LeRobot passes `pytest`
- [x] 2.2 Change SETUP.md step 7 to those commands; verify they run as written in a second fresh environment

## 3. Guide and message fixes

- [x] 3.1 Change the "CloudXR is not running" message to suggest `--setup-oob --usb-local`; verify with a preflight test
- [x] 3.2 Point the SETUP.md `no permissions` troubleshooting row at step 9; verify the step holds the USB rule
- [x] 3.3 Check Meta's current developer-mode requirements (team, account verification, age) and add them to SETUP.md; verify each statement has a linked Meta page
- [x] 3.4 Add the Secure Boot password screen to SETUP.md step 1; verify against Ubuntu's documentation

## 4. Integration

- [x] 4.1 With the default location, run `pytest` and `./start_connector.sh --check-only` with CloudXR and Isaac Sim running; verify both pass
