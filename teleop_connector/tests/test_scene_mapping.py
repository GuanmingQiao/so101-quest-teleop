"""Task 3.2: LeRobot FK, after the joint mapping and base transform, agrees with FK from the
Seeed scene joint frames over at least 20 poses (frames saved in assets/so101/scene_frames.json)."""
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation as R

pytest.importorskip("placo")
pytest.importorskip("lerobot.model.kinematics")

from teleop_connector.intents import ARM_JOINTS
from teleop_connector.robots.kinematics import LeRobotKinematics
from teleop_connector.robots.scene_check import load_frames, scene_fk
from teleop_connector.robots.so101 import SIM_RANGES_DEG, So101Settings

TOL_POSITION_M = 0.0005   # stated tolerance: 0.5 mm
TOL_ROTATION_DEG = 0.05


def test_mapping_matches_scene_over_many_poses():
    s = So101Settings()
    frames = load_frames()
    kin = LeRobotKinematics(s.urdf, ARM_JOINTS, frame="gripper_link")
    base = np.eye(4)
    base[:3, :3] = R.from_euler("z", s.base_yaw_deg, degrees=True).as_matrix()
    base[:3, 3] = s.base_position_world
    lo = np.array([SIM_RANGES_DEG[j][0] for j in ARM_JOINTS])
    hi = np.array([SIM_RANGES_DEG[j][1] for j in ARM_JOINTS])
    rng = np.random.default_rng(11)
    poses = [np.zeros(5)] + list(rng.uniform(0.9 * lo, 0.9 * hi, (39, 5)))
    for q_sim in poses:
        urdf_q = (q_sim - np.array(s.offset_deg)) / np.array(s.sign)
        mine = base @ kin.fk(urdf_q)
        scene = scene_fk(frames, q_sim)
        assert np.linalg.norm(mine[:3, 3] - scene[:3, 3]) < TOL_POSITION_M
        rot_err = np.rad2deg((R.from_matrix(mine[:3, :3]).inv() * R.from_matrix(scene[:3, :3])).magnitude())
        assert rot_err < TOL_ROTATION_DEG


def test_ranges_match_seeed_protocol_when_checkout_is_present():
    path = Path.home() / "rebot-arm-dli-isaacsim/scripts"
    if not (path / "so101_protocol.py").exists():
        pytest.skip("Seeed checkout not found")
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("so101_protocol", path / "so101_protocol.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["so101_protocol"] = mod
    spec.loader.exec_module(mod)
    assert dict(mod.SO101_JOINT_RANGES_DEG) == dict(SIM_RANGES_DEG)
