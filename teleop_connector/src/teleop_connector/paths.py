"""Where the other programs are. They sit in the workspace folder, the home folder unless SO101_WORKSPACE is set."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

WORKSPACE_VAR = "SO101_WORKSPACE"
PROJECT_ROOT = Path(__file__).resolve().parents[2]      # teleop_connector/
REPO_ROOT = PROJECT_ROOT.parent


def workspace(env=None) -> Path:
    """The folder holding rebot_lerobot, rebot-arm-dli-isaacsim, IsaacLab and IsaacCapture."""
    env = os.environ if env is None else env
    value = env.get(WORKSPACE_VAR)
    return Path(value).expanduser() if value else Path.home()


def seeed_project(env=None) -> Path:
    return workspace(env) / "rebot-arm-dli-isaacsim"


@dataclass(frozen=True)
class Paths:
    repo: Path
    seeed: Path
    isaacsim: Path          # the standalone Isaac Sim, for external scenes
    isaaclab: Path
    isaaccapture: Path      # source checkout, for the leader plugin
    lerobot_python: Path    # converts Isaac Lab recordings
    cloudxr: Path

    def expand(self, text: str) -> str:
        """Fill the {repo}, {seeed} and {isaacsim} placeholders of scene files."""
        return text.format(repo=self.repo, seeed=self.seeed, isaacsim=self.isaacsim)

    @property
    def connector_python(self) -> Path:
        return self.repo / "teleop_connector" / ".venv" / "bin" / "python"

    @property
    def isaaclab_python(self) -> Path:
        return self.isaaclab / ".venv" / "bin" / "python"

    @property
    def leader_plugin(self) -> Path:
        return self.isaaccapture / "build" / "src" / "plugins" / "so101_leader" / "so101_leader_plugin"


def locate(env=None) -> Paths:
    env = os.environ if env is None else env
    base = workspace(env)

    def chosen(variable: str, default: Path) -> Path:
        return Path(env[variable]).expanduser() if env.get(variable) else default

    return Paths(
        repo=REPO_ROOT,
        seeed=base / "rebot-arm-dli-isaacsim",
        isaacsim=chosen("ISAACSIM_ROOT", Path.home() / "isaacsim"),
        isaaclab=chosen("ISAACLAB_ROOT", base / "IsaacLab"),
        isaaccapture=base / "IsaacCapture",
        lerobot_python=base / "rebot_lerobot" / ".venv" / "bin" / "python",
        cloudxr=Path.home() / ".cloudxr",
    )
