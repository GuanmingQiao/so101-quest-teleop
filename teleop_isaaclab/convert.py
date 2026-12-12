#!/usr/bin/env python3
"""Turn an Isaac Lab recording (HDF5) into a LeRobot dataset, using an output device description.

Two steps, because no single environment has both libraries:

    unpack  RECORDING.hdf5 STAGING --device DEVICE.toml   Isaac Lab's Python (has h5py): one .npz per episode
    build   STAGING --dataset-root DIR --repo-id ID --device DEVICE.toml   connector Python (has LeRobot)

The HDF5 file is only read. Which fields are read, joint names and units, and the cameras all come from the device
description (teleop_isaaclab/devices/*.toml); this file names none of them. Per frame t the state is the position at t
and the action is the target recorded `action_shift` steps later; the last frames are dropped. The frame rate is
1 / (dt * decimation) of the recording and nothing is resampled.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path

import numpy as np

DEFAULT_DEVICE = Path(__file__).resolve().parent / "devices" / "so101.toml"


def load_device(path: Path = DEFAULT_DEVICE) -> dict:
    device = tomllib.loads(Path(path).read_text())
    for key in ("device", "input", "joints", "cameras"):
        if key not in device:
            raise ValueError(f"{path}: missing [{key}]")
    return device


def joint_names(device: dict) -> list[str]:
    return [f"{j['name']}.pos" for j in device["joints"]]


def to_device_units(radians: np.ndarray, device: dict) -> tuple[np.ndarray, int]:
    """(N, joints) radians to the device's units, and how many values were outside the range and clamped."""
    if device["device"]["unit"] != "range100":
        raise ValueError(f"unknown unit convention {device['device']['unit']!r}")
    joints = device["joints"]
    degrees = np.degrees(np.asarray(radians, float))
    if degrees.ndim != 2 or degrees.shape[1] != len(joints):
        raise ValueError(f"expected (N, {len(joints)}) joint values, got {degrees.shape}")
    degrees = degrees * np.array([j["sign"] for j in joints]) + np.array([j["offset_deg"] for j in joints])
    lower = np.array([j["min_deg"] for j in joints], float)
    upper = np.array([j["max_deg"] for j in joints], float)
    normalized = (degrees - lower) / (upper - lower)
    clamped = int(np.sum((normalized < -1e-6) | (normalized > 1 + 1e-6)))
    normalized = np.clip(normalized, 0.0, 1.0)
    unipolar = np.array([bool(j.get("unipolar", False)) for j in joints])
    raw = np.where(unipolar, normalized * 100.0, normalized * 200.0 - 100.0)
    return raw.astype(np.float32), clamped


def align(state: np.ndarray, action: np.ndarray, images: dict[str, np.ndarray], shift: int):
    """State, action and images per frame: the action is the target recorded `shift` steps later."""
    n = len(state)
    if len(action) != n or any(len(v) != n for v in images.values()):
        raise ValueError("positions, targets and images have different lengths")
    if n <= shift:
        raise ValueError(f"an episode needs more than {shift} step(s), has {n}")
    stop = n - shift
    return state[:stop], action[shift:], {k: v[:stop] for k, v in images.items()}


def frame_rate(env_args: dict) -> int:
    sim = env_args.get("sim_args") or {}
    try:
        rate = 1.0 / (float(sim["dt"]) * int(sim["decimation"]))
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("the recording does not say its time step (env_args.sim_args dt and decimation)") from exc
    if not math.isclose(rate, round(rate), abs_tol=1e-6):
        raise ValueError(f"frame rate {rate} is not a whole number")
    return int(round(rate))


