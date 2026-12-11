"""Task 4.4: every missing prerequisite is named, and nothing is sent."""
from pathlib import Path

from teleop_connector import main as main_module
from teleop_connector.config import Config
from teleop_connector.paths import seeed_project
from teleop_connector.preflight import check

OK = dict(env={"XR_RUNTIME_JSON": __file__}, tcp_listening=lambda p: True, udp_free=lambda h, p: False, importable=lambda m: True)


def config(**kw):
    sink = {"check_simulator": True}
    sink["scripts_dir"] = str(seeed_project() / "scripts")
    return Config(device="quest_controller", sink_options=sink, **kw)


def has(problems, text):
    return any(text in p for p in problems)


def test_all_present_gives_no_problems():
    assert check(config(), **OK) == []


def test_each_missing_item_is_named():
    assert has(check(config(), **{**OK, "tcp_listening": lambda p: False}), "CloudXR is not running")
    assert has(check(config(), **{**OK, "env": {}}), "cloudxr.env")
    assert has(check(config(), **{**OK, "udp_free": lambda h, p: True}), "Isaac Sim is not listening on UDP 5015")
    assert has(check(config(), **{**OK, "importable": lambda m: m != "isaaccapture"}), "'isaaccapture'")
    assert has(check(config(), **{**OK, "importable": lambda m: m != "placo"}), "'placo'")
    bad = Config(device="quest_controller", sink_options={"scripts_dir": "/nonexistent"})
    assert has(check(bad, **OK), "Seeed project not found")
    assert has(check(config(robot_options={"urdf": "/nonexistent.urdf"}), **OK), "SO-101 model file missing")


def test_cloudxr_hint_is_the_usb_start_command():
    assert has(check(config(), **{**OK, "tcp_listening": lambda p: False}), "--setup-oob --usb-local")


def test_all_problems_reported_together_and_unknown_names_listed():
    problems = check(config(), env={}, tcp_listening=lambda p: False, udp_free=lambda h, p: True, importable=lambda m: False)
    assert len(problems) >= 6
    assert has(check(Config(device="nope"), **OK), "available devices")


def test_nothing_is_constructed_or_sent_when_a_prerequisite_is_missing(tmp_path, capsys):
    built = []
    cfg = tmp_path / "c.toml"
    cfg.write_text('device = "quest_controller"\n')
    code = main_module.main(["--config", str(cfg)], sink_factory=lambda **kw: built.append(kw),
                            check=lambda c: ["CloudXR is not running"])
    assert code == 2 and built == []
    assert "CloudXR is not running" in capsys.readouterr().err
