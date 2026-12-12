"""Starts and stops the processes of a session.

`build_plan` says which processes a combination of scene, input and view needs, as data.
`Supervisor` runs a plan: each step is started once the one before is ready, a process that dies
ends the session, and stopping waits for an episode that is being saved.
"""
from __future__ import annotations

import os
import re
import shlex
import signal
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping

from .catalog import Input, Scene
from .paths import Paths
from .preflight import CLOUDXR_PORTS, udp_port_free

# Stop order: nothing that sends outlives what it sends to, and the runtime goes last.
STOP_ORDER = ("connector", "plugin", "simulator", "cloudxr")


@dataclass(frozen=True)
class Ready:
    """How to know a step is up. `kind`: tcp (ports), udp (host, port), log (pattern), command
    (argv, pattern), alive (seconds)."""

    kind: str
    value: tuple


@dataclass(frozen=True)
class Step:
    name: str
    argv: tuple[str, ...]
    env: Mapping[str, str] = field(default_factory=dict)
    cwd: str | None = None
    ready: Ready | None = None
    timeout: float = 120.0
    manual: tuple[str, ...] = ()          # printed once ready; the operator confirms with Enter
    foreground: bool = False              # keeps the terminal, for its keys and messages
    cloudxr_env: bool = False             # gets the environment the CloudXR runtime wrote
    ends_session: bool = False            # a normal exit is the end of the session, not a failure
    show: str | None = None               # log lines matching this are repeated in the terminal
    save: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Options:
    view: str
    link: str = "usb"                     # how the headset reaches CloudXR: usb or wifi
    record: bool = False
    port: str | None = None               # leader arm serial device
    leader_id: str | None = None
    calibration: Path | None = None
    config: Path | None = None
    dataset_root: str | None = None       # external scenes: where the scene program saves
    task_name: str | None = None
    repo_id: str | None = None
    raw_file: Path | None = None          # isaaclab: the HDF5 recording
    num_demos: int = 0


def _cloudxr_step(python: Path, scene: Scene, input_: Input, options: Options, paths: Paths, connector_dir: Path) -> Step:
    argv = [str(python), "-m", "isaaccapture.cloudxr.service", "run"]
    headset = input_.needs_headset or options.view == "headset"
    manual: tuple[str, ...] = ()
    if not headset:
        argv += ["--cloudxr-env-config", str(connector_dir / "config" / "cloudxr-standalone.env")]
        ready = Ready("log", (r"WSS proxy:\s*running",))
    elif options.link == "usb":
        argv += ["--setup-oob", "--usb-local"]
        ready = Ready("command", ((str(python), "-m", "isaaccapture.cloudxr.service", "status"), r"OOB:\s+active"))
        manual = ("Put on the headset. Accept any certificate warning or Allow prompt, and wait for the "
                  "CloudXR page to connect.",)
    else:
        argv += ["--host-client"]
        ready = Ready("log", (r"WSS proxy:\s*running",))
        manual = ("On the headset's browser open https://<this laptop's IP>:48322/client/, accept the "
                  "certificate and press Connect.",)
    return Step("cloudxr", tuple(argv), ready=ready, timeout=240.0, manual=manual, show=r"OOB TELEOP|https://|[Ee]rror")


def build_plan(scene: Scene, input_: Input, options: Options, paths: Paths, *, port: str | None = None) -> list[Step]:
    """The steps in start order. `port` is the leader's serial device, already resolved."""
    connector_dir = paths.repo / "teleop_connector"
    external = scene.runtime == "external"
    python = paths.connector_python if external else paths.isaaclab_python
    pythonpath = str(connector_dir / "src") if external else str(paths.repo)
    steps: list[Step] = []

    cloudxr = input_.needs_cloudxr or options.view == "headset"
    if cloudxr:
        steps.append(_cloudxr_step(python, scene, input_, options, paths, connector_dir))

    if input_.plugin:
        from .devices.so101_leader import COLLECTION_ID, find_calibration

        calibration = find_calibration(options.calibration, options.leader_id)
        steps.append(Step("plugin", (str(paths.leader_plugin), port or "", COLLECTION_ID, str(calibration)),
                          ready=Ready("alive", (3.0,)), cloudxr_env=True, show=r"\[(error|warning)\]"))

    if external:
        steps += _external_steps(scene, input_, options, paths, port, python, connector_dir, pythonpath, cloudxr)
    else:
        steps.append(_isaaclab_step(scene, input_, options, paths, cloudxr))
    return steps


