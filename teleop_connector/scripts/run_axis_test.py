"""Task 5.1: drive the simulated arm from the connector with the simulated source.

Needs Isaac Sim running with `./run_so101.sh --no-start-bridge ...`. Six directions, wrist roll and
gripper, each away from home and back. Prints the commanded tip movement in robot and world axes.
World axes (Seeed scene): robot forward = world -Y, robot left = world +X, up = +Z.
"""
import sys, time
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from teleop_connector.devices.simulated import SimulatedSource
from teleop_connector.intents import EndEffectorIntent
from teleop_connector.loop import Controller
from teleop_connector.robots.kinematics import pose_parts
from teleop_connector.robots.so101 import So101Control
from teleop_connector.sinks import SeeedUdpSink

DIST, GO, BACK, REST = 0.05, 75, 75, 30
robot = So101Control()
home_pos, home_quat = pose_parts(robot.home_matrix())
sink = SeeedUdpSink()


def intent(offset=(0, 0, 0), twist_deg=0.0, closedness=0.0):
    quat = (R.from_quat(home_quat) * R.from_euler("z", twist_deg, degrees=True)).as_quat()   # twist about the tool axis
    return EndEffectorIntent(tuple(home_pos + np.array(offset)), tuple(quat), closedness, True)


phases = [
    ("FORWARD  (robot +x, 5 cm)", intent((DIST, 0, 0))),
    ("BACK     (robot -x, 5 cm)", intent((-DIST, 0, 0))),
    ("LEFT     (robot +y, 5 cm)", intent((0, DIST, 0))),
    ("RIGHT    (robot -y, 5 cm)", intent((0, -DIST, 0))),
    ("UP       (robot +z, 5 cm)", intent((0, 0, DIST))),
    ("DOWN     (robot -z, 5 cm)", intent((0, 0, -DIST))),
    ("ROLL +45 (clockwise seen from behind the arm)", intent(twist_deg=45)),
    ("ROLL -45 (counter-clockwise seen from behind)", intent(twist_deg=-45)),
    ("GRIPPER half closed", intent(closedness=0.5)),
    ("GRIPPER fully closed", intent(closedness=1.0)),
]
world_from_base = R.from_euler("z", -90, degrees=True)
period, nxt = 1 / 60, time.monotonic()
source = SimulatedSource([])
controller = Controller(source, robot, sink)


def run(target, ticks):
    global nxt
    for _ in range(ticks):
        source._script.append(target); source._started = True
        controller.tick()
        nxt += period
        time.sleep(max(0, nxt - time.monotonic()))


print("settling at home ...", flush=True)
run(intent(), 60)
for name, target in phases:
    print(f"\n>>> {name}", flush=True)
    run(target, GO)
    pos, quat = pose_parts(robot.measured_matrix())
    d = pos - home_pos
    ang = R.from_quat(quat) * R.from_quat(home_quat).inv()
    print(f"    tip moved (robot x,y,z) = {np.round(d, 3)} m;  in world X,Y,Z = {np.round(world_from_base.apply(d), 3)};"
          f"  wrist_roll command = {robot.hold().joints_deg[4]:+.1f} deg;  jaw = {robot.hold().joints_deg[5]:.1f} deg", flush=True)
    time.sleep(1.0); nxt = time.monotonic()
    print("    returning home", flush=True)
    run(intent(), BACK + REST)
print("\ndone", flush=True)
sink.close()
