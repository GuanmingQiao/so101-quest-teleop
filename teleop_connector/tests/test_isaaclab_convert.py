"""Converter from Isaac Lab recordings to LeRobot datasets (teleop_isaaclab/convert.py), on synthetic recordings.

Unpacking needs h5py (Isaac Lab's Python) and building needs LeRobot's dataset dependencies (the rebot_lerobot venv);
those tests run them as subprocesses and skip without them.
"""
import hashlib
import json
import math
import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from teleop_isaaclab import convert  # noqa: E402

ISAAC_PYTHON = Path.home() / "IsaacLab" / ".venv" / "bin" / "python"
SEEED_SCRIPTS = Path.home() / "rebot-arm-dli-isaacsim" / "scripts"
# LeRobot with its dataset dependencies lives in the rebot_lerobot install, not in the connector or Isaac Lab venvs.
LEROBOT_PYTHON = Path.home() / "rebot_lerobot" / ".venv" / "bin" / "python"
needs_lerobot_python = pytest.mark.skipif(not LEROBOT_PYTHON.exists(), reason="rebot_lerobot venv is not installed")
needs_isaac_python = pytest.mark.skipif(not ISAAC_PYTHON.exists(), reason="Isaac Lab's Python is not installed")

# Writes a synthetic recording for a device with N joints and one or two cameras, field names given on the command line.
MAKE = """
import json, sys, h5py, numpy as np
path, joints, state_key, action_key, cams = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5:]
with h5py.File(path, "w") as f:
    data = f.create_group("data")
    data.attrs["env_args"] = json.dumps({"env_name": "Synthetic", "sim_args": {"dt": 0.01, "decimation": 5}})
    for number in range(2):
        demo = data.create_group(f"demo_{number}")
        demo.attrs["success"] = number == 0
        steps = 6
        ramp = np.linspace(0, 0.5, steps)[:, None] * np.ones((1, joints))
        demo.create_dataset(state_key, data=ramp)
        demo.create_dataset(action_key, data=ramp + 0.1)
        for cam in cams:
            key, h, w = cam.split(":")
            demo.create_dataset(key, data=np.random.randint(0, 255, (steps, int(h), int(w), 3), dtype=np.uint8))
"""


def make_recording(tmp_path, joints=6, state="obs/joint_pos_abs", action="obs/joint_pos_target",
                   cams=("obs/wrist_cam:480:640", "obs/external_cam:480:640")):
    path = tmp_path / "rec.hdf5"
    subprocess.run([str(ISAAC_PYTHON), "-I", "-c", MAKE, str(path), str(joints), state, action, *cams], check=True)
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- pure logic -----------------------------------------------------------------------------------------------

def test_units_map_the_ranges_onto_minus_100_to_100_and_0_to_100():
    device = convert.load_device()
    lower = np.radians([j["min_deg"] - j["offset_deg"] for j in device["joints"]])[None]
    upper = np.radians([j["max_deg"] - j["offset_deg"] for j in device["joints"]])[None]
    low, c_low = convert.to_device_units(lower, device)
    high, c_high = convert.to_device_units(upper, device)
    assert low[0].tolist() == pytest.approx([-100] * 5 + [0], abs=1e-3)
    assert high[0].tolist() == pytest.approx([100] * 5 + [100], abs=1e-3)
    assert c_low == c_high == 0
    _, clamped = convert.to_device_units(upper + 1.0, device)
    assert clamped == 6


def test_the_action_is_the_target_one_step_later():
    pos = np.arange(5)[:, None] * np.ones((1, 6))
    state, action, images = convert.align(pos, pos + 100, {"front": np.arange(5)}, shift=1)
    assert state[:, 0].tolist() == [0, 1, 2, 3] and action[:, 0].tolist() == [101, 102, 103, 104]
    assert images["front"].tolist() == [0, 1, 2, 3]
    with pytest.raises(ValueError):
        convert.align(pos, pos[:4], {}, shift=1)
    with pytest.raises(ValueError):
        convert.align(pos[:1], pos[:1], {}, shift=1)


