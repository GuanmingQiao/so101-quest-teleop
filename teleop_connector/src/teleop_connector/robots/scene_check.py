"""Forward kinematics from the Seeed scene's joint frames (numpy only).

Same chain as Seeed's `so101_teleop.py::_build_kinematics/_fk`: each revolute joint
composes parent * T(localPos0, localRot0) * Rz(q) * T(localPos1, localRot1)^-1.
The frames are stored in `assets/so101/scene_frames.json` (dumped from the scene file
by `scripts/check_scene_mapping.py`), so the mapping check needs no USD library.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

FRAMES_JSON = Path(__file__).resolve().parents[3] / "assets/so101/scene_frames.json"


def load_frames(path: Path = FRAMES_JSON) -> dict:
    return json.loads(Path(path).read_text())


def scene_fk(frames: dict, q_deg) -> np.ndarray:
    """World pose (4x4) of the scene's gripper link for five sim joint angles (deg)."""
    pos = np.array(frames["base_position"], float)
    rot = R.from_quat(frames["base_quat_xyzw"])
    for q, j in zip(np.deg2rad(q_deg), frames["joints"]):
        p0, r0 = np.array(j["pos0"], float), R.from_quat(j["rot0_xyzw"])
        p1, r1 = np.array(j["pos1"], float), R.from_quat(j["rot1_xyzw"])
        pos = pos + rot.apply(p0)
        rot = rot * r0 * R.from_rotvec([0, 0, q])
        pos = pos + rot.apply(-r1.inv().apply(p1))
        rot = rot * r1.inv()
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = rot.as_matrix(), pos
    return T
