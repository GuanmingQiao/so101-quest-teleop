"""Gripper tilt compensation for a wrist that cannot bend as far as a hand."""
from __future__ import annotations

import math

import numpy as np


def scale_tilt(quat_xyzw, scale: float) -> tuple[float, ...]:
    """Multiply the gripper's up/down tilt from horizontal by `scale`, stopping at vertical.

    A five-joint wrist cannot point the gripper down as far as a hand can turn, and the clutch scales
    position only. The gripper points along the tool frame's z axis. Heading and twist are left alone.
    This depends only on the pose itself, so releasing and re-squeezing the clutch cannot make it jump.
    """
    from scipy.spatial.transform import Rotation

    q = np.asarray(quat_xyzw, float)
    if scale == 1.0 or not np.all(np.isfinite(q)) or np.linalg.norm(q) < 1e-6:
        return tuple(float(v) for v in q)
    turn = Rotation.from_quat(q)
    axis = turn.as_matrix()[:, 2]
    level = np.cross(axis, (0.0, 0.0, 1.0))    # turning about this raises the gripper
    length = np.linalg.norm(level)
    if length < 1e-6:                          # already vertical
        return tuple(float(v) for v in q)
    tilt = math.asin(max(-1.0, min(1.0, float(axis[2]))))
    wanted = max(-math.pi / 2, min(math.pi / 2, scale * tilt))
    out = Rotation.from_rotvec(level / length * (wanted - tilt)) * turn
    return tuple(float(v) for v in out.as_quat())