def test_frame_rate_comes_from_the_recording():
    assert convert.frame_rate({"sim_args": {"dt": 0.01, "decimation": 5}}) == 20
    assert convert.frame_rate({"sim_args": {"dt": 1 / 60, "decimation": 2}}) == 30
    with pytest.raises(ValueError, match="time step"):
        convert.frame_rate({})
    with pytest.raises(ValueError, match="whole"):
        convert.frame_rate({"sim_args": {"dt": 0.01, "decimation": 3}})


def test_features_come_from_the_description():
    device = convert.load_device()
    assert list(convert.features(device)) == ["observation.state", "observation.images.front",
                                              "observation.images.external", "action"]
    device["joints"][0]["name"] = "renamed"
    assert convert.features(device)["action"]["names"][0] == "renamed.pos"
    device["cameras"][0]["name"] = "top"
    assert "observation.images.top" in convert.features(device)


# ---- the description matches its sources -----------------------------------------------------------------------

def test_signs_and_offsets_equal_the_connector_profile():
    from teleop_connector.robots.so101 import So101Settings

    defaults = So101Settings()
    joints = convert.load_device()["joints"][:5]
    assert [j["sign"] for j in joints] == list(defaults.sign)
    assert [j["offset_deg"] for j in joints] == pytest.approx(list(defaults.offset_deg))


@pytest.mark.skipif(not (SEEED_SCRIPTS / "so101_protocol.py").exists(), reason="Seeed checkout not present")
def test_ranges_equal_seeeds():
    sys.path.insert(0, str(SEEED_SCRIPTS))
    try:
        import so101_protocol
    finally:
        sys.path.remove(str(SEEED_SCRIPTS))
    for joint in convert.load_device()["joints"]:
        assert (joint["min_deg"], joint["max_deg"]) == so101_protocol.SO101_JOINT_RANGES_DEG[joint["name"]]


def test_conversion_code_does_not_use_the_seeed_project():
    source = (REPO / "teleop_isaaclab" / "convert.py").read_text()
    assert "so101_protocol" not in source and "dataset_writer" not in source and "rebot-arm" not in source
    for word in ("shoulder", "wrist", "gripper", "elbow", "joint_pos", "wrist_cam", "external_cam"):
        assert word not in source, f"conversion code names {word!r}; it belongs in the description"


# ---- unpack and build on synthetic recordings --------------------------------------------------------------------

