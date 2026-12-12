"""Prerequisite checks. Each missing item is named; nothing is started or sent while something is missing.

`check` is the connector's own check, made just before it starts sending. `check_session` is the
launcher's check, made before it starts any process.
"""
from __future__ import annotations

import glob
import importlib.util
import os
import shutil
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from .catalog import Input, Scene
from .paths import WORKSPACE_VAR, Paths, locate

CLOUDXR_PORTS = (48322, 49100)


def _importable(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _tcp_listening(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def udp_port_free(host: str, port: int) -> bool:
    """True when nobody is bound to the port (so the simulator is not listening)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.bind((host, port))
        except OSError:
            return False
        return True


def serial_ports() -> list[str]:
    """Stable names first: /dev/ttyACM numbers change on replug."""
    return sorted(glob.glob("/dev/serial/by-id/*")) or sorted(glob.glob("/dev/ttyACM*") + glob.glob("/dev/ttyUSB*"))


def adb_devices() -> list[tuple[str, str]]:
    """(serial, state) of the devices adb sees."""
    try:
        out = subprocess.run(["adb", "devices"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [tuple(line.split("\t", 1)) for line in out.splitlines()[1:] if "\t" in line]


@dataclass(frozen=True)
class Probes:
    """How the machine is asked. Tests replace these."""

    tcp_listening: Callable[[int], bool] = _tcp_listening
    udp_free: Callable[[str, int], bool] = udp_port_free
    importable: Callable[[str], bool] = _importable
    which: Callable[[str], str | None] = shutil.which
    serial_ports: Callable[[], list[str]] = serial_ports
    headsets: Callable[[], list[tuple[str, str]]] = adb_devices
    port_exists: Callable[[str], bool] = os.path.exists
    port_usable: Callable[[str], bool] = lambda port: os.access(port, os.R_OK | os.W_OK)


def resolve_port(port: str | None, probes: Probes) -> tuple[str | None, str | None]:
    """(serial port to use, problem)."""
    if port:
        if not probes.port_exists(port):
            return None, f"serial port {port} does not exist: plug in the leader arm"
    else:
        found = probes.serial_ports()
        if not found:
            return None, "no serial port found: plug in the leader arm and its power"
        if len(found) > 1:
            return None, f"several serial ports ({', '.join(found)}): choose the leader arm with --port"
        port = found[0]
    if not probes.port_usable(port):
        return port, (f"no permission to open {port}: run `sudo usermod -aG dialout $USER`, "
                      "then log out and in again")
    return port, None


def _calibration_problem(leader: Mapping, env) -> str | None:
    from .devices.so101_leader import CalibrationError, find_calibration, gripper_ends

    try:
        gripper_ends(find_calibration(leader.get("calibration"), leader.get("leader_id"), env))
    except CalibrationError as exc:
        return str(exc)
    return None


def _file_problems(scene: Scene, needs, paths: Paths) -> list[str]:
    problems = []
    for need in needs:
        file = Path(paths.expand(need))
        if file.exists():
            continue
        if need.startswith("{seeed}"):
            problems.append(f"Seeed project not found: {file} is missing (clone rebot-arm-dli-isaacsim there, "
                            f"apply the patches, or set {WORKSPACE_VAR} to the folder that holds it)")
        else:
            hint = f" ({scene.setup})" if scene.setup and need.startswith("{repo}") else ""
            problems.append(f"missing: {file}{hint}")
    return problems


def _robot_problems(scene: Scene, robot_options: Mapping, probes: Probes) -> list[str]:
    if scene.robot != "so101":
        return []
    from .paths import PROJECT_ROOT
    from .robots.so101 import So101Settings

    urdf = Path(str(robot_options.get("urdf", So101Settings().urdf))).expanduser()
    if not urdf.is_absolute():
        urdf = PROJECT_ROOT / urdf
    problems = [] if urdf.is_file() else [f"SO-101 model file missing: {urdf}"]
    for module, hint in (("placo", "install the LeRobot 'kinematics' extra"), ("lerobot", "install LeRobot")):
        if not probes.importable(module):
            problems.append(f"Python package '{module}' is not installed ({hint})")
    return problems


def check(scene: Scene, input_: Input, *, leader: Mapping | None = None, robot_options: Mapping | None = None,
          paths: Paths | None = None, env: Mapping[str, str] | None = None, probes: Probes = Probes()) -> list[str]:
    """What the connector needs right now: files, packages, a running CloudXR and a listening simulator."""
    env = os.environ if env is None else env
    paths = paths or locate(env)
    leader = leader or {}
    robot_options = scene.robot_options if robot_options is None else robot_options
    problems = _file_problems(scene, scene.needs, paths) + _robot_problems(scene, robot_options, probes)

    if input_.name == "so101_leader":
        problem = _calibration_problem(leader, env)
        if problem:
            problems.append(problem)
        if leader.get("port") and not probes.port_exists(leader["port"]):
            problems.append(f"serial port {leader['port']} does not exist: plug in the leader arm")

    if input_.needs_cloudxr:
        if not probes.importable("isaaccapture"):
            problems.append("Python package 'isaaccapture' is not installed (see SETUP.md, connector environment)")
        runtime = env.get("XR_RUNTIME_JSON")
        if not runtime or not Path(runtime).is_file():
            problems.append("CloudXR environment is not loaded: `teleop run` loads it, or run "
                            "`source ~/.cloudxr/run/cloudxr.env` after starting CloudXR")
        if not all(probes.tcp_listening(port) for port in CLOUDXR_PORTS):
            problems.append("CloudXR is not running: `teleop run` starts it")

    host, port = scene.endpoint.get("host", "127.0.0.1"), int(scene.endpoint["port"])
    if probes.udp_free(host, port):
        problems.append(f"the simulator is not listening on UDP {port}: start the scene first (`teleop run` does)")
    return problems


def check_session(scene: Scene, input_: Input, view: str, *, record: bool = False, link: str = "usb",
                  leader: Mapping | None = None, robot_options: Mapping | None = None, paths: Paths | None = None,
                  env: Mapping[str, str] | None = None, probes: Probes = Probes()) -> list[str]:
    """What has to be in place before the launcher starts anything."""
    env = os.environ if env is None else env
    paths = paths or locate(env)
    leader = leader or {}
    problems: list[str] = []
    headset = input_.needs_headset or view == "headset"
    cloudxr = input_.needs_cloudxr or view == "headset"

    if scene.runtime == "external":
        robot_options = scene.robot_options if robot_options is None else robot_options
        needs = tuple(scene.needs) + tuple(scene.views.get(view, {}).get("needs", ()))
        problems += _file_problems(scene, needs, paths) + _robot_problems(scene, robot_options, probes)
        python = paths.connector_python
        if input_.needs_cloudxr and not probes.importable("isaaccapture"):
            problems.append("Python package 'isaaccapture' is not installed (see SETUP.md, connector environment)")
        host, port = scene.endpoint.get("host", "127.0.0.1"), int(scene.endpoint["port"])
        if not probes.udp_free(host, port):
            problems.append(f"UDP {port} is already taken: close the scene program that is still running")
    else:
        python = paths.isaaclab_python
        if not python.is_file():
            problems.append(f"Isaac Lab is not installed: {python} is missing (see SETUP.md, Isaac Lab)")
        elif env.get("OMNI_KIT_ACCEPT_EULA", "").lower() not in ("y", "yes", "1"):
            marker = paths.isaaclab / ".venv" / "lib"
            if not list(marker.glob("python*/site-packages/isaacsim/kit/EULA_ACCEPTED")):
                problems.append("Isaac Sim's licence is not accepted for Isaac Lab yet: run "
                                f"`{python} -c 'import isaacsim'` once and answer the question")
        if record:
            if not paths.lerobot_python.is_file():
                problems.append(f"LeRobot environment for conversion is missing: {paths.lerobot_python}")
            if not (paths.seeed / "scripts" / "so101_protocol.py").is_file():
                problems.append("the converter takes its joint units from the Seeed project, which is missing: "
                                f"{paths.seeed}")

    if input_.plugin:
        if not paths.leader_plugin.is_file():
            problems.append(f"leader arm plugin is not built: run tools/build_so101_plugin.sh ({paths.leader_plugin})")
    if input_.needs_port:
        problem = _calibration_problem(leader, env)
        if problem:
            problems.append(problem)
        _, problem = resolve_port(leader.get("port"), probes)
        if problem:
            problems.append(problem)

    if cloudxr:
        if python.is_file() or scene.runtime == "external":
            if not (paths.cloudxr / "run" / "eula_accepted").is_file():
                problems.append("NVIDIA's CloudXR licence is not accepted yet: run "
                                f"`{python} -m isaaccapture.cloudxr.service start --accept-eula` once, then "
                                f"`{python} -m isaaccapture.cloudxr.service stop`")
        if any(probes.tcp_listening(port) for port in CLOUDXR_PORTS):
            problems.append("CloudXR is already running: stop it with "
                            f"`{python} -m isaaccapture.cloudxr.service stop`")

    if headset and link == "usb":
        if not probes.which("adb"):
            problems.append("adb is not installed: sudo apt install adb")
        else:
            states = [state for _, state in probes.headsets()]
            if "device" not in states:
                problems.append("headset not found over USB"
                                + (f" (adb reports: {', '.join(states)})" if states else "")
                                + ": plug in the cable, wake the headset and allow USB debugging")
        if not probes.which("turnserver"):
            problems.append("coturn is not installed: sudo apt install coturn")
    return problems