def unpack(hdf5: Path, staging: Path, device: dict, task: str | None = None) -> int:
    import h5py

    spec_in = device["input"]
    cameras = device["cameras"]
    staging.mkdir(parents=True, exist_ok=True)
    clamped_total, episodes, unsuccessful = 0, 0, 0
    with h5py.File(hdf5, "r") as file:
        data = file["data"]
        env_args = json.loads(data.attrs["env_args"])
        fps = frame_rate(env_args)
        for name in sorted(data, key=lambda n: int(n.rsplit("_", 1)[1])):
            demo = data[name]
            if "success" in demo.attrs and not demo.attrs["success"]:
                unsuccessful += 1
            wanted = [spec_in["state"], spec_in["action"], *(c["source"] for c in cameras)]
            missing = [k for k in wanted if k not in demo]
            if missing:
                raise ValueError(f"{name} has no {', '.join(missing)}: record with the camera task")
            images = {}
            for cam in cameras:
                array = np.asarray(demo[cam["source"]], np.uint8)
                if array.shape[1:] != (cam["height"], cam["width"], 3):
                    raise ValueError(f"{name}: {cam['name']} images are {array.shape[1:]}, "
                                     f"not {(cam['height'], cam['width'], 3)}")
                images[cam["name"]] = array
            state, action, images = align(np.asarray(demo[spec_in["state"]]), np.asarray(demo[spec_in["action"]]),
                                          images, int(spec_in["action_shift"]))
            state, c1 = to_device_units(state, device)
            action, c2 = to_device_units(action, device)
            clamped_total += c1 + c2
            np.savez(staging / f"episode_{episodes:05d}.npz", state=state, action=action,
                     **{f"image_{k}": v for k, v in images.items()})
            episodes += 1
    default_task = env_args.get("env_name", "teleoperation")
    (staging / "info.json").write_text(json.dumps({"fps": fps, "task": task or default_task, "episodes": episodes}))
    print(f"unpacked {episodes} episode(s) at {fps} frames per second")
    if unsuccessful:
        print(f"note: {unsuccessful} episode(s) did not end in a success: samples, not demonstrations")
    if clamped_total:
        print(f"warning: {clamped_total} value(s) were outside the device ranges and were clamped")
    return episodes


def features(device: dict) -> dict:
    names = joint_names(device)
    joints = {"dtype": "float32", "shape": (len(names),), "names": names}
    out = {"observation.state": joints}
    for cam in device["cameras"]:
        out[f"observation.images.{cam['name']}"] = {
            "dtype": "video", "shape": (cam["height"], cam["width"], 3), "names": ["height", "width", "channels"]}
    out["action"] = dict(joints)
    return out


def build(staging: Path, root: Path, repo_id: str, device: dict) -> int:
    from lerobot.configs.video import RGBEncoderConfig
    from lerobot.datasets.lerobot_dataset import LeRobotDataset

    info = json.loads((staging / "info.json").read_text())
    files = sorted(staging.glob("episode_*.npz"))
    if not files:
        print("no episode in the recording; the dataset is unchanged")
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
        dataset = LeRobotDataset.create(repo_id=repo_id, fps=fps, features=features(device), root=root,
                                        robot_type=device["device"]["robot_type"], use_videos=True,
                                        batch_encoding_size=1, rgb_encoder=encoder)
    try:
        for file in files:
            episode = np.load(file)
            for i in range(len(episode["action"])):
                frame = {"action": episode["action"][i], "observation.state": episode["state"][i],
                         "task": info["task"]}
                for cam in device["cameras"]:
                    frame[f"observation.images.{cam['name']}"] = episode[f"image_{cam['name']}"][i]
                dataset.add_frame(frame)
            dataset.save_episode(parallel_encoding=False)
            print(f"saved {file.stem} ({len(episode['action'])} frames)")
    finally:
        dataset.finalize()
    print(f"dataset: {root}")
    return len(files)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--device", type=Path, default=DEFAULT_DEVICE, help="output device description (TOML)")
    sub = parser.add_subparsers(dest="step", required=True)
    one = sub.add_parser("unpack")
    one.add_argument("hdf5", type=Path)
    one.add_argument("staging", type=Path)
    one.add_argument("--task-name")
    two = sub.add_parser("build")
    two.add_argument("staging", type=Path)
    two.add_argument("--dataset-root", type=Path, required=True)
    two.add_argument("--repo-id", required=True)
    args = parser.parse_args(argv)
    try:
        device = load_device(args.device)
        if args.step == "unpack":
            unpack(args.hdf5, args.staging, device, args.task_name)
        else:
            build(args.staging, args.dataset_root.resolve(), args.repo_id, device)
    except (OSError, ValueError, KeyError) as exc:
        print(f"conversion failed: {exc}\nThe recording is unchanged; run the conversion again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
