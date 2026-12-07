# Quest 3 teleoperation of the simulated SO-101: setup and operating guide (Ubuntu 22.04)

Quest 3 controller → CloudXR → Isaac Capture → this connector → Seeed's SO-101 project in Isaac Sim,
which records LeRobot datasets. Test results behind this guide are in [checks.md](checks.md).

## Tested versions

| Part | Version |
|---|---|
| Laptop | RTX 4080 Laptop (12 GB), 30 GiB RAM, Ubuntu 22.04.5, NVIDIA driver 580.196.07 |
| Isaac Sim | 6.2.0, installed in `~/isaacsim` |
| Seeed project | [rebot-arm-dli-isaacsim](https://github.com/Seeed-Projects/rebot-arm-dli-isaacsim) commit 6235773, in `~/rebot-arm-dli-isaacsim` |
| Seeed LeRobot | [Seeed-Projects/lerobot](https://github.com/Seeed-Projects/lerobot) commit d490e47 (0.7.1), in `~/rebot_lerobot/lerobot` |
| Python | 3.12.16, uv 0.13.12 |
| Isaac Capture | 1.8.174a1 (pre-release; keep the pin) |
| CloudXR runtime | 6.4.1 |
| placo | 0.9.15 |

All connector packages are pinned in [requirements.lock.txt](../requirements.lock.txt).

## One-time setup

### 1. Simulator and recording

Follow the [Seeed wiki](https://wiki.seeedstudio.com/soarm101_isaac_sim_dli/), with these changes:

- First: `sudo apt install build-essential linux-headers-$(uname -r) git-lfs ffmpeg`, and install `uv`.
- Isaac Sim 6.2.0 in `~/isaacsim`; run `./isaac-sim.compatibility_check.sh`.
- Keep `rebot-arm-dli-isaacsim` and `rebot_lerobot` side by side in your home folder.
- Install LeRobot with `uv pip install -e "./lerobot[dataset,viz,training,feetech,hardware]"`.
- Apply the three patches in [patches/](../patches/) to the Seeed project (required for saving, and for
  recording close to 30 frames per second). Run once, and again after any `git pull`, from this folder:

```bash
for p in "$PWD"/patches/*.patch; do git -C ~/rebot-arm-dli-isaacsim apply "$p"; done
```

The first Isaac Sim start takes a few minutes. If Ubuntu says it is not responding, choose **Wait**.

### 2. Connector environment

In `teleop_connector/`:

```bash
uv venv --python 3.12 .venv
```

```bash
VIRTUAL_ENV=.venv uv pip install -e "$HOME/rebot_lerobot/lerobot[kinematics]" "isaaccapture[cloudxr,retargeters-lite]~=1.8.0" pytest usd-core --extra-index-url https://pypi.nvidia.com --prerelease=allow --index-strategy unsafe-best-match
```

Check it (no headset or simulator needed):

```bash
.venv/bin/python -m pytest -q
```

### 3. Network and firewall

The laptop and the Quest must reach each other directly. School or office Wi-Fi often blocks this (it did at
NYP); a phone hotspot or your own router works. A 5 GHz or Wi-Fi 6 network is preferable.

If `ufw` is on:

```bash
sudo ufw allow 47998/udp
```

```bash
sudo ufw allow 49100/tcp
```

```bash
sudo ufw allow 48322/tcp
```

### 4. Stop the laptop suspending

Turn off automatic suspend (Settings → Power) and keep the lid open. A suspend during a session once left the
GPU unusable until reboot (`cuInit` error 999, "Xid 154" in `journalctl -k`).

## Starting a session

**1. CloudXR** (in `teleop_connector/`). The first run asks you to accept NVIDIA's licence.

```bash
.venv/bin/python -m isaaccapture.cloudxr.service start --accept-eula --host-client
```

It prints the web client address, `https://<laptop-IP>:48322/client/`. If the laptop's IP changes, run
`... service stop` and start it again.

**2. Isaac Sim**, in a second terminal. Wait for the arm and the `[teleop:HOLD]` lines.

```bash
cd ~/rebot-arm-dli-isaacsim && ./run_so101.sh --no-start-bridge --single-viewport --realtime-renderer
```

**3. Connector**, in a third terminal (in `teleop_connector/`):

```bash
./start_connector.sh
```

It checks the prerequisites first, names anything missing, and sends nothing until all are present.
`./start_connector.sh --check-only` just checks.

**4. Headset.** In the Quest browser open `https://<laptop-IP>:48322/` once and accept the certificate, then
open the client address and connect. The headset shows the room (passthrough); watch the laptop screen.
In Isaac Sim, click the 3D view and press **F11** to enlarge it.

**Facing direction:** face the way the robot faces on screen, and use the headset's recentre function while
facing that way. Your forward, left and up then move the gripper forward, left and up.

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

Datasets are written to `~/rebot-arm-dli-isaacsim/datasets/so101_vials_front_side`.

## Tuning ([config/connector.toml](../config/connector.toml); restart the connector after a change)

| Setting | Default | Meaning |
|---|---|---|
| `position_scale` | 2.0 | arm moves this many times your hand distance. Lower for fine work, higher to reach with less movement |
| `tilt_scale` | 2.0 | gripper tilts up/down this many times the controller tilt |
| `squeeze_threshold` | 0.5 | how hard to squeeze the grip |
| `tracking_grace_s` | 1.0 | tracking lost for less than this: no re-squeeze needed. 0 = always re-squeeze. Keep at 0 for a real arm |
| `hand` | right | which controller |

## Known limits

- Grasping vials is hard: no depth view (a flat monitor) and high default scale. Try `position_scale = 1.0` to 1.5.
- Near full stretch the gripper can only tilt about 22° down. Pull back to get a steeper angle.
- The elbow can occasionally swing between its two shapes.
- The operator faces a fixed direction; the system does not follow head direction.

## Troubleshooting

| Symptom | Do this |
|---|---|
| "CloudXR session stopped" or "signaling websocket timed out" on the headset | Close the browser page and reopen it. If it persists, restart CloudXR |
| Headset cannot open the page | Same network? Firewall ports open? Try a phone hotspot |
| Connector: "Isaac Sim is not listening on UDP 5015" | Start Isaac Sim and wait until its status lines appear |
| Grip does nothing | State is paused or stopped: press A. After a reset (B), release the grip once |
| Arm stops and the log says input lost | The headset cannot see the controller. Bring it into view. After a loss of 1 s or more, release and squeeze again (the gripper stays closed while you hold the trigger) |
| Isaac Sim stops reacting while the connector runs | Close it (Ctrl+C) and start it again, then restart the connector |
| `CUDA error 999` in Isaac Sim | Reboot |

To record diagnostic data, set `TELEOP_SAMPLE_LOG=samples.csv` and `TELEOP_COMMAND_LOG=commands.csv` before
`./start_connector.sh`.
