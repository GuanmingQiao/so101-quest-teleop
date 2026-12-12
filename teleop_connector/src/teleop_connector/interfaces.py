"""The extension points: input source, device profile, robot profile and sink (transport). Plain protocols, no base-class machinery."""
from __future__ import annotations

from typing import Any, Mapping, Protocol, runtime_checkable

from .intents import ArmCommand, Intent


@runtime_checkable
class InputSource(Protocol):
    """Produces intents. `read()` returns the newest intent, or None when
    there is no usable sample (untracked, not connected, nothing new).

    has_clutch: the operator holds something to move the arm. Without one (a leader arm), the
    arm follows whenever the session runs, and losing the input for long pauses the session."""

    has_clutch: bool

    @property
    def connected(self) -> bool: ...

    def start(self) -> None: ...

    def read(self) -> Intent | None: ...

    def close(self) -> None: ...


@runtime_checkable
class DeviceProfile(Protocol):
    """Builds an input source for one kind of device from its options.

    kind: the intent it produces, "end_effector" or "joint".
    initial_state: session state it starts in (see `session`).
    `options` always contains `hand` ("left" or "right") and `session`; the program also adds
    `home_pose` (4x4) and `anchor_pose` (callable returning 4x4) from the robot."""

    name: str
    kind: str
    initial_state: str

    def create_source(self, options: Mapping[str, Any]) -> InputSource: ...


@runtime_checkable
class RobotControl(Protocol):
    """Turns intents into joint commands. Holds the last command."""

    def step(self, intent: Intent) -> ArmCommand: ...

    def hold(self) -> ArmCommand: ...

    def reset(self, wait_for_release: bool = True) -> ArmCommand:
        """Start going home. With a clutch, ignore input until it has been released."""

    @property
    def home(self) -> ArmCommand: ...

    def home_matrix(self) -> Any:
        """4x4 pose of the end effector at home, in the robot base frame."""

    def measured_matrix(self) -> Any:
        """4x4 pose of the end effector at the last command that was sent."""

    def anchor_matrix(self) -> Any:
        """The pose a released clutch should re-anchor to: `measured_matrix` with any
        orientation compensation the robot applies taken out again."""


@runtime_checkable
class RobotProfile(Protocol):
    """accepts: the intent kinds this robot can be driven by."""

    name: str
    accepts: tuple[str, ...]

    def create_control(self, options: Mapping[str, Any]) -> RobotControl: ...


@runtime_checkable
class Sink(Protocol):
    """The transport: sends commands to the scene host."""

    def send(self, command: ArmCommand, *, engaged: bool = False) -> None: ...

    def close(self) -> None: ...
