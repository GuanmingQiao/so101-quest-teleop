#!/usr/bin/env python3
"""Turn an Isaac Lab SO-101 recording (HDF5) into a LeRobot dataset laid out like the Seeed recordings.

Two steps, because no one environment has both libraries:

    unpack  RAW.hdf5 STAGING      Isaac Lab's Python (has h5py): one .npz per demonstration
    build   STAGING --dataset-root DIR --repo-id ID   LeRobot's Python: append them to the dataset

`teleop record` and `teleop convert` run both. The HDF5 file is only read.

Per frame t: state = joint positions at t, action = joint targets one step later (the last frame is
dropped). Joints are written in Seeed's units. The frame rate comes from the recording itself.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
JOINT_NAMES = [f"{j}.pos" for j in JOINTS]
CAMERAS = {"front": "wrist_cam", "external": "external_cam"}      # Seeed name -> Isaac Lab observation
SIZE = (480, 640)


def seeed_joint_conventions(scene_file: Path = REPO / "teleop_connector" / "catalog" / "scenes" / "seeed-vials.toml"):
    """(sign, offset in degrees) of the five arm joints, as the Seeed scene counts them."""
    import tomllib

    options = tomllib.loads(Path(scene_file).read_text())["robot_options"]
    return np.array(options["sign"], float), np.array(options["offset_deg"], float)


def seeed_ranges(scripts: Path) -> dict[str, tuple[float, float]]:
    """The joint ranges (degrees) of the Seeed project, which define its units."""
    sys.path.insert(0, str(scripts))
    try:
        import so101_protocol
    finally:
        sys.path.remove(str(scripts))
    return dict(so101_protocol.SO101_JOINT_RANGES_DEG)


def to_seeed_units(urdf_rad: np.ndarray, sign, offset_deg, ranges) -> tuple[np.ndarray, int]:
    """(N, 6) simulated joints in Seeed's raw units, and how many values had to be clamped.

    Arm joints are -100..100 and the gripper 0..100 over Seeed's joint ranges.
    """
    degrees = np.degrees(np.asarray(urdf_rad, float))
    degrees[:, :5] = degrees[:, :5] * np.asarray(sign, float) + np.asarray(offset_deg, float)
    lower = np.array([ranges[j][0] for j in JOINTS], float)
    upper = np.array([ranges[j][1] for j in JOINTS], float)
    normalized = (degrees - lower) / (upper - lower)
    clamped = int(np.sum((normalized < -1e-6) | (normalized > 1 + 1e-6)))
    normalized = np.clip(normalized, 0.0, 1.0)
    raw = normalized * 200.0 - 100.0
    raw[:, 5] = normalized[:, 5] * 100.0
    return raw.astype(np.float32), clamped


def align(joint_pos: np.ndarray, joint_target: np.ndarray, images: dict[str, np.ndarray]):
    """State, action and images per frame: the action is the target recorded one step later."""
    n = len(joint_pos)
    if len(joint_target) != n or any(len(v) != n for v in images.values()):
        raise ValueError("positions, targets and images have different lengths")
    if n < 2:
        raise ValueError("a demonstration needs at least two steps")
    return joint_pos[:-1], joint_target[1:], {k: v[:-1] for k, v in images.items()}


def frame_rate(env_args: dict) -> int:
    sim = env_args.get("sim_args") or {}
    try:
        rate = 1.0 / (float(sim["dt"]) * int(sim["decimation"]))
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("the recording does not say its time step (env_args.sim_args)") from exc
    if not math.isclose(rate, round(rate), abs_tol=1e-6):
        raise ValueError(f"frame rate {rate} is not a whole number")
    return int(round(rate))


def unpack(hdf5: Path, staging: Path, scripts: Path, task: str | None = None) -> int:
    import h5py

    sign, offset = seeed_joint_conventions()
    ranges = seeed_ranges(scripts)
    staging.mkdir(parents=True, exist_ok=True)
    total_clamped, episodes = 0, 0
    with h5py.File(hdf5, "r") as file:
        data = file["data"]
        env_args = json.loads(data.attrs["env_args"])
        fps = frame_rate(env_args)
        names = sorted(data, key=lambda n: int(n.rsplit("_", 1)[1]))
        for name in names:
            demo = data[name]
            if "success" in demo.attrs and not demo.attrs["success"]:
                continue
            missing = [k for k in ("joint_pos_abs", "joint_pos_target", *CAMERAS.values()) if f"obs/{k}" not in demo]
            if missing:
                raise ValueError(f"{name} has no {', '.join(missing)}: record with a camera task (teleop record)")
            images = {camera: np.asarray(demo[f"obs/{key}"], np.uint8) for camera, key in CAMERAS.items()}
            for camera, array in images.items():
                if array.shape[1:] != (*SIZE, 3):
                    raise ValueError(f"{name}: {camera} images are {array.shape[1:]}, not {(*SIZE, 3)}")
            state, action, images = align(np.asarray(demo["obs/joint_pos_abs"]),
                                          np.asarray(demo["obs/joint_pos_target"]), images)
            state, c1 = to_seeed_units(state, sign, offset, ranges)
            action, c2 = to_seeed_units(action, sign, offset, ranges)
            total_clamped += c1 + c2
            np.savez(staging / f"episode_{episodes:05d}.npz", state=state, action=action, **images)
            episodes += 1
    default_task = env_args.get("env_name", "teleoperation")
    (staging / "info.json").write_text(json.dumps({"fps": fps, "task": task or default_task, "episodes": episodes}))
    print(f"unpacked {episodes} demonstration(s) at {fps} frames per second")
    if total_clamped:
        print(f"warning: {total_clamped} joint value(s) were outside Seeed's ranges and were clamped")
    return episodes


def features(height: int = SIZE[0], width: int = SIZE[1]) -> dict:
    """The same features as the Seeed project's dataset_writer_so101.py."""
    image = {"dtype": "video", "shape": (height, width, 3), "names": ["height", "width", "channels"]}
    joints = {"dtype": "float32", "shape": (6,), "names": JOINT_NAMES}
    return {"observation.state": joints, "observation.images.front": dict(image),
            "observation.images.external": dict(image), "action": dict(joints)}


