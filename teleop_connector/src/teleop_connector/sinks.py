"""Transports: how commands reach a scene host. Each registers under a name scene files use."""
from __future__ import annotations

import importlib.util
import math
import socket
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from .intents import ArmCommand
from .paths import seeed_project
from .registry import register_transport

SEEED_JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")


@dataclass
class RecordingSink:
    """Keeps every command sent, for tests."""

    sent: list[ArmCommand] = field(default_factory=list)
    engaged_flags: list[bool] = field(default_factory=list)
    closed: bool = False

    def send(self, command: ArmCommand, *, engaged: bool = False) -> None:
        self.sent.append(command)
        self.engaged_flags.append(engaged)

    def close(self) -> None:
        self.closed = True


def load_protocol(scripts_dir: str | Path | None = None):
    """Import Seeed's `so101_protocol.py` from the checkout (design D7).

    Without `scripts_dir`, the checkout in the workspace folder is used (see `paths`).
    """
    scripts = Path(scripts_dir).expanduser() if scripts_dir else seeed_project() / "scripts"
    path = scripts / "so101_protocol.py"
    if not path.is_file():
        raise FileNotFoundError(f"Seeed protocol file not found: {path}")
    spec = importlib.util.spec_from_file_location("so101_protocol", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["so101_protocol"] = module
    spec.loader.exec_module(module)
    return module


class SeeedUdpSink:
    """Sends each command as one Seeed UDP datagram (JSON), always, including while holding.

    Encoding, unit conversion and ranges all come from Seeed's own `so101_protocol.py`,
    so the connector cannot drift from the simulator. `leader_positions` is what the
    recorder stores as the dataset action.
    """

    SOURCE = "so101_connector"

    def __init__(self, host: str = "127.0.0.1", port: int = 5015, scripts_dir: str | Path | None = None,
                 clock=time.time):
        self.protocol = load_protocol(scripts_dir)
        self.address = (host, int(port))
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sequence = 0
        self._clock = clock

    def payload(self, command: ArmCommand) -> dict:
        p = self.protocol
        values = command.as_dict()
        if set(values) != set(SEEED_JOINTS):
            raise ValueError(f"the Seeed protocol carries SO-101 joints only, got: {', '.join(command.names)}")
        action = {f"{joint}.pos": p.rad_to_raw(joint, math.radians(values[joint])) for joint in SEEED_JOINTS}
        self._sequence += 1
        payload = p.leader_action_to_payload(action, sequence=self._sequence, timestamp=self._clock())
        payload["source"] = self.SOURCE
        return payload

    def send(self, command: ArmCommand, *, engaged: bool = False) -> None:
        self._socket.sendto(self.protocol.encode_payload(self.payload(command)), self.address)

    def close(self) -> None:
        self._socket.close()


register_transport("seeed-so101", SeeedUdpSink)
