"""Meta Quest controller device profile (design D3, task 4.1).

Isaac Capture does the input work: `ControllersSource` (CloudXR), a rebase of the
headset frame to the robot base frame, `SO101ClutchRetargeter`,
`SO101GripperRetargeter` and `DefaultTeleopStateManager`. This module wires them
and turns their outputs into `EndEffectorIntent`.

Buttons (right hand; the left hand's A/B are X/Y): A toggles run/pause, B resets,
A and B together stop. Grip = clutch, trigger = gripper.

Two ways to run the same nodes:
- `QuestControllerSource`: the live source (TeleopSession, needs CloudXR and a headset).
- `QuestChain`: calls the same nodes directly on supplied controller samples. Used by
  the tests and for replaying recorded samples; needs Isaac Capture but no headset.
Both produce a `QuestSample`, which `QuestIntentBuilder` turns into an intent.

Isaac Capture is imported inside these classes, never at module import.
"""
from __future__ import annotations

import logging
import math
import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import numpy as np

from ..intents import EndEffectorIntent
from ..registry import register_device

log = logging.getLogger(__name__)

# Headset (OpenXR stage: x right, y up, -z forward) to robot base (x forward, y left, z up).
# The operator faces the robot's forward direction; the headset's recentre sets "forward".
XR_TO_ROBOT = np.array([[0, 0, -1, 0],
                        [-1, 0, 0, 0],
                        [0, 1, 0, 0],
                        [0, 0, 0, 1]], dtype=np.float32)


