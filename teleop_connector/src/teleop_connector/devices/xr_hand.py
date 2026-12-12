"""Hand tracking input: one hand moves the arm, pinches of the other hand work the controls.

The tracked hands are turned into the same "controller" sample the XR controller input produces, so
clutching, anchoring and lost-tracking behaviour are the controller's own code (`xr_controller`).

Driving hand (`hand` in connector.toml): palm moves the arm; thumb to index distance sets the
gripper. Other hand: thumb to index pinch, held, is the clutch; thumb to middle pinch resets.
Session start and pause are on the keyboard; the session starts running, since nothing moves
without the clutch pinch.

No palm angle calibration is needed: the clutch uses only how the rotation changes.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import numpy as np

from ..intents import EndEffectorIntent
from ..registry import register_device
from ..session import Session
from .xr_controller import XrChain, XrIntentBuilder, _controller_group, anchor_clutch

log = logging.getLogger(__name__)

# OpenXR hand joint indices.
PALM, THUMB_TIP, INDEX_TIP, MIDDLE_TIP = 0, 5, 10, 15


@dataclass(frozen=True)
class Hand:
    """One tracked hand: 26 joint positions (m), orientations (xyzw) and validity."""

    positions: np.ndarray
    orientations: np.ndarray
    valid: np.ndarray

    def distance(self, a: int, b: int) -> float | None:
        """Distance between two joints, or None when either is not tracked."""
        if not (self.valid[a] and self.valid[b]):
            return None
        d = float(np.linalg.norm(np.asarray(self.positions[a], float) - np.asarray(self.positions[b], float)))
        return d if np.isfinite(d) else None


@dataclass(frozen=True)
class HandControls:
    """What the two hands mean, in controller terms."""

    tracked: bool
    valid: bool = False
    position: tuple[float, float, float] = (0.0, 0.0, 0.0)
    orientation: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
    squeeze: float = 0.0
    trigger: float = 0.0
    reset_held: bool = False


class HandGestures:
    """Pinches with hysteresis, so a hand held near the threshold does not flicker."""

    def __init__(self, pinch_on_m: float = 0.02, pinch_off_m: float = 0.035,
                 gripper_closed_m: float = 0.02, gripper_open_m: float = 0.08):
        if not 0 < pinch_on_m < pinch_off_m:
            raise ValueError("pinch_on_m must be positive and smaller than pinch_off_m")
        if not 0 <= gripper_closed_m < gripper_open_m:
            raise ValueError("gripper_closed_m must be smaller than gripper_open_m")
        self.on, self.off = pinch_on_m, pinch_off_m
        self.closed, self.open = gripper_closed_m, gripper_open_m
        self._clutch = False
        self._reset = False
        self._trigger = 0.0

    def _pinch(self, held: bool, distance: float | None) -> bool:
        if distance is None:
            return False
        return distance < (self.off if held else self.on)

    def update(self, driving: Hand | None, other: Hand | None) -> HandControls:
        if other is None:
            self._clutch = self._reset = False
        else:
            self._clutch = self._pinch(self._clutch, other.distance(THUMB_TIP, INDEX_TIP))
            # An index pinch brings the middle finger close too, so it wins over reset.
            self._reset = not self._clutch and self._pinch(self._reset, other.distance(THUMB_TIP, MIDDLE_TIP))
        if driving is None:
            return HandControls(tracked=False, reset_held=self._reset)
        gap = driving.distance(THUMB_TIP, INDEX_TIP)
        if gap is not None:
            self._trigger = min(1.0, max(0.0, (self.open - gap) / (self.open - self.closed)))
        return HandControls(
            tracked=True,
            valid=bool(driving.valid[PALM]),
            position=tuple(float(v) for v in driving.positions[PALM]),
            orientation=tuple(float(v) for v in driving.orientations[PALM]),
            squeeze=1.0 if self._clutch else 0.0,
            trigger=self._trigger,
            reset_held=self._reset,
        )


class HandProcessor:
    """Hands in, intent out. No headset needed, so tests and replays can drive it."""

    def __init__(self, hand: str, home_pose, anchor_pose: Callable[[], np.ndarray], session: Session,
                 gestures: HandGestures | None = None, *, position_scale: float = 1.0):
        self.hand, self.session, self.anchor_pose = hand, session, anchor_pose
        self.gestures = gestures or HandGestures()
        self.chain = XrChain(hand, home_pose, position_scale=position_scale, squeeze_threshold=0.5)
        self.builder = XrIntentBuilder()
        self._resets_seen = session.resets
        self._prev_reset_held = False

    def process(self, left: Hand | None, right: Hand | None) -> EndEffectorIntent:
        driving, other = (right, left) if self.hand == "right" else (left, right)
        c = self.gestures.update(driving, other)
        session_reset = self.session.resets != self._resets_seen
        self._resets_seen = self.session.resets
        group = None
        if c.tracked:
            group = _controller_group(c.position, c.orientation, squeeze=c.squeeze, trigger=c.trigger,
                                      b=float(c.reset_held), valid=c.valid)
        gesture_reset = c.reset_held and not self._prev_reset_held
        self._prev_reset_held = c.reset_held
        sample = self.chain.process(group, state=self.session.state, reset=session_reset or gesture_reset)
        if not self.chain.clutch.is_engaged:
            anchor_clutch(self.chain.clutch, self.anchor_pose())
        return self.builder.build(sample, session_reset)


def _hand(group) -> Hand | None:
    from isaaccapture.retargeting_engine.tensor_types import HandInputIndex as H

    if group.is_none:
        return None
    return Hand(np.asarray(group[H.JOINT_POSITIONS]), np.asarray(group[H.JOINT_ORIENTATIONS]),
                np.asarray(group[H.JOINT_VALID]).astype(bool))


class XrHandSource:
    """Live source: a CloudXR session that only reads the hands; the processing is `HandProcessor`."""

    has_clutch = True

    def __init__(self, make_processor: Callable[[], HandProcessor]):
        self._make_processor = make_processor
        self.processor: HandProcessor | None = None
        self._teleop = None
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def start(self) -> None:
        from isaaccapture.retargeting_engine.deviceio_source_nodes import HandsSource
        from isaaccapture.retargeting_engine.interface import OutputCombiner
        from isaaccapture.teleop_session_manager import TeleopSession, TeleopSessionConfig

        hands = HandsSource(name="hands")
        pipeline = OutputCombiner({"left": hands.output(HandsSource.LEFT), "right": hands.output(HandsSource.RIGHT)})
        self.processor = self._make_processor()
        self._teleop = TeleopSession(TeleopSessionConfig(app_name="so101-teleop-connector", pipeline=pipeline))
        self._teleop.__enter__()
        self._connected = True

    def read(self) -> EndEffectorIntent | None:
        if self._teleop is None:
            return None
        try:
            result = self._teleop.step()
        except Exception:
            log.exception("input session failed")
            self._connected = False
            return None
        return self.processor.process(_hand(result["left"]), _hand(result["right"]))

    def close(self) -> None:
        if self._teleop is not None:
            self._teleop.__exit__(None, None, None)
            self._teleop = None
        self._connected = False


@dataclass
class XrHandDevice:
    name: str = "xr_hand"
    kind: str = "end_effector"
    initial_state: str = "running"    # nothing moves without the clutch pinch

    def create_source(self, options: Mapping[str, Any]) -> XrHandSource:
        keys = ("pinch_on_m", "pinch_off_m", "gripper_closed_m", "gripper_open_m")
        gestures = HandGestures(**{k: float(options[k]) for k in keys if k in options})
        return XrHandSource(lambda: HandProcessor(
            options["hand"], options["home_pose"], options["anchor_pose"], options["session"], gestures,
            position_scale=float(options.get("position_scale", 1.0))))


register_device(XrHandDevice())
