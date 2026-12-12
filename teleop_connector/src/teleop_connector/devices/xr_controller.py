"""XR controller input (Quest 3, Pico and other headsets CloudXR serves).

Isaac Capture does the input work: `ControllersSource`, a rebase of the headset frame to the robot
base frame, `SO101ClutchRetargeter` and `SO101GripperRetargeter`. This module wires them to the
session state and turns their outputs into `EndEffectorIntent`.

Buttons (right controller; the left one's A/B are X/Y): A toggles run/pause, B resets,
A and B together stop. Grip = clutch, trigger = gripper.

Two ways to run the same nodes:
- `XrControllerSource`: the live source (TeleopSession, needs CloudXR and a headset).
- `XrChain`: calls the nodes directly on supplied controller samples. Used by the hand input, by
  tests and for replaying recorded samples; needs Isaac Capture but no headset.
Both produce an `XrSample`, which `XrIntentBuilder` turns into an intent.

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
from ..session import Session

log = logging.getLogger(__name__)

# Headset (OpenXR stage: x right, y up, -z forward) to robot base (x forward, y left, z up).
# The operator faces the robot's forward direction; the headset's recentre sets "forward".
XR_TO_ROBOT = np.array([[0, 0, -1, 0],
                        [-1, 0, 0, 0],
                        [0, 1, 0, 0],
                        [0, 0, 0, 1]], dtype=np.float32)


def anchor_clutch(clutch, anchor_matrix) -> None:
    """Keep a released clutch's home on the arm's actual pose, so the next squeeze cannot jump.

    The clutch takes position from the measured pose but orientation from what it last commanded, which a
    five-joint arm often could not reach. `anchor_matrix` comes from the robot, which takes its own
    orientation compensation out. Call only while not engaged (Isaac Capture supports calling it every
    such frame).
    """
    clutch.set_home_base_T_ee(np.array(anchor_matrix, dtype=np.float64))


class ControllerButtons:
    """A and B+A on one controller change the session, by the same rules as Isaac Capture's default
    state manager: a lost controller stops the session, and held buttons do not count as new presses."""

    def __init__(self) -> None:
        self._was_present = False
        self._prev_a = True

    def update(self, session: Session, a: bool, b: bool, present: bool) -> bool:
        """Returns True when the clutch should forget its latch (controller just lost)."""
        if not present:
            lost = self._was_present
            if lost:
                session.stop()
            self._was_present, self._prev_a = False, True
            return lost
        self._was_present = True
        if a and b:
            session.stop()
        elif a and not self._prev_a:
            session.toggle()
        self._prev_a = a
        return False


@dataclass(frozen=True)
class XrSample:
    """One frame of Isaac Capture output for the selected controller."""

    ee_pose: tuple[float, ...]   # x, y, z, qx, qy, qz, qw in the robot base frame
    closedness: float            # trigger or pinch, 0 open .. 1 closed
    engaged: bool                # clutch retargeter: RUNNING and squeeze above threshold
    tracked: bool                # the controller sample exists at all
    grip_valid: bool             # the grip pose is valid
    b_pressed: bool = False
    a_pressed: bool = False
    state: str | None = None     # "running", "paused", "stopped" when known


class XrIntentBuilder:
    """Sample to intent: validity, reset edge, and a gripper that follows the trigger
    only while the session is running."""

    def __init__(self) -> None:
        self._prev_b = False
        self._gripper = 0.0

    def build(self, s: XrSample, session_reset: bool = False) -> EndEffectorIntent:
        reset = s.b_pressed and not self._prev_b
        self._prev_b = s.b_pressed
        if reset or session_reset:
            self._gripper = 0.0
        elif s.state in (None, "running"):
            self._gripper = float(s.closedness)
        pose_ok = all(math.isfinite(v) for v in s.ee_pose)
        valid = s.tracked and s.grip_valid and pose_ok
        pos, quat = tuple(float(v) for v in s.ee_pose[:3]), tuple(float(v) for v in s.ee_pose[3:7])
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


class XrChain:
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

    def process(self, group, state: str = "running", reset: bool = False) -> XrSample:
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
        return XrSample(tuple(float(v) for v in np.asarray(pose)), float(closed), bool(self.clutch.is_engaged),
                           tracked, bool(group[I.GRIP_IS_VALID]) if tracked else False,
                           bool(group[I.SECONDARY_CLICK] > 0.5) if tracked else False,
                           bool(group[I.PRIMARY_CLICK] > 0.5) if tracked else False, state)


class XrControllerSource:
    """Live source: CloudXR session, Isaac Capture graph, one sample per `read()`."""

    has_clutch = True

    def __init__(self, hand: str, home_pose, anchor_pose: Callable[[], np.ndarray], session: Session, *,
                 position_scale: float = 1.0, squeeze_threshold: float = 0.5):
        self.hand, self.home_pose, self.anchor_pose = hand, np.asarray(home_pose, np.float64), anchor_pose
        self.position_scale, self.squeeze_threshold = position_scale, squeeze_threshold
        self.session = session
        self.builder = XrIntentBuilder()
        self.buttons = ControllerButtons()
        self._resets_seen = session.resets
        self._reset_clutch = False
        self._prev_b = False
        self._teleop = None
        self._connected = False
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
        from isaaccapture.retargeting_engine.tensor_types import TransformMatrix

        key = ControllersSource.RIGHT if self.hand == "right" else ControllersSource.LEFT
        controllers = ControllersSource(name="controllers")
        rebase = ValueInput("rebase", TransformMatrix())
        measured = ValueInput("measured_base_T_ee", TransformMatrix())
        moved = controllers.transformed(rebase.output("value"))
        self.clutch = SO101ClutchRetargeter("clutch", home_base_T_ee=self.home_pose, input_device=key,
                                            position_scale=self.position_scale, squeeze_threshold=self.squeeze_threshold)
        clutch = self.clutch.connect({key: moved.output(key),
                                      SO101ClutchRetargeter.MEASURED_BASE_T_EE_INPUT: measured.output("value")})
        gripper = SO101GripperRetargeter("gripper", input_device=key).connect({key: moved.output(key)})
        return OutputCombiner({"ee_pose": clutch.output("ee_pose"), "gripper": gripper.output("gripper_command"),
                               "controller": controllers.output(key)})

    def start(self) -> None:
        from isaaccapture.teleop_session_manager import TeleopSession, TeleopSessionConfig

        config = TeleopSessionConfig(app_name="so101-teleop-connector", pipeline=self._build_graph())
        self._teleop = TeleopSession(config)
        self._teleop.__enter__()
        self._connected = True

    def read(self) -> EndEffectorIntent | None:
        from isaaccapture.retargeting_engine.interface.execution_events import ExecutionEvents, ExecutionState
        from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex as I

        if self._teleop is None:
            return None
        session_reset = self.session.resets != self._resets_seen
        self._resets_seen = self.session.resets
        state = self.session.state
        events = ExecutionEvents(reset=session_reset or self._reset_clutch, execution_state=ExecutionState(state))
        self._reset_clutch = False
        try:
            result = self._teleop.step(execution_events=events, external_inputs={
                "rebase": {"value": _matrix_group(XR_TO_ROBOT)},
                "measured_base_T_ee": {"value": _matrix_group(self.anchor_pose())},
            })
        except Exception:  # CloudXR or the session went away
            log.exception("input session failed")
            self._connected = False
            return None
        engaged = bool(self.clutch.is_engaged)
        if not engaged:
            anchor_clutch(self.clutch, self.anchor_pose())
        group = result["controller"]
        tracked = not group.is_none
        a = bool(group[I.PRIMARY_CLICK] > 0.5) if tracked else False
        b = bool(group[I.SECONDARY_CLICK] > 0.5) if tracked else False
        sample = XrSample(tuple(float(v) for v in np.asarray(result["ee_pose"][0])), float(result["gripper"][0]),
                          engaged, tracked, bool(group[I.GRIP_IS_VALID]) if tracked else False, b, a, state)
        self._reset_clutch = self.buttons.update(self.session, a, b, tracked) or (b and not self._prev_b)
        self._prev_b = b
        if self._log is not None:      # TELEOP_SAMPLE_LOG=file.csv: raw controller data for diagnosis
            if tracked:
                v = [float(x) for x in np.asarray(group[I.GRIP_POSITION])] + [float(x) for x in np.asarray(group[I.GRIP_ORIENTATION])]
                v += [float(group[I.SQUEEZE_VALUE]), float(group[I.TRIGGER_VALUE]), float(bool(group[I.GRIP_IS_VALID]))]
            else:
                v = [float("nan")] * 10
            self._log.write(",".join(f"{x:.5f}" for x in [time.monotonic(), *v, *sample.ee_pose, float(sample.engaged)]) + "\n")
        return self.builder.build(sample, session_reset)

    def close(self) -> None:
        if self._teleop is not None:
            self._teleop.__exit__(None, None, None)
            self._teleop = None
        self._connected = False
        if self._log:
            self._log.close()
            self._log = None


@dataclass
class XrControllerDevice:
    name: str = "xr_controller"
    kind: str = "end_effector"
    initial_state: str = "stopped"    # press A twice (or B on the keyboard) to start

    def create_source(self, options: Mapping[str, Any]) -> XrControllerSource:
        return XrControllerSource(options["hand"], options["home_pose"], options["anchor_pose"], options["session"],
                                  position_scale=float(options.get("position_scale", 1.0)),
                                  squeeze_threshold=float(options.get("squeeze_threshold", 0.5)))


register_device(XrControllerDevice())
