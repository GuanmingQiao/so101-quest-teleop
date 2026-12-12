"""Isaac Lab's SO-101 cube stacking (Quest controller) with a wrist and an external camera.

Adds to the "policy" observations, which Isaac Lab's recorder saves for every step: both camera images, the absolute
joint positions in the order of JOINTS, and the joint position targets the robot was commanded (the inverse kinematics
result, which the stock recorder does not save).

Cameras: the wrist camera is the one already in the robot's USD file (`wowrobo_2MP_camera`, modelled on the real
SO-101 mount), not a new one. The external camera is a top-down view above the cube workspace; its pose is a first
choice, to be adjusted on screen (task 3.4 of the change).
"""
import isaaclab.sim as sim_utils
from isaaclab.managers import EventTermCfg as EventTerm
from isaaclab.managers import ObservationTermCfg as ObsTerm
from isaaclab.managers import SceneEntityCfg
from isaaclab.sensors import CameraCfg
from isaaclab.utils import configclass

from isaaclab_tasks.contrib.stack import mdp
from isaaclab_tasks.contrib.stack.config.so101 import stack_ik_abs_env_cfg
from isaaclab_tasks.utils.presets import MultiBackendRendererCfg, set_isaac_rtx_global_settings

JOINTS = ["shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"]
WIDTH, HEIGHT = 640, 480  # as the Seeed recordings, never lowered
XR_RESOLUTION = 0.5  # headset render resolution multiplier (the recorded cameras are not affected)


def joint_pos_target(env, asset_cfg: SceneEntityCfg = SceneEntityCfg("robot")):
    """The joint position targets last written to the robot (after inverse kinematics)."""
    return env.scene[asset_cfg.name].data.joint_pos_target.torch[:, asset_cfg.joint_ids]


def set_render_settings(env, env_ids, xr_resolution: float):
    """Startup event: cheaper headset rendering. Runs once, after the simulator is up and before XR starts.

    Lowers the Kit XR render resolution and switches off post effects (bloom, depth of field, motion blur, chromatic
    aberration), as the Seeed project's patch does. The recorded camera size is set on the cameras and stays 640x480.
    """
    import carb.settings

    settings = carb.settings.get_settings()
    for profile in ("ar", "vr"):
        settings.set_float(f"/persistent/xr/profile/{profile}/render/resolutionMultiplier", xr_resolution)
    for key in ("bloom", "dof", "motionBlur", "chromaticAberration"):
        settings.set_int(f"/rtx/post/{key}/enabled", 0)
    print(
        "[teleop_isaaclab] XR render resolution multiplier",
        settings.get("/persistent/xr/profile/ar/render/resolutionMultiplier"),
        "| post effects off | render_interval",
        env.cfg.sim.render_interval,
        "| decimation",
        env.cfg.decimation,
    )


def _camera(prim_path: str, focal_length: float, offset: CameraCfg.OffsetCfg) -> CameraCfg:
    return CameraCfg(
        renderer_cfg=MultiBackendRendererCfg().rtx,
        prim_path=prim_path,
        update_period=0.0,
        width=WIDTH,
        height=HEIGHT,
        data_types=["rgb"],
        offset=offset,
        spawn=sim_utils.PinholeCameraCfg(
            focal_length=focal_length, focus_distance=400.0, horizontal_aperture=20.955, clipping_range=(0.02, 4.0)
        ),
    )


def add_cameras(cfg) -> None:
    # Wrist: the camera that is part of the robot asset (spawn=None reads it instead of creating one). Its pose and
    # lens (focal length 13.6, 640x480) come from the asset, so the offset below is ignored.
    cfg.scene.wrist_cam = CameraCfg(
        renderer_cfg=MultiBackendRendererCfg().rtx,
        prim_path="{ENV_REGEX_NS}/Robot/gripper/wowrobo_2MP_camera",
        update_period=0.0,
        width=WIDTH,
        height=HEIGHT,
        data_types=["rgb"],
        spawn=None,
    )
    # External: straight down from 1.25 m, centred at x = 0.10 m, so the view holds everything the arm can reach (about
    # 0.4 m from the base at the origin, mostly forward; the cubes are at x 0.15 to 0.30 m, y +-0.10 m). ROS
    # convention, rotation (x, y, z, w) = 180 degrees about (1, -1, 0): optical axis down, image up is world +X (away
    # from the robot base), image right is world -Y. At 1.25 m the view covers 1.09 m (y) by 0.82 m (x), so x from
    # -0.31 to 0.51 m; a 4 cm cube is about 23 pixels wide.
    cfg.scene.external_cam = _camera(
        "{ENV_REGEX_NS}/teleop_external_cam",
        24.0,
        CameraCfg.OffsetCfg(pos=(0.10, 0.0, 1.25), rot=(0.70711, -0.70711, 0.0, 0.0), convention="ros"),
    )
    cfg.num_rerenders_on_reset = 3
    for camera in (cfg.scene.wrist_cam, cfg.scene.external_cam):
        # DLAA also cleans the render noise: with anti-aliasing off the recorded images were badly grainy.
        set_isaac_rtx_global_settings(camera.renderer_cfg, antialiasing_mode="DLAA")

    # One render per environment step instead of about two (the stack task renders every 2nd physics step but steps the
    # environment every 5th); each render redraws the headset view and both cameras.
    cfg.sim.render_interval = cfg.decimation
    cfg.events.set_render_settings = EventTerm(
        func=set_render_settings, mode="startup", params={"xr_resolution": XR_RESOLUTION}
    )

    policy = cfg.observations.policy
    for name in ("wrist_cam", "external_cam"):
        setattr(
            policy,
            name,
            ObsTerm(func=mdp.image_rgb, params={"sensor_cfg": SceneEntityCfg(name), "normalize": False}),
        )
    ordered = SceneEntityCfg("robot", joint_names=JOINTS, preserve_order=True)
    policy.joint_pos_abs = ObsTerm(func=mdp.joint_pos, params={"asset_cfg": ordered})
    policy.joint_pos_target = ObsTerm(func=joint_pos_target, params={"asset_cfg": ordered})
    policy.concatenate_terms = False


@configclass
class SO101ControllerCamerasEnvCfg(stack_ik_abs_env_cfg.SO101CubeStackEnvCfg):
    def __post_init__(self):
        super().__post_init__()
        add_cameras(self)
