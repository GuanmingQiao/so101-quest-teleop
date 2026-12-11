"""The workspace folder: default, chosen and missing."""
from pathlib import Path

from teleop_connector import preflight
from teleop_connector.config import Config
from teleop_connector.paths import seeed_project, workspace
from teleop_connector.sinks import SeeedUdpSink

OK = dict(tcp_listening=lambda p: True, udp_free=lambda h, p: False, importable=lambda m: True)


def seeed_problems(env, **sink_options):
    config = Config(device="quest_controller", sink_options=sink_options)
    problems = preflight.check(config, env={"XR_RUNTIME_JSON": __file__, **env}, **OK)
    return [p for p in problems if "Seeed project not found" in p]


def make_project(root: Path) -> Path:
    scripts = root / "rebot-arm-dli-isaacsim" / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "so101_protocol.py").write_text("MARKER = 'chosen'\n")
    return scripts


def test_default_is_the_home_folder():
    assert workspace({}) == Path.home()
    assert workspace({"SO101_WORKSPACE": ""}) == Path.home()
    assert seeed_project({}) == Path.home() / "rebot-arm-dli-isaacsim"


def test_chosen_folder_is_used(tmp_path):
    env = {"SO101_WORKSPACE": str(tmp_path)}
    assert seeed_project(env) == tmp_path / "rebot-arm-dli-isaacsim"
    make_project(tmp_path)
    assert seeed_problems(env) == []


def test_tilde_is_expanded():
    assert workspace({"SO101_WORKSPACE": "~/work"}) == Path.home() / "work"


def test_missing_project_names_the_folder_searched(tmp_path):
    problems = seeed_problems({"SO101_WORKSPACE": str(tmp_path)})
    assert len(problems) == 1 and str(tmp_path / "rebot-arm-dli-isaacsim") in problems[0]


def test_scripts_dir_overrides_the_workspace(tmp_path):
    scripts = make_project(tmp_path)
    assert seeed_problems({"SO101_WORKSPACE": "/nonexistent"}, scripts_dir=str(scripts)) == []


def test_sink_loads_the_protocol_from_the_workspace(tmp_path, monkeypatch):
    make_project(tmp_path)
    monkeypatch.setenv("SO101_WORKSPACE", str(tmp_path))
    sink = SeeedUdpSink(port=1)
    assert sink.protocol.MARKER == "chosen"
    sink.close()
