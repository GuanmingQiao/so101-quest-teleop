"""Tasks 3.3 and 3.4: workspace and step limits, joint limits, and the JointIntent path.
Real LeRobot kinematics and limiter are used for the limit tests."""
import numpy as np
import pytest

from teleop_connector.intents import ARM_JOINTS, EndEffectorIntent, JointIntent
from teleop_connector.robots.so101 import SIM_RANGES_DEG, So101Control, So101Settings


@pytest.fixture(scope="module")
def real():
    pytest.importorskip("placo")
    pytest.importorskip("lerobot.model.kinematics")
    pytest.importorskip("lerobot.robots.so_follower.robot_kinematic_processor")
    return True


def make(real, **overrides):
    return So101Control(So101Settings(**overrides))


def drive(control, position, ticks, gripper=0.0):
    """Hold the hand at `position` (orientation as at home) and return per-tick tip positions and commands."""
    _, quat = control.measured_pose()
    tips, commands = [], [control.hold()]
    for _ in range(ticks):
        commands.append(control.step(EndEffectorIntent(tuple(position), tuple(quat), gripper, True)))
        tips.append(control.measured_pose()[0])
    return np.array(tips), commands


def max_joint_step(commands):
    arr = np.array([c.joints_deg[:5] for c in commands])
    return np.abs(np.diff(arr, axis=0)).max()


def test_target_beyond_workspace_stays_at_boundary(real):
    c = make(real)
    s = c.s
    tips, commands = drive(c, (3.0, 0.0, 0.2), 300)
    assert tips[:, 0].max() <= s.workspace_max[0] + 0.004     # box edge plus solver tolerance
    assert max_joint_step(commands) <= s.max_joint_step_deg + 1e-6


def test_target_below_table_stays_above_table(real):
    c = make(real)
    tips, _ = drive(c, (0.3, 0.0, -0.3), 300)
    assert tips[:, 2].min() >= c.s.workspace_min[2] - 0.004
    assert tips[:, 2].min() > -0.0024          # above the table top, which is z = -0.0024 in this frame


def test_sudden_jump_is_approached_no_faster_than_the_step_limit(real):
    c = make(real)
    start = c.measured_pose()[0]
    tips, commands = drive(c, (start[0], start[1] + 0.15, start[2]), 100)
    steps = np.linalg.norm(np.diff(np.vstack([start, tips]), axis=0), axis=1)
    assert steps.max() <= c.s.max_ee_step_m * 1.6          # step limit plus solver error
    assert tips[-1][1] > start[1] + 0.12                   # and it does get there


def test_unreachable_pose_moves_nearby_without_joint_flips(real):
    c = make(real, workspace_max=(2.0, 2.0, 2.0), workspace_min=(-2.0, -2.0, -2.0))
    tips, commands = drive(c, (1.2, 0.0, 0.2), 400)
    arr = np.array([cmd.joints_deg for cmd in commands])
    assert np.all(np.isfinite(arr))
    assert max_joint_step(commands) <= c.s.max_joint_step_deg + 1e-6
    for i, joint in enumerate(ARM_JOINTS):
        lo, hi = SIM_RANGES_DEG[joint]
        assert arr[:, i].min() >= lo - 1e-9 and arr[:, i].max() <= hi + 1e-9
    assert np.linalg.norm(tips[-1] - np.array([1.2, 0, 0.2])) < np.linalg.norm(c.measured_pose()[0] * 0 + np.array([0.391, 0, 0.2265]) - np.array([1.2, 0, 0.2]))


# ---- Task 3.4: joint intents go through no inverse kinematics --------------------------
class ExplodingKinematics:
    def fk(self, joints_deg):
        raise AssertionError("FK/IK must not be used for a JointIntent")

    ik = fk


class NoLimiter:
    def action(self, a):
        raise AssertionError("EE limiter must not be used for a JointIntent")


