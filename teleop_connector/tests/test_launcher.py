"""What the launcher starts, and how it runs and stops processes (stand-in processes)."""
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from helpers import SCENES, calibration, machine, probes
from teleop_connector import cli
from teleop_connector.launcher import (Options, Ready, Step, Supervisor, build_plan, convert_commands,
                                       read_cloudxr_env)

VIALS, STACK = SCENES.scene("seeed-vials"), SCENES.scene("so101-stack")
PAD, LEADER, SIM = (SCENES.input(n) for n in ("xr_controller", "so101_leader", "simulated"))


@pytest.fixture
def paths(tmp_path):
    return machine(tmp_path)


def names(steps):
    return [s.name for s in steps]


def argv(steps, name):
    return " ".join(next(s for s in steps if s.name == name).argv)


# ---- the plan ------------------------------------------------------------------------
def test_seeed_headset_session_over_the_cable(paths):
    steps = build_plan(VIALS, PAD, Options(view="headset"), paths)
    assert names(steps) == ["cloudxr", "simulator", "connector"]
    assert "--setup-oob --usb-local" in argv(steps, "cloudxr")
    assert "--accept-eula" not in argv(steps, "cloudxr")          # licences are the operator's to accept
    sim = next(s for s in steps if s.name == "simulator")
    assert sim.argv[0] == str(paths.seeed / "run_so101.sh") and "--xr" in sim.argv and sim.cwd == str(paths.seeed)
    assert sim.ready == Ready("udp", ("127.0.0.1", 5015)) and sim.cloudxr_env and sim.manual
    connector = next(s for s in steps if s.name == "connector")
    assert "--scene seeed-vials --input xr_controller" in argv(steps, "connector")
    assert connector.foreground and connector.cloudxr_env


def test_seeed_on_the_screen_has_no_vr_flags(paths):
    steps = build_plan(VIALS, PAD, Options(view="desktop"), paths)
    assert "--xr" not in argv(steps, "simulator") and "--setup-oob" in argv(steps, "cloudxr")


def test_wifi_serves_the_client_page(paths):
    steps = build_plan(VIALS, PAD, Options(view="headset", link="wifi"), paths)
    assert "--host-client" in argv(steps, "cloudxr") and "--usb-local" not in argv(steps, "cloudxr")


def test_recording_arguments_go_to_the_scene_program(paths):
    options = Options(view="desktop", record=True, dataset_root="/data/mine", task_name="stack it", repo_id="local/x")
    sim = next(s for s in build_plan(VIALS, PAD, options, paths) if s.name == "simulator")
    assert sim.argv[-6:] == ("--dataset-root", "/data/mine", "--task-name", "stack it", "--repo-id", "local/x")
    assert sim.save


def test_leader_arm_starts_the_plugin_without_a_headset(paths, tmp_path, monkeypatch):
    monkeypatch.setenv("HF_LEROBOT_CALIBRATION", str(tmp_path / "cal"))
    file = calibration(tmp_path / "cal")
    steps = build_plan(VIALS, LEADER, Options(view="desktop"), paths, port="/dev/serial/by-id/leader")
    assert names(steps) == ["cloudxr", "plugin", "simulator", "connector"]
    assert "cloudxr-standalone.env" in argv(steps, "cloudxr") and "--setup-oob" not in argv(steps, "cloudxr")
    assert next(s for s in steps if s.name == "plugin").argv == (
        str(paths.leader_plugin), "/dev/serial/by-id/leader", "so101_leader", str(file))
    assert "--port /dev/serial/by-id/leader" in argv(steps, "connector")


def test_isaac_lab_run_and_record(paths):
    steps = build_plan(STACK, PAD, Options(view="headset"), paths)
    assert names(steps) == ["cloudxr", "simulator"]
    sim = steps[-1]
    assert sim.argv[1:3] == ("teleop", "run") and "--xr" in sim.argv
    assert "IsaacContrib-Stack-Cube-SO101-IK-Abs-v0" in sim.argv and "physics=isaacsim_physx" in sim.argv
    assert sim.env["ISAACLAB_CXR_SKIP_AUTOLAUNCH"] == "1" and sim.ends_session
    assert str(paths.isaaclab_python) == steps[0].argv[0]       # CloudXR from the same environment

    record = build_plan(STACK, PAD, Options(view="headset", record=True, raw_file=Path("/r/a.hdf5"), num_demos=3),
                        paths)[-1]
    text = " ".join(record.argv)
    assert "teleop record --task Teleop-Stack-Cube-SO101-IK-Abs-Cameras-v0" in text
    assert "--dataset_file /r/a.hdf5 --num_demos 3 --step_hz 20" in text
    assert "--external_callback teleop_isaaclab.register" in text


