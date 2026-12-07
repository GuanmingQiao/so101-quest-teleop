"""The two intent types: the boundary between input devices and robot control.

Everything that produces an intent lives to the left of this boundary, and
everything that consumes one to the right. See design D2.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Union

ARM_JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
ALL_JOINTS = ARM_JOINTS + ("gripper",)


@dataclass(frozen=True)
class EndEffectorIntent:
    """A hand-style target: a pose in the robot base frame plus a gripper value.

    position: metres. orientation: quaternion (x, y, z, w).
    gripper: closedness, 0 (open) .. 1 (closed).
    engaged: the operator is holding the clutch and the session is running.
    valid: the sample is trustworthy (tracked, finite). Invalid samples are held.
    reset: the operator asked to go back to the home pose.
    """

    position: tuple[float, float, float]
    orientation: tuple[float, float, float, float]
    gripper: float
    engaged: bool
    valid: bool = True
    reset: bool = False


@dataclass(frozen=True)
class JointIntent:
    """A joint-style target: named joint angles in degrees plus a gripper value.

    Angles use the simulator's joint convention (the same as `ArmCommand`).
    Joints that are missing keep their last commanded value.
    """

    joints_deg: Mapping[str, float] = field(default_factory=dict)
    gripper: float = 0.0
    engaged: bool = True
    valid: bool = True
    reset: bool = False


Intent = Union[EndEffectorIntent, JointIntent]


@dataclass(frozen=True)
class ArmCommand:
    """What robot control hands to the sink: six joint targets in degrees.

    Order is `ALL_JOINTS` (five arm joints, then the gripper jaw), in the
    simulator's joint convention and ranges (Seeed `so101_protocol.py`).
    """

    joints_deg: tuple[float, float, float, float, float, float]

    def as_dict(self) -> dict[str, float]:
        return dict(zip(ALL_JOINTS, self.joints_deg))
