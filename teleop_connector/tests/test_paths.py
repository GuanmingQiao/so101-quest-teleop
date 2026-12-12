"""The workspace folder: default, chosen and missing."""
from pathlib import Path

from teleop_connector import catalog, preflight
from teleop_connector.paths import locate, seeed_project, workspace
from teleop_connector.sinks import SeeedUdpSink

SCENES = catalog.load()
PROBES = preflight.Probes(tcp_listening=lambda p: True, udp_free=lambda h, p: False, importable=lambda m: True)


def seeed_problems(env):
    problems = preflight.check(SCENES.scene("seeed-vials"), SCENES.input("xr_controller"),
                               env={"XR_RUNTIME_JSON": __file__, **env}, probes=PROBES)
    return [p for p in problems if "Seeed project not found" in p]


def make_project(root: Path) -> Path:
    project = root / "rebot-arm-dli-isaacsim"
    (project / "scripts").mkdir(parents=True)
    (project / "run_so101.sh").write_text("")
    (project / "scripts" / "so101_protocol.py").write_text("MARKER = 'chosen'\n")
    return project / "scripts"


def test_default_is_the_home_folder():
    assert workspace({}) == Path.home()
    assert workspace({"SO101_WORKSPACE": ""}) == Path.home()
    assert seeed_project({}) == Path.home() / "rebot-arm-dli-isaacsim"


def test_chosen_folder_is_used(tmp_path):
    env = {"SO101_WORKSPACE": str(tmp_path)}
    assert seeed_project(env) == tmp_path / "rebot-arm-dli-isaacsim"
    assert locate(env).isaaclab == tmp_path / "IsaacLab"
    make_project(tmp_path)
    assert seeed_problems(env) == []


def test_other_installs_can_be_pointed_at(tmp_path):
    paths = locate({"ISAACSIM_ROOT": str(tmp_path / "sim"), "ISAACLAB_ROOT": str(tmp_path / "lab")})
    assert paths.isaacsim == tmp_path / "sim" and paths.isaaclab == tmp_path / "lab"


def test_tilde_is_expanded():
    assert workspace({"SO101_WORKSPACE": "~/work"}) == Path.home() / "work"


def test_missing_project_names_the_folder_searched(tmp_path):
    problems = seeed_problems({"SO101_WORKSPACE": str(tmp_path)})
    assert problems and all(str(tmp_path / "rebot-arm-dli-isaacsim") in p for p in problems)


def test_sink_loads_the_protocol_from_the_workspace(tmp_path, monkeypatch):
    make_project(tmp_path)
    monkeypatch.setenv("SO101_WORKSPACE", str(tmp_path))
    sink = SeeedUdpSink(port=1)
    assert sink.protocol.MARKER == "chosen"
    sink.close()