def test_the_scripted_input_needs_no_cloudxr(paths):
    assert names(build_plan(VIALS, SIM, Options(view="desktop"), paths)) == ["simulator", "connector"]


def test_conversion_uses_both_environments(paths):
    unpack, build = convert_commands(paths, Path("a.hdf5"), Path("a.staging"), "/d", "local/x")
    assert unpack[0] == str(paths.isaaclab_python) and unpack[2] == "unpack"
    assert build[0] == str(paths.lerobot_python) and build[2] == "build"


def test_cloudxr_environment_file(tmp_path):
    file = tmp_path / "cloudxr.env"
    file.write_text("# comment\nexport A=/x/y\nexport B='two words'\nnot this\n")
    assert read_cloudxr_env(file) == {"A": "/x/y", "B": "two words"}


# ---- running processes ---------------------------------------------------------------
def fake(name, body, **kwargs):
    """A step that runs `body` in Python."""
    return Step(name, (sys.executable, "-c", textwrap.dedent(body)), **kwargs)


SERVICE = """
import signal, sys, time
def stop(*_):
    open(sys.argv[0] if False else {order!r}, "a").write({name!r} + "\\n"); sys.exit(0)
signal.signal(signal.SIGINT, stop)
print("ready", flush=True)
time.sleep(30)
"""


def service(name, order, **kwargs):
    return fake(name, SERVICE.format(order=str(order), name=name), ready=Ready("log", ("ready",)), **kwargs)


def supervisor(steps, tmp_path, said, **kwargs):
    return Supervisor(steps, tmp_path / "logs", out=said.append, poll_s=0.02, grace_s=5, **kwargs)


def stop_after(sup, seconds):
    """Interrupt the supervisor once the session is running, as Ctrl+C would."""
    original, say = sup.show_new_lines, sup.say
    running_since = []

    def note(text):
        say(text)
        if text.startswith("session running"):
            running_since.append(time.monotonic())

    def show():
        original()
        if running_since and time.monotonic() - running_since[0] > seconds:
            running_since.clear()
            raise KeyboardInterrupt

    sup.say, sup.show_new_lines = note, show
    return sup


def test_steps_start_when_ready_and_stop_in_order(tmp_path):
    order, said = tmp_path / "order", []
    steps = [service(n, order) for n in ("cloudxr", "plugin", "simulator", "connector")]
    assert stop_after(supervisor(steps, tmp_path, said), 0.2).run() == 0
    assert order.read_text().split() == ["connector", "plugin", "simulator", "cloudxr"]
    started = [line.split()[1] for line in said if line.startswith("starting")]
    assert started == ["cloudxr", "plugin", "simulator", "connector"]


def test_a_process_that_dies_ends_the_session_and_is_named(tmp_path):
    order, said = tmp_path / "order", []
    steps = [service("cloudxr", order),
             fake("simulator", "import time; time.sleep(0.3); raise SystemExit(3)")]
    assert supervisor(steps, tmp_path, said).run() == 1
    assert any("simulator stopped unexpectedly (exit code 3)" in line and "simulator.log" in line for line in said)
    assert order.read_text().split() == ["cloudxr"]


def test_a_step_that_never_gets_ready_is_reported(tmp_path):
    said = []
    steps = [fake("cloudxr", "import time; time.sleep(30)", ready=Ready("log", ("never",)), timeout=0.3)]
    assert supervisor(steps, tmp_path, said).run() == 1
    assert any("cloudxr was not ready" in line for line in said)


def test_closing_the_simulator_ends_the_session_normally(tmp_path):
    order, said = tmp_path / "order", []
    steps = [service("cloudxr", order), fake("simulator", "import time; time.sleep(0.2)", ends_session=True)]
    assert supervisor(steps, tmp_path, said).run() == 0
    assert "simulator has closed" in said


