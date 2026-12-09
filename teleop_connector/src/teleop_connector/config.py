"""Configuration file loading and name lookup (design D2)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import registry
from .interfaces import DeviceProfile, RobotProfile

HANDS = ("left", "right")


class ConfigError(Exception):
    """The configuration cannot be used. Raised before anything is sent."""


@dataclass
class Config:
    device: str = "quest_controller"
    hand: str = "right"
    robot: str = "so101"
    device_options: dict[str, Any] = field(default_factory=dict)
    robot_options: dict[str, Any] = field(default_factory=dict)
    sink_options: dict[str, Any] = field(default_factory=dict)
    loop_hz: float = 60.0
    tracking_grace_s: float = 1.0    # tracking dropouts shorter than this need no re-squeeze


def load_config(path: str | Path) -> Config:
    try:
        data = tomllib.loads(Path(path).read_text())
    except FileNotFoundError as exc:
        raise ConfigError(f"configuration file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"configuration file {path} is not valid TOML: {exc}") from exc
    return config_from_dict(data)


def config_from_dict(data: dict[str, Any]) -> Config:
    known = {"device", "hand", "robot", "loop_hz", "tracking_grace_s", "device_options", "robot_options", "sink_options"}
    unknown = sorted(set(data) - known)
    if unknown:
        raise ConfigError(f"unknown configuration keys: {', '.join(unknown)}; allowed: {', '.join(sorted(known))}")
    return Config(**data)


def resolve(config: Config) -> tuple[DeviceProfile, RobotProfile, dict[str, Any]]:
    """Look up the device and robot by name and return them with the device
    options (including the selected hand). Raises ConfigError, listing the
    available names, when a name or the hand is unknown."""
    registry.load_builtin_profiles()
    problems = []
    if config.device not in registry.DEVICES:
        problems.append(f"unknown device {config.device!r}; available devices: {', '.join(sorted(registry.DEVICES)) or 'none'}")
    if config.robot not in registry.ROBOTS:
        problems.append(f"unknown robot {config.robot!r}; available robots: {', '.join(sorted(registry.ROBOTS)) or 'none'}")
    if config.hand not in HANDS:
        problems.append(f"unknown hand {config.hand!r}; use one of: {', '.join(HANDS)}")
    if config.loop_hz <= 0:
        problems.append("loop_hz must be positive")
    if config.tracking_grace_s < 0:
        problems.append("tracking_grace_s must not be negative")
    if problems:
        raise ConfigError("; ".join(problems))
    options = {**config.device_options, "hand": config.hand}
    return registry.DEVICES[config.device], registry.ROBOTS[config.robot], options
