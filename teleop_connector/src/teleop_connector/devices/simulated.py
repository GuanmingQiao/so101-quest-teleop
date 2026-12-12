"""Simulated input source: scripted intents of either kind, no hardware.

Used by the tests and for developing the control path without a headset
(spec: "Developing without hardware"). It also shows what a new device
profile looks like (design D2, task 6.2).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from ..intents import EndEffectorIntent, Intent, JointIntent
from ..registry import register_device

IDENTITY_QUAT = (0.0, 0.0, 0.0, 1.0)


class SimulatedSource:
    """Plays back a list of intents, one per `read()`. A None entry means
    'no usable sample'. After the script ends, `read()` returns None and
    `connected` becomes False (like a headset that went away)."""

    def __init__(self, script: Iterable[Intent | None], has_clutch: bool = True):
        self.has_clutch = has_clutch
        self._script = deque(script)
        self._started = False

    @property
    def connected(self) -> bool:
        return self._started and bool(self._script)

    def start(self) -> None:
        self._started = True

    def read(self) -> Intent | None:
        return self._script.popleft() if self._script else None

    def close(self) -> None:
        self._started = False


def end_effector_line(origin, direction, steps: int, step_m: float = 0.002, *, orientation=IDENTITY_QUAT,
                      gripper: float = 0.0, engaged: bool = True) -> list[EndEffectorIntent]:
    """Straight-line hand motion from `origin` along `direction`."""
    ox, oy, oz = origin
    dx, dy, dz = direction
    return [
        EndEffectorIntent((ox + dx * step_m * i, oy + dy * step_m * i, oz + dz * step_m * i),
                          orientation, gripper, engaged)
        for i in range(1, steps + 1)
    ]


def joint_ramp(joint: str, start_deg: float, end_deg: float, steps: int, gripper: float = 0.0) -> list[JointIntent]:
    return [
        JointIntent({joint: start_deg + (end_deg - start_deg) * i / steps}, gripper, engaged=True)
        for i in range(1, steps + 1)
    ]


# Default scripts per hand, so left/right selection can be tested: the right
# hand moves sideways one way, the left hand the other way.
_DIRECTIONS = {"right": (0.0, 1.0, 0.0), "left": (0.0, -1.0, 0.0)}


@dataclass
class SimulatedDevice:
    name: str = "simulated"
    kind: str = "end_effector"        # options["kind"] = "joint" switches the script
    initial_state: str = "running"

    def create_source(self, options: Mapping[str, Any]) -> SimulatedSource:
        hand = options.get("hand", "right")
        if "scripts" in options:  # {"left": [...], "right": [...]}
            return SimulatedSource(options["scripts"][hand])
        kind = options.get("kind", "end_effector")
        steps = int(options.get("steps", 20))
        if kind == "joint":
            sign = 1.0 if hand == "right" else -1.0
            return SimulatedSource(joint_ramp("shoulder_pan", 0.0, sign * 20.0, steps), has_clutch=False)
        origin = tuple(options.get("origin", (0.2, 0.0, 0.1)))
        return SimulatedSource(end_effector_line(origin, _DIRECTIONS[hand], steps))


register_device(SimulatedDevice())
