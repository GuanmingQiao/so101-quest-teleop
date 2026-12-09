"""Smoke test of the live Quest source graph: no sink, nothing sent. Needs CloudXR running (headset optional)."""
import sys, time
sys.path.insert(0, "src")
from teleop_connector.devices.quest import QuestControllerSource
from teleop_connector.robots.so101 import So101Control

robot = So101Control()
src = QuestControllerSource("right", robot.home_matrix(), robot.measured_matrix)
src.start()
print("session started", flush=True)
t0 = time.time(); last = 0
while time.time() - t0 < float(sys.argv[1] if len(sys.argv) > 1 else 8):
    i = src.read()
    if i is None:
        print("read -> None; connected =", src.connected); break
    if time.time() - last > 0.5:
        last = time.time()
        print(f"valid={i.valid} engaged={i.engaged} reset={i.reset} pos={[round(v,3) for v in i.position]} grip={i.gripper:.2f}", flush=True)
src.close()