def _external_steps(scene, input_, options, paths, port, python, connector_dir, pythonpath, cloudxr) -> list[Step]:
    view = scene.views[options.view]
    argv = [paths.expand(a) for a in view["command"]]
    cwd = paths.expand(scene.cwd) if scene.cwd else None
    if cwd and argv[0].startswith("./"):
        argv[0] = str(Path(cwd) / argv[0])
    values = {"dataset_root": options.dataset_root, "task": options.task_name, "repo_id": options.repo_id}
    for name, value in values.items():
        if value:
            argv += [a.format(value=value) for a in scene.record_args.get(name, ())]
    host, udp = scene.endpoint.get("host", "127.0.0.1"), int(scene.endpoint["port"])
    simulator = Step(
        "simulator", tuple(argv), cwd=cwd, ready=Ready("udp", (host, udp)), timeout=900.0,
        manual=tuple(view.get("manual", ())), cloudxr_env=options.view == "headset",
        show=r"\[record|\[dataset|\[error", save=dict(scene.save), ends_session=True,
    )
    command = [str(python), "-m", "teleop_connector", "--scene", scene.name, "--input", input_.name]
    for flag, value in (("--config", options.config), ("--port", port), ("--leader-id", options.leader_id),
                        ("--leader-calibration", options.calibration)):
        if value:
            command += [flag, str(value)]
    connector = Step("connector", tuple(command), env={"PYTHONPATH": pythonpath}, foreground=True,
                     cloudxr_env=cloudxr, ends_session=True)
    return [simulator, connector]


def _isaaclab_step(scene, input_, options, paths, cloudxr) -> Step:
    task = (scene.record_tasks if options.record else scene.tasks)[input_.name]
    argv = [str(paths.isaaclab / ".venv" / "bin" / "isaaclab"), "teleop", "record" if options.record else "run",
            "--task", task, "--viz", "kit", *scene.args]
    if options.view == "headset":
        argv.append("--xr")
    if options.record:
        argv += ["--dataset_file", str(options.raw_file), "--num_demos", str(options.num_demos),
                 "--step_hz", str(scene.step_hz)]
    if scene.callback:
        argv += ["--external_callback", scene.callback]
    manual = ["In the Isaac Sim window, start the XR session."] if options.view == "headset" else []
    manual.append("Click the 3D view, then press B to start (P pauses, R resets).")
    env = {"ISAACLAB_CXR_SKIP_AUTOLAUNCH": "1", "PYTHONPATH": str(paths.repo)}
    return Step("simulator", tuple(argv), env=env, cwd=str(paths.isaaclab), ready=Ready("alive", (5.0,)),
                manual=tuple(manual), cloudxr_env=cloudxr, ends_session=True,
                show=r"Recorded \d|Recording|Success|control keys|\[ERROR\]|Error:|Traceback")


def convert_commands(paths: Paths, raw_file: Path, staging: Path, dataset_root: str, repo_id: str,
                     task_name: str | None = None) -> list[list[str]]:
    """Isaac Lab's Python reads the HDF5, LeRobot's writes the dataset."""
    script = str(paths.repo / "tools" / "convert_isaaclab_to_lerobot.py")
    unpack = [str(paths.isaaclab_python), script, "unpack", str(raw_file), str(staging),
              "--seeed-scripts", str(paths.seeed / "scripts")]
    if task_name:
        unpack += ["--task-name", task_name]
    return [unpack, [str(paths.lerobot_python), script, "build", str(staging),
                     "--dataset-root", str(dataset_root), "--repo-id", repo_id]]


