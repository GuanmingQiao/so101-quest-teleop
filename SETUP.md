# Setup: teleoperating simulated arms (Ubuntu 22.04)

A VR headset, hand tracking or a SO-101 leader arm drives a simulated arm in Isaac Sim or Isaac Lab, and episodes
are recorded as LeRobot datasets. How the pieces fit is in [ARCHITECTURE.md](ARCHITECTURE.md); test results behind
this guide are in [DEVLOG.md](DEVLOG.md).

Steps 1 to 8 are for the Seeed scene, step 9 for a headset, and steps 11 and 12 are only needed for a leader arm and
for Isaac Lab.

## Tested versions

| Part | Version |
|---|---|
| Laptop | RTX 4080 Laptop (12 GB), 30 GiB RAM, Ubuntu 22.04.5, NVIDIA driver 580.196.07 (Isaac Sim's page lists 595.58.03 as its tested driver; 580 worked here) |
| Isaac Sim | 6.2.0 standalone zip |
| Seeed project | [Seeed-Projects/rebot-arm-dli-isaacsim](https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim) commit 6235773 |
| Seeed LeRobot | [Seeed-Projects/lerobot](https://github.com/Seeed-Projects/lerobot) commit d490e47 (0.7.1) |
| Python | 3.12.16, uv 0.13.12 |
| Isaac Capture | 1.7.135, in the connector environment and in Isaac Lab (use one version on a machine) |
| CloudXR runtime | 6.4.1 (comes with Isaac Capture) |
| Isaac Lab (optional) | branch `release/3.1.0`, commit 04160522 |
| placo | 0.9.15 |
| adb, coturn (Ubuntu packages) | 1:10.0.0+r36-9, 4.5.2-3.1 |

All connector packages are pinned in [requirements.lock.txt](teleop_connector/requirements.lock.txt).

The headset results in this guide (speed figures, controls) were measured with Isaac Capture 1.8.174a1 and the
three separate commands that `teleop` now runs. They have not been repeated on 1.7.135.

## What you need

- A laptop with an NVIDIA GPU of at least 12 GB, Ubuntu 22.04, about 60 GB of free disk, on mains power.
- A Quest 3 and a USB-C cable that carries data. The headset needs a Meta account that **owns** it
  (developer mode needs this), the Meta Horizon app on a phone, and a developer team (step 9).
- A Wi-Fi network for the headset. It does not need to reach the laptop.

## Folder layout

The layout below puts everything under your home folder. The names matter: the Seeed scripts and this connector
look for `~/isaacsim`, `~/rebot_lerobot` and `~/rebot-arm-dli-isaacsim` by default.

To keep `rebot_lerobot` and `rebot-arm-dli-isaacsim` somewhere else, set `SO101_WORKSPACE` to the folder that
holds both of them (they must stay side by side). Add the line to `~/.bashrc` so every terminal has it, then open a
new terminal:

```bash
echo 'export SO101_WORKSPACE="$HOME/so101"' >> ~/.bashrc
```

Skip this to use your home folder; the commands below work either way. Isaac Sim has its own setting,
`ISAACSIM_ROOT`, if it is not in `~/isaacsim`.

```text
~/
├── isaacsim/                      Isaac Sim 6.2.0 (unzipped)
├── rebot_lerobot/
│   ├── lerobot/                   Seeed's LeRobot fork, commit d490e47
│   └── .venv/                     Python env used by Seeed's recorder (written by the steps below)
├── rebot-arm-dli-isaacsim/        Seeed project, commit 6235773, plus our patches
│   ├── scenes/                    sorting scene and the VR copy
│   ├── scripts/                   so101_teleop.py and friends
│   └── datasets/<name>/           recorded episodes
├── so101-quest-teleop/            this repository (main branch)
│   ├── SETUP.md, ARCHITECTURE.md, DEVLOG.md
│   └── teleop_connector/
│       ├── .venv/                 connector Python env
│       ├── patches/               changes to apply to the Seeed project
│       ├── scripts/               checks and make_vr_scene.py
│       ├── config/connector.toml  tuning
└── .cloudxr/                      created by CloudXR on first start
```

## One-time setup

Do these in order. Run each command block in a terminal.

### 1. System packages, NVIDIA driver, uv

```bash
sudo apt update && sudo apt install -y build-essential linux-headers-$(uname -r) git git-lfs ffmpeg unzip curl adb coturn
```

```bash
git lfs install
```

Install the NVIDIA driver if `nvidia-smi` does not work (Ubuntu: Software & Updates → Additional Drivers, choose a
proprietary 580 or newer driver, then reboot).

If the laptop has **Secure Boot** on, installing the driver may ask you to make up a password. Remember it: it is
needed once, at the next restart. A blue text screen (MokManager) then appears before Ubuntu starts. Choose
**Enroll MOK**, confirm, enter that password and reboot. If you skip the screen, the driver does not load; install
it again to get another chance
([Ubuntu's Secure Boot page](https://documentation.ubuntu.com/security/security-features/platform-protections/secure-boot/)).

Check:

```bash
nvidia-smi
```

Install uv (Python package manager), then open a new terminal so `uv` is on the path:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

The `coturn` package starts a system service that holds the port CloudXR needs. Turn it off:

```bash
sudo systemctl disable --now coturn
```

### 2. Isaac Sim 6.2.0

Download `isaac-sim-standalone-6.2.0-linux-x86_64.zip` (about 13 GB) from the Isaac Sim
[download page](https://docs.isaacsim.omniverse.nvidia.com/latest/installation/download.html), into `~/Downloads`
(the page's link is `https://downloads.isaacsim.nvidia.com/isaac-sim-standalone-6.2.0-linux-x86_64.zip`). Check that
the file is intact (the page lists this MD5):

```bash
md5sum ~/Downloads/isaac-sim-standalone-6.2.0-linux-x86_64.zip
```

It should print `dde88af0b6423dd3135727385a344fb3`. Then:

```bash
mkdir ~/isaacsim && unzip ~/Downloads/isaac-sim-standalone-6.2.0-linux-x86_64.zip -d ~/isaacsim && cd ~/isaacsim && ./post_install.sh
```

```bash
cd ~/isaacsim && ./isaac-sim.compatibility_check.sh
```

The check should say it passed. The first full start takes a few minutes; if Ubuntu says the app is not
responding, choose **Wait**.

### 3. Seeed's LeRobot (the recorder's Python environment)

```bash
mkdir -p "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot && cd "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot && git clone https://github.com/Seeed-Projects/lerobot.git && git -C lerobot checkout d490e47
```

```bash
cd "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot && uv venv --python 3.12 .venv && VIRTUAL_ENV=.venv uv pip install -e "./lerobot[dataset,viz,training,feetech,hardware]"
```

### 4. The Seeed project

It goes in your workspace folder (home unless you set `SO101_WORKSPACE`), where the connector looks for it. Its robot and scene files are Git LFS
files, so `git lfs install` (step 1) must come first.

```bash
cd "${SO101_WORKSPACE:-$HOME}" && git clone https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim.git && cd rebot-arm-dli-isaacsim && git checkout 6235773 && git lfs pull
```

Check that the LFS files are real files and not small pointer files (the first number should be large):

```bash
du -h "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim/assets/so101/*.usd | head -3
```

### 5. This repository

Clone it next to the others:

```bash
cd ~ && git clone https://github.com/GuanmingQiao/so101-quest-teleop.git
```

All remaining commands that say "in `teleop_connector/`" are run from here:

```bash
cd ~/so101-quest-teleop/teleop_connector
```

### 6. Apply the patches to the Seeed project

Run once from `teleop_connector/`, and again after any `git pull` in the Seeed project. The patches are needed for
saving episodes, recording close to 30 frames per second, the VR mode and the vial physics fix. They apply in
file-name order to a clean checkout of commit 6235773:

```bash
for p in "$PWD"/patches/*.patch; do git -C "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim apply "$p" || break; done
```

If one fails, the Seeed project is not clean: `git -C "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim status` shows what differs.

### 7. Connector environment

In `teleop_connector/`:

```bash
uv venv --python 3.12 .venv
```

```bash
VIRTUAL_ENV=.venv uv pip install -r requirements.lock.txt --extra-index-url https://pypi.nvidia.com --index-strategy unsafe-best-match
```

Then add Seeed's LeRobot from your copy (its dependencies are already in the lock file):

```bash
VIRTUAL_ENV=.venv uv pip install --no-deps -e "${SO101_WORKSPACE:-$HOME}/rebot_lerobot/lerobot"
```

Check it (no headset or simulator needed; the tests should all pass):

```bash
.venv/bin/python -m pytest -q
```

### 8. VR viewpoint scene

VR uses a copy of the sorting scene with a saved starting position behind the robot,
`scenes/so101_vials_sorting_vr.usd` in the Seeed project. Create it after applying the patches, and again
whenever the original scene changes (it overwrites the old copy). In `teleop_connector/`:

```bash
.venv/bin/python scripts/make_vr_scene.py
```

### 9. Wired connection to the headset

Let Ubuntu talk to the headset over USB:

```bash
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="2833", MODE="0660", GROUP="plugdev", TAG+="uaccess"' | sudo tee /etc/udev/rules.d/51-meta-quest.rules
```

```bash
sudo udevadm control --reload-rules && sudo udevadm trigger
```

Before developer mode can be turned on, Meta requires the following
([Meta's device setup page](https://developers.meta.com/horizon/documentation/native/android/mobile-device-setup/)):

- you are at least 18 years old;
- your Meta account belongs to a developer team: create one, or ask a team's admin to add you, on the Meta Horizon
  Developer Dashboard;
- the account is verified once, with a mobile number (SMS two-factor) or a payment method (not PayPal), on the
  [verification page](https://developers.meta.com/vr/manage/verify/).

Then turn on **developer mode** in the Meta Horizon phone app (Menu → Devices → your headset → Headset settings →
Developer mode); the account must own the headset. Join the headset to a Wi-Fi network, plug the cable in, put the
headset on and accept **Allow USB debugging** (tick "Always allow"). Check:

```bash
adb devices
```

The headset must be listed as `device`, not `unauthorized` or `no permissions`.

### 10. Stop the laptop suspending

Turn off automatic suspend (Settings → Power), keep the lid open and stay on mains power. A suspend during a
session once left the GPU unusable until reboot (`cuInit` error 999, "Xid 154" in `journalctl -k`).

### 11. SO-101 leader arm (optional)

Not yet tried with an arm.

Let your user open the arm's serial port, then **log out and in again**:

```bash
sudo usermod -aG dialout $USER
```

Plug in the arm's USB cable and power, and find its port:

```bash
ls /dev/serial/by-id/
```

Calibrate once, with LeRobot (replace the port):

```bash
cd "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot && .venv/bin/lerobot-calibrate --teleop.type=so101_leader --teleop.port=/dev/ttyACM0 --teleop.id=so101_leader
```

Build Isaac Capture's leader-arm plugin (downloads its source from GitHub into the workspace folder; needs
`build-essential` from step 1):

```bash
cd ~/so101-quest-teleop && tools/build_so101_plugin.sh
```

Then:

```bash
cd ~/so101-quest-teleop && ./teleop run --scene seeed-vials --input so101_leader --view desktop
```

The session starts paused. Press **B** in the terminal: the simulated arm moves to the leader's pose at a limited
speed and then follows it. Check each joint turns the same way as the leader before recording. With more than one
serial device plugged in, add `--port /dev/serial/by-id/...`.

If the arm is unplugged, the session pauses; plug it back in and press **B**. If it does not follow again, restart
`teleop`: the plugin does not reconnect by itself.

### 12. Isaac Lab (optional)

Not yet run on this machine beyond installing it and building the task configurations. Isaac Lab brings its own
Isaac Sim from pip, separate from `~/isaacsim`.

```bash
cd "${SO101_WORKSPACE:-$HOME}" && git clone --branch release/3.1.0 https://github.com/isaac-sim/IsaacLab.git && cd IsaacLab && git checkout 04160522 && uv sync --extra teleop --extra isaacsim
```

Accept Isaac Sim's licence once, at its prompt:

```bash
cd "${SO101_WORKSPACE:-$HOME}"/IsaacLab && .venv/bin/python -c 'import isaacsim'
```

Recording also needs the LeRobot environment from step 3 and the Seeed project from step 4 (the dataset uses its
joint units).

```bash
cd ~/so101-quest-teleop && ./teleop run --scene so101-stack --input so101_leader --view desktop
```

In the Isaac Sim 3D view press **B** to start, **P** to pause, **R** to reset. To record:

```bash
cd ~/so101-quest-teleop && ./teleop record --scene so101-stack --input so101_leader --view desktop --dataset-root ~/datasets/stack
```

Only successful attempts are saved. The raw recording is kept in `recordings/`; the dataset is built from it when
the session ends, and `./teleop convert` builds it again. Isaac Lab scenes run at 20 frames per second, so do not add
them to a 30 fps Seeed dataset.

## Other scenes

`so101-table` shows the generic Isaac Sim host with an SO-101 on a table. Make its scene once, then run it:

```bash
cd ~/so101-quest-teleop && teleop_connector/.venv/bin/python hosts/make_table_scene.py
```

```bash
cd ~/so101-quest-teleop && ./teleop run --scene so101-table --input xr_controller
```

## Accept NVIDIA's CloudXR licence (once)

```bash
cd ~/so101-quest-teleop/teleop_connector && .venv/bin/python -m isaaccapture.cloudxr.service start --accept-eula
```

```bash
cd ~/so101-quest-teleop/teleop_connector && .venv/bin/python -m isaaccapture.cloudxr.service stop
```

`--accept-eula` accepts the licence for you, so read it first.

## Starting a session

Before you start: clear your working space and keep the headset's boundary on (in VR you cannot see the room). Put
the headset on or keep it awake, join it to Wi-Fi and plug in the cable. Then, from the repository:

```bash
cd ~/so101-quest-teleop && ./teleop check --scene seeed-vials --input xr_controller
```

```bash
cd ~/so101-quest-teleop && ./teleop run --scene seeed-vials --input xr_controller
```

`teleop` starts CloudXR, then Isaac Sim, then the connector, and tells you what to do by hand:

1. **Headset:** it opens the client page and connects by itself, which takes about a minute. If the headset shows a
   certificate warning or an **Allow** prompt, accept it. Press Enter in the terminal when asked.
2. **Isaac Sim:** when the arm has loaded, click **Start XR**, then press Enter.
3. **Controls:** press **A** twice on the controller (or **B** on the keyboard).

**Monitor instead of VR:** add `--view desktop`. A headset used for input still has to be connected.

**Without the cable:** add `--link wifi` and open the address it prints on the headset's browser. The headset and
laptop must be able to reach each other.

**Facing direction:** you start behind the robot, facing the way it faces. If the table is not in front of you,
or your hand directions do not match the view, face forward and use the headset's recentre function. Your
forward, left and up then move the gripper forward, left and up. You can lean to look around the vials.

**To finish:** press Ctrl+C in the terminal. It stops the connector, waits for any episode still being saved, then
closes Isaac Sim and CloudXR. Closing the Isaac Sim window ends the session too. Logs are in `logs/`.

**If the cable comes out:** the arm holds still. Plug it back in. If the view or the controller does not come
back, press Ctrl+C and start again.

## Controls (right hand; set `hand = "left"` to use the left, where A/B are X/Y)

**XR controller**

| Action | Control |
|---|---|
| Start moving | press **A** twice (stopped → paused → running) |
| Pause / resume | **A** |
| Move the arm | hold **grip** (clutch) and move |
| Close the gripper | **trigger** (proportional) |
| Return the arm home | **B** |
| Stop | **A** and **B** together |

The session goes back to *stopped* after a connector restart or a longer tracking loss: press A twice again.
The terminal prints each state change.

**Using the clutch:** release the grip, move your hand somewhere comfortable, squeeze again. The arm stays
still meanwhile. Do this often, and keep the controller where the headset can see it.

**Hand tracking** (`--input xr_hand`; not yet tried on a headset). Put the controllers down so the headset tracks
your hands.

| Action | Gesture |
|---|---|
| Move the arm | hold a **left** thumb–index pinch (clutch) and move the right hand |
| Close the gripper | bring **right** thumb and index finger together (proportional) |
| Return the arm home | **left** thumb–middle pinch |
| Pause / resume | **P** / **B** on the keyboard |

The pinch distances are in `[inputs.xr_hand]` in `connector.toml`.

**Keyboard**, in the terminal running `teleop`, for every input: **B** start, **P** pause, **R** reset. A foot
pedal that types these letters works as it is.

## Recording episodes

Start with `teleop record` to choose where the episodes go (`--dataset-root`, and optionally `--task-name` and
`--repo-id`):

```bash
cd ~/so101-quest-teleop && ./teleop record --scene seeed-vials --input xr_controller --dataset-root ~/datasets/vials
```

Click the 3D view once so it receives keys.

| Key (in the 3D view) | Action |
|---|---|
| **S** | start / stop and save an episode |
| **C** | cancel the episode |
| **R** | reset the scene and move the vials |

**Between episodes, in this order:**

1. Release the grip and press **B** on the controller (leader arm: **P**, then **R** in the terminal); wait for the arm to
   reach home.
2. Press **R** in the 3D view.

The link to the simulator is one-way, so pressing R first would send the reset arm back to where it was.
Always reset before the next recording: if the vials are still in the rack, an episode can be marked
successful without the arm doing anything.

Recording keys are on the laptop keyboard, in the Isaac Sim 3D view; the controller buttons do not record or reset.
The same letter **R** means *reset the arm* in the terminal and *reset the scene* in the 3D view.

**Saving takes a while.** After the second **S**, wait for `[dataset] Episode saved` before closing Isaac Sim,
or the episode is lost.

### Where episodes are saved

| You pass `--dataset-root` | Episodes go to |
|---|---|
| a folder, `~/datasets/my_task` | exactly there (a relative path is relative to where you run `teleop`) |
| nothing (`teleop run`) | `datasets/so101_vials_front_side` in the Seeed project |

- A new name starts a new dataset. Do not create the folder yourself: an existing folder that is not a LeRobot
  dataset makes saving fail, even if it is empty.
- The name of an existing dataset adds episodes to it.
- Do not add to a dataset recorded before the vial physics patch.
- The default comes from `recording` in the Seeed project's `config/domain_randomization_so101.json`.

## Simulation speed settings

The command in `catalog/scenes/seeed-vials.toml` and the defaults that `--xr` brings are the settings our figures
were measured with. All are Isaac Sim flags: add or change them in that file's `command` and start again.

| Flag | Value used | Effect |
|---|---|---|
| `--realtime-renderer` | in the command | recording cameras render in Real-Time instead of Path Tracing, a much lighter GPU load |
| `--single-viewport` | in the command | no extra camera windows on the laptop; recording still captures them |
| `--xr-resolution` | 0.5 (default) | headset image size multiplier, 0.1 to 2.0. Lower is faster and blurrier |
| `--xr-render-every` | 4 (default) | physics steps per drawn frame: 4 draws at up to 30 Hz. Fewer steps draw more often and cost speed |
| `--grasp-guide` | off with `--xr` | shows the guide line to the nearest vial; makes the simulation much slower when not recording |
| `--draw-side-camera` | off | draws a camera that is never recorded; costs about 1 ms per drawn frame |

The last two exist only after the patches (setup step 6), and so do the `--xr` flags.

Measured on the [tested laptop](#tested-versions) while recording, one VR run per setting:

| `--xr-resolution` | Simulation speed | Recorded frames/s (the dataset assumes 30) |
|---|---|---|
| 0.5 | 85% | 25.7 |
| 0.75 | 78% | 23.5 |
| 1.0 | 72% | 22.0 |

To see these figures on your machine, read the `[xr] sim speed` line that Isaac Sim prints once a second with
`--xr`. Stay on mains power. A different GPU will give different numbers.

## Tuning ([teleop_connector/config/connector.toml](teleop_connector/config/connector.toml); restart the connector after a change)

| Setting | Default | Meaning |
|---|---|---|
| `position_scale` (`[inputs.…]`) | 2.0 | arm moves this many times your hand distance. Lower for fine work, higher to reach with less movement |
| `tilt_scale` | 2.0 | gripper tilts up/down this many times the controller tilt |
| `squeeze_threshold` | 0.5 | how hard to squeeze the grip |
| `tracking_grace_s` | 1.0 | tracking lost for less than this: no re-squeeze needed. 0 = always re-squeeze. Keep at 0 for a real arm |
| `hand` | right | which controller |

## Known limits

- The simulation runs slower than real time in VR, about 80 to 85% while recording
  (see [Simulation speed settings](#simulation-speed-settings)).
- Over the tested cable and port the link runs at USB 2 speed. If the picture is choppy, try a USB 3 cable and port.
- A gripped vial stops the jaw partly open; this is expected.
- The arm stops 1 cm above the table. After pushing your hand far below that point you must lift it just as far
  before the arm rises; releasing and squeezing the grip again also clears it.
- You see more in the headset than the recording cameras do.
- Near full stretch the gripper can only tilt about 22° down. Pull back to get a steeper angle.
- The elbow can occasionally swing between its two shapes.
- The operator faces a fixed direction; the system does not follow head direction.

## Troubleshooting

| Symptom | Do this |
|---|---|
| `adb devices` shows `no permissions` | Check the udev rule (setup step 9), then unplug and replug |
| `adb devices` shows `unauthorized` | Put the headset on and accept **Allow USB debugging** |
| CloudXR cannot start the TURN server, or port 3478 is busy | `sudo systemctl disable --now coturn` |
| `teleop`: "CloudXR is already running" | Stop it with the command it prints |
| `teleop`: "... was not ready" or "stopped unexpectedly" | Read the log file it names |
| Leader arm: no permission to open the port | Setup step 11: join `dialout`, then log out and in |
| Status: "Headset has no non-loopback network" | Join the headset to any Wi-Fi network |
| Headset does not connect, or "CloudXR session stopped" | Wake the headset, press Ctrl+C, then start again |
| `[physics] Non-finite joint values` in Isaac Sim | Press **R** |
| Connector: "the simulator is not listening on UDP 5015" | Start the session with `teleop`, which waits for it |
| Grip does nothing | State is paused or stopped: press A. After a reset (B), release the grip once |
| Arm stops and the log says input lost | The headset cannot see the controller. Bring it into view. After a loss of 1 s or more, release and squeeze again (the gripper stays closed while you hold the trigger) |
| Isaac Sim stops reacting while the connector runs | Press Ctrl+C and start again |
| `CUDA error 999` in Isaac Sim | Reboot |

To record diagnostic data, set `TELEOP_SAMPLE_LOG=samples.csv` and `TELEOP_COMMAND_LOG=commands.csv` before
`./teleop run` (controller input only for the first).
