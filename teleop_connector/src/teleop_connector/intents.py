"""The two intent types: the boundary between input devices and robot control.

Everything that produces an intent lives to the left of this boundary, and
everything that consumes one to the right. See design D2.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Union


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

    Angles use the robot model's own (URDF) convention, so an input needs to know nothing about a
    simulator. The robot applies the scene's signs and offsets. Joints that are missing keep their
    last commanded value. gripper: closedness, 0 (open) .. 1 (closed).
    """

    joints_deg: Mapping[str, float] = field(default_factory=dict)
    gripper: float = 0.0
    engaged: bool = True
    valid: bool = True
    reset: bool = False


Intent = Union[EndEffectorIntent, JointIntent]


@dataclass(frozen=True)
class ArmCommand:
    """What robot control hands to the transport: joint targets in degrees, by name.

    Values use the scene simulator's joint convention and ranges. `names` come from the robot,
    so a robot may have any number of joints.
    """

    joints_deg: tuple[float, ...]
    names: tuple[str, ...]

    def as_dict(self) -> dict[str, float]:
        return dict(zip(self.names, self.joints_deg))
