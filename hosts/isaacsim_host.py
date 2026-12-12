"""Show any SO-101 scene in Isaac Sim and drive its arm from the connector's UDP messages.

Run with Isaac Sim's Python (`teleop` does):

    ~/isaacsim/python.sh hosts/isaacsim_host.py --scene my_scene.usda [--xr]

It opens the scene, applies the newest command to the arm's joint drives and holds the last one when
commands stop. It does not record, randomise or run any task: a scene that needs that needs its own
program (or an Isaac Lab task).

Messages: JSON with "joint_positions", six angles in radians in the order of --joints (the Seeed
format, which the `seeed-so101` transport sends).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import socket
import time

SEEED_JOINTS = "Rotation,Pitch,Elbow,Wrist_Pitch,Wrist_Roll,Jaw"
SILENCE_S = 0.5


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--scene", required=True, help="USD scene file")
    p.add_argument("--robot-prim", default="/World/Robot", help="the arm's articulation prim")
    p.add_argument("--joints", default=SEEED_JOINTS, help="the arm's joint names, in the messages' order")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=5015)
    p.add_argument("--xr", action="store_true", help="view in a headset (needs CloudXR; click Start XR)")
    p.add_argument("--view-anchor", default="/World/ViewAnchor", help="where the headset view starts")
    p.add_argument("--camera", default="/World/ViewCamera", help="the desktop view's camera, if the scene has it")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--exit-after", type=float, help="stop after this many seconds and print the joints (for checks)")
    return p.parse_args(argv)


class Commands:
    """The newest command from the connector; older ones waiting in the socket are skipped."""

    def __init__(self, host: str, port: int, count: int):
        self.count = count
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind((host, port))
        self.socket.setblocking(False)
        self.last_time: float | None = None
        self._rejected = False

    def newest(self) -> list[float] | None:
        latest = None
        while True:
            try:
                data = self.socket.recv(65535)
            except BlockingIOError:
                break
            joints = self.decode(data)
            if joints is not None:
                latest = joints
        if latest is not None:
            self.last_time = time.monotonic()
        return latest

    def decode(self, data: bytes) -> list[float] | None:
        try:
            joints = [float(v) for v in json.loads(data)["joint_positions"]]
            if len(joints) == self.count and all(math.isfinite(v) for v in joints):
                return joints
        except (ValueError, KeyError, TypeError):
            pass
        if not self._rejected:
            self._rejected = True
            print(f"[host] ignoring a message without {self.count} finite joint_positions", flush=True)
        return None

    def silent(self) -> bool:
        return self.last_time is not None and time.monotonic() - self.last_time > SILENCE_S

    def close(self) -> None:
        self.socket.close()


def main() -> int:
    args = parse_args()
    if args.xr and not os.environ.get("XR_RUNTIME_JSON"):
        raise SystemExit("--xr needs CloudXR: `teleop run` loads its environment")
    scene = os.path.abspath(args.scene)
    if not os.path.isfile(scene):
        raise SystemExit(f"scene not found: {scene}")

    from isaacsim import SimulationApp

    app = SimulationApp({"headless": args.headless},
                        **({"experience": f"{os.environ['EXP_PATH']}/isaacsim.exp.base.xr.vr.kit"} if args.xr else {}))
    import carb
    import numpy as np
    from isaacsim.core.api import World
    from isaacsim.core.prims import SingleArticulation
    from isaacsim.core.utils.stage import get_current_stage, open_stage
    from isaacsim.core.utils.types import ArticulationAction

    settings = carb.settings.get_settings()
    if not args.headless:
        settings.set_string("/rtx/rendermode", "RealTimePathTracing")
    commands = None
    try:
        if not open_stage(scene):
            raise SystemExit(f"Isaac Sim could not open {scene}")
        for _ in range(30):
            app.update()
        stage = get_current_stage()
        if not stage.GetPrimAtPath(args.robot_prim).IsValid():
            raise SystemExit(f"{scene} has no prim {args.robot_prim} (--robot-prim)")
        if args.xr:
            if stage.GetPrimAtPath(args.view_anchor).IsValid():
                for profile in ("ar", "vr"):
                    settings.set_string(f"/persistent/xr/profile/{profile}/anchorMode", "custom anchor")
                    settings.set_string(f"/xrstage/profile/{profile}/customAnchor", args.view_anchor)
            else:
                print(f"[host] no {args.view_anchor} in the scene: the headset view starts at the origin", flush=True)
        elif not args.headless and stage.GetPrimAtPath(args.camera).IsValid():
            from omni.kit.viewport.utility import get_active_viewport

            get_active_viewport().camera_path = args.camera

        world = World(stage_units_in_meters=1.0, physics_dt=1 / 120, rendering_dt=1 / 60)
        robot = world.scene.add(SingleArticulation(prim_path=args.robot_prim, name="arm"))
        world.reset()
        robot.initialize()
        names = args.joints.split(",")
        missing = [n for n in names if n not in robot.dof_names]
        if missing:
            raise SystemExit(f"the arm has no joint(s) {', '.join(missing)}; it has: {', '.join(robot.dof_names)}")
        indices = np.array([robot.dof_names.index(n) for n in names])
        commands = Commands(args.host, args.port, len(names))
        print(f"[host] ready: {scene}, listening on UDP {args.port}", flush=True)

        started, silent = time.monotonic(), False
        while app.is_running():
            step_start = time.monotonic()
            if args.exit_after is not None and step_start - started > args.exit_after:
                break
            joints = commands.newest()
            if joints is not None:
                robot.get_articulation_controller().apply_action(
                    ArticulationAction(joint_positions=np.array(joints), joint_indices=indices))
            if commands.silent() != silent:
                silent = commands.silent()
                print("[host] no commands: holding" if silent else "[host] commands again", flush=True)
            # Two physics steps per drawn frame, paced to real time.
            world.step(render=False)
            world.step(render=True)
            time.sleep(max(0.0, 1 / 60 - (time.monotonic() - step_start)))
        if args.exit_after is not None:
            measured = robot.get_joint_positions()[indices]
            print("[host] joints (deg): " + json.dumps([round(math.degrees(float(v)), 2) for v in measured]), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        if commands is not None:
            commands.close()
        app.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
