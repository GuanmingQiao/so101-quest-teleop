"""Prerequisite checks (task 4.4). Each missing item is named; nothing is sent."""
from __future__ import annotations

import importlib.util
import os
import socket
from pathlib import Path

from .config import Config, ConfigError, resolve
from .paths import WORKSPACE_VAR, seeed_project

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


def _udp_port_free(host: str, port: int) -> bool:
    """True when nobody is bound to the port (so the simulator is not listening)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.bind((host, port))
        except OSError:
            return False
        return True


def check(config: Config, *, env=None, tcp_listening=_tcp_listening, udp_free=_udp_port_free,
          importable=_importable) -> list[str]:
    """Return a list of problems, empty when the connector can start."""
    env = os.environ if env is None else env
    problems: list[str] = []
    try:
        resolve(config)
    except ConfigError as exc:
        return [f"configuration: {exc}"]

    sink = config.sink_options
    override = sink.get("scripts_dir")
    scripts = Path(str(override)).expanduser() if override else seeed_project(env) / "scripts"
    if not (scripts / "so101_protocol.py").is_file():
        problems.append(f"Seeed project not found: {scripts / 'so101_protocol.py'} is missing "
                        f"(clone rebot-arm-dli-isaacsim there, or set {WORKSPACE_VAR} to the folder that holds it)")

    if config.robot == "so101":
        from .robots.so101 import So101Settings

        urdf = Path(config.robot_options.get("urdf", So101Settings().urdf))
        if not urdf.is_file():
            problems.append(f"SO-101 model file missing: {urdf}")
        for module, hint in (("placo", "uv pip install the LeRobot 'kinematics' extra"), ("lerobot", "install LeRobot")):
            if not importable(module):
                problems.append(f"Python package '{module}' is not installed ({hint})")

    if config.device == "quest_controller":
        if not importable("isaaccapture"):
            problems.append("Python package 'isaaccapture' is not installed (install isaaccapture[cloudxr,retargeters-lite]~=1.8.0)")
        runtime = env.get("XR_RUNTIME_JSON")
        if not runtime or not Path(runtime).is_file():
            problems.append("CloudXR environment is not loaded: run `source ~/.cloudxr/run/cloudxr.env` first "
                            "(start_connector.sh does this) after starting CloudXR")
        for port in CLOUDXR_PORTS:
            if not tcp_listening(port):
                problems.append(f"CloudXR is not running (nothing listening on TCP {port}): start it with "
                                "`python -m isaaccapture.cloudxr.service start --accept-eula --setup-oob --usb-local`")
                break

    if sink.get("check_simulator", True) and udp_free(str(sink.get("host", "127.0.0.1")), int(sink.get("port", 5015))):
        problems.append(f"Isaac Sim is not listening on UDP {sink.get('port', 5015)}: start it with "
                        "`./run_so101.sh --no-start-bridge --single-viewport --realtime-renderer`")
    return problems