def scale_tilt(quat_xyzw, scale: float) -> tuple[float, ...]:
    """Multiply the gripper's up/down tilt from horizontal by `scale`, stopping at vertical.

    A wrist cannot bend far enough to point the gripper down at 1:1, and the clutch scales position only.
    The gripper points along the tool frame's z axis. Heading and twist are left alone. This depends only
    on the pose itself, so releasing and re-squeezing the clutch cannot make it jump.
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


def anchor_clutch(clutch, measured_matrix, tilt_scale: float = 1.0) -> None:
    """Keep a released clutch's home on the arm's actual pose, so the next squeeze cannot jump.

    The clutch takes position from the measured pose but orientation from what it last commanded, which a
    five-joint arm often could not reach. Call only while not engaged (Isaac Capture supports calling it
    every such frame). The tilt is stored divided by `tilt_scale`, which `scale_tilt` multiplies back.
    """
    home = np.array(measured_matrix, dtype=np.float64)
    if tilt_scale != 1.0:
        from scipy.spatial.transform import Rotation

        quat = Rotation.from_matrix(home[:3, :3]).as_quat()
        home[:3, :3] = Rotation.from_quat(scale_tilt(quat, 1.0 / tilt_scale)).as_matrix()
    clutch.set_home_base_T_ee(home)


@dataclass(frozen=True)
class QuestSample:
    """One frame of Isaac Capture output for the selected controller."""

    ee_pose: tuple[float, ...]   # x, y, z, qx, qy, qz, qw in the robot base frame
    closedness: float            # trigger, 0 open .. 1 closed
    engaged: bool                # clutch retargeter: RUNNING and squeeze above threshold
    tracked: bool                # the controller sample exists at all
    grip_valid: bool             # the grip pose is valid
    b_pressed: bool = False
    state: str | None = None     # "running", "paused", "stopped" when known


class QuestIntentBuilder:
    """Sample to intent: validity, reset edge, and a gripper that follows the trigger
    only while the session is running."""

    def __init__(self, tilt_scale: float = 1.0) -> None:
        self.tilt_scale = tilt_scale
        self._prev_b = False
        self._gripper = 0.0

    def build(self, s: QuestSample) -> EndEffectorIntent:
        reset = s.b_pressed and not self._prev_b
        self._prev_b = s.b_pressed
        if reset:
            self._gripper = 0.0
        elif s.state in (None, "running"):
            self._gripper = float(s.closedness)
        pose_ok = all(math.isfinite(v) for v in s.ee_pose)
        valid = s.tracked and s.grip_valid and pose_ok
        pos, quat = tuple(float(v) for v in s.ee_pose[:3]), tuple(float(v) for v in s.ee_pose[3:7])
        if pose_ok:
            quat = scale_tilt(quat, self.tilt_scale)
        return EndEffectorIntent(pos, quat, self._gripper, engaged=bool(s.engaged and valid), valid=valid, reset=reset)


def _controller_group(pos, quat, *, squeeze=0.0, trigger=0.0, a=0.0, b=0.0, valid=True):
    """Build a controller sample tensor group (used by tests and replay)."""
    from isaaccapture.retargeting_engine.interface.tensor_group import TensorGroup
    from isaaccapture.retargeting_engine.tensor_types import ControllerInput
    from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex as I

    g = TensorGroup(ControllerInput())
    for p, o, v in ((I.GRIP_POSITION, I.GRIP_ORIENTATION, I.GRIP_IS_VALID), (I.AIM_POSITION, I.AIM_ORIENTATION, I.AIM_IS_VALID)):
        g[p], g[o], g[v] = np.array(pos, np.float32), np.array(quat, np.float32), bool(valid)
    g[I.PRIMARY_CLICK], g[I.SECONDARY_CLICK] = float(a), float(b)
    g[I.THUMBSTICK_X] = g[I.THUMBSTICK_Y] = g[I.THUMBSTICK_CLICK] = g[I.MENU_CLICK] = 0.0
    g[I.SQUEEZE_VALUE], g[I.TRIGGER_VALUE] = float(squeeze), float(trigger)
    return g


def _matrix_group(matrix):
    from isaaccapture.retargeting_engine.interface.tensor_group import TensorGroup
    from isaaccapture.retargeting_engine.tensor_types import TransformMatrix

    g = TensorGroup(TransformMatrix())
    g[0] = np.asarray(matrix, dtype=np.float32)
    return g


class QuestChain:
    """The same nodes as the live graph, called directly on supplied samples (no headset)."""

    def __init__(self, hand: str, home_pose: np.ndarray, *, position_scale: float = 1.0,
                 squeeze_threshold: float = 0.5, rebase: np.ndarray = XR_TO_ROBOT):
        from isaaccapture.retargeters import SO101ClutchRetargeter, SO101GripperRetargeter
        from isaaccapture.retargeting_engine.deviceio_source_nodes import ControllersSource
        from isaaccapture.retargeting_engine.utilities.controller_transform import ControllerTransform

        self.key = ControllersSource.RIGHT if hand == "right" else ControllersSource.LEFT
        self.other = ControllersSource.LEFT if hand == "right" else ControllersSource.RIGHT
        self.transform = ControllerTransform("rebase")
        self.clutch = SO101ClutchRetargeter("clutch", home_base_T_ee=np.asarray(home_pose, np.float64), input_device=self.key,
                                            position_scale=position_scale, squeeze_threshold=squeeze_threshold)
        self.gripper = SO101GripperRetargeter("gripper", input_device=self.key)
        self._rebase = _matrix_group(rebase)

    def process(self, group, state: str = "running", reset: bool = False) -> QuestSample:
        """`group`: a controller tensor group (see `_controller_group`) or None for an untracked controller."""
        from isaaccapture.retargeting_engine.interface.execution_events import ExecutionEvents, ExecutionState
        from isaaccapture.retargeting_engine.interface.retargeter_core_types import ComputeContext
        from isaaccapture.retargeting_engine.interface.tensor_group import OptionalTensorGroup
        from isaaccapture.retargeting_engine.tensor_types import ControllerInput
        from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex as I

        def none():
            g = OptionalTensorGroup(ControllerInput())
            g.set_none()
            return g

        ctx = ComputeContext(execution_events=ExecutionEvents(reset=reset, execution_state=ExecutionState(state)))
        inputs = {self.key: group if group is not None else none(), self.other: none(), "transform": self._rebase}
        moved = self.transform(inputs, ctx)
        pose = self.clutch({self.key: moved[self.key]}, ctx)["ee_pose"][0]
        closed = self.gripper({self.key: moved[self.key]}, ctx)["gripper_command"][0]
        tracked = group is not None
        return QuestSample(tuple(float(v) for v in np.asarray(pose)), float(closed), bool(self.clutch.is_engaged),
                           tracked, bool(group[I.GRIP_IS_VALID]) if tracked else False,
                           bool(group[I.SECONDARY_CLICK] > 0.5) if tracked else False, state)


class QuestControllerSource:
    """Live source: CloudXR session, Isaac Capture graph, one sample per `read()`."""

    def __init__(self, hand: str, home_pose, measured_pose: Callable[[], np.ndarray], *, position_scale: float = 1.0,
                 squeeze_threshold: float = 0.5, tilt_scale: float = 1.0):
        self.hand, self.home_pose, self.measured_pose = hand, np.asarray(home_pose, np.float64), measured_pose
        self.position_scale, self.squeeze_threshold = position_scale, squeeze_threshold
        self.builder = QuestIntentBuilder(tilt_scale)
        self.tilt_scale = tilt_scale
        self._session = None
        self._connected = False
        self._state = None
        path = os.environ.get("TELEOP_SAMPLE_LOG")
        self._log = open(path, "w") if path else None
        if self._log:
            self._log.write("t,gx,gy,gz,qx,qy,qz,qw,squeeze,trigger,valid,ex,ey,ez,eqx,eqy,eqz,eqw,engaged\n")

    @property
    def connected(self) -> bool:
        return self._connected

    def _build_graph(self):
        from isaaccapture.retargeters import SO101ClutchRetargeter, SO101GripperRetargeter
        from isaaccapture.retargeting_engine.deviceio_source_nodes import ControllersSource
        from isaaccapture.retargeting_engine.interface import OutputCombiner
        from isaaccapture.retargeting_engine.interface.value_input import ValueInput
        from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex as I
        from isaaccapture.retargeting_engine.tensor_types import TransformMatrix
        from isaaccapture.teleop_session_manager import DefaultTeleopStateManager, create_bool_selector

        key = ControllersSource.RIGHT if self.hand == "right" else ControllersSource.LEFT
        controllers = ControllersSource(name="controllers")
        rebase = ValueInput("rebase", TransformMatrix())
        measured = ValueInput("measured_base_T_ee", TransformMatrix())
        moved = controllers.transformed(rebase.output("value"))

        def button(index, name):
            return create_bool_selector(controllers.output(key), name=name, selector_fn=lambda g, i=index: float(g[i]))

        kill = create_bool_selector(controllers.output(key), name="kill_btn",
                                    selector_fn=lambda g: float(g[I.PRIMARY_CLICK] > 0.5 and g[I.SECONDARY_CLICK] > 0.5))
        state = DefaultTeleopStateManager(name="state").connect({
            "kill_button": kill.output("value"),
            "run_toggle_button": button(I.PRIMARY_CLICK, "run_toggle").output("value"),
            "reset_button": button(I.SECONDARY_CLICK, "reset_btn").output("value"),
        })
        self.clutch = SO101ClutchRetargeter("clutch", home_base_T_ee=self.home_pose, input_device=key,
                                            position_scale=self.position_scale, squeeze_threshold=self.squeeze_threshold)
        clutch = self.clutch.connect({key: moved.output(key),
                                      SO101ClutchRetargeter.MEASURED_BASE_T_EE_INPUT: measured.output("value")})
        gripper = SO101GripperRetargeter("gripper", input_device=key).connect({key: moved.output(key)})
        pipeline = OutputCombiner({"ee_pose": clutch.output("ee_pose"), "gripper": gripper.output("gripper_command"),
                                   "controller": controllers.output(key)})
        return pipeline, state

    def start(self) -> None:
        from isaaccapture.teleop_session_manager import TeleopSession, TeleopSessionConfig

        pipeline, state = self._build_graph()
        config = TeleopSessionConfig(app_name="so101-quest-connector", pipeline=pipeline, teleop_control_pipeline=state)
        self._session = TeleopSession(config)
        self._session.__enter__()
        self._connected = True

    def read(self) -> EndEffectorIntent | None:
        from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex as I

        if self._session is None:
            return None
        try:
            result = self._session.step(external_inputs={
                "rebase": {"value": _matrix_group(XR_TO_ROBOT)},
                "measured_base_T_ee": {"value": _matrix_group(self.measured_pose())},
            })
        except Exception:  # CloudXR or the session went away
            log.exception("input session failed")
            self._connected = False
            return None
        engaged = bool(self.clutch.is_engaged)
        if not engaged:
            anchor_clutch(self.clutch, self.measured_pose(), self.tilt_scale)
        group = result["controller"]
        tracked = not group.is_none
        state = getattr(self._session, "_last_execution_state", None)
        name = getattr(state, "value", state)
        if name != self._state:
            log.warning("session state: %s -> %s%s", self._state, name,
                        "  (press A to move on: stopped -> paused -> running)" if name in ("stopped", "paused") else "")
            self._state = name
        sample = QuestSample(
            tuple(float(v) for v in np.asarray(result["ee_pose"][0])), float(result["gripper"][0]),
            engaged, tracked, bool(group[I.GRIP_IS_VALID]) if tracked else False,
            bool(group[I.SECONDARY_CLICK] > 0.5) if tracked else False,
            getattr(state, "value", state))
        if self._log is not None:      # TELEOP_SAMPLE_LOG=file.csv: raw controller data for diagnosis
            if tracked:
                v = [float(x) for x in np.asarray(group[I.GRIP_POSITION])] + [float(x) for x in np.asarray(group[I.GRIP_ORIENTATION])]
                v += [float(group[I.SQUEEZE_VALUE]), float(group[I.TRIGGER_VALUE]), float(bool(group[I.GRIP_IS_VALID]))]
            else:
                v = [float("nan")] * 10
            self._log.write(",".join(f"{x:.5f}" for x in [time.monotonic(), *v, *sample.ee_pose, float(sample.engaged)]) + "\n")
        return self.builder.build(sample)

    def close(self) -> None:
        if self._session is not None:
            self._session.__exit__(None, None, None)
            self._session = None
        self._connected = False
        if self._log:
            self._log.close()
            self._log = None


@dataclass
class QuestControllerDevice:
    name: str = "quest_controller"

    def create_source(self, options: Mapping[str, Any]) -> QuestControllerSource:
        return QuestControllerSource(options["hand"], options["home_pose"], options["measured_pose"],
                                     position_scale=float(options.get("position_scale", 1.0)),
                                     squeeze_threshold=float(options.get("squeeze_threshold", 0.5)),
                                     tilt_scale=float(options.get("tilt_scale", 1.0)))


register_device(QuestControllerDevice())
