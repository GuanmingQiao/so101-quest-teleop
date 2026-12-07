"""Kinematics adapter (design D5): only `fk` and `ik`, so the solver can be replaced.

LeRobot (placo) is imported when the adapter is created, never at package import.
Joint angles are degrees, in the URDF's own convention; poses are 4x4 matrices in
the URDF base_link frame.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, Sequence

import numpy as np
from scipy.spatial.transform import Rotation


class Kinematics(Protocol):
    def fk(self, joints_deg: np.ndarray) -> np.ndarray: ...

    def ik(self, joints_deg: np.ndarray, pose: np.ndarray) -> np.ndarray: ...


def pose_matrix(position: Sequence[float], quat_xyzw: Sequence[float]) -> np.ndarray:
    T = np.eye(4)
    T[:3, :3] = Rotation.from_quat(quat_xyzw).as_matrix()
    T[:3, 3] = position
    return T


def pose_parts(T: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return T[:3, 3].copy(), Rotation.from_matrix(T[:3, :3]).as_quat()


class LeRobotKinematics:
    def __init__(self, urdf_path: str | Path, joint_names: Sequence[str], frame: str = "gripper_frame_link",
                 orientation_weight: float = 0.003, position_weight: float = 1.0):
        from lerobot.model.kinematics import RobotKinematics  # lazy: placo

        self._kin = RobotKinematics(str(urdf_path), frame, list(joint_names))
        self.orientation_weight = orientation_weight
        self.position_weight = position_weight

    def fk(self, joints_deg: np.ndarray) -> np.ndarray:
        return np.array(self._kin.forward_kinematics(np.asarray(joints_deg, float)))

    def ik(self, joints_deg: np.ndarray, pose: np.ndarray) -> np.ndarray:
        return np.array(self._kin.inverse_kinematics(
            np.asarray(joints_deg, float), pose, self.position_weight, self.orientation_weight))
