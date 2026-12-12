"""Task 4.2: a test decodes the sink's datagrams with Seeed's own decoder: all fields, rising sequence."""
import math
import socket
from pathlib import Path

import pytest

from teleop_connector.intents import ArmCommand
from teleop_connector.paths import seeed_project
from teleop_connector.robots.so101 import ALL_JOINTS
from teleop_connector.sinks import SeeedUdpSink

pytestmark = pytest.mark.skipif(not (seeed_project() / "scripts/so101_protocol.py").exists(), reason="Seeed checkout not found")


def receiver():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    s.settimeout(2.0)
    return s, s.getsockname()[1]


def test_datagrams_decode_with_all_fields_and_rising_sequence():
    rx, port = receiver()
    sink = SeeedUdpSink(port=port, clock=lambda: 1234.5)
    commands = [ArmCommand((10.0 * i, -20.0, 30.0, 40.0, 5.0, 70.0 - i), ALL_JOINTS) for i in range(5)]
    for c in commands:
        sink.send(c)
    packets = [sink.protocol.decode_payload(rx.recvfrom(65535)[0]) for _ in commands]
    assert [p.sequence for p in packets] == [1, 2, 3, 4, 5]
    for p, c in zip(packets, commands):
        assert len(p.joint_positions) == 6 and len(p.leader_positions) == 6
        assert [math.degrees(v) for v in p.joint_positions] == pytest.approx(list(c.joints_deg), abs=1e-6)
        assert p.timestamp == 1234.5
        assert 0.0 <= p.gripper_position <= 1.0
    assert packets[0].gripper_position == pytest.approx(sink.protocol.jaw_openness(math.radians(70.0)))
    sink.close(); rx.close()


def test_payload_carries_source_and_leader_action_values():
    sink = SeeedUdpSink(port=1)
    payload = sink.payload(ArmCommand((0.0, 0.0, 0.0, 0.0, 0.0, 70.0), ALL_JOINTS))
    assert payload["source"] == "so101_connector"
    assert payload["leader_positions"] == pytest.approx([0.0, 0.0, 5.2631578947, 0.0, 0.0, 72.7272727], abs=1e-3)
    sink.close()


def test_missing_seeed_checkout_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError, match="so101_protocol.py"):
        SeeedUdpSink(scripts_dir=tmp_path)


def test_a_robot_with_other_joints_is_refused_by_the_seeed_transport():
    sink = SeeedUdpSink(port=1)
    with pytest.raises(ValueError, match="SO-101"):
        sink.send(ArmCommand((1.0, 2.0), ("a", "b")))
    sink.close()
