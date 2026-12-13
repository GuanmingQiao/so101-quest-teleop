# Quest 3 teleoperation of simulated robots in VR, over a USB cable (Ubuntu 22.04)

This guide gets you to a point where you can drive a simulated robot arm with a Quest 3 controller, over a USB
cable, and record demonstrations as LeRobot datasets. The Quest, CloudXR and Isaac Capture part is the same for every
scene; what runs the scene differs. This repository supports two ways:

| You want to | What runs the scene | Follow |
|---|---|---|
| Run an **Isaac Lab scene** (verified: the SO-101 stacking task) | Isaac Lab, driven by Isaac Capture directly; no connector code | Steps 1, 5, 7, 9 and 10 of [One-time setup](#one-time-setup), then [Recording Isaac Lab scenes](#recording-isaac-lab-scenes-with-the-quest-so-101-stacking-task) |
| Run a **custom project** through this connector (verified: Seeed's SO-101 vial-sorting project in Isaac Sim) | The project's own program; the connector turns the controller data into the commands it expects | All of [One-time setup](#one-time-setup), then [Starting a session](#starting-a-session) |

How the pieces fit is in [ARCHITECTURE.md](ARCHITECTURE.md); test results behind this guide are in [DEVLOG.md](DEVLOG.md).

## Tested versions

| Part | Version |
|---|---|
| Laptop | RTX 4080 Laptop (12 GB), 30 GiB RAM, Ubuntu 22.04.5, NVIDIA driver 580.196.07 (Isaac Sim's page lists 595.58.03 as its tested driver; 580 worked here) |
| Isaac Sim | 6.2.0 standalone zip |
| Seeed project | [Seeed-Projects/rebot-arm-dli-isaacsim](https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim) commit 6235773 |
| Seeed LeRobot | [Seeed-Projects/lerobot](https://github.com/Seeed-Projects/lerobot) commit d490e47 (0.7.1) |
| Python | 3.12.16, uv 0.13.12 |
| Isaac Capture | 1.7.135 (tagged release; see the pin note below) |
| Isaac Lab (optional, for Isaac Lab scenes) | `release/3.1.0`, commit 0416052; its own Python 3.12 environment, installed with the `ovxr` and `isaacsim` extras. It pins Isaac Capture 1.7.135 |
| CloudXR runtime | 6.4.1 (downloaded by Isaac Capture on first start) |
| placo | 0.9.15 |
| adb, coturn (Ubuntu packages) | 1:10.0.0+r36-9, 4.5.2-3.1 |

All connector packages are pinned in [requirements.lock.txt](teleop_connector/requirements.lock.txt).

**Pin Isaac Capture to the latest tagged release, and keep one version on the machine.** The connector and Isaac Lab
both install it, so they must agree; 1.8.174a1, a pre-release without a tag, was used earlier and is not used now.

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

Do these in order. Run each command block in a terminal. For Isaac Lab scenes only, steps 1, 5, 7, 9 and 10 apply
(plus step 3 if you convert recordings to datasets, and the Isaac Lab setup in its own section); steps 2, 4, 6 and 8
are for the Seeed project.

**Folders.** Command blocks that start with a `cd` line go into the folder where that software is. The folders shown
(`~/isaacsim`, `~/so101-quest-teleop`, ...) are where the tested laptop has it; **change each `cd` line to where it is
on your workstation.** The other lines then run unchanged.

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
mkdir ~/isaacsim
unzip ~/Downloads/isaac-sim-standalone-6.2.0-linux-x86_64.zip -d ~/isaacsim
cd ~/isaacsim
./post_install.sh
```

```bash
cd ~/isaacsim
./isaac-sim.compatibility_check.sh
```

The check should say it passed. The first full start takes a few minutes; if Ubuntu says the app is not
responding, choose **Wait**.

### 3. Seeed's LeRobot (the recorder's Python environment)

```bash
mkdir -p "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot
cd "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot
git clone https://github.com/Seeed-Projects/lerobot.git
git -C lerobot checkout d490e47
```

```bash
cd "${SO101_WORKSPACE:-$HOME}"/rebot_lerobot
uv venv --python 3.12 .venv
VIRTUAL_ENV=.venv uv pip install -e "./lerobot[dataset,viz,training,feetech,hardware]"
```

### 4. The Seeed project

It goes in your workspace folder (home unless you set `SO101_WORKSPACE`), where the connector looks for it. Its robot and scene files are Git LFS
files, so `git lfs install` (step 1) must come first.

```bash
cd "${SO101_WORKSPACE:-$HOME}"
git clone https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim.git
cd rebot-arm-dli-isaacsim
git checkout 6235773
git lfs pull
```

Check that the LFS files are real files and not small pointer files (the first number should be large):

```bash
du -h "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim/assets/so101/*.usd | head -3
```

### 5. This repository

Clone it next to the others:

```bash
cd ~
git clone https://github.com/GuanmingQiao/so101-quest-teleop.git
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

## Starting a session

Before you start: clear your working space, keep the headset's boundary on (in VR you cannot see the room),
put the headset on or keep it awake, join it to Wi-Fi and plug in the cable. As in the setup, change each `cd` line
to where that software is on your workstation.

**1. CloudXR** (first terminal). The first run downloads the CloudXR runtime and asks you to accept NVIDIA's licence.

```bash
cd ~/so101-quest-teleop/teleop_connector
.venv/bin/python -m isaaccapture.cloudxr.service start --accept-eula --setup-oob --usb-local
```

It opens the client page on the headset and connects by itself, which takes about a minute. If the headset
shows a certificate warning or an **Allow** prompt, accept it. To check the link:

```bash
cd ~/so101-quest-teleop/teleop_connector
.venv/bin/python -m isaaccapture.cloudxr.service status
```

A working session shows `CloudXR OOB: active`.

**2. Isaac Sim**, in a second terminal:

```bash
cd "${SO101_WORKSPACE:-$HOME}"/rebot-arm-dli-isaacsim
source ~/.cloudxr/run/cloudxr.env
./run_so101.sh --xr --scene scenes/so101_vials_sorting_vr.usd --no-start-bridge --single-viewport --realtime-renderer --dataset-root datasets/so101_physics_fix
```

Wait for the arm and the `[teleop:HOLD]` lines, then click **Start XR**. The scene appears in the headset.

Change the folder after `--dataset-root` to choose [where episodes are saved](#where-episodes-are-saved), and keep
the other flags to get the [speed we measured](#simulation-speed-settings).

**3. Connector**, in a third terminal:

```bash
cd ~/so101-quest-teleop/teleop_connector
./start_connector.sh
```

It checks the prerequisites first, names anything missing, and sends nothing until all are present.
`./start_connector.sh --check-only` just checks (run it from `teleop_connector/`).

**Facing direction:** you start behind the robot, facing the way it faces. If the table is not in front of you,
or your hand directions do not match the view, face forward and use the headset's recentre function. Your
forward, left and up then move the gripper forward, left and up. You can lean to look around the vials.

**To finish:** wait for any save to complete (see below), close Isaac Sim and the connector, then:

```bash
cd ~/so101-quest-teleop/teleop_connector
.venv/bin/python -m isaaccapture.cloudxr.service stop
```

**If the cable comes out:** the arm holds still. Plug it back in. If the view or the controller does not come
back, stop and start CloudXR (step 1), click **Start XR** again, and press A twice.

**Monitor instead of VR:** leave `--xr` and `--scene ...` out of step 2, do not click Start XR, and watch the
laptop screen.

## Controls (right hand; set `hand = "left"` to use the left, where A/B are X/Y)

| Action | Control |
|---|---|
| Start moving | press **A** twice (stopped → paused → running) |
| Pause / resume | **A** |
| Move the arm | hold **grip** (clutch) and move |
| Close the gripper | **trigger** (proportional) |
| Return the arm home | **B** |
| Stop | **A** and **B** together |

The session goes back to *stopped* after a connector restart or a longer tracking loss: press A twice again.
The connector's terminal prints each state change.

**Using the clutch:** release the grip, move your hand somewhere comfortable, squeeze again. The arm stays
still meanwhile. Do this often, and keep the controller where the headset can see it.

## Recording episodes

Click the 3D view once so it receives keys.

| Key (in the 3D view) | Action |
|---|---|
| **S** | start / stop and save an episode |
| **C** | cancel the episode |
| **R** | reset the scene and move the vials |

**Between episodes, in this order:**

1. Release the grip and press **B**; wait for the arm to reach home.
2. Press **R** in the 3D view.

The link to the simulator is one-way, so pressing R first would send the reset arm back to where it was.
Always reset before the next recording: if the vials are still in the rack, an episode can be marked
successful without the arm doing anything.

Recording keys are on the laptop keyboard; the controller buttons do not record or reset.

**Saving takes a while.** After the second **S**, wait for `[dataset] Episode saved` before closing Isaac Sim,
or the episode is lost.

### Where episodes are saved

Set it with `--dataset-root` in the Isaac Sim command (step 2). `so101_physics_fix` is only the name used in this
guide. Use any folder, for example `--dataset-root datasets/my_task`:

| You pass | Episodes go to |
|---|---|
| a relative path, `datasets/my_task` | inside the Seeed project (`run_so101.sh` changes to that folder first) |
| an absolute path, `"$HOME"/so101_datasets/my_task` | exactly there |
| no `--dataset-root` | `datasets/so101_vials_front_side` in the Seeed project |

- A new name starts a new dataset. Do not create the folder yourself: an existing folder that is not a LeRobot
  dataset makes saving fail, even if it is empty.
- The name of an existing dataset adds episodes to it.
- Do not add to a dataset recorded before the vial physics patch.

The default comes from `recording.dataset_root` in the Seeed project's `config/domain_randomization_so101.json`.
The same section sets `repo_id` (default `local/so101_vials_front_side`) and `task_name`, the task description stored
with each episode. Override them for one session with `--repo-id` and `--task-name`. Changing the folder does not
change either of them.

## Simulation speed settings

The step 2 command and the defaults that `--xr` brings are the settings our figures were measured with. All are
Isaac Sim flags: add or change them in that command and restart Isaac Sim.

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
| `position_scale` | 2.0 | arm moves this many times your hand distance. Lower for fine work, higher to reach with less movement |
| `tilt_scale` | 2.0 | gripper tilts up/down this many times the controller tilt |
| `squeeze_threshold` | 0.5 | how hard to squeeze the grip |
| `tracking_grace_s` | 1.0 | tracking lost for less than this: no re-squeeze needed. 0 = always re-squeeze. Keep at 0 for a real arm |
| `hand` | right | which controller |

## Recording Isaac Lab scenes with the Quest (SO-101 stacking task)

This records Quest-driven episodes of NVIDIA's Isaac Lab SO-101 stacking task, with wrist and external camera images,
and converts them to a LeRobot dataset laid out like the Seeed recordings (20 fps instead of 30). It uses a camera
variant of the task kept in this repository (`teleop_isaaclab/`, nothing in the Isaac Lab folder is changed for it) and
Isaac Lab's Kit XR mode, which Isaac Lab has deprecated (removed in its 3.2). Needs steps 1, 7 and 9 above
(and step 3, whose `rebot_lerobot` environment builds the dataset). A recording is only saved as a demonstration when the
cubes end up stacked (see [Saving a recording](#saving-a-recording)).

**Folders.** Every command block below starts with a `cd` line. The folders shown (`~/IsaacLab`,
`~/so101-quest-teleop`, ...) are where the tested laptop has the software; **change each `cd` to where it is on your
workstation.** The rest of the block then runs unchanged.

### One-time setup

Clone Isaac Lab at the tested commit (`cd` to the folder you keep software in):

```bash
cd ~
git clone https://github.com/isaac-sim/IsaacLab.git
cd IsaacLab
git checkout 0416052
```

Install its environment (about 30 GB: 12 GB for Isaac Lab, 17 GB for the Isaac Sim package that Kit XR needs):

```bash
cd ~/IsaacLab
uv sync --python 3.12 --locked --extra ovxr --extra isaacsim
```

The first time Isaac Sim is imported it asks you to accept NVIDIA's Omniverse licence. Read and accept it yourself.

Check that both environments have the same Isaac Capture version (both must print the version in the
[tested versions](#tested-versions) table):

```bash
cd ~/IsaacLab
.venv/bin/python -c 'import importlib.metadata as m; print(m.version("isaaccapture"))'
```

```bash
cd ~/so101-quest-teleop/teleop_connector
.venv/bin/python -c 'import importlib.metadata as m; print(m.version("isaaccapture"))'
```

### Recording a session

Order matters. Wear the headset when you start step 1, and close old browser tabs in it first.

**1. CloudXR over the cable** (terminal 1):

```bash
cd ~/so101-quest-teleop/teleop_connector
source .venv/bin/activate
python -m isaaccapture.cloudxr.service start --accept-eula --setup-oob --usb-local
```

Accept any certificate warning in the headset. `python -m isaaccapture.cloudxr.service status` should say it is
running (the first start can show `degraded` until the page loads).

**2. Isaac Lab, recording** (terminal 2). Set `PYTHONPATH` to this repository, load CloudXR's environment, and start
Isaac Lab **without its own CloudXR**:

```bash
cd ~/IsaacLab
source ~/.cloudxr/run/cloudxr.env
source .venv/bin/activate
export PYTHONPATH=~/so101-quest-teleop
isaaclab teleop record --task Local-Stack-Cube-SO101-IK-Abs-Cameras-v0 --external_callback teleop_isaaclab.register.register_tasks --visualizer kit --xr --no-auto_launch_cloudxr physics=isaacsim_physx --dataset_file ~/so101_datasets/isaaclab/sample.hdf5 --num_demos 1
```

(`PYTHONPATH` is the folder where you cloned this repository.) Use the `--no-auto_launch_cloudxr` flag, not an
environment variable: without it Isaac Lab stops with "A CloudXR runtime is already serving".

In the Isaac Sim window open the **XR** panel, set **OpenXR** and **System OpenXR Runtime**, and press **Start XR**.
The scene can look empty in the window and the headset for a few minutes after the start (first shader and scene
load); wait.

**3. Connect the headset after Isaac Lab is running.** In the headset browser open
`https://127.0.0.1:48322/client/`, accept the certificate, press **Connect**, then **Play**. The terminal prints
`Teleoperation activated`. If the headset connected before Isaac Lab was ready, Play does nothing and shows no
error: disconnect and connect again now.

**Controls** (right hand): hold the **grip** and move to drive the arm (release, move, squeeze again to reposition),
the **trigger** closes the gripper. **Play** and **Reset** are in the client page in the headset; the controller
buttons **A** and **B** do nothing here. The headset shows the XR view, not the two recording cameras; to check the
camera views use the Isaac Sim window on the laptop in normal (non-VR) mode.

Recording speed: about 12 steps per second against 20 simulated, so the simulation runs slower than real time. The
camera task sets a headset render resolution of 0.5, one render per environment step and post effects off; **keep
anti-aliasing on (DLAA)**: turning it off was faster but made the recorded images grainy.

**To finish:** see [Saving a recording](#saving-a-recording), then `python -m isaaccapture.cloudxr.service stop` in
terminal 1.

### Saving a recording

`isaaclab teleop record` saves an episode only when it **ends in a stacking success** (blue cube at the bottom, red in
the middle, green on top, gripper open, everything still, for 10 steps). **Reset** throws the unsaved attempt away and
Ctrl+C saves nothing. Picking up the cubes is hard; to check the pipeline without stacking you can save an
unsuccessful episode by editing two lines in
`source/isaaclab_teleop/isaaclab_teleop/entrypoints/record_demos.py` in the Isaac Lab folder:
`dataset_export_mode = DatasetExportMode.EXPORT_ALL`, and add the line `env_cfg.recorders.export_in_close = True`.
Then move the arm for about a minute, **do not press Reset**, and press Ctrl+C in terminal 2: the episode is saved.
Undo the edit with `git checkout source/isaaclab_teleop/isaaclab_teleop/entrypoints/record_demos.py` in the Isaac Lab
folder. **Episodes saved this way are samples, not demonstrations.**

### Converting a recording to a LeRobot dataset

Two steps, because no single environment has both libraries: Isaac Lab's has `h5py`, the `rebot_lerobot` one has
LeRobot with its dataset dependencies. The recording is only read, so a failed conversion can be run again.

```bash
cd ~/so101-quest-teleop
~/IsaacLab/.venv/bin/python -m teleop_isaaclab.convert unpack ~/so101_datasets/isaaclab/sample.hdf5 ~/so101_datasets/isaaclab_staging --task-name "SO-101 stack cubes"
```

```bash
cd ~/so101-quest-teleop
~/rebot_lerobot/.venv/bin/python -m teleop_isaaclab.convert build ~/so101_datasets/isaaclab_staging --dataset-root ~/so101_datasets/isaaclab_lerobot/sample --repo-id local/isaaclab_so101_sample
```

(Replace `~/IsaacLab` and `~/rebot_lerobot` by where those environments are.) The dataset holds `observation.state` and
`action` (six `<joint>.pos` values in Seeed's units), the images `observation.images.front` and
`observation.images.external` (640x480), at the recording's step rate (20 fps, nothing is resampled; Seeed's are
30 fps, so the two are not merged). The action is the joint target the arm was commanded, not the end-effector pose.
Joint names, units, field mapping and camera names are in `teleop_isaaclab/devices/so101.toml`, not in the conversion
code. `front` is mapped to the wrist camera and `external` to the top-down camera.

To look at an episode (the `PATH` part is needed from the Isaac Lab shell, which cannot find the viewer otherwise):

```bash
cd ~/rebot_lerobot
PATH=.venv/bin:$PATH lerobot-dataset-viz --repo-id local/isaaclab_so101_sample --root ~/so101_datasets/isaaclab_lerobot/sample --episode-index 0
```

**Checked:** layout equal to a Seeed dataset (feature names, shapes, dtypes, video settings), loads in the viewer,
durations equal simulated time, and one real demonstration (blue, red, green stacked, saved automatically by the
success rule, converted, and looked right in the viewer). **Not checked:** training a policy on such data. [DEVLOG.md](DEVLOG.md) has the measurements and the field list of a recording.

### Other Isaac Lab scenes (not tested here)

Isaac Lab's documentation lists the tasks that are set up for Isaac Capture, in the table "Isaac Capture (XR Headset)
Environments" of `docs/source/features/isaac_teleop.rst` in the Isaac Lab folder. These are the ones that work with
the Quest **controllers** (the same input as above). **Only the SO-101 stacking task has been run in this project.**
The others should start with the commands below, but nobody has tried them on this laptop, and a larger scene may need
more GPU memory than 12 GB. Report what you find in [DEVLOG.md](DEVLOG.md).

| Task | Scene | XR mode | Quest input |
|---|---|---|---|
| `IsaacContrib-Stack-Cube-Franka-IK-Abs` | Franka arm stacking three cubes (closest to the SO-101 task) | Kit XR | right controller: grip moves the hand, trigger closes the gripper |
| `IsaacContrib-PickPlace-FixedBaseUpperBodyIK-G1-Abs` | Unitree G1 humanoid upper body, fixed base, pick and place | OVXR | both controllers: grip poses move the arms; trigger, squeeze and both together close the index, middle and thumb |
| `IsaacContrib-PickPlace-Locomanipulation-G1-Abs` | Unitree G1 walking and pick and place | OVXR | as above, plus left thumbstick walks, right thumbstick X turns, right thumbstick Y sets hip height |

The Fourier GR1T2 and G1 Inspire hand tasks (`IsaacContrib-PickPlace-GR1T2-Abs`, `...-WaistEnabled-Abs`,
`IsaacContrib-NutPour-GR1T2-Pink-IK-Abs`, `IsaacContrib-ExhaustPipe-GR1T2-Pink-IK-Abs`,
`IsaacContrib-PickPlace-G1-InspireFTP-Abs`) need the Quest's hand tracking, which this guide does not set up, so they
are left out. To see whether any other task has an Isaac Capture setup, run
`grep -rl isaac_teleop source/isaaclab_tasks/isaaclab_tasks` in the Isaac Lab folder: the files it lists are the tasks
that define one.

**Kit XR task (Franka stacking).** Use [Recording a session](#recording-a-session) as written, with these changes in
step 2: drop the `export PYTHONPATH` line and the `--external_callback ...` option (they only register our SO-101 camera
variant), and change the task and the file name:

```bash
cd ~/IsaacLab
source ~/.cloudxr/run/cloudxr.env
source .venv/bin/activate
isaaclab teleop record --task IsaacContrib-Stack-Cube-Franka-IK-Abs --visualizer kit --xr --no-auto_launch_cloudxr physics=isaacsim_physx --dataset_file ~/so101_datasets/isaaclab/franka_sample.hdf5 --num_demos 1
```

Steps 1 and 3 are unchanged. The Isaac Sim **XR** panel step applies to Kit XR.

**OVXR tasks (G1).** Steps 1 and 3 of [Recording a session](#recording-a-session) are unchanged (CloudXR over the cable
first, headset connected after Isaac Lab is running). Step 2 becomes the command below. OVXR opens no Isaac Sim window,
so there is no **XR** panel step, and the first start can take a few minutes while the renderer builds (240 s on the
first SO-101 start). To try the scene without recording, replace `record` with `run` and drop the
`--dataset_file` and `--num_demos` options.

```bash
cd ~/IsaacLab
source ~/.cloudxr/run/cloudxr.env
source .venv/bin/activate
isaaclab teleop record --task IsaacContrib-PickPlace-FixedBaseUpperBodyIK-G1-Abs --device cuda:0 physics=ovphysx --ovxr --no-auto_launch_cloudxr --dataset_file ~/so101_datasets/isaaclab/g1_sample.hdf5 --num_demos 1
```

(For the walking task, change the task name.) Isaac Lab's documentation says OVXR recordings are state-only, so expect
no camera images.

**Use `--device cuda:0` on OVXR, not `--device cpu`.** Isaac Lab's documentation shows `--device cpu`, but on the
SO-101 stacking task (`IsaacContrib-Stack-Cube-SO101-IK-Abs-v0`) CPU physics gave a gripper too weak to hold a cube,
while Kit XR on the GPU gripped well. Overriding the solver type did not change it; `--device cuda:0` did, and the
grip became good, but the frame rate dropped a lot (not measured). Only the SO-101 task was tested; the G1 command
above uses `cuda:0` for the same reason but has not been run.

**G1 tasks on Kit XR instead.** Kit XR is the path verified for the SO-101 task here, and it gives you the Isaac Sim
window. Isaac Lab's documentation shows the walking task (`IsaacContrib-PickPlace-Locomanipulation-G1-Abs`) with
`--visualizer kit --xr physics=isaacsim_physx`; it shows no Kit XR example for the fixed-base task, which should work
the same way but is a guess. Use the Kit XR steps above (including the **XR** panel step) with this command. There is no
`--device cpu`, and the physics is `isaacsim_physx`, not `ovphysx`:

```bash
cd ~/IsaacLab
source ~/.cloudxr/run/cloudxr.env
source .venv/bin/activate
isaaclab teleop record --task IsaacContrib-PickPlace-Locomanipulation-G1-Abs --visualizer kit --xr --no-auto_launch_cloudxr physics=isaacsim_physx --dataset_file ~/so101_datasets/isaaclab/g1_kit_sample.hdf5 --num_demos 1
```

Kit XR is deprecated (removed in Isaac Lab 3.2), and a humanoid scene in Isaac Sim may need more GPU memory than the cube
task; this has not been measured.

**What differs from the SO-101 recording:**
- **No camera images.** These tasks define no cameras. Our camera variant (`teleop_isaaclab/`) exists only for the
  SO-101 task, so a Franka or G1 recording is joint and object states only.
- **No LeRobot conversion.** The converter and its description file (`teleop_isaaclab/devices/so101.toml`) describe the
  SO-101 only, and it needs the joint targets the arm was commanded, which the stock recorder does not save (our SO-101
  camera variant adds them). Another robot would need its own description file and a task that records its joint
  targets. Neither has been done or tried.
- **The save rule differs.** Every task saves an episode only when its own success condition is met, and Ctrl+C saves
  nothing. For the Franka task that is the cubes stacked; for the G1 tasks read the task's `terminations` in the Isaac
  Lab source before you record.
- **Controls differ.** The controller mapping is the table above; the SO-101 notes (grip, trigger, **Play** and
  **Reset** in the headset client page) still apply to the session itself.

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
| Status: "Headset has no non-loopback network" | Join the headset to any Wi-Fi network |
| Headset does not connect, or "CloudXR session stopped" | Wake the headset, run `... service stop`, then start again |
| `[physics] Non-finite joint values` in Isaac Sim | Press **R** |
| Connector: "Isaac Sim is not listening on UDP 5015" | Start Isaac Sim and wait until its status lines appear |
| Grip does nothing | State is paused or stopped: press A. After a reset (B), release the grip once |
| Arm stops and the log says input lost | The headset cannot see the controller. Bring it into view. After a loss of 1 s or more, release and squeeze again (the gripper stays closed while you hold the trigger) |
| Isaac Sim stops reacting while the connector runs | Close it (Ctrl+C) and start it again, then restart the connector |
| `CUDA error 999` in Isaac Sim | Reboot |

To record diagnostic data, set `TELEOP_SAMPLE_LOG=samples.csv` and `TELEOP_COMMAND_LOG=commands.csv` before
`./start_connector.sh`.
