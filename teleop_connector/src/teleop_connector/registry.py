"""Plain dictionaries of device and robot profiles, looked up by name."""
from __future__ import annotations

from .interfaces import DeviceProfile, RobotProfile

DEVICES: dict[str, DeviceProfile] = {}
ROBOTS: dict[str, RobotProfile] = {}


def register_device(profile: DeviceProfile) -> DeviceProfile:
    DEVICES[profile.name] = profile
    return profile


def register_robot(profile: RobotProfile) -> RobotProfile:
    ROBOTS[profile.name] = profile
    return profile


def load_builtin_profiles() -> None:
    """Import the built-in profile modules, which register themselves.
    Imports are cheap: heavy libraries are loaded only when a source or
    control is created."""
    from .devices import quest, simulated  # noqa: F401
    from .robots import so101  # noqa: F401
