"""Task 1.5 throwaway check: SO-101 clutch, gripper and session state manager, no Isaac Lab.

Buttons:  right A = run/pause toggle, right B = reset, right A and B together = kill (stop).
          Right grip = clutch, right trigger = gripper. Stop with Ctrl+C.
The output pose is in headset space (no rebase to the robot), so only its changes matter here.
"""
import time

import numpy as np

from isaaccapture.retargeters import SO101ClutchRetargeter, SO101GripperRetargeter
from isaaccapture.retargeting_engine.deviceio_source_nodes import ControllersSource
from isaaccapture.retargeting_engine.interface import OutputCombiner
from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex
from isaaccapture.teleop_session_manager import (
    DefaultTeleopStateManager,
    TeleopSession,
    TeleopSessionConfig,
    create_bool_selector,
)

HOME = np.eye(4)
HOME[:3, 3] = [0.20, 0.0, 0.15]

controllers = ControllersSource(name="controllers")
R, L = ControllersSource.RIGHT, ControllersSource.LEFT


def button(source, index, name):
    return create_bool_selector(
        controllers.output(source), name=name, selector_fn=lambda g, i=index: float(g[i])
    )


run_toggle = button(R, ControllerInputIndex.PRIMARY_CLICK, "run_toggle")
reset_btn = button(R, ControllerInputIndex.SECONDARY_CLICK, "reset_btn")
kill_btn = create_bool_selector(
    controllers.output(R),
    name="kill_btn",
    selector_fn=lambda g: float(
        g[ControllerInputIndex.PRIMARY_CLICK] > 0.5 and g[ControllerInputIndex.SECONDARY_CLICK] > 0.5
    ),
)
state_mgr = DefaultTeleopStateManager(name="state")
control = state_mgr.connect(
    {
        "kill_button": kill_btn.output("value"),
        "run_toggle_button": run_toggle.output("value"),
        "reset_button": reset_btn.output("value"),
    }
)

clutch = SO101ClutchRetargeter(name="clutch", home_base_T_ee=HOME)
clutch_c = clutch.connect({R: controllers.output(R)})
gripper = SO101GripperRetargeter(name="gripper")
gripper_c = gripper.connect({R: controllers.output(R)})
pipeline = OutputCombiner({"ee_pose": clutch_c.output("ee_pose"), "gripper": gripper_c.output("gripper_command")})

config = TeleopSessionConfig(app_name="so101-check-clutch", pipeline=pipeline, teleop_control_pipeline=control)
last = 0.0
with TeleopSession(config) as session:
    while True:
        result = session.step()
        now = time.monotonic()
        if now - last < 0.25:
            continue
        last = now
        pose = np.asarray(result["ee_pose"][0])
        print(
            f"state={getattr(session._last_execution_state, 'value', session._last_execution_state)!s:8} "
            f"engaged={clutch.is_engaged!s:5} pos={np.round(pose[:3], 3)} jaw={float(result['gripper'][0]):.2f}",
            flush=True,
        )
