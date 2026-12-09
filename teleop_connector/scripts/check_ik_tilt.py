"""Task 1.7 extra: hand tilt (which a 5-joint arm cannot copy) combined with twist, position held."""
import numpy as np
from lerobot.model.kinematics import RobotKinematics
exec(open("scripts/check_ik.py").read().split("kin = RobotKinematics")[0])
kin = RobotKinematics(URDF, "gripper_frame_link", ARM)
T0 = kin.forward_kinematics(HOME); rng = np.random.default_rng(0)
for ow in (0.01, 0.003):
    pe, re, jj = [], [], []
    for _ in range(200):
        tilt = rot_about(rng.normal(size=2).tolist() + [0], rng.uniform(0, 20))
        tw = rng.uniform(-60, 60)
        T = T0.copy(); T[:3, :3] = T0[:3, :3] @ tilt @ rot_about([0, 0, 1], tw)
        q = HOME.copy()
        for k in range(1, 5):   # ramp the target over 4 ticks like the live loop
            Tk = T0.copy(); f = k / 4
            Tk[:3, :3] = T0[:3, :3] @ rot_about(rng.normal(size=3), 0) @ (tilt if f == 1 else np.eye(3)) @ rot_about([0,0,1], tw * f)
            q2 = kin.inverse_kinematics(q, Tk, 1.0, ow); jj.append(np.abs(q2 - q).max()); q = q2
        Tf = kin.forward_kinematics(q)
        pe.append(np.linalg.norm(Tf[:3, 3] - T0[:3, 3]) * 1000)
        Tc = T0.copy(); Tc[:3, :3] = Tf[:3, :3]
        re.append(abs(roll_of(T0, Tf) - tw) if True else 0)
    print(f"ow={ow}: pos err mean {np.mean(pe):.2f} max {np.max(pe):.2f} mm; roll err (about tool z) mean {np.mean(re):.1f} max {np.max(re):.1f} deg; max joint jump {np.max(jj):.1f} deg")
