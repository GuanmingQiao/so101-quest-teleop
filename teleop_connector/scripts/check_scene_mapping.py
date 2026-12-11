"""Task 3.2: compare LeRobot/URDF FK, after joint mapping, with FK from the Seeed scene joint frames.

Reads the joint frames from the scene file exactly as Seeed's `_build_kinematics` does,
computes the gripper-link world pose for random joint sets, and fits the fixed transform
world <- URDF base_link. If the mapping is right, that transform is the same for every pose.
"""
import itertools
import sys
from pathlib import Path

import numpy as np
from pxr import Usd, UsdGeom
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from teleop_connector.intents import ARM_JOINTS
from teleop_connector.paths import seeed_project
from teleop_connector.robots.kinematics import LeRobotKinematics
from teleop_connector.robots.scene_check import FRAMES_JSON, scene_fk as _scene_fk
from teleop_connector.robots.so101 import SIM_RANGES_DEG, So101Settings
import json

SCENE = seeed_project() / "scenes/so101_vials_sorting.usda"
SIM_JOINTS = ("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll")


def quat(q):  # pxr Quat -> scipy xyzw
    return R.from_quat([*q.GetImaginary(), q.GetReal()])


def load_scene():
    stage = Usd.Stage.Open(str(SCENE))
    frames = []
    for name in SIM_JOINTS:
        j = stage.GetPrimAtPath(f"/World/Robot/joints/{name}")
        frames.append((np.array(j.GetAttribute("physics:localPos0").Get(), float), quat(j.GetAttribute("physics:localRot0").Get()),
                       np.array(j.GetAttribute("physics:localPos1").Get(), float), quat(j.GetAttribute("physics:localRot1").Get()),
                       j.GetAttribute("physics:axis").Get(), j.GetAttribute("physics:lowerLimit").Get(), j.GetAttribute("physics:upperLimit").Get()))
    ops = UsdGeom.Xformable(stage.GetPrimAtPath("/World/Robot")).GetOrderedXformOps()
    base = (np.array(ops[0].Get(), float), quat(ops[1].Get()))
    return stage, frames, base


def dump_frames(frames, base):
    data = {"source": str(SCENE.name), "base_position": base[0].tolist(), "base_quat_xyzw": base[1].as_quat().tolist(),
            "joints": [{"name": n, "pos0": f[0].tolist(), "rot0_xyzw": f[1].as_quat().tolist(),
                        "pos1": f[2].tolist(), "rot1_xyzw": f[3].as_quat().tolist()} for n, f in zip(SIM_JOINTS, frames)]}
    FRAMES_JSON.write_text(json.dumps(data, indent=1))
    return data


def scene_fk(frames, base, q_deg):
    return _scene_fk(DATA, q_deg)


def mapped_fk(kin, sign, offset, q_sim):
    return kin.fk((np.asarray(q_sim) - offset) / sign)


def spread(Ts):
    """Position spread (mm) and rotation spread (deg) of a set of 4x4 transforms."""
    P = np.array([T[:3, 3] for T in Ts]); Rs = R.from_matrix([T[:3, :3] for T in Ts])
    mean = Rs.mean()
    return np.linalg.norm(P - P.mean(0), axis=1).max() * 1000, np.rad2deg((mean.inv() * Rs).magnitude()).max()


