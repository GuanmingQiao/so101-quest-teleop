"""Entry point: `python -m teleop_connector --config config/connector.toml`."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import preflight
from .config import ConfigError, load_config, resolve
from .loop import Controller
from .sinks import SeeedUdpSink

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "config" / "connector.toml"


def main(argv=None, *, sink_factory=SeeedUdpSink, check=preflight.check) -> int:
    parser = argparse.ArgumentParser(prog="teleop_connector")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--check-only", action="store_true", help="run the prerequisite checks and exit")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        print(f"cannot start: {exc}", file=sys.stderr)
        return 2
    problems = check(config)
    if problems:
        print("cannot start, nothing was sent:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 2
    if args.check_only:
        print("all prerequisites found")
        return 0

    device, robot_profile, device_options = resolve(config)
    robot = robot_profile.create_control(config.robot_options)
    device_options = {**device_options, "home_pose": robot.home_matrix(), "measured_pose": robot.measured_matrix}
    sink_opts = config.sink_options
    sink = sink_factory(host=sink_opts.get("host", "127.0.0.1"), port=int(sink_opts.get("port", 5015)),
                        scripts_dir=sink_opts.get("scripts_dir", "~/rebot-arm-dli-isaacsim/scripts"))
    source = device.create_source(device_options)
    controller = Controller(source, robot, sink, status_every=int(config.loop_hz),
                            grace_s=config.tracking_grace_s)
    try:
        source.start()
        logging.info("running: %s (%s hand) -> %s at %.0f Hz. Ctrl+C to stop.", config.device, config.hand, config.robot, config.loop_hz)
        controller.run_forever(config.loop_hz)
    except KeyboardInterrupt:
        pass
    finally:
        source.close()
        sink.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
