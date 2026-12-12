"""The Isaac Lab to LeRobot converter. The end-to-end test uses the real Isaac Lab and LeRobot
environments on a made-up recording, and is skipped where they are not installed."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

from teleop_connector.paths import REPO_ROOT, locate

sys.path.insert(0, str(REPO_ROOT / "tools"))
import convert_isaaclab_to_lerobot as convert  # noqa: E402

PATHS = locate()
SCRIPT = str(REPO_ROOT / "tools" / "convert_isaaclab_to_lerobot.py")
RANGES = {"shoulder_pan": (-110.0, 110.0), "shoulder_lift": (-100.0, 100.0), "elbow_flex": (-100.0, 90.0),
          "wrist_flex": (-95.0, 95.0), "wrist_roll": (-160.0, 160.0), "gripper": (-10.0, 100.0)}


def test_units_are_seeeds():
    sign, offset = convert.seeed_joint_conventions()
    raw, clamped = convert.to_seeed_units(np.zeros((1, 6)), sign, offset, RANGES)
    assert clamped == 0
    assert raw[0, 0] == pytest.approx(0.0)                                   # middle of -110..110
    assert raw[0, 5] == pytest.approx(10 / 110 * 100)                        # gripper is 0..100
    assert raw[0, 4] == pytest.approx((-2.78916 + 160) / 320 * 200 - 100)    # wrist_roll offset applied
    raw, clamped = convert.to_seeed_units(np.full((1, 6), 3.0), sign, offset, RANGES)
    assert clamped == 6 and raw.max() == 100.0       # 172 degrees is beyond every joint's range


def test_the_action_is_the_next_target():
    pos = np.arange(5)[:, None] * np.ones((1, 6))
    state, action, images = convert.align(pos, pos + 100, {"front": np.arange(5)})
    assert state[:, 0].tolist() == [0, 1, 2, 3] and action[:, 0].tolist() == [101, 102, 103, 104]
    assert images["front"].tolist() == [0, 1, 2, 3]
    with pytest.raises(ValueError):
        convert.align(pos, pos[:4], {})


def test_frame_rate_comes_from_the_recording():
    assert convert.frame_rate({"sim_args": {"dt": 0.01, "decimation": 5}}) == 20
    with pytest.raises(ValueError, match="time step"):
        convert.frame_rate({})


MAKE = """
import json, sys, h5py, numpy as np
path, decimation = sys.argv[1], int(sys.argv[2])
with h5py.File(path, "w") as f:
    data = f.create_group("data")
    data.attrs["env_args"] = json.dumps({"env_name": "Stack", "sim_args": {"dt": 0.01, "decimation": decimation}})
    for number, success in ((0, True), (1, False), (2, True)):
        demo = data.create_group(f"demo_{number}")
        demo.attrs["success"] = success
        obs = demo.create_group("obs")
        steps = 6
        obs.create_dataset("joint_pos_abs", data=np.linspace(0, 0.5, steps)[:, None] * np.ones((1, 6)))
        obs.create_dataset("joint_pos_target", data=np.linspace(0.1, 0.6, steps)[:, None] * np.ones((1, 6)))
        for camera, value in (("wrist_cam", 40), ("external_cam", 200)):
            frames = np.full((steps, 480, 640, 3), value, np.uint8)
            frames[:, : 40] = np.arange(steps, dtype=np.uint8)[:, None, None, None] * 30
            obs.create_dataset(camera, data=frames, compression="gzip")
"""

READ = """
import json, sys
from lerobot.datasets.lerobot_dataset import LeRobotDataset
d = LeRobotDataset("local/test", root=sys.argv[1])
item = d[0]
print(json.dumps({"episodes": d.meta.total_episodes, "frames": len(d), "fps": d.fps,
                  "keys": sorted(k for k in d.meta.features if k.startswith(("obs", "act"))),
                  "state": d.meta.features["observation.state"]["names"],
                  "shape": list(item["observation.images.front"].shape), "action": item["action"].tolist()}))
"""


@pytest.mark.skipif(not (PATHS.isaaclab_python.is_file() and PATHS.lerobot_python.is_file()
                         and (PATHS.seeed / "scripts" / "so101_protocol.py").is_file()),
                    reason="needs the Isaac Lab and LeRobot environments and the Seeed project")
def test_a_recording_becomes_a_lerobot_dataset(tmp_path):
    def run(python, *args):
        result = subprocess.run([str(python), *args], capture_output=True, text=True, timeout=600)
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    raw, dataset = tmp_path / "raw.hdf5", tmp_path / "dataset"
    run(PATHS.isaaclab_python, "-c", textwrap.dedent(MAKE), str(raw), "5")
    for round_, expected in ((1, 2), (2, 4)):              # a second recording is added to the same dataset
        staging = tmp_path / f"staging{round_}"
        out = run(PATHS.isaaclab_python, SCRIPT, "unpack", str(raw), str(staging),
                  "--seeed-scripts", str(PATHS.seeed / "scripts"))
        assert "unpacked 2 demonstration(s) at 20" in out      # the failed one is left out
        run(PATHS.lerobot_python, SCRIPT, "build", str(staging), "--dataset-root", str(dataset), "--repo-id", "local/test")
        info = json.loads(run(PATHS.lerobot_python, "-c", READ, str(dataset)).splitlines()[-1])
        assert info["episodes"] == expected and info["frames"] == expected * 5 and info["fps"] == 20
    assert info["keys"] == ["action", "observation.images.external", "observation.images.front", "observation.state"]
    assert info["state"] == convert.JOINT_NAMES and info["shape"] == [3, 480, 640]
    assert len(info["action"]) == 6

    other = tmp_path / "other.hdf5"                        # another frame rate is refused, not merged
    run(PATHS.isaaclab_python, "-c", textwrap.dedent(MAKE), str(other), "2")
    run(PATHS.isaaclab_python, SCRIPT, "unpack", str(other), str(tmp_path / "s3"),
        "--seeed-scripts", str(PATHS.seeed / "scripts"))
    result = subprocess.run([str(PATHS.lerobot_python), SCRIPT, "build", str(tmp_path / "s3"), "--dataset-root",
                             str(dataset), "--repo-id", "local/test"], capture_output=True, text=True, timeout=600)
    assert result.returncode == 1 and "frames per second" in result.stderr


def test_a_failed_conversion_keeps_the_recording(tmp_path, capsys):
    from helpers import machine
    from teleop_connector import cli

    class Failed:
        returncode = 1

    raw = tmp_path / "raw.hdf5"
    raw.write_bytes(b"data")
    assert cli.convert(machine(tmp_path / "m"), raw, str(tmp_path / "d"), "local/x", None, run=lambda c: Failed()) == 1
    assert raw.read_bytes() == b"data" and "teleop convert" in capsys.readouterr().err
