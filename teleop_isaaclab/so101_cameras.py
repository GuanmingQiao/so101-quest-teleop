"""Isaac Lab's SO-101 cube stacking with a wrist and an external camera, for recording datasets.

Adds to the "policy" observations, which the recorder saves: both images, the joint positions and
the joint targets. The converter takes the target one step later as the action (design D13).

The camera poses are first guesses, to be adjusted on screen.
"""
import isaaclab.sim as sim_utils
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.sensors import CameraCfg
from isaaclab.utils import configclass

from isaaclab_tasks.contrib.stack import mdp
from isaaclab_tasks.contrib.stack.config.so101 import stack_ik_abs_env_cfg, stack_joint_teleop_env_cfg
from isaaclab_tasks.utils.presets import MultiBackendRendererCfg, set_isaac_rtx_global_settings

JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
WIDTH, HEIGHT = 640, 480      # as the Seeed recordings


def joint_pos_target(env, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")):
    return env.scene[asset_cfg.name].data.joint_pos_target.torch[:, asset_cfg.joint_ids]


def _camera(prim_path: str, focal_length: float, offset: CameraCfg.OffsetCfg) -> CameraCfg:
    return CameraCfg(
        renderer_cfg=MultiBackendRendererCfg().rtx, prim_path=prim_path, update_period=0.0,
        width=WIDTH, height=HEIGHT, data_types=["rgb"], offset=offset,
        spawn=sim_utils.PinholeCameraCfg(focal_length=focal_length, focus_distance=400.0,
                                         horizontal_aperture=20.955, clipping_range=(0.02, 4.0)),
    )


def add_cameras(cfg) -> None:
    # The jaws point along the gripper link's -Z; this sits beside them, tilted towards the tips.
    cfg.scene.wrist_cam = _camera(
        "{ENV_REGEX_NS}/Robot/gripper/teleop_wrist_cam", 14.0,
        CameraCfg.OffsetCfg(pos=(0.0, 0.07, 0.0), rot=(-0.30071, 0.0, 0.0, 0.95372), convention="opengl"))
    # In front of the table looking back at the cubes, 30 degrees down.
    cfg.scene.external_cam = _camera(
        "{ENV_REGEX_NS}/teleop_external_cam", 24.0,
        CameraCfg.OffsetCfg(pos=(0.74, 0.0, 0.33), rot=(-0.61237, -0.61237, 0.35355, 0.35355), convention="ros"))
    cfg.num_rerenders_on_reset = 3
    for camera in (cfg.scene.wrist_cam, cfg.scene.external_cam):
        set_isaac_rtx_global_settings(camera.renderer_cfg, antialiasing_mode="DLAA")

    policy = cfg.observations.policy
    for name in ("wrist_cam", "external_cam"):
        setattr(policy, name, ObsTerm(func=mdp.image_rgb,
                                      params={"sensor_cfg": SceneEntityCfg(name), "normalize": False}))
    ordered = SceneEntityCfg("robot", joint_names=JOINTS, preserve_order=True)
    policy.joint_pos_abs = ObsTerm(func=mdp.joint_pos, params={"asset_cfg": ordered})
    policy.joint_pos_target = ObsTerm(func=joint_pos_target, params={"asset_cfg": ordered})
    policy.concatenate_terms = False


@configclass
class SO101ControllerCamerasEnvCfg(stack_ik_abs_env_cfg.SO101CubeStackEnvCfg):
    def __post_init__(self):
        super().__post_init__()
        add_cameras(self)


@configclass
class SO101LeaderCamerasEnvCfg(stack_joint_teleop_env_cfg.SO101CubeStackEnvCfg):
    def __post_init__(self):
        super().__post_init__()
        add_cameras(self)
