"""Leader arm input, with recorded-style joint samples and no arm."""
import math

import pytest

from helpers import calibration
from teleop_connector.devices.so101_leader import (JOINTS, CalibrationError, GripperEnds, LeaderSource,
                                                   find_calibration, gripper_ends, to_intent)
from teleop_connector.loop import Controller
from teleop_connector.session import Session
from teleop_connector.sinks import RecordingSink

ENDS = GripperEnds(closed=-1.0, open=1.0)


def sample(**changes):
    return {**{j: 0.0 for j in JOINTS}, **changes}


class Reader:
    def __init__(self, *samples):
        self.samples = list(samples)

    def start(self):
        pass

    def read(self):
        return self.samples.pop(0) if len(self.samples) > 1 else self.samples[0]

    def close(self):
        pass


def test_the_only_calibration_is_used_and_either_lerobot_folder_counts(tmp_path):
    env = {"HF_LEROBOT_CALIBRATION": str(tmp_path)}
    with pytest.raises(CalibrationError, match="lerobot-calibrate"):
        find_calibration(env=env)
    file = calibration(tmp_path)                     # the Seeed fork's folder, so_leader
    assert find_calibration(env=env) == file
    assert find_calibration(leader_id="so101_leader", env=env) == file
    with pytest.raises(CalibrationError, match="'other'"):
        find_calibration(leader_id="other", env=env)
    calibration(tmp_path, name="second")
    with pytest.raises(CalibrationError, match="--leader-id"):
        find_calibration(env=env)
    assert find_calibration(path=file, env=env) == file
    with pytest.raises(CalibrationError, match="not found"):
        find_calibration(path=tmp_path / "no.json", env=env)


def test_gripper_ends_come_from_the_calibrated_range(tmp_path):
    ends = gripper_ends(calibration(tmp_path, low=2000, high=3024))     # 1024 ticks = a quarter turn
    assert ends.open == pytest.approx(math.pi / 4) and ends.closed == pytest.approx(-math.pi / 4)
    assert ends.closedness(ends.closed) == 1.0 and ends.closedness(ends.open) == 0.0
    assert ends.closedness(0.0) == pytest.approx(0.5)
    assert ends.closedness(-9) == 1.0 and ends.closedness(9) == 0.0
    broken = tmp_path / "broken.json"
    broken.write_text("{}")
    with pytest.raises(CalibrationError):
        gripper_ends(broken)


def test_angles_become_degrees_and_closedness():
    intent = to_intent(sample(shoulder_pan=math.pi / 2, elbow_flex=-math.pi / 4, gripper=-1.0), ENDS)
    assert intent.joints_deg["shoulder_pan"] == pytest.approx(90.0)
    assert intent.joints_deg["elbow_flex"] == pytest.approx(-45.0)
    assert "gripper" not in intent.joints_deg and intent.gripper == 1.0
    assert to_intent(sample(wrist_roll=float("nan")), ENDS) is None
    assert to_intent({"shoulder_pan": 0.0}, ENDS) is None


def test_no_data_from_the_plugin_is_no_sample():
    source = LeaderSource(ENDS, reader=Reader(None))
    source.start()
    assert source.read() is None


def test_unplugging_holds_pauses_and_needs_a_new_start(control):
    plugged, reader = [True], Reader(sample(shoulder_pan=0.3))
    source = LeaderSource(ENDS, port="/dev/leader", reader=reader,
                          port_exists=lambda p: plugged[0])
    source.start()
    session, sink, now = Session("running", report=lambda m: None), RecordingSink(), [0.0]
    controller = Controller(source, control, sink, session=session, report=lambda m: None, grace_s=1.0,
                            clock=lambda: now[0])

    def run(ticks):
        for _ in range(ticks):
            controller.tick()
            now[0] += 1 / 60 + 1e-9

    run(10)
    held = sink.sent[-1]
    assert held != control.home
    plugged[0] = False                  # the plugin goes on publishing the last values
    run(90)
    assert session.state == "paused" and sink.sent[-1] == held
    plugged[0], reader.samples = True, [sample(shoulder_pan=-0.3)]
    run(30)
    assert sink.sent[-1] == held        # back, but not started again
    session.start()
    run(30)
    assert sink.sent[-1] != held
