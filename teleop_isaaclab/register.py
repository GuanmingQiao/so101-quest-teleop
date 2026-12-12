"""Registers the camera task with gymnasium.

This module imports nothing from Isaac Lab on purpose: Isaac Lab calls it before the simulator starts, when
importing `isaaclab.sim` would fail. The environment configuration is resolved later, by name, once the simulator is up.
"""
import gymnasium as gym

CAMERAS_TASK_ID = "Local-Stack-Cube-SO101-IK-Abs-Cameras-v0"


def register_tasks():
    if CAMERAS_TASK_ID in gym.registry:
        return None
    gym.register(
        id=CAMERAS_TASK_ID,
        entry_point="isaaclab.envs:ManagerBasedRLEnv",
        kwargs={"env_cfg_entry_point": "teleop_isaaclab.so101_cameras:SO101ControllerCamerasEnvCfg"},
        disable_env_checker=True,
    )
    return None  # no extra command-line arguments for Isaac Lab to parse
