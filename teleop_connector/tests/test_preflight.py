"""Every missing prerequisite is named, and nothing is started or sent."""
import pytest

from helpers import SCENES, calibration, machine, probes
from teleop_connector import main as main_module
from teleop_connector import preflight

VIALS = SCENES.scene("seeed-vials")
STACK = SCENES.scene("so101-stack")
PAD = SCENES.input("xr_controller")
LEADER = SCENES.input("so101_leader")


def has(problems, text):
    return any(text in p for p in problems)


@pytest.fixture
def paths(tmp_path):
    return machine(tmp_path)


def connector(paths, input_=PAD, env=None, leader=None, **changes):
    """The connector's own check: CloudXR running and the simulator listening."""
    running = {"tcp_listening": lambda p: True, "udp_free": lambda h, p: False}
    return preflight.check(VIALS, input_, leader=leader, paths=paths,
                           env={"XR_RUNTIME_JSON": __file__} if env is None else env,
                           probes=probes(**{**running, **changes}))


def session(paths, scene=VIALS, input_=PAD, view="headset", env=None, record=False, leader=None, robot_options=None,
            **changes):
    return preflight.check_session(scene, input_, view, record=record, leader=leader, paths=paths,
                                   robot_options=robot_options, env={} if env is None else env,
                                   probes=probes(**changes))


def test_all_present_gives_no_problems(paths):
    assert connector(paths) == []
    assert session(paths) == []
    assert session(paths, view="desktop") == []
    assert session(paths, scene=STACK, record=True) == []


def test_the_connector_names_what_is_missing(paths):
    assert has(connector(paths, tcp_listening=lambda p: False), "CloudXR is not running")
    assert has(connector(paths, env={}), "cloudxr.env")
    assert has(connector(paths, udp_free=lambda h, p: True), "not listening on UDP 5015")
    assert has(connector(paths, importable=lambda m: m != "isaaccapture"), "'isaaccapture'")
    assert has(connector(paths, importable=lambda m: m != "placo"), "'placo'")
    (paths.seeed / "scripts" / "so101_protocol.py").unlink()
    assert has(connector(paths), "Seeed project not found")


def test_headset_session_names_what_is_missing(paths):
    assert has(session(paths, headsets=lambda: []), "headset not found over USB")
    assert has(session(paths, headsets=lambda: [("x", "unauthorized")]), "unauthorized")
    assert has(session(paths, which=lambda n: None), "coturn")
    assert has(session(paths, tcp_listening=lambda p: True), "CloudXR is already running")
    assert has(session(paths, udp_free=lambda h, p: False), "UDP 5015 is already taken")
    (paths.cloudxr / "run" / "eula_accepted").unlink()
    assert has(session(paths), "CloudXR licence")
    (paths.seeed / "scenes" / "so101_vials_sorting_vr.usd").unlink()
    assert has(session(paths), "so101_vials_sorting_vr.usd")
    assert not has(session(paths, view="desktop"), "so101_vials_sorting_vr.usd")


def test_a_seeed_session_does_not_need_isaac_lab(paths):
    paths.isaaclab_python.unlink()
    assert session(paths) == []
    assert has(session(paths, scene=STACK), "Isaac Lab is not installed")


def test_isaac_lab_licence_is_asked_for_not_accepted_for_you(paths):
    next(paths.isaaclab.rglob("EULA_ACCEPTED")).unlink()
    assert has(session(paths, scene=STACK), "Isaac Sim's licence")
    assert session(paths, scene=STACK, env={"OMNI_KIT_ACCEPT_EULA": "YES"}) == []


def test_leader_arm_needs_calibration_plugin_and_port_but_no_headset_on_screen(paths, tmp_path):
    env = {"HF_LEROBOT_CALIBRATION": str(tmp_path / "cal")}
    assert has(session(paths, input_=LEADER, view="desktop", env=env), "lerobot-calibrate")
    calibration(tmp_path / "cal")
    assert session(paths, input_=LEADER, view="desktop", env=env, headsets=lambda: []) == []
    assert has(session(paths, input_=LEADER, view="desktop", env=env, serial_ports=lambda: []), "no serial port")
    assert has(session(paths, input_=LEADER, view="desktop", env=env, serial_ports=lambda: ["/a", "/b"]), "--port")
    assert has(session(paths, input_=LEADER, view="desktop", env=env, port_usable=lambda p: False), "dialout")
    assert has(session(paths, input_=LEADER, view="desktop", env=env, leader={"port": "/dev/nope"},
                       port_exists=lambda p: False), "/dev/nope")
    paths.leader_plugin.unlink()
    assert has(session(paths, input_=LEADER, view="desktop", env=env), "build_so101_plugin.sh")


def test_less_common_prerequisites_are_named_too(paths):
    assert has(session(paths, which=lambda n: None), "adb is not installed")
    assert has(session(paths, importable=lambda m: m != "lerobot"), "'lerobot'")
    assert has(session(paths, robot_options={"urdf": "/nope.urdf"}), "SO-101 model file missing")
    paths.lerobot_python.unlink()
    assert has(session(paths, scene=STACK, record=True), "LeRobot environment")
    (paths.seeed / "scripts" / "so101_protocol.py").unlink()
    assert has(session(paths, scene=STACK, record=True), "joint units")
    assert session(paths, scene=STACK) == []                     # only recording needs those two


def test_all_problems_reported_together(paths):
    problems = session(paths, headsets=lambda: [], which=lambda n: None, importable=lambda m: False,
                       tcp_listening=lambda p: True, udp_free=lambda h, p: False)
    assert len(problems) >= 5


def test_nothing_is_constructed_or_sent_when_a_prerequisite_is_missing(capsys):
    built = []
    code = main_module.main([], sink_factory=lambda **kw: built.append(kw),
                            check=lambda *a, **kw: ["CloudXR is not running"])
    assert code == 2 and built == []
    assert "CloudXR is not running" in capsys.readouterr().err


@pytest.mark.parametrize("argv, text", [
    (["--scene", "nope"], "available"),
    (["--input", "gamepad"], "available"),
    (["--scene", "so101-stack"], "needs no connector"),
    (["--scene", "seeed-vials", "--input", "nope"], "xr_controller"),
])
def test_the_connector_refuses_unknown_names(argv, text, capsys):
    assert main_module.main(argv, sink_factory=lambda **kw: pytest.fail("sent")) == 2
    assert text in capsys.readouterr().err