@needs_isaac_python
def test_unpack_reads_what_the_description_names(tmp_path):
    recording = make_recording(tmp_path)
    before = sha(recording)
    staging = tmp_path / "staging"
    out = subprocess.run([str(ISAAC_PYTHON), "-I", "-c",
                          "import sys; sys.path.insert(0, sys.argv[1]); from teleop_isaaclab import convert; "
                          "raise SystemExit(convert.main(sys.argv[2:]))", str(REPO),
                          "unpack", str(recording), str(staging)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "20 frames per second" in out.stdout and "did not end in a success" in out.stdout
    episode = np.load(staging / "episode_00000.npz")
    assert episode["state"].shape == (5, 6) and episode["action"].shape == (5, 6)
    assert episode["image_front"].shape == (5, 480, 640, 3)
    assert json.loads((staging / "info.json").read_text())["fps"] == 20
    assert sha(recording) == before


def run_unpack(device_file, recording, staging):
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from teleop_isaaclab import convert; "
            "raise SystemExit(convert.main(sys.argv[2:]))")
    return subprocess.run([str(ISAAC_PYTHON), "-I", "-c", code, str(REPO), "--device", str(device_file),
                           "unpack", str(recording), str(staging)], capture_output=True, text=True)


@needs_isaac_python
def test_a_renamed_joint_changes_the_dataset_without_code_changes(tmp_path):
    text = convert.DEFAULT_DEVICE.read_text().replace('name = "shoulder_pan"', 'name = "base_yaw"')
    device_file = tmp_path / "renamed.toml"
    device_file.write_text(text)
    assert convert.features(convert.load_device(device_file))["action"]["names"][0] == "base_yaw.pos"


TWO_JOINTS = """
[device]
name = "toy"
robot_type = "toy_arm"
unit = "range100"
[input]
state = "obs/q"
action = "obs/q_target"
action_shift = 1
[[joints]]
name = "a"
sign = 1.0
offset_deg = 0.0
min_deg = -90.0
max_deg = 90.0
[[joints]]
name = "b"
sign = -1.0
offset_deg = 0.0
min_deg = -90.0
max_deg = 90.0
[[cameras]]
name = "cam"
source = "obs/image"
height = 48
width = 64
"""


@needs_isaac_python
def test_a_made_up_two_joint_device_converts_with_only_a_description(tmp_path):
    device_file = tmp_path / "toy.toml"
    device_file.write_text(TWO_JOINTS)
    recording = make_recording(tmp_path, joints=2, state="obs/q", action="obs/q_target", cams=("obs/image:48:64",))
    staging = tmp_path / "staging"
    out = run_unpack(device_file, recording, staging)
    assert out.returncode == 0, out.stderr
    episode = np.load(staging / "episode_00000.npz")
    assert episode["state"].shape == (5, 2) and episode["image_cam"].shape == (5, 48, 64, 3)
    assert episode["state"][0].tolist() == [0.0, 0.0]          # radians 0 -> middle of the range
    assert episode["state"][-1][0] > 0 > episode["state"][-1][1]   # the second joint has sign -1
    assert list(convert.features(convert.load_device(device_file))) == ["observation.state",
                                                                         "observation.images.cam", "action"]


@needs_isaac_python
def test_a_recording_without_joint_targets_is_refused_and_left_unchanged(tmp_path):
    recording = make_recording(tmp_path, action="obs/not_the_target")
    before = sha(recording)
    out = run_unpack(convert.DEFAULT_DEVICE, recording, tmp_path / "staging")
    assert out.returncode == 1
    assert "obs/joint_pos_target" in out.stderr and "unchanged" in out.stderr
    assert sha(recording) == before
    assert not list((tmp_path / "staging").glob("episode_*.npz"))


@needs_isaac_python
def test_a_failed_unpack_on_a_wrong_image_size_leaves_the_input_unchanged(tmp_path):
    recording = make_recording(tmp_path, cams=("obs/wrist_cam:100:100", "obs/external_cam:480:640"))
    before = sha(recording)
    out = run_unpack(convert.DEFAULT_DEVICE, recording, tmp_path / "staging")
    assert out.returncode == 1 and "front images are" in out.stderr
    assert sha(recording) == before


def fake_staging(tmp_path, fps, device):
    staging = tmp_path / f"staging{fps}"
    staging.mkdir()
    rng = np.random.default_rng(0)
    arrays = {"state": rng.uniform(-50, 50, (4, 6)).astype(np.float32),
              "action": rng.uniform(-50, 50, (4, 6)).astype(np.float32)}
    for cam in device["cameras"]:
        arrays[f"image_{cam['name']}"] = rng.integers(0, 255, (4, cam["height"], cam["width"], 3), dtype=np.uint8)
    np.savez(staging / "episode_00000.npz", **arrays)
    (staging / "info.json").write_text(json.dumps({"fps": fps, "task": "t", "episodes": 1}))
    return staging


def run_build(staging, root):
    code = ("import sys; sys.path.insert(0, sys.argv[1]); from teleop_isaaclab import convert; "
            "raise SystemExit(convert.main(sys.argv[2:]))")
    return subprocess.run([str(LEROBOT_PYTHON), "-I", "-c", code, str(REPO), "build", str(staging),
                           "--dataset-root", str(root), "--repo-id", "local/test"], capture_output=True, text=True)


@needs_lerobot_python
def test_a_dataset_is_built_and_a_different_frame_rate_is_refused(tmp_path):
    device = convert.load_device()
    root = tmp_path / "ds"
    out = run_build(fake_staging(tmp_path, 20, device), root)
    assert out.returncode == 0, out.stderr
    info = json.loads((root / "meta" / "info.json").read_text())
    assert info["fps"] == 20 and info["total_frames"] == 4
    assert info["features"]["action"]["names"] == convert.joint_names(device)
    out = run_build(fake_staging(tmp_path, 30, device), root)
    assert out.returncode == 1 and "frames per second" in out.stderr
    assert json.loads((root / "meta" / "info.json").read_text())["total_frames"] == 4


# ---- layout comparison with a real Seeed dataset ----------------------------------------------------------------

SEEED_INFO = Path(__file__).parent / "fixtures" / "seeed_so101_info.json"   # meta/info.json of so101_vials_front_side
KNOWN_DIFFERENCES = {"fps", "video.fps"}    # 20 Hz simulation steps against Seeed's 30 fps; listed, not failures


def layout_differences(seeed: dict, ours: dict) -> list[str]:
    """Differences in feature names, dtypes, shapes and video settings, except the known frame-rate ones."""
    out = []
    if seeed["codebase_version"] != ours["codebase_version"]:
        out.append(f"codebase_version {seeed['codebase_version']} vs {ours['codebase_version']}")
    if seeed["robot_type"] != ours["robot_type"]:
        out.append(f"robot_type {seeed['robot_type']} vs {ours['robot_type']}")
    for name in sorted(set(seeed["features"]) | set(ours["features"])):
        a, b = seeed["features"].get(name), ours["features"].get(name)
        if a is None or b is None:
            out.append(f"feature {name} only in {'ours' if a is None else 'Seeed'}")
            continue
        for part in ("dtype", "shape", "names"):
            if a.get(part) != b.get(part):
                out.append(f"{name} {part}: {a.get(part)} vs {b.get(part)}")
        for key in sorted(set(a.get("info", {})) | set(b.get("info", {}))):
            if key not in KNOWN_DIFFERENCES and a.get("info", {}).get(key) != b.get("info", {}).get(key):
                out.append(f"{name} {key}: {a['info'].get(key)} vs {b['info'].get(key)}")
    return out


def test_the_comparison_names_a_changed_feature():
    seeed = json.loads(SEEED_INFO.read_text())
    assert layout_differences(seeed, seeed) == []
    renamed = json.loads(SEEED_INFO.read_text())
    renamed["features"]["action"]["names"][0] = "base_yaw.pos"
    assert layout_differences(seeed, renamed) == [
        "action names: ['shoulder_pan.pos', 'shoulder_lift.pos', 'elbow_flex.pos', 'wrist_flex.pos', "
        "'wrist_roll.pos', 'gripper.pos'] vs ['base_yaw.pos', 'shoulder_lift.pos', 'elbow_flex.pos', "
        "'wrist_flex.pos', 'wrist_roll.pos', 'gripper.pos']"]
    resized = json.loads(SEEED_INFO.read_text())
    resized["features"]["observation.images.front"]["shape"] = [240, 320, 3]
    assert any("shape" in line for line in layout_differences(seeed, resized))


@needs_lerobot_python
def test_the_converted_dataset_has_the_seeed_layout(tmp_path):
    device = convert.load_device()
    root = tmp_path / "ds"
    assert run_build(fake_staging(tmp_path, 20, device), root).returncode == 0
    ours = json.loads((root / "meta" / "info.json").read_text())
    seeed = json.loads(SEEED_INFO.read_text())
    assert layout_differences(seeed, ours) == []
    assert (seeed["fps"], ours["fps"]) == (30, 20)          # the known difference
