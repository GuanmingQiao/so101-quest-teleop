"""Task 1.3 throwaway check: print the right controller's pose, squeeze and trigger.

Run with CloudXR started and the Quest 3 connected. Stop with Ctrl+C.
"""
import time

from isaaccapture.retargeting_engine.deviceio_source_nodes import ControllersSource
from isaaccapture.retargeting_engine.interface import OutputCombiner
from isaaccapture.retargeting_engine.tensor_types import ControllerInputIndex
from isaaccapture.teleop_session_manager import TeleopSession, TeleopSessionConfig

controllers = ControllersSource(name="controllers")
pipeline = OutputCombiner({"right": controllers.output(ControllersSource.RIGHT)})
config = TeleopSessionConfig(app_name="so101-check-controller", pipeline=pipeline)

names = [i.name for i in ControllerInputIndex]
print("controller fields:", names)

with TeleopSession(config) as session:
    last = 0.0
    while True:
        result = session.step()
        group = result["right"]
        now = time.monotonic()
        if now - last < 0.25:
            continue
        last = now
        if group.is_none:
            print("right controller: not tracked")
            continue
        values = {n: group[ControllerInputIndex[n]] for n in names}
        keep = [n for n in names if ("POSITION" not in n and "ORIENTATION" not in n)]
        print({n: values[n] for n in keep})
