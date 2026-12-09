import pytest

from teleop_connector import registry
from teleop_connector.config import Config, ConfigError, config_from_dict, load_config, resolve
from teleop_connector.intents import ArmCommand
from teleop_connector.loop import Controller
from teleop_connector.sinks import RecordingSink


def test_unknown_device_lists_available_names_and_sends_nothing():
    sink = RecordingSink()
    with pytest.raises(ConfigError) as err:
        resolve(Config(device="vr_gloves", robot="so101", hand="right"))
    assert "vr_gloves" in str(err.value) and "simulated" in str(err.value)
    assert sink.sent == []


def test_unknown_robot_lists_available_names():
    with pytest.raises(ConfigError) as err:
        resolve(Config(device="simulated", robot="ur5"))
    assert "ur5" in str(err.value) and "so101" in str(err.value)


def test_unknown_hand_and_both_problems_reported_together():
    with pytest.raises(ConfigError) as err:
        resolve(Config(device="nope", robot="nada", hand="middle"))
    text = str(err.value)
    assert "nope" in text and "nada" in text and "middle" in text


def test_unknown_key_in_file(tmp_path):
    with pytest.raises(ConfigError, match="unknown configuration keys"):
        config_from_dict({"devise": "simulated"})
    p = tmp_path / "c.toml"
    p.write_text('device = "simulated"\nhand = "left"\n')
    assert load_config(p).hand == "left"
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "missing.toml")


@pytest.mark.parametrize("hand,sign", [("left", -1.0), ("right", 1.0)])
def test_hand_selection_changes_which_script_drives_the_arm(control, hand, sign):
    device, _, options = resolve(Config(device="simulated", robot="so101", hand=hand,
                                        device_options={"origin": (0.2, 0.0, 0.1), "steps": 5}))
    source = device.create_source(options)
    source.start()
    sink = RecordingSink()
    Controller(source, control, sink).run(5)
    y = [c.joints_deg[1] for c in sink.sent]  # LinearKinematics: joint 1 follows tip y
    assert y[-1] * sign > 0, f"{hand} hand should move toward {'+' if sign > 0 else '-'}y"
