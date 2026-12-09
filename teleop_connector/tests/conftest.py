import numpy as np
import pytest

from teleop_connector.robots.so101 import So101Control, So101Settings


class LinearKinematics:
    """Stand-in solver for logic tests: tip = origin + joints[:3] / 100 (metres)."""
    origin = np.array([0.2, 0.0, 0.1])

    def fk(self, joints_deg):
        T = np.eye(4)
        T[:3, 3] = self.origin + np.asarray(joints_deg, float)[:3] / 100.0
        return T

    def ik(self, joints_deg, pose):
        out = np.array(joints_deg, float)
        out[:3] = (pose[:3, 3] - self.origin) * 100.0
        return out


class PassThroughLimiter:
    """Stand-in for LeRobot's EEBoundsAndSafety: box clip and per-step limit (same behaviour)."""
    def __init__(self, lo, hi, step):
        self.lo, self.hi, self.step, self._last_pos = np.array(lo), np.array(hi), step, None

    def action(self, a):
        p = np.clip([a["ee.x"], a["ee.y"], a["ee.z"]], self.lo, self.hi)
        d = p - self._last_pos
        n = float(np.linalg.norm(d))
        if n > self.step:
            p = self._last_pos + d * self.step / n
        a.update({"ee.x": p[0], "ee.y": p[1], "ee.z": p[2]})
        return a


@pytest.fixture
def settings():
    return So101Settings(workspace_min=(0.0, -0.5, 0.0), workspace_max=(0.5, 0.5, 0.5), max_ee_step_m=0.01)


@pytest.fixture
def control(settings):
    s = settings
    return So101Control(s, LinearKinematics(), PassThroughLimiter(s.workspace_min, s.workspace_max, s.max_ee_step_m))
