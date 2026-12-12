"""SO-101 robot profile and control (design D3-D6, tasks 3.1-3.4).

Frames and conventions
- Intent poses are in the URDF `base_link` frame (metres); intent joint angles are URDF degrees.
- A scene simulator may use its own joint convention: `sim = sign * urdf + offset_deg` per arm
  joint. Commands leave this module in the simulator convention.
- Everything that can differ between scenes is in `So101Settings`; a scene file overrides it.
  The defaults are the Seeed vial scene.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from ..intents import ArmCommand, EndEffectorIntent, Intent, JointIntent
from ..registry import register_robot
from .kinematics import Kinematics, pose_matrix, pose_parts
from .tilt import scale_tilt

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # .../teleop_connector

ARM_JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
ALL_JOINTS = ARM_JOINTS + ("gripper",)

# Seeed's simulator joint ranges in degrees (scripts/so101_protocol.py). A test
# compares this copy with the checkout's file when it is present.
SIM_RANGES_DEG = {
    "shoulder_pan": (-110.0, 110.0),
    "shoulder_lift": (-100.0, 100.0),
    "elbow_flex": (-100.0, 90.0),
    "wrist_flex": (-95.0, 95.0),
    "wrist_roll": (-160.0, 160.0),
    "gripper": (-10.0, 100.0),
}


@dataclass
class So101Settings:
    urdf: Path = PROJECT_ROOT / "assets/so101/so101_kinematics_only.urdf"
    # sim = sign * urdf + offset. Fitted to the Seeed scene in task 3.2 (0.000 mm over 50 poses):
    # signs +1; only wrist_roll differs (the URDF roll range is shifted by 2.8 deg).
    sign: tuple[float, ...] = (1.0, 1.0, 1.0, 1.0, 1.0)
    offset_deg: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0, -2.78916)
    # URDF base_link in the scene (world) frame: heading -90 deg, so robot +x (forward) is world -Y.
    base_position_world: tuple[float, float, float] = (0.0, 0.46576, 0.00238)
    base_yaw_deg: float = -90.0
    home_sim_deg: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0, 0.0)
    jaw_open_deg: float = 70.0
    jaw_closed_deg: float = 0.0
    ranges_deg: Mapping[str, tuple[float, float]] = field(default_factory=lambda: dict(SIM_RANGES_DEG))
    # workspace box in the URDF base frame, metres. The table top is world z = 0, which is
    # z = -0.0024 in this frame, so z_min = 0.01 keeps the tip 1.2 cm above the table.
    # Home (sim zero pose) is at (0.391, 0, 0.227). The arm reaches about 0.43-0.47 forward at mid heights (5.1).
    workspace_min: tuple[float, float, float] = (0.05, -0.30, 0.01)
    workspace_max: tuple[float, float, float] = (0.44, 0.30, 0.40)
    max_ee_step_m: float = 0.01        # per control step (0.6 m/s at 60 Hz)
    max_joint_step_deg: float = 4.0    # per control step, 60 Hz
    home_tolerance_deg: float = 0.5
    # Hand input only: the gripper tilts up/down this many times the hand's tilt (see `tilt`).
    tilt_scale: float = 1.0


class So101Control:
    def __init__(self, settings: So101Settings | None = None, kinematics: Kinematics | None = None,
                 ee_limiter=None):
        self.s = settings or So101Settings()
        if kinematics is None:
            from .kinematics import LeRobotKinematics
            from .planar_ik import PlanarArmIK

            # LeRobot gives forward kinematics; the inverse is solved directly (design D5).
            ranges = np.array([self.s.ranges_deg[n] for n in ARM_JOINTS], float).T
            urdf = (ranges - np.array(self.s.offset_deg)) / np.array(self.s.sign)
            kinematics = PlanarArmIK(LeRobotKinematics(self.s.urdf, ARM_JOINTS),
                                     urdf.min(axis=0), urdf.max(axis=0))
        self.kin = kinematics
        if ee_limiter is None:
            from lerobot.robots.so_follower.robot_kinematic_processor import EEBoundsAndSafety

            # The limiter logs a warning on every rate-limited step; at 60 Hz that is noise
            # (a fast hand move is normal), so only errors are shown.
            logging.getLogger(EEBoundsAndSafety.__module__).setLevel(logging.ERROR)
            ee_limiter = EEBoundsAndSafety(
                end_effector_bounds={"min": np.array(self.s.workspace_min), "max": np.array(self.s.workspace_max)},
                max_ee_step_m=self.s.max_ee_step_m, raise_on_jump=False)
        self.ee_limiter = ee_limiter
        self._sign = np.array(self.s.sign)
        self._offset = np.array(self.s.offset_deg)
        self._home = ArmCommand(tuple(self.s.home_sim_deg) + (self.s.jaw_open_deg,), ALL_JOINTS)
        self._last = np.array(self._home.joints_deg)
        self._homing = False
        self._await_release = False
        self._wait_for_release = True
        # Anti-windup (task 5.2): the part of the hand's travel beyond the workspace box. It is subtracted from later targets, so reversing the hand moves the arm at once
        # instead of first "unwinding" the overshoot. The floor is the exception: travel below it is kept, so
        # a hand that pushed past the table and eases back does not lift the arm off what it is gripping.
        self._windup = np.zeros(3)
        self._aim = np.zeros(3)
        self.debug: dict = {}
        self._was_engaged = False

    # --- conventions -------------------------------------------------
    def sim_to_urdf(self, sim_arm_deg) -> np.ndarray:
        return (np.asarray(sim_arm_deg, float) - self._offset) / self._sign

    def urdf_to_sim(self, urdf_deg) -> np.ndarray:
        return self._sign * np.asarray(urdf_deg, float) + self._offset

    @property
    def home(self) -> ArmCommand:
        return self._home

    def home_matrix(self) -> np.ndarray:
        return self.kin.fk(self.sim_to_urdf(self._home.joints_deg[:5]))

    def measured_matrix(self) -> np.ndarray:
        return self.kin.fk(self.sim_to_urdf(self._last[:5]))

    def anchor_matrix(self) -> np.ndarray:
        """Where a released clutch re-anchors: the measured pose with the tilt compensation divided
        out again, since `tilt_scale` multiplies it back on the next command."""
        T = self.measured_matrix()
        if self.s.tilt_scale != 1.0:
            from scipy.spatial.transform import Rotation

            quat = Rotation.from_matrix(T[:3, :3]).as_quat()
            T = T.copy()
            T[:3, :3] = Rotation.from_quat(scale_tilt(quat, 1.0 / self.s.tilt_scale)).as_matrix()
        return T

    def measured_pose(self) -> tuple[np.ndarray, np.ndarray]:
        """Position and quaternion (xyzw) of the last *sent* command: feeds the clutch (design D3)."""
        return pose_parts(self.kin.fk(self.sim_to_urdf(self._last[:5])))

    # --- limits ------------------------------------------------------
    def _limit_joints(self, target: np.ndarray) -> np.ndarray:
        """Step clamp then range clamp. The five arm joints are scaled together, so a step toward the
        target keeps its direction (clamping each joint on its own bends the path near the edge of reach)."""
        delta = target - self._last
        biggest = float(np.abs(delta[:5]).max())
        if biggest > self.s.max_joint_step_deg:
            delta[:5] *= self.s.max_joint_step_deg / biggest
        delta[5] = min(self.s.max_joint_step_deg, max(-self.s.max_joint_step_deg, delta[5]))
        out = self._last + delta
        for i, name in enumerate(ALL_JOINTS):
            lo, hi = self.s.ranges_deg[name]
            out[i] = min(hi, max(lo, out[i]))
        return out

    def _commit(self, target: np.ndarray) -> ArmCommand:
        self._last = self._limit_joints(target)
        return ArmCommand(tuple(float(v) for v in self._last), ALL_JOINTS)

    def _jaw(self, closedness: float) -> float:
        c = min(1.0, max(0.0, float(closedness)))
        return self.s.jaw_open_deg + (self.s.jaw_closed_deg - self.s.jaw_open_deg) * c

    # --- control -----------------------------------------------------
    def hold(self) -> ArmCommand:
        return ArmCommand(tuple(float(v) for v in self._last), ALL_JOINTS)

    def reset(self, wait_for_release: bool = True) -> ArmCommand:
        self._homing = True
        self._wait_for_release = wait_for_release
        self._await_release = False
        self._was_engaged = False
        return self._homing_step()

    def _homing_step(self) -> ArmCommand:
        command = self._commit(np.array(self._home.joints_deg))
        if np.abs(self._last - np.array(self._home.joints_deg)).max() <= self.s.home_tolerance_deg:
            self._homing, self._await_release = False, self._wait_for_release
        return command

    def step(self, intent: Intent) -> ArmCommand:
        if self._homing:
            return self._homing_step()
        if self._await_release:  # ignore input from before the reset until the clutch is released
            if not intent.engaged:
                self._await_release = False
            return self.hold()
        if isinstance(intent, JointIntent):
            return self._step_joint(intent)
        if isinstance(intent, EndEffectorIntent):
            return self._step_end_effector(intent)
        raise TypeError(f"unsupported intent: {type(intent).__name__}")

    def _step_joint(self, intent: JointIntent) -> ArmCommand:
        """No IK on the way in: the scene's joint convention, then joint range, table and step limits.
        There is no workspace box here: a leader arm at rest is often outside it."""
        if not intent.engaged:
            return self.hold()
        target = self._last.copy()
        for name, value in intent.joints_deg.items():
            if name not in ARM_JOINTS:
                raise KeyError(f"unknown joint {name!r}; known: {', '.join(ARM_JOINTS)}")
            if not math.isfinite(value):
                return self.hold()
            i = ARM_JOINTS.index(name)
            target[i] = self.s.sign[i] * value + self.s.offset_deg[i]
        if not math.isfinite(intent.gripper):
            return self.hold()
        target[5] = self._jaw(intent.gripper)
        safe = self._above_floor(target)
        if safe is not target:        # steering along the table: never accept a solution still below it
            step = self._limit_joints(safe)
            if self.kin.fk(self.sim_to_urdf(step[:5]))[2, 3] < self.s.workspace_min[2] - 0.004:
                return self.hold()
        return self._commit(safe)

    def _step_end_effector(self, intent: EndEffectorIntent) -> ArmCommand:
        values = (*intent.position, *intent.orientation, intent.gripper)
        if not all(math.isfinite(v) for v in values):
            return self.hold()
        target = self._last.copy()
        target[5] = self._jaw(intent.gripper)
        if not intent.engaged:
            self._was_engaged = False
        else:
            if not self._was_engaged:
                self._windup[:] = 0.0       # the clutch has just latched: raw and arm agree
                self._aim = self.kin.fk(self.sim_to_urdf(self._last[:5]))[:3, 3].copy()
            self._was_engaged = True
            urdf_now = self.sim_to_urdf(self._last[:5])
            wanted = np.array(intent.position) - self._windup
            boxed = np.clip(wanted, self.s.workspace_min, self.s.workspace_max)
            beyond = wanted - boxed
            beyond[2] = max(beyond[2], 0.0)         # below the floor: remembered (see __init__)
            self._windup += beyond                  # other travel beyond the box is forgotten
            x, y, z = boxed
            # The step limit runs from the previous aim point, which stays inside the box and moves toward
            # the hand. Running it from the achieved pose made out-of-reach targets oscillate (design D4).
            self.ee_limiter._last_pos = self._aim
            clipped = self.ee_limiter.action(
                {"ee.x": x, "ee.y": y, "ee.z": z, "ee.wx": 0.0, "ee.wy": 0.0, "ee.wz": 0.0})
            pos = (clipped["ee.x"], clipped["ee.y"], clipped["ee.z"])
            self._aim = np.array(pos, float)
            solution = self.kin.ik(urdf_now, pose_matrix(pos, scale_tilt(intent.orientation, self.s.tilt_scale)))
            if not np.all(np.isfinite(solution)):
                return self.hold()
            target[:5] = self.urdf_to_sim(solution[:5])
            self.debug = {"wanted_z": float(wanted[2]), "pos_z": float(pos[2]), "windup_z": float(self._windup[2])}
            return self._commit(self._above_floor(target))
        return self._commit(target)

    def _above_floor(self, target: np.ndarray) -> np.ndarray:
        """Moving all joints toward a very different pose can cut below the floor on the way even though
        both ends are above it. If the next step would, steer it along the floor instead."""
        step = self._limit_joints(target)
        pose = self.kin.fk(self.sim_to_urdf(step[:5]))
        floor = self.s.workspace_min[2]
        if pose[2, 3] >= floor - 0.001:
            return target
        pose = pose.copy()
        pose[2, 3] = floor
        lifted = step.copy()
        lifted[:5] = self.urdf_to_sim(self.kin.ik(self.sim_to_urdf(step[:5]), pose)[:5])
        return lifted


@dataclass
class So101Profile:
    name: str = "so101"
    accepts: tuple[str, ...] = ("end_effector", "joint")

    def create_control(self, options: Mapping[str, Any]) -> So101Control:
        settings = options.get("settings")
        if settings is None:
            values = {k: v for k, v in options.items() if k not in ("settings", "kinematics")}
            values = {k: tuple(v) if isinstance(v, list) else v for k, v in values.items()}
            if "urdf" in values:
                urdf = Path(values["urdf"]).expanduser()
                values["urdf"] = urdf if urdf.is_absolute() else PROJECT_ROOT / urdf
            settings = So101Settings(**values)
        return So101Control(settings, options.get("kinematics"))


register_robot(So101Profile())
