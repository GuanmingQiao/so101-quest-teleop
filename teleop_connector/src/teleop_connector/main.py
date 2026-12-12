"""The connector for external scenes: `python -m teleop_connector --scene NAME --input NAME`.

`teleop` starts this with the other processes; it can also be run on its own against a scene
program that is already running.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import catalog, preflight, registry
from .config import ConfigError, load_config
from .loop import Controller
from .session import KeyboardControls, Session

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config" / "connector.toml"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="teleop_connector")
    parser.add_argument("--scene", default="seeed-vials", help="an external scene from catalog/scenes")
    parser.add_argument("--input", default="xr_controller", help="an input from catalog/inputs")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--port", help="serial port of the leader arm")
    parser.add_argument("--leader-id", help="which LeRobot leader calibration to use")
    parser.add_argument("--leader-calibration", help="path of a LeRobot leader calibration file")
    parser.add_argument("--log-file", help="also write the connector's log here")
    parser.add_argument("--check-only", action="store_true", help="run the prerequisite checks and exit")
    return parser


def main(argv=None, *, sink_factory=None, check=preflight.check) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.log_file:
        handler = logging.FileHandler(args.log_file)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logging.getLogger().addHandler(handler)

    try:
        config = load_config(args.config)
        scenes = catalog.load()
        scene, input_ = scenes.scene(args.scene), scenes.input(args.input)
        if scene.runtime != "external":
            raise catalog.CatalogError(f"scene {scene.name} runs in Isaac Lab and needs no connector")
        if input_.name not in catalog.accepted_inputs(scenes, scene):
            raise catalog.CatalogError(f"scene {scene.name} does not accept the input {input_.name}; "
                                       f"it accepts: {', '.join(catalog.accepted_inputs(scenes, scene))}")
    except (ConfigError, catalog.CatalogError) as exc:
        print(f"cannot start: {exc}", file=sys.stderr)
        return 2

    leader = {"port": args.port, "leader_id": args.leader_id, "calibration": args.leader_calibration}
    options = {**scene.robot_options, **config.robots.get(scene.robot, {})}
    problems = check(scene, input_, leader=leader, robot_options=options)
    if problems:
        print("cannot start, nothing was sent:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2
    if args.check_only:
        print("all prerequisites found")
        return 0

    device = registry.DEVICES[input_.name]
    robot = registry.ROBOTS[scene.robot].create_control(options)
    session = Session(device.initial_state)
    keyboard = KeyboardControls(session)
    source = device.create_source({
        **config.inputs.get(input_.name, {}),
        "hand": config.hand, "session": session,
        "home_pose": robot.home_matrix(), "anchor_pose": robot.anchor_matrix,
        **{k: v for k, v in leader.items() if v},
    })
    factory = sink_factory or registry.TRANSPORTS[scene.transport]
    sink = factory(host=scene.endpoint.get("host", "127.0.0.1"), port=int(scene.endpoint["port"]))
    controller = Controller(source, robot, sink, status_every=int(config.loop_hz),
                            grace_s=config.tracking_grace_s, session=session, poll=keyboard.poll)
    try:
        source.start()
        keyboard.start()
        logging.info("running: %s -> %s in %s at %.0f Hz, session %s. Ctrl+C to stop.",
                     input_.name, scene.robot, scene.name, config.loop_hz, session.state)
        controller.run_forever(config.loop_hz)
    except KeyboardInterrupt:
        pass
    finally:
        keyboard.close()
        source.close()
        sink.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
