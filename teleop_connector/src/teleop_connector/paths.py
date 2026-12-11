"""Where the software outside this repository lives.

``SO101_WORKSPACE`` names the folder that holds both ``rebot-arm-dli-isaacsim`` and
``rebot_lerobot`` (the Seeed recorder finds the second relative to the first).
Without it, that folder is the home folder.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

WORKSPACE_VAR = "SO101_WORKSPACE"


def workspace(env: Mapping[str, str] | None = None) -> Path:
    value = (os.environ if env is None else env).get(WORKSPACE_VAR)
    return Path(value).expanduser() if value else Path.home()


def seeed_project(env: Mapping[str, str] | None = None) -> Path:
    return workspace(env) / "rebot-arm-dli-isaacsim"
