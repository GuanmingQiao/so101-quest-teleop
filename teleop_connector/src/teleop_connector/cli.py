"""`teleop`: list, check, run and record combinations of scene, input and view."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from . import catalog, launcher, preflight
from .config import ConfigError, load_config
from .paths import PROJECT_ROOT, Paths, locate

DEFAULT_CONFIG = PROJECT_ROOT / "config" / "connector.toml"


def derived_tasks(paths: Paths) -> list[str]:
    """Task names of teleop_isaaclab, read from its source: importing it needs gymnasium."""
    import ast

    try:
        tree = ast.parse((paths.repo / "teleop_isaaclab" / "__init__.py").read_text())
    except (OSError, SyntaxError):
        return []
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "TASKS":
            return list(ast.literal_eval(node.value))
    return []


def list_text(scenes: catalog.Catalog, paths: Paths) -> str:
    lines = []
    for scene in scenes.scenes.values():
        runtime = "Isaac Lab" if scene.runtime == "isaaclab" else "Isaac Sim + connector"
        lines.append(f"{scene.name}: {scene.description}  [{runtime}{', can record' if scene.can_record else ''}]")
        for name in catalog.accepted_inputs(scenes, scene):
            input_ = scenes.inputs[name]
            if input_.hidden:
                continue
            views = ", ".join(f"{view} ({'verified' if f'{name}:{view}' in scene.verified else 'not verified'})"
                              for view in catalog.usable_views(scene, input_))
            lines.append(f"    --input {name:14} --view {views}")
    tasks = derived_tasks(paths)
    if tasks:
        lines.append("Our own Isaac Lab tasks (used for recording, or run one with --task):")
        lines += [f"    {task}" for task in tasks]
    lines.append("Any other Isaac Lab task with a teleop pipeline: --task NAME (not verified).")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="teleop", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="the scenes, inputs and views, and which have been run on hardware")

    def session(name: str, help_: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_)
        which = p.add_mutually_exclusive_group(required=True)
        which.add_argument("--scene")
        which.add_argument("--task", help="an Isaac Lab task not in the catalogue")
        p.add_argument("--input", required=True)
        p.add_argument("--view", choices=catalog.VIEWS, help="default: headset for headset inputs, else desktop")
        p.add_argument("--link", choices=("usb", "wifi"), default="usb", help="how the headset connects")
        p.add_argument("--port", help="serial port of the leader arm")
        p.add_argument("--leader-id", help="which LeRobot leader calibration to use")
        p.add_argument("--leader-calibration", type=Path, help="path of a LeRobot leader calibration file")
        p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
        p.add_argument("--dataset-root", help="where the LeRobot dataset goes")
        p.add_argument("--repo-id", help="dataset name, for example local/my_task")
        p.add_argument("--task-name", help="the task description stored with each episode")
        return p

    session("run", "start a session")
    session("record", "start a session that saves a dataset").add_argument(
        "--num-demos", type=int, default=0, help="Isaac Lab: stop after this many (0: until Ctrl+C)")
    session("check", "report what a session would be missing; starts nothing").add_argument(
        "--record", action="store_true")

    convert = sub.add_parser("convert", help="build the LeRobot dataset from a kept Isaac Lab recording")
    convert.add_argument("recording", type=Path)
    convert.add_argument("--dataset-root", required=True)
    convert.add_argument("--repo-id", required=True)
    convert.add_argument("--task-name")
    return parser


def convert(paths: Paths, recording: Path, dataset_root: str, repo_id: str, task_name: str | None,
            run=subprocess.run) -> int:
    if not recording.is_file():
        print(f"no recording at {recording}", file=sys.stderr)
        return 1
    staging = recording.with_suffix(".staging")
    shutil.rmtree(staging, ignore_errors=True)
    commands = launcher.convert_commands(paths, recording, staging, str(Path(dataset_root).resolve()), repo_id, task_name)
    try:
        for command in commands:
            if run(command).returncode != 0:
                print(f"conversion failed; the recording is kept at {recording}\nrun it again with: "
                      f"teleop convert {recording} --dataset-root {dataset_root} --repo-id {repo_id}", file=sys.stderr)
                return 1
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    print(f"the raw recording is kept at {recording}; delete it when you no longer need it")
    return 0


def _scene_for(args, scenes: catalog.Catalog) -> catalog.Scene:
    if args.scene:
        return scenes.scene(args.scene)
    inputs = {args.input: args.task}
    return catalog.Scene(name=args.task, description="Isaac Lab task", runtime="isaaclab", tasks=inputs,
                         args=("physics=isaacsim_physx",), callback="teleop_isaaclab.register")


def main(argv=None, *, paths: Paths | None = None, probes: preflight.Probes = preflight.Probes(),
         supervisor=launcher.Supervisor) -> int:
    args = build_parser().parse_args(argv)
    paths = paths or locate()
    try:
        scenes = catalog.load()
        if args.command == "list":
            print(list_text(scenes, paths))
            return 0
        if args.command == "convert":
            return convert(paths, args.recording, args.dataset_root, args.repo_id, args.task_name)

        input_ = scenes.input(args.input)
        scene = _scene_for(args, scenes)
        record = args.command == "record" or getattr(args, "record", False)
        view = args.view or ("headset" if input_.needs_headset else "desktop")
        catalog.check_combination(scenes, scene, input_, view, record=record)
        if record and scene.runtime == "isaaclab" and not args.dataset_root and args.command == "record":
            raise catalog.CatalogError("recording an Isaac Lab scene needs --dataset-root, where the dataset goes")
        config = load_config(args.config)
        robot_options = {**scene.robot_options, **config.robots.get(scene.robot or "", {})}
        leader = {"port": args.port, "leader_id": args.leader_id, "calibration": args.leader_calibration}
        problems = preflight.check_session(scene, input_, view, record=record, link=args.link, leader=leader,
                                           robot_options=robot_options, paths=paths, probes=probes)
    except (ConfigError, catalog.CatalogError) as exc:
        print(f"cannot start: {exc}", file=sys.stderr)
        return 2
    if problems:
        print("cannot start, nothing was started:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 2
    if args.command == "check":
        print("all prerequisites found")
        return 0

    port = preflight.resolve_port(args.port, probes)[0] if input_.needs_port else None
    stamp = datetime.now()
    raw_file = None
    if record and scene.runtime == "isaaclab":
        raw_file = paths.repo / "recordings" / f"{stamp:%Y%m%d-%H%M%S}-{scene.name}.hdf5"
        raw_file.parent.mkdir(parents=True, exist_ok=True)
    external_root = args.dataset_root if scene.runtime == "external" else None
    options = launcher.Options(
        view=view, link=args.link, record=record, port=port, leader_id=args.leader_id,
        calibration=args.leader_calibration, config=args.config.resolve(),
        dataset_root=str(Path(external_root).resolve()) if external_root else None,
        task_name=args.task_name, repo_id=args.repo_id, raw_file=raw_file,
        num_demos=getattr(args, "num_demos", 0))
    steps = launcher.build_plan(scene, input_, options, paths, port=port)

    if record and scene.record_note:
        print(scene.record_note)
    if record and scene.runtime == "isaaclab":
        print("Only successful attempts are saved; reset to drop one. The count is shown in this terminal.")
    log_dir = launcher.session_dir(paths, scene.name, input_.name, stamp)
    status = supervisor(steps, log_dir, cloudxr_env_file=paths.cloudxr / "run" / "cloudxr.env",
                        confirm=input if sys.stdin.isatty() else None).run()
    print(f"logs: {log_dir}")

    if raw_file:
        if not raw_file.is_file():
            print("nothing was recorded")
            return status
        return convert(paths, raw_file, args.dataset_root, args.repo_id or f"local/{scene.name}", args.task_name) or status
    return status


if __name__ == "__main__":
    raise SystemExit(main())
