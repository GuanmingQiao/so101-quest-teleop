"""Smoke test of the live controller source graph: no sink, nothing sent. Needs CloudXR running (headset optional)."""
import sys
import time

sys.path.insert(0, "src")
from teleop_connector.devices.xr_controller import XrControllerSource
from teleop_connector.robots.so101 import So101Control
from teleop_connector.session import Session

robot = So101Control()
src = XrControllerSource("right", robot.home_matrix(), robot.anchor_matrix, Session("running"))
src.start()
print("session started", flush=True)
t0 = time.time()
last = 0
while time.time() - t0 < float(sys.argv[1] if len(sys.argv) > 1 else 8):
    i = src.read()
    if i is None:
        print("read -> None; connected =", src.connected)
        break
    if time.time() - last > 0.5:
        last = time.time()
        print(f"valid={i.valid} engaged={i.engaged} reset={i.reset} pos={[round(v, 3) for v in i.position]} "
              f"grip={i.gripper:.2f}", flush=True)
src.close()
