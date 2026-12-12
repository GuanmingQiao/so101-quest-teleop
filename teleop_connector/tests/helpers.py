"""A pretend machine for the prerequisite and launcher tests."""
import dataclasses
from pathlib import Path

from teleop_connector import catalog, preflight
from teleop_connector.paths import Paths

SCENES = catalog.load()
GOOD = preflight.Probes(
    tcp_listening=lambda p: False, udp_free=lambda h, p: True, importable=lambda m: True,
    which=lambda name: f"/usr/bin/{name}", serial_ports=lambda: ["/dev/serial/by-id/leader"],
    headsets=lambda: [("1WMHH0000", "device")], port_exists=lambda p: True, port_usable=lambda p: True)


def probes(**changes) -> preflight.Probes:
    return dataclasses.replace(GOOD, **changes)


def touch(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def machine(root: Path) -> Paths:
    """Folders with every file the launcher looks for."""
    paths = Paths(repo=root / "repo", seeed=root / "seeed", isaacsim=root / "isaacsim", isaaclab=root / "IsaacLab",
                  isaaccapture=root / "IsaacCapture", lerobot_python=root / "lerobot" / "python",
                  cloudxr=root / "cloudxr")
    for file in (paths.seeed / "run_so101.sh", paths.seeed / "scripts" / "so101_protocol.py",
                 paths.seeed / "scenes" / "so101_vials_sorting_vr.usd", paths.isaacsim / "python.sh",
                 paths.connector_python, paths.isaaclab_python, paths.leader_plugin, paths.lerobot_python,
                 paths.cloudxr / "run" / "eula_accepted",
                 paths.isaaclab / ".venv/lib/python3.12/site-packages/isaacsim/kit/EULA_ACCEPTED"):
        touch(file)
    return paths


def calibration(root: Path, name: str = "so101_leader", low: int = 2000, high: int = 3300) -> Path:
    import json

    joint = {"id": 1, "drive_mode": 0, "homing_offset": 0, "range_min": 0, "range_max": 4095}
    data = {j: dict(joint) for j in ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll")}
    data["gripper"] = {**joint, "range_min": low, "range_max": high}
    return touch(root / "teleoperators" / "so_leader" / f"{name}.json", json.dumps(data))