if __name__ == "__main__":
    stage, frames, base = load_scene()
    DATA = dump_frames(frames, base)
    print("scene robot base:", np.round(base[0], 4), "yaw deg", np.round(base[1].as_euler("xyz", degrees=True), 3))
    print("scene joint axes:", [str(f[4]) for f in frames])
    print("scene joint limits (deg):", {n: (round(f[5], 1), round(f[6], 1)) for n, f in zip(SIM_JOINTS, frames)})
    print("Seeed protocol ranges   :", SIM_RANGES_DEG)
    kin = LeRobotKinematics(So101Settings().urdf, ARM_JOINTS, frame="gripper_link")
    rng = np.random.default_rng(7)
    lo = np.array([SIM_RANGES_DEG[j][0] for j in ARM_JOINTS]); hi = np.array([SIM_RANGES_DEG[j][1] for j in ARM_JOINTS])
    poses = rng.uniform(0.6 * lo, 0.6 * hi, (30, 5))
    Tw = [scene_fk(frames, base, q) for q in poses]
    best = None
    for sign in itertools.product([1.0, -1.0], repeat=5):
        sign = np.array(sign)
        Tb = [mapped_fk(kin, sign, np.zeros(5), q) for q in poses]
        Tx = [a @ np.linalg.inv(b) for a, b in zip(Tw, Tb)]   # world <- urdf base, per pose
        s = spread(Tx)
        if best is None or s[0] + s[1] < best[0][0] + best[0][1]:
            best = (s, sign, Tx)
    (pos_spread, rot_spread), sign, Tx = best
    mean = R.from_matrix([T[:3, :3] for T in Tx]).mean()
    print(f"\nbest signs {sign}  zero offsets assumed")
    print(f"world<-base transform spread over 30 poses: position {pos_spread:.2f} mm, rotation {rot_spread:.3f} deg")
    print("world<-base translation (m):", np.round(np.mean([T[:3, 3] for T in Tx], 0), 4))
    print("world<-base rotation (euler xyz deg):", np.round(mean.as_euler("xyz", degrees=True), 3))
    # Home: sim zero pose
    print("tip (gripper_frame) at sim zero in base frame:", np.round(LeRobotKinematics(So101Settings().urdf, ARM_JOINTS).fk(np.zeros(5))[:3, 3], 4))

    # --- fit joint offsets (sim = urdf + offset) so the transform is the same for every pose
    from scipy.optimize import least_squares

    # Gauge: a shoulder_pan offset and a rotation of the base about z are indistinguishable,
    # so the pan offset is fixed at 0 (both ranges are +-110) and the yaw absorbs it.
    def residual(free):
        offset = np.concatenate([[0.0], free])
        Tx = [a @ np.linalg.inv(mapped_fk(kin, sign, offset, q)) for a, q in zip(Tw, poses)]
        m = R.from_matrix([T[:3, :3] for T in Tx]).mean()
        P = np.array([T[:3, 3] for T in Tx])
        rot = np.concatenate([(m.inv() * R.from_matrix(T[:3, :3])).as_rotvec() for T in Tx])
        return np.concatenate([(P - P.mean(0)).ravel() * 10, rot])
    fit = least_squares(residual, np.zeros(4), x_scale=5.0)
    off = np.concatenate([[0.0], fit.x])
    Tx = [a @ np.linalg.inv(mapped_fk(kin, sign, off, q)) for a, q in zip(Tw, poses)]
    ps, rs = spread(Tx)
    m = R.from_matrix([T[:3, :3] for T in Tx]).mean()
    print(f"\nfitted offsets (sim = urdf + offset), deg: {np.round(off, 3)}")
    print(f"after fit: spread position {ps:.3f} mm, rotation {rs:.4f} deg")
    print("world<-base translation (m):", np.round(np.mean([T[:3, 3] for T in Tx], 0), 5))
    print("world<-base rotation (euler xyz deg):", np.round(m.as_euler("xyz", degrees=True), 4))
    # held-out poses
    test = rng.uniform(0.9 * lo, 0.9 * hi, (20, 5))
    Tmean = np.eye(4); Tmean[:3, :3] = m.as_matrix(); Tmean[:3, 3] = np.mean([T[:3, 3] for T in Tx], 0)
    errs = [np.linalg.norm((Tmean @ mapped_fk(kin, sign, off, q))[:3, 3] - scene_fk(frames, base, q)[:3, 3]) for q in test]
    print(f"held-out 20 poses: gripper-link position error mean {np.mean(errs)*1000:.3f} mm, max {np.max(errs)*1000:.3f} mm")
    np.save("/tmp/claude-1000/s/700855063921/scratchpad/fit_offsets.npy", off)
