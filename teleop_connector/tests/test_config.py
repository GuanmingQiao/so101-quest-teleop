"""The tuning file. What to run comes from the catalogue (test_catalog.py)."""
import pytest

from teleop_connector.config import ConfigError, config_from_dict, load_config
from teleop_connector.main import DEFAULT_CONFIG
from teleop_connector import registry
from teleop_connector.loop import Controller
from teleop_connector.session import Session
from teleop_connector.sinks import RecordingSink


def test_the_shipped_file_loads():
    config = load_config(DEFAULT_CONFIG)
    assert config.hand == "right" and config.loop_hz == 60.0
    assert config.robots["so101"]["tilt_scale"] == 2.0
    assert set(config.inputs) == {"xr_controller", "xr_hand"}


def test_unknown_key_and_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="unknown configuration keys"):
        config_from_dict({"hnd": "left"})
    p = tmp_path / "c.toml"
    p.write_text('hand = "left"\n')
    assert load_config(p).hand == "left"
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.toml")


def test_old_device_and_robot_keys_say_where_they_went():
    with pytest.raises(ConfigError, match="chosen with `teleop`"):
        config_from_dict({"device": "quest_controller", "robot": "so101"})


def test_bad_values_are_reported_together():
    with pytest.raises(ConfigError) as err:
        config_from_dict({"hand": "middle", "loop_hz": 0, "tracking_grace_s": -1})
    assert all(word in str(err.value) for word in ("middle", "loop_hz", "tracking_grace_s"))


@pytest.mark.parametrize("hand,sign", [("left", -1.0), ("right", 1.0)])
def test_hand_selection_changes_which_script_drives_the_arm(control, hand, sign):
    registry.load_builtin_profiles()
    source = registry.DEVICES["simulated"].create_source(
        {"hand": hand, "origin": (0.2, 0.0, 0.1), "steps": 5, "session": Session()})
    source.start()
    sink = RecordingSink()
    Controller(source, control, sink).run(5)
    y = [c.joints_deg[1] for c in sink.sent]  # LinearKinematics: joint 1 follows tip y
    assert y[-1] * sign > 0, f"{hand} hand should move toward {'+' if sign > 0 else '-'}y"
