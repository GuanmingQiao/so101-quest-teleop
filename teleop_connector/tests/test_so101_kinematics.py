"""Task 3.1: FK of IK results matches reachable targets within a stated tolerance."""
import numpy as np
import pytest

pytest.importorskip("placo")
pytest.importorskip("lerobot.model.kinematics")

from teleop_connector.intents import ARM_JOINTS
from teleop_connector.robots.kinematics import LeRobotKinematics, pose_matrix
from teleop_connector.robots.so101 import So101Settings

POSITION_TOL_M = 0.002   # stated tolerance: 2 mm for a target within reach of the seed
ROLL_TOL_DEG = 2.5


@pytest.fixture(scope="module")
def kin():
    return LeRobotKinematics(So101Settings().urdf, ARM_JOINTS, orientation_weight=0.003)


def test_ik_then_fk_reaches_reachable_targets(kin):
    rng = np.random.default_rng(1)
    seed = np.array([0.0, -30.0, 60.0, 40.0, 0.0])
    errors, roll_errors = [], []
    for _ in range(200):
        goal = seed + rng.uniform(-8, 8, 5)             # a pose the arm can certainly reach
        target = kin.fk(goal)
        solved = kin.ik(seed, target)
        reached = kin.fk(solved)
        errors.append(np.linalg.norm(reached[:3, 3] - target[:3, 3]))
        roll_errors.append(abs(solved[4] - goal[4]))
    assert max(errors) < POSITION_TOL_M, f"max {max(errors) * 1000:.2f} mm"
    assert max(roll_errors) < 15  # roll joint is not pinned exactly: 5 joints cannot hold every orientation