def test_stopping_waits_for_an_episode_being_saved(tmp_path):
    order, said, saved = tmp_path / "order", [], tmp_path / "saved"
    sim = fake("simulator", f"""
        import signal, sys, time
        def stop(*_):
            open({str(order)!r}, "a").write("simulator\\n"); sys.exit(0)
        signal.signal(signal.SIGINT, stop)
        print("[record] Episode queued: 3 frames", flush=True)
        time.sleep(1.0)
        open({str(saved)!r}, "w").write("yes")
        print("[dataset] Episode saved; total completed: 1", flush=True)
        time.sleep(30)
        """, ready=Ready("log", ("queued",)), show=r"\[record|\[dataset",
        save={"queued": r"Episode queued", "done": r"Episode saved|dataset-error"})
    assert stop_after(supervisor([sim], tmp_path, said), 0.0).run() == 0
    assert saved.read_text() == "yes"
    assert any("waiting for 1 episode(s)" in line for line in said)
    assert any("[simulator] [dataset] Episode saved" in line for line in said)


def test_manual_steps_wait_for_the_operator_only_before_something_else(tmp_path):
    order, said, asked = tmp_path / "order", [], []
    steps = [service("cloudxr", order, manual=("put on the headset",)), service("simulator", order, manual=("press B",))]
    stop_after(supervisor(steps, tmp_path, said, confirm=asked.append), 0.1).run()
    assert len(asked) == 1 and "BY HAND: press B" in said


# ---- the command ---------------------------------------------------------------------
class Recorder:
    runs = []

    def __init__(self, steps, log_dir, **kwargs):
        self.steps = steps
        Recorder.runs.append(self)

    def run(self):
        return 0


@pytest.fixture
def started():
    Recorder.runs.clear()
    return Recorder.runs


def teleop(paths, *args, **changes):
    return cli.main(list(args), paths=paths, probes=probes(**changes), supervisor=Recorder)


def test_list_shows_inputs_views_and_verification(paths, capsys, started):
    assert teleop(paths, "list") == 0
    out = capsys.readouterr().out
    assert "seeed-vials" in out and "so101_leader" in out and "not verified" in out
    assert "simulated" not in out


def test_refusals_start_nothing(paths, capsys, started):
    assert teleop(paths, "run", "--scene", "so101-stack", "--input", "xr_controller", "--view", "desktop") == 2
    assert "use: headset" in capsys.readouterr().err
    assert teleop(paths, "run", "--scene", "seeed-vials", "--input", "xr_controller", headsets=lambda: []) == 2
    assert "headset not found" in capsys.readouterr().err
    assert teleop(paths, "record", "--scene", "franka-stack", "--input", "xr_controller") == 2
    assert "cannot record" in capsys.readouterr().err
    assert teleop(paths, "run", "--scene", "franka-stack", "--input", "xr_hand") == 2
    assert "does not accept" in capsys.readouterr().err
    assert teleop(paths, "record", "--scene", "so101-stack", "--input", "xr_controller") == 2
    assert "--dataset-root" in capsys.readouterr().err
    assert started == []


def test_check_starts_nothing(paths, capsys, started):
    assert teleop(paths, "check", "--scene", "seeed-vials", "--input", "xr_controller") == 0
    assert "all prerequisites found" in capsys.readouterr().out and started == []


def test_run_picks_the_view_and_runs_the_plan(paths, started):
    assert teleop(paths, "run", "--scene", "seeed-vials", "--input", "xr_controller") == 0
    assert names(started[0].steps) == ["cloudxr", "simulator", "connector"]
    assert "--xr" in argv(started[0].steps, "simulator")


def test_a_recording_is_converted_after_the_session(paths, monkeypatch, tmp_path):
    converted = []

    class Records(Recorder):
        def run(self):
            sim = self.steps[-1].argv
            Path(sim[sim.index("--dataset_file") + 1]).write_bytes(b"raw")     # what Isaac Lab leaves behind
            return 0

    monkeypatch.setattr(cli, "convert", lambda paths, recording, *rest: converted.append((recording, rest)) or 0)
    code = cli.main(["record", "--scene", "so101-stack", "--input", "xr_controller", "--dataset-root",
                     str(tmp_path / "d")], paths=paths, probes=probes(), supervisor=Records)
    assert code == 0 and len(converted) == 1
    recording, (dataset_root, repo_id, _) = converted[0]
    assert recording.read_bytes() == b"raw" and recording.parent == paths.repo / "recordings"
    assert dataset_root == str(tmp_path / "d") and repo_id == "local/so101-stack"


def test_an_unlisted_task_can_be_run_by_name(paths, started):
    assert teleop(paths, "run", "--task", "My-Task-v0", "--input", "xr_controller") == 0
    assert "My-Task-v0" in argv(started[0].steps, "simulator")