def test_joint_intent_applies_joint_limits_and_does_not_call_ik():
    c = So101Control(So101Settings(max_joint_step_deg=500.0), ExplodingKinematics(), NoLimiter())
    out = c.step(JointIntent({"shoulder_pan": 200.0, "elbow_flex": -300.0, "wrist_roll": 50.0}, gripper=1.0))
    d = out.as_dict()
    assert d["shoulder_pan"] == SIM_RANGES_DEG["shoulder_pan"][1]
    assert d["elbow_flex"] == SIM_RANGES_DEG["elbow_flex"][0]
    assert d["wrist_roll"] == 50.0
    assert d["gripper"] == 0.0      # closedness 1.0 -> jaw closed


def test_joint_intent_step_is_limited_and_unknown_joint_rejected():
    c = So101Control(So101Settings(), ExplodingKinematics(), NoLimiter())
    assert c.step(JointIntent({"shoulder_pan": 90.0})).joints_deg[0] == 4.0
    with pytest.raises(KeyError):
        c.step(JointIntent({"wrist_twist": 1.0}))


def test_reset_returns_home_within_limits_and_ignores_old_input(control):
    # control fixture: logic stand-ins (no LeRobot needed)
    for _ in range(30):
        control.step(JointIntent({"shoulder_pan": 40.0}))
    assert control.hold().joints_deg[0] > 20
    cmd = control.reset()
    steps = 0
    while control.hold().joints_deg[0] > 0.5 and steps < 100:
        previous = control.hold().joints_deg[0]
        cmd = control.step(JointIntent({"shoulder_pan": 40.0}, engaged=True))   # old motion must not be applied
        assert cmd.joints_deg[0] <= previous
        steps += 1
    assert cmd.joints_deg[:5] == control.home.joints_deg[:5]
    # still engaged after arriving: ignored until the clutch is released once
    assert control.step(JointIntent({"shoulder_pan": 40.0}, engaged=True)).joints_deg[0] == 0.0
    control.step(JointIntent({}, engaged=False))
    assert control.step(JointIntent({"shoulder_pan": 40.0}, engaged=True)).joints_deg[0] == 4.0


def test_no_windup_after_pushing_beyond_the_workspace(real):
    """Hand goes far past the top of the workspace, then comes back: the arm must start down at once."""
    c = make(real)
    start, quat = c.measured_pose()
    quat = tuple(quat)
    def hand(dz, ticks):
        for _ in range(ticks):
            c.step(EndEffectorIntent(tuple(start + np.array([0, 0, dz])), quat, 0.0, True))
        return c.measured_pose()[0][2]
    top = hand(0.60, 120)                 # 0.6 m above home is far outside the box (z max 0.40)
    assert top < c.s.workspace_max[2] + 0.015      # held at the box top or the arm's reach, whichever is lower
    back = hand(0.45, 40)                 # hand comes down 15 cm, still above the box top
    assert back < top - 0.03, "arm should already be coming down"


def test_hand_travel_below_the_floor_is_remembered(real):
    """Pushing past the table and easing back must not lift the arm until the hand is back above it."""
    c = make(real)
    _, quat = c.measured_pose()
    quat = tuple(quat)

    def hand(z, ticks=150):
        for _ in range(ticks):
            c.step(EndEffectorIntent((0.25, 0.0, z), quat, 0.0, True))
        return c.measured_pose()[0][2]

    floor = c.s.workspace_min[2]
    hand(0.10)
    down = hand(floor - 0.05)                      # 5 cm past the floor
    assert down == pytest.approx(floor, abs=0.004)
    assert hand(floor - 0.02) == pytest.approx(down, abs=0.002)   # easing up 3 cm: stays down
    assert hand(floor) == pytest.approx(down, abs=0.002)
    assert hand(floor + 0.03) == pytest.approx(floor + 0.03, abs=0.004)   # above it: follows again


def test_gripper_also_obeys_the_step_limit():
    from teleop_connector.intents import JointIntent

    control = So101Control()
    before = control.hold().joints_deg[5]
    after = control.step(JointIntent({}, 1.0, True)).joints_deg[5]
    assert abs(after - before) <= control.s.max_joint_step_deg + 1e-9
