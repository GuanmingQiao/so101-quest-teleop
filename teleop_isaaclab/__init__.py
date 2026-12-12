"""Our Isaac Lab tasks, added to Isaac Lab's without changing it.

`teleop` loads them with `--external_callback teleop_isaaclab.register`. Registration only names the
config classes; nothing from Isaac is imported until a task is built.
"""
import gymnasium as gym

# task -> "module:config class" inside this package
TASKS = {
    "Teleop-Stack-Cube-SO101-IK-Abs-Cameras-v0": "so101_cameras:SO101ControllerCamerasEnvCfg",
    "Teleop-Stack-Cube-SO101-Joint-Teleop-Cameras-v0": "so101_cameras:SO101LeaderCamerasEnvCfg",
}


def register() -> None:
    for task, config in TASKS.items():
        if task not in gym.registry:
            gym.register(id=task, entry_point="isaaclab.envs:ManagerBasedRLEnv",
                         kwargs={"env_cfg_entry_point": f"{__name__}.{config}"}, disable_env_checker=True)
