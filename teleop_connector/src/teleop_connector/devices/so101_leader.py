"""SO-101 leader arm input: the simulated arm follows the leader joint for joint.

Isaac Capture's `so101_leader` plugin reads the servos and publishes joint angles in radians, zero
at the middle of each joint's calibrated range (the same zero as the SO-101 URDF). This source reads
them and sends them on as a `JointIntent` in degrees; the robot applies the scene's conventions.

The calibration is the file LeRobot's `lerobot-calibrate` writes, which the plugin reads too. It is
needed here for the gripper's ends.

The plugin keeps publishing the last values if the arm is unplugged and does not reconnect, so this
source also watches the serial device: without it there is no sample, and the session pauses.
"""
from __future__ import annotations

import json
import logging
import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from ..intents import JointIntent
from ..registry import register_device

log = logging.getLogger(__name__)

COLLECTION_ID = "so101_leader"
ARM = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")
JOINTS = ARM + ("gripper",)
TICKS_PER_TURN = 4096
# LeRobot names the folder after its class; the Seeed fork and upstream differ.
CALIBRATION_NAMES = ("so_leader", "so101_leader")


class CalibrationError(Exception):
    """No usable leader calibration."""


def calibration_root(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get("HF_LEROBOT_CALIBRATION"):
        return Path(env["HF_LEROBOT_CALIBRATION"]).expanduser()
    if env.get("HF_LEROBOT_HOME"):
        return Path(env["HF_LEROBOT_HOME"]).expanduser() / "calibration"
    cache = Path(env["HF_HOME"]).expanduser() if env.get("HF_HOME") else Path.home() / ".cache" / "huggingface"
    return cache / "lerobot" / "calibration"


def find_calibration(path: str | Path | None = None, leader_id: str | None = None,
                     env: Mapping[str, str] | None = None) -> Path:
    """The calibration file to use: `path`, else the one named `leader_id`, else the only one."""
    how = "calibrate it with `lerobot-calibrate --teleop.type=so101_leader --teleop.port=PORT --teleop.id=so101_leader`"
    if path:
        file = Path(path).expanduser()
        if not file.is_file():
            raise CalibrationError(f"leader calibration file not found: {file}")
        return file
    folders = [calibration_root(env) / "teleoperators" / name for name in CALIBRATION_NAMES]
    found = [f for folder in folders if folder.is_dir() for f in sorted(folder.glob("*.json"))]
    if leader_id:
        found = [f for f in found if f.stem == leader_id]
    if not found:
        wanted = f"named {leader_id!r} " if leader_id else ""
        raise CalibrationError(f"no leader calibration {wanted}in {folders[0]} or {folders[1]}: {how}")
    if len(found) > 1:
        raise CalibrationError(f"several leader calibrations ({', '.join(str(f) for f in found)}): "
                               "choose one with --leader-id or --leader-calibration")
    return found[0]


@dataclass(frozen=True)
class GripperEnds:
    """The leader gripper's angles (rad) when closed and when open."""

    closed: float
    open: float

    def closedness(self, angle: float) -> float:
        return min(1.0, max(0.0, (self.open - angle) / (self.open - self.closed)))


def gripper_ends(calibration: str | Path) -> GripperEnds:
    """From a LeRobot calibration. LeRobot's gripper reads 0 (closed) at one end of its range and the
    plugin's angle is measured from the middle with the same direction, so closed is the lower
    angle whatever the drive mode."""
    try:
        data = json.loads(Path(calibration).read_text())
        gripper = data["gripper"]
        half = (int(gripper["range_max"]) - int(gripper["range_min"])) / 2 * 2 * math.pi / TICKS_PER_TURN
        missing = [j for j in JOINTS if j not in data]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CalibrationError(f"{calibration} is not a LeRobot SO-101 calibration: {exc}") from exc
    if missing or half <= 0:
        raise CalibrationError(f"{calibration} is not a complete SO-101 calibration")
    return GripperEnds(closed=-half, open=half)


def to_intent(angles_rad: Mapping[str, float], ends: GripperEnds) -> JointIntent | None:
    """Leader angles to an intent; None when a joint is missing or not a number."""
    if any(j not in angles_rad or not math.isfinite(angles_rad[j]) for j in JOINTS):
        return None
    return JointIntent({j: math.degrees(angles_rad[j]) for j in ARM}, gripper=ends.closedness(angles_rad["gripper"]))


class IsaacCaptureJointReader:
    """The live reader: an Isaac Capture session subscribed to the plugin's joint states."""

    def __init__(self) -> None:
        self._teleop = None

    def start(self) -> None:
        from isaaccapture.retargeting_engine.deviceio_source_nodes import JointStateSource
        from isaaccapture.retargeting_engine.interface import OutputCombiner
        from isaaccapture.teleop_session_manager import TeleopSession, TeleopSessionConfig

        source = JointStateSource(name="leader", collection_id=COLLECTION_ID, joint_names=list(JOINTS))
        pipeline = OutputCombiner({"joints": source.output(JointStateSource.JOINTS)})
        self._teleop = TeleopSession(TeleopSessionConfig(app_name="so101-teleop-connector", pipeline=pipeline))
        self._teleop.__enter__()

    def read(self) -> dict[str, float] | None:
        """Joint angles in radians by name, or None while the plugin is not publishing."""
        group = self._teleop.step()["joints"]
        if group.is_none:
            return None
        return {name: float(group[i]) for i, name in enumerate(JOINTS)}

    def close(self) -> None:
        if self._teleop is not None:
            self._teleop.__exit__(None, None, None)
            self._teleop = None


class LeaderSource:
    has_clutch = False

    def __init__(self, ends: GripperEnds, port: str | None = None, reader=None,
                 port_exists: Callable[[str], bool] = os.path.exists):
        """`port`: the serial device to watch; None with the plugin's synthetic backend."""
        self.ends, self.port = ends, port
        self.reader = reader or IsaacCaptureJointReader()
        self._port_exists = port_exists
        self._connected = False
        self._present = True

    @property
    def connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        self.reader.start()
        self._connected = True

    def read(self) -> JointIntent | None:
        if not self._connected:
            return None
        if self.port is not None:
            present = self._port_exists(self.port)
            if present != self._present:
                self._present = present
                log.warning("leader arm %s: %s", "back" if present else "unplugged", self.port)
            if not present:
                return None
        try:
            angles = self.reader.read()
        except Exception:
            log.exception("input session failed")
            self._connected = False
            return None
        return None if angles is None else to_intent(angles, self.ends)

    def close(self) -> None:
        self.reader.close()
        self._connected = False


@dataclass
class So101LeaderDevice:
    name: str = "so101_leader"
    kind: str = "joint"
    initial_state: str = "paused"    # press B to start

    def create_source(self, options: Mapping[str, Any]) -> LeaderSource:
        calibration = find_calibration(options.get("calibration"), options.get("leader_id"))
        return LeaderSource(gripper_ends(calibration), options.get("port"))


register_device(So101LeaderDevice())
