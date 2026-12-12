"""Plain dictionaries of device, robot and transport profiles, looked up by name.

Every module in `devices/` and `robots/` is imported, so adding one needs no list to be edited.
Imports must stay cheap: heavy libraries are loaded only when a source or control is created.
"""
from __future__ import annotations

import importlib
import pkgutil
from typing import Any, Callable

from .interfaces import DeviceProfile, RobotProfile

DEVICES: dict[str, DeviceProfile] = {}
ROBOTS: dict[str, RobotProfile] = {}
TRANSPORTS: dict[str, Callable[..., Any]] = {}     # name -> factory(host, port, **options) -> Sink


def register_device(profile: DeviceProfile) -> DeviceProfile:
    DEVICES[profile.name] = profile
    return profile


def register_robot(profile: RobotProfile) -> RobotProfile:
    ROBOTS[profile.name] = profile
    return profile


def register_transport(name: str, factory: Callable[..., Any]) -> None:
    TRANSPORTS[name] = factory


def load_builtin_profiles() -> None:
    from . import devices, robots, sinks  # noqa: F401  (sinks registers the transports)

    for package in (devices, robots):
        for module in pkgutil.iter_modules(package.__path__):
            importlib.import_module(f"{package.__name__}.{module.name}")
