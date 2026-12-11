# Design

## Context

See [proposal.md](proposal.md). Current state that shapes the approach:

- Tested only on an RTX 4080 Laptop (12 GB), 30 GiB RAM, driver 580.196.07. GPU memory peaked at 3.8 to 4.3 GB in
  VR tests ([DEVLOG.md](../../../DEVLOG.md)). NVIDIA states 16 GB, 32 GB RAM and driver 595.58.03 for Isaac Sim
  6.2.0; the compatibility check on the tested laptop gave a 10 GB minimum.
- Isaac Sim is a 13 GB zip, about 26 GB installed. The whole setup needs about 60 GB.
- The Seeed launch script takes `ISAACSIM_ROOT` and runs `python.sh`, so a pip-installed Isaac Sim does not work.
- The Seeed recorder finds its Python at `../rebot_lerobot/.venv/bin/python`, relative to the Seeed project.
- We apply six patches to a fixed Seeed commit; they need a clean checkout.
- The school owns laptops and headsets. Students install and have sudo.

## Goals / Non-Goals

**Goals:**
- A non-technical student can finish all three parts by following the screen.
- Re-running is always safe.

**Non-Goals:**
- Other operating systems, headsets other than Quest 3, a real SO-101 arm, Wi-Fi streaming.
- Automating anything inside the headset or the Meta phone app.
- Disk imaging and fleet management.
- Updating an installation to newer versions of Isaac Sim or Isaac Capture.

## Decisions

**1. The installer lives in this repository; USB is only a source of files.** One copy to fix during a term.
A self-contained USB installer would go stale and diverge between drives. For each large item the order is:
already installed, then cache folder, then download. Downloads and cache files are checked against checksums.

**2. Each step is `check` / `fix` / `explain`, with no saved progress.** Progress is read from the laptop itself,
so reboots, manual changes and interrupted runs need no special handling. Chosen locations are settings, not
progress, and are checked like everything else. A saved state file was rejected
because it can disagree with the machine. `preflight.py` is the starting pattern. The engine has no UI code and
is testable without hardware.

**3. GTK 3 window using the system Python (`python3-gi`).** It ships with Ubuntu 22.04 desktop, so nothing has to
be installed before the window opens, and it has a native folder chooser. Tkinter needs an extra package; a
local web page cannot return a real folder path from its file dialog. Heavy work runs outside the UI.

**4. Two layers.** System steps are collected and run together through one password prompt, only if something is
missing. The installer itself never runs as root, so no files in the student's folders end up owned by root.

**5. Reuse only Isaac Sim.** Detect by `VERSION` starting with `6.2.0` and an executable `python.sh`, in
`~/isaacsim` and other usual places, then let the student browse. Everything we patch or pin is our own copy:
reusing a student's checkout would risk their work and fail on version or local changes.

**6. One managed folder, one location setting.** The Seeed project and `rebot_lerobot` sit side by side in it, so
the recorder's relative path still works. The installer remembers the Isaac Sim and managed-folder locations and
passes them to each process as `ISAACSIM_ROOT` and `SO101_WORKSPACE` (added by `fix-setup-gaps`). CloudXR stays
in `~/.cloudxr`.

**7. Pinned installs.** Commits, versions, URLs and checksums are listed in one place. The connector environment
is installed from the lock file, with LeRobot added separately from the managed copy.

**8. Licences are shown, not pre-accepted.** The installer asks the student before passing any accept-EULA flag.

**9. Headsets are prepared once by staff.** Developer team, account verification, developer mode and Wi-Fi are a
staff checklist. The student part is: USB rule, plug in, accept **Allow USB debugging**, confirm `adb devices`
shows `device`.

**10. Session launch.** Start runs CloudXR, Isaac Sim and the connector in order, waiting for each to be ready,
and tells the student when to click **Start XR** and press A twice. Stop waits for any episode save to finish.

**11. Bootstrap with `git clone`.** The student installs git, clones the repository and runs `bash installer.sh`, which
starts the window with the system Python. The engine stays compatible with that Python (3.10).

**12. Managed folder is `~/so101`.** It is passed on as `SO101_WORKSPACE`.

## Test Plan

On this laptop's current Ubuntu. Remove everything the setup installs except Isaac Sim, including the NVIDIA driver
and all recorded datasets (operator confirmed deleting them on 2026-12-11). Then run `bash installer.sh` and follow
only the screen. It passes when all three parts finish and an episode is saved.

## Risks / Trade-offs

- [8 GB GPU is below NVIDIA's minimum and untried on 8 GB hardware] → Accepted by the operator without a further
  test; VR recording used 4.3 GB on the 12 GB laptop. The installer warns below 8 GB and does not claim support.
- [NVIDIA lists driver 595; only 580 was tried] → Accept 580 or newer. Offer Ubuntu's `nvidia-driver-580` when it is
  missing or older.
- [Secure Boot asks for a password at reboot] → Explain it with a picture before rebooting; check the driver again
  afterwards.
- [Isaac Capture is a pre-release from NVIDIA's index and may disappear] → Keep the wheels in the download cache.
- [A whole class downloads at once] → Use the cache or shared folder; resume partial downloads.
- [Passing the Isaac Sim zip on may count as redistribution] → Confirm with the school or NVIDIA before preparing
  drives. The installer works without them.
- [A class laptop is shared by several logins] → Each login needs its own 60 GB. One laptop per student is assumed.

## Migration Plan

Complete `fix-setup-gaps` first. Add the installer next to SETUP.md, which
stays as the manual route. Run the test plan above. Trial it with a non-technical tester before class use.

## Open Questions

- Where the shared download folder or drives come from, pending the licensing answer.