def build(staging: Path, root: Path, repo_id: str) -> int:
    from lerobot.configs.video import RGBEncoderConfig
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    info = json.loads((staging / "info.json").read_text())
    files = sorted(staging.glob("episode_*.npz"))
    if not files:
        print("no successful demonstration in the recording; the dataset is unchanged")
        return 0
    fps, encoder = int(info["fps"]), RGBEncoderConfig(vcodec="h264")
    if (root / "meta" / "info.json").is_file():
        dataset = LeRobotDataset.resume(repo_id=repo_id, root=root, batch_encoding_size=1, rgb_encoder=encoder)
        if int(dataset.fps) != fps:
            raise ValueError(f"{root} is {dataset.fps} frames per second and this recording is {fps}: "
                             "use another --dataset-root")
    elif root.exists():
        raise FileExistsError(f"{root} exists and is not a LeRobot dataset")
    else:
        dataset = LeRobotDataset.create(repo_id=repo_id, fps=fps, features=features(), root=root,
                                        robot_type="so101_follower", use_videos=True, batch_encoding_size=1,
                                        rgb_encoder=encoder)
    try:
        for file in files:
            episode = np.load(file)
            arrays = {k: episode[k] for k in ("action", "state", "front", "external")}
            for i in range(len(arrays["action"])):
                dataset.add_frame({"action": arrays["action"][i], "observation.state": arrays["state"][i],
                                   "observation.images.front": arrays["front"][i],
                                   "observation.images.external": arrays["external"][i], "task": info["task"]})
            dataset.save_episode(parallel_encoding=False)
            print(f"saved {file.stem} ({len(arrays['action'])} frames)")
    finally:
        dataset.finalize()
    print(f"dataset: {root}")
    return len(files)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="step", required=True)
    one = sub.add_parser("unpack")
    one.add_argument("hdf5", type=Path)
    one.add_argument("staging", type=Path)
    one.add_argument("--seeed-scripts", type=Path, required=True)
    one.add_argument("--task-name")
    two = sub.add_parser("build")
    two.add_argument("staging", type=Path)
    two.add_argument("--dataset-root", type=Path, required=True)
    two.add_argument("--repo-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.step == "unpack":
            unpack(args.hdf5, args.staging, args.seeed_scripts, args.task_name)
        else:
            build(args.staging, args.dataset_root.resolve(), args.repo_id)
    except (OSError, ValueError, KeyError) as exc:
        print(f"conversion failed: {exc}\nThe recording is kept; run the conversion again with `teleop convert`.",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
