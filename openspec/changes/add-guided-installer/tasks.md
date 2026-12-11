# Tasks

## 1. Engine

- [ ] 1.1 Add `installer/` with the step interface (check, fix, explain, dependencies) and a runner; verify with unit tests for skip, failure, dependent steps and re-run, under Python 3.10
- [ ] 1.2 Record versions, commits, URLs and checksums in one manifest; verify they match SETUP.md and the patches in a test
- [ ] 1.3 Add hardware and OS checks (Ubuntu 22.04, NVIDIA GPU memory, RAM, free disk); verify each failure message with faked readings
- [ ] 1.4 Add downloading with resume, checksum and cache folder; verify with a local server and a damaged cached file

## 2. Install steps

- [ ] 2.1 System steps behind one password prompt: apt packages, coturn disabled, udev rule, NVIDIA driver 580 or newer; verify with tests of the generated commands and that nothing runs when all are present
- [ ] 2.2 Isaac Sim: detect, browse, download and install, with licence acceptance; verify detection and rejection with fake folders and that `~/isaacsim` is found
- [ ] 2.3 uv, LeRobot, Seeed project with patches, connector environment and VR scene under `~/so101`; verify by installing into a temporary workspace and running `pytest` there
- [ ] 2.4 Remember chosen locations and pass `ISAACSIM_ROOT` and `SO101_WORKSPACE` to processes; verify with a test
- [ ] 2.5 Problem report; verify it holds check results and logs and no datasets

## 3. Headset and session

- [ ] 3.1 Headset step from `adb devices` states; verify each state with faked output and the ready state with the real headset
- [ ] 3.2 Session start with readiness waits and clean-up on failure; verify with fake processes and once on the real setup
- [ ] 3.3 Safe stop that waits for an episode save; identify the recorder's save messages and verify by stopping during a real save

## 4. Window

- [ ] 4.1 `installer.sh` and the GTK window: step list, licence and "do this now" screens, folder chooser, Start, Stop, report; verify by driving it on this laptop
- [ ] 4.2 Add the installer route to SETUP.md and ARCHITECTURE.md, with the staff headset checklist; verify the documented commands run

## 5. Test on this laptop

- [ ] 5.1 List what will be removed (NVIDIA driver, packages, uv, LeRobot, Seeed project with datasets, CloudXR files, udev rule), then remove it; verify `~/isaacsim` is intact and the rest is gone
- [ ] 5.2 Run `bash installer.sh` through all three parts; verify no other command was needed and an episode is saved, and record the result in DEVLOG.md