def read_cloudxr_env(env_file: Path) -> dict[str, str]:
    """The `export KEY=value` lines the CloudXR runtime writes."""
    values: dict[str, str] = {}
    for line in env_file.read_text().splitlines():
        name, sep, value = line.removeprefix("export ").partition("=")
        if sep and line.startswith("export "):
            parts = shlex.split(value)
            values[name.strip()] = parts[0] if parts else ""
    return values


class SessionError(Exception):
    """A step failed; the message says which and where its log is."""


class Supervisor:
    def __init__(self, steps: list[Step], log_dir: Path, *, cloudxr_env_file: Path | None = None,
                 out: Callable[[str], None] = print, confirm: Callable[[str], object] | None = None,
                 poll_s: float = 0.2, grace_s: float = 30.0):
        """`confirm` waits for the operator after a manual step; None prints and goes on."""
        self.steps, self.log_dir = steps, Path(log_dir)
        self.cloudxr_env_file = cloudxr_env_file
        self._out, self.confirm = out, confirm
        self.poll_s, self.grace_s = poll_s, grace_s
        self.running: dict[str, tuple[Step, subprocess.Popen]] = {}
        self._offsets: dict[str, int] = {}

    def say(self, text: str) -> None:
        try:
            self._out(text)
        except OSError:       # the terminal is gone; stopping must still finish
            pass

    def log_path(self, name: str) -> Path:
        return self.log_dir / f"{name}.log"

    def _log(self, name: str) -> str:
        """What the process printed, without the first line, which is the command that was run."""
        try:
            text = self.log_path(name).read_text(errors="replace")
        except OSError:
            return ""
        return text.partition("\n")[2] if text.startswith("$ ") else text

    def start(self, step: Step) -> None:
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        if step.cloudxr_env and self.cloudxr_env_file and self.cloudxr_env_file.is_file():
            env.update(read_cloudxr_env(self.cloudxr_env_file))
        env.update(step.env)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        argv = list(step.argv)
        self.say(f"starting {step.name} (log: {self.log_path(step.name)})")
        try:
            if step.foreground:
                proc = subprocess.Popen([*argv, "--log-file", str(self.log_path(step.name))], env=env, cwd=step.cwd)
            else:
                with open(self.log_path(step.name), "w") as log:
                    log.write("$ " + shlex.join(argv).replace("\n", "\\n") + "\n")
                    log.flush()
                    proc = subprocess.Popen(argv, env=env, cwd=step.cwd, stdin=subprocess.DEVNULL, stdout=log,
                                            stderr=subprocess.STDOUT, start_new_session=True)
        except OSError as exc:
            raise SessionError(f"{step.name} could not be started: {exc}") from exc
        self.running[step.name] = (step, proc)

    def _is_ready(self, step: Step, started: float) -> bool:
        ready = step.ready
        if ready is None:
            return True
        if ready.kind == "alive":
            return time.monotonic() - started >= ready.value[0]
        if ready.kind == "tcp":
            from .preflight import _tcp_listening
            return all(_tcp_listening(port) for port in ready.value)
        if ready.kind == "udp":
            return not udp_port_free(*ready.value)
        if ready.kind == "log":
            return re.search(ready.value[0], self._log(step.name)) is not None
        if ready.kind == "command":
            argv, pattern = ready.value
            try:
                result = subprocess.run(argv, capture_output=True, text=True, timeout=20)
            except (OSError, subprocess.TimeoutExpired):
                return False
            return re.search(pattern, result.stdout) is not None
        raise ValueError(f"unknown readiness check {ready.kind!r}")

    def wait_ready(self, step: Step) -> None:
        started = time.monotonic()
        while True:
            self._check_alive()
            self.show_new_lines()
            if self._is_ready(step, started):
                return
            if time.monotonic() - started > step.timeout:
                raise SessionError(f"{step.name} was not ready after {step.timeout:.0f} s; see {self.log_path(step.name)}")
            time.sleep(self.poll_s)

    def _check_alive(self) -> str | None:
        """The name of a step whose normal end ends the session, else None. Raises on a failure."""
        for name, (step, proc) in self.running.items():
            code = proc.poll()
            if code is None:
                continue
            if step.ends_session and code == 0:
                return name
            raise SessionError(f"{name} stopped unexpectedly (exit code {code}); see {self.log_path(name)}")
        return None

    def show_new_lines(self) -> None:
        for name, (step, _) in self.running.items():
            if not step.show or step.foreground:
                continue
            try:
                with open(self.log_path(name), errors="replace") as log:
                    log.seek(self._offsets.get(name, 0))
                    while True:
                        position = log.tell()
                        line = log.readline()
                        if not line.endswith("\n"):       # a partial line is read next time
                            self._offsets[name] = position
                            break
                        if not line.startswith("$ ") and re.search(step.show, line):
                            self.say(f"  [{name}] {line.rstrip()}")
            except OSError:
                continue

    def run(self) -> int:
        """Run the session until it is stopped. Returns the exit status."""
        status = 0
        try:
            for step in self.steps:
                self.start(step)
                self.wait_ready(step)
                for line in step.manual:
                    self.say(f"BY HAND: {line}")
                if step.manual and self.confirm and step is not self.steps[-1]:
                    self.confirm("then press Enter here... ")
                    self._check_alive()
            self.say("session running; Ctrl+C here stops it")
            while True:
                ended = self._check_alive()
                self.show_new_lines()
                if ended:
                    self.say(f"{ended} has closed")
                    break
                time.sleep(self.poll_s)
        except SessionError as exc:
            self.say(f"ERROR: {exc}")
            status = 1
        except (KeyboardInterrupt, EOFError):
            self.say("stopping")
        finally:
            self.stop()
        return status

    def pending_saves(self, step: Step) -> int:
        if not step.save:
            return 0
        text = self._log(step.name)
        queued = len(re.findall(step.save["queued"], text))
        return max(0, queued - len(re.findall(step.save["done"], text)))

    def stop(self) -> None:
        # A second Ctrl+C must not cut a save or leave processes behind.
        try:
            previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        except ValueError:            # not the main thread
            previous = None
        try:
            order = sorted(self.running, key=lambda n: STOP_ORDER.index(n) if n in STOP_ORDER else len(STOP_ORDER))
            for name in order:
                step, proc = self.running[name]
                self._wait_for_save(step, proc)
                self._end(step, proc)
                self.show_new_lines()
                del self.running[name]
        finally:
            if previous is not None:
                signal.signal(signal.SIGINT, previous)

    def _wait_for_save(self, step: Step, proc: subprocess.Popen) -> None:
        last = None
        while proc.poll() is None and self.pending_saves(step):
            if last is None or time.monotonic() - last > 15:
                self.say(f"waiting for {self.pending_saves(step)} episode(s) to finish saving before closing {step.name}")
                last = time.monotonic()
            self.show_new_lines()
            time.sleep(self.poll_s)

    def _end(self, step: Step, proc: subprocess.Popen) -> None:
        def send(sig: int) -> None:
            try:
                if step.foreground:
                    proc.send_signal(sig)
                else:
                    os.killpg(proc.pid, sig)
            except (ProcessLookupError, PermissionError):
                pass

        if proc.poll() is None:
            self.say(f"stopping {step.name}")
            for sig, wait in ((signal.SIGINT, self.grace_s), (signal.SIGTERM, self.grace_s / 2),
                              (signal.SIGKILL, 10.0)):
                send(sig)
                try:
                    proc.wait(timeout=wait)
                    break
                except subprocess.TimeoutExpired:
                    continue
        if not step.foreground:
            send(signal.SIGKILL)      # anything the process left behind in its group


def session_dir(paths: Paths, scene: str, input_: str, now: datetime | None = None) -> Path:
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    return paths.repo / "logs" / f"{stamp}-{scene}-{input_}"


__all__ = ["Options", "Ready", "Step", "Supervisor", "SessionError", "build_plan", "convert_commands",
           "read_cloudxr_env", "session_dir", "CLOUDXR_PORTS"]
