"""The four extension points (design D2): input source, device profile,
robot profile and sink. Plain protocols, no base-class machinery."""
from __future__ import annotations

from typing import Any, Mapping, Protocol, runtime_checkable

from .intents import ArmCommand, Intent


@runtime_checkable
class InputSource(Protocol):
    """Produces intents. `read()` returns the newest intent, or None when
    there is no usable sample (untracked, not connected, nothing new)."""

    @property
    def connected(self) -> bool: ...

    def start(self) -> None: ...

    def read(self) -> Intent | None: ...

    def close(self) -> None: ...


@runtime_checkable
class DeviceProfile(Protocol):
    """Builds an input source for one kind of device from its options.
    `options` always contains `hand` ("left" or "right") when the device has hands."""

    name: str

    def create_source(self, options: Mapping[str, Any]) -> InputSource: ...


@runtime_checkable
class RobotControl(Protocol):
    """Turns intents into joint commands. Holds the last command."""

    def step(self, intent: Intent) -> ArmCommand: ...

    def hold(self) -> ArmCommand: ...

    def reset(self) -> ArmCommand: ...

    @property
    def home(self) -> ArmCommand: ...

    def home_matrix(self) -> Any:
        """4x4 pose of the end effector at home, in the robot base frame."""

    def measured_matrix(self) -> Any:
        """4x4 pose of the end effector at the last command that was sent."""


@runtime_checkable
class RobotProfile(Protocol):
    name: str

    def create_control(self, options: Mapping[str, Any]) -> RobotControl: ...


@runtime_checkable
class Sink(Protocol):
    def send(self, command: ArmCommand, *, engaged: bool = False) -> None: ...

    def close(self) -> None: ...
