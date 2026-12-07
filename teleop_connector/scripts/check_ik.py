"""Task 1.7: offline LeRobot IK check on the SO-101 URDF.

Straight lines and wrist twists from a home pose. Reports position error,
roll error and the largest joint jump between neighbouring waypoints.
"""
import sys
import numpy as np
from lerobot.model.kinematics import RobotKinematics

URDF = "assets/so101/so101_kinematics_only.urdf"   # original URDF with meshes removed (placo needs the files otherwise)
ARM = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll"]
HOME = np.array([0.0, -30.0, 60.0, 40.0, 0.0])      # URDF degrees, a mid-reach pose
STEP = 0.005                                         # 5 mm per waypoint
FLIP_DEG = 10.0                                      # joint jump per waypoint counted as a flip


def rot_about(axis, deg):
    a = np.deg2rad(deg); axis = np.asarray(axis, float); axis /= np.linalg.norm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def roll_of(T0, T):
    """Rotation of T about the tool z axis relative to T0, degrees."""
    R = T0[:3, :3].T @ T[:3, :3]
    return np.rad2deg(np.arctan2(R[1, 0], R[0, 0]))


def run(kin, ow, label):
    T0 = kin.forward_kinematics(HOME)
    print(f"\n== orientation_weight={ow}  ({label})  home tip at {np.round(T0[:3,3],4)}")
    for name, d in [("+x", [1,0,0]), ("-x", [-1,0,0]), ("+y", [0,1,0]), ("-y", [0,-1,0]),
                    ("+z", [0,0,1]), ("-z", [0,0,-1])]:
        for length in (0.05, 0.10):
            q = HOME.copy(); worst = 0.0; maxjump = 0.0; reach = None
            n = int(length / STEP)
            for i in range(1, n + 1):
                T = T0.copy(); T[:3, 3] = T0[:3, 3] + np.array(d) * STEP * i
                q2 = kin.inverse_kinematics(q, T, 1.0, ow)
                err = np.linalg.norm(kin.forward_kinematics(q2)[:3, 3] - T[:3, 3])
                maxjump = max(maxjump, np.abs(q2 - q).max()); worst = max(worst, err); q = q2
            tilt = np.rad2deg(np.arccos(np.clip((kin.forward_kinematics(q)[:3,:3] @ np.array([0,0,1])) @ (T0[:3,:3] @ np.array([0,0,1])), -1, 1)))
            print(f"  {name} {length*100:4.0f} cm  pos err max {worst*1000:6.2f} mm  max joint jump {maxjump:5.1f} deg"
                  f"  tool tilt at end {tilt:5.1f} deg  {'FLIP' if maxjump > FLIP_DEG else ''}")
    # wrist twists: rotate the target about the tool z axis, position held
    for tw in (-90, -45, 45, 90):
        q = HOME.copy(); maxjump = 0.0
        for a in np.linspace(0, tw, abs(tw) // 5 + 1)[1:]:
            T = T0.copy(); T[:3, :3] = T0[:3, :3] @ rot_about([0, 0, 1], a)
            q2 = kin.inverse_kinematics(q, T, 1.0, ow)
            maxjump = max(maxjump, np.abs(q2 - q).max()); q = q2
        Tf = kin.forward_kinematics(q)
        print(f"  twist {tw:+4d} deg: achieved roll {roll_of(T0, Tf):+7.2f} deg (err {roll_of(T0, Tf)-tw:+6.2f})"
              f"  pos err {np.linalg.norm(Tf[:3,3]-T0[:3,3])*1000:6.2f} mm  wrist_roll joint {q[4]:+7.2f}"
              f"  max jump {maxjump:5.1f} {'FLIP' if maxjump > FLIP_DEG else ''}")


kin = RobotKinematics(URDF, "gripper_frame_link", ARM)
for ow, label in [(0.01, "design starting point"), (0.0, "position only"), (0.1, "stronger orientation")]:
    run(kin, ow, label)
