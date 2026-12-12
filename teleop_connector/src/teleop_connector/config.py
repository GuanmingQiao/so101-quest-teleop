"""Tuning values (`config/connector.toml`). What to run comes from the catalogue (`catalog/`)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

HANDS = ("left", "right")


class ConfigError(Exception):
    """The configuration cannot be used. Raised before anything is sent."""


@dataclass
class Config:
    hand: str = "right"
    loop_hz: float = 60.0
    tracking_grace_s: float = 1.0    # input dropouts shorter than this need no re-squeeze or restart
    inputs: dict[str, dict[str, Any]] = field(default_factory=dict)    # options per input name
    robots: dict[str, dict[str, Any]] = field(default_factory=dict)    # options per robot name


def load_config(path: str | Path) -> Config:
    try:
        data = tomllib.loads(Path(path).read_text())
    except FileNotFoundError as exc:
        raise ConfigError(f"configuration file not found: {path}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"configuration file {path} is not valid TOML: {exc}") from exc
    return config_from_dict(data)


def config_from_dict(data: dict[str, Any]) -> Config:
    known = {"hand", "loop_hz", "tracking_grace_s", "inputs", "robots"}
    unknown = sorted(set(data) - known)
    if unknown:
        moved = " (`device` and `robot` are now chosen with `teleop`, see README.md)" if {"device", "robot"} & set(unknown) else ""
        raise ConfigError(f"unknown configuration keys: {', '.join(unknown)}; allowed: {', '.join(sorted(known))}{moved}")
    config = Config(**data)
    problems = []
    if config.hand not in HANDS:
        problems.append(f"unknown hand {config.hand!r}; use one of: {', '.join(HANDS)}")
    if config.loop_hz <= 0:
        problems.append("loop_hz must be positive")
    if config.tracking_grace_s < 0:
        problems.append("tracking_grace_s must not be negative")
    if problems:
        raise ConfigError("; ".join(problems))
    return config
