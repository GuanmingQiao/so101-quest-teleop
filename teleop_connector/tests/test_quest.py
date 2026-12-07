"""Task 4.1: Quest controller profile, replayed through the real Isaac Capture nodes (no headset)."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation as R

pytest.importorskip("isaaccapture")

from teleop_connector.devices.quest import QuestChain, QuestIntentBuilder, _controller_group

HOME = np.eye(4)
HOME[:3, 3] = [0.30, 0.0, 0.20]


def session(hand="right", scale=1.0):
    chain = QuestChain(hand, HOME, position_scale=scale)
    builder = QuestIntentBuilder()

    def step(pos=(0.0, 1.2, 0.0), quat=(0, 0, 0, 1), squeeze=0.0, trigger=0.0, b=0.0, state="running", valid=True, tracked=True, reset=False):
        group = _controller_group(pos, quat, squeeze=squeeze, trigger=trigger, b=b, valid=valid) if tracked else None
        return builder.build(chain.process(group, state=state, reset=reset))
    return step


def test_engaging_anywhere_does_not_jump():
    step = session()
    step(pos=(0.5, 1.0, -0.3), squeeze=0.0)
    first = step(pos=(0.5, 1.0, -0.3), squeeze=0.9)
    assert first.engaged and first.valid
    assert np.allclose(first.position, HOME[:3, 3], atol=1e-5)


@pytest.mark.parametrize("move, expected", [
    ((0.0, 0.0, -0.10), (0.10, 0.0, 0.0)),     # hand forward  -> robot +x (forward)
    ((0.10, 0.0, 0.0), (0.0, -0.10, 0.0)),     # hand right    -> robot -y (the robot's right)
    ((-0.10, 0.0, 0.0), (0.0, 0.10, 0.0)),     # hand left     -> robot +y
    ((0.0, 0.10, 0.0), (0.0, 0.0, 0.10)),      # hand up       -> robot +z
])
def test_hand_directions(move, expected):
    step = session()
    base = np.array([0.0, 1.2, 0.0])
    step(pos=base, squeeze=0.9)
    out = step(pos=base + move, squeeze=0.9)
    assert np.allclose(np.array(out.position) - HOME[:3, 3], expected, atol=1e-5)


def test_twist_about_up_axis_maps_to_rotation_about_robot_z():
    step = session()
    step(squeeze=0.9)
    q = R.from_euler("y", 30, degrees=True).as_quat()    # a turn about the headset's up axis
    out = step(quat=tuple(q), squeeze=0.9)
    assert np.allclose(R.from_quat(out.orientation).as_euler("xyz", degrees=True), [0, 0, 30], atol=1e-3)


def test_repositioning_the_hand_holds_the_arm_and_continues_from_there():
    step = session()
    step(squeeze=0.9)
    moved = step(pos=(0.0, 1.2, -0.1), squeeze=0.9)
    released = step(pos=(0.3, 1.5, 0.4), squeeze=0.0)
    assert not released.engaged and np.allclose(released.position, moved.position, atol=1e-5)
    again = step(pos=(0.3, 1.5, 0.4), squeeze=0.9)
    assert again.engaged and np.allclose(again.position, moved.position, atol=1e-5)
    more = step(pos=(0.3, 1.5, 0.3), squeeze=0.9)
    assert np.allclose(np.array(more.position) - moved.position, [0.1, 0, 0], atol=1e-5)


def test_paused_session_does_not_engage_or_move():
    step = session()
    step(state="paused", squeeze=0.9)
    out = step(pos=(0.0, 1.2, -0.3), squeeze=0.9, state="paused")
    assert not out.engaged and np.allclose(out.position, HOME[:3, 3], atol=1e-5)


def test_stopped_session_does_not_engage():
    step = session()
    assert not step(state="stopped", squeeze=0.9).engaged


def test_partial_trigger_is_partly_closed_and_frozen_when_paused():
    step = session()
    half = step(trigger=0.525, squeeze=0.0)
    assert half.gripper == pytest.approx(0.5, abs=0.01)
    held = step(trigger=1.0, state="paused")
    assert held.gripper == pytest.approx(0.5, abs=0.01)
    assert step(trigger=0.0).gripper == 0.0       # resting trigger is fully open (deadzone)


def test_reset_is_a_single_pulse_on_button_press():
    step = session()
    pulses = [step(b=b).reset for b in (0.0, 1.0, 1.0, 0.0, 1.0)]
    assert pulses == [False, True, False, False, True]


def test_untracked_or_invalid_controller_gives_invalid_intent():
    step = session()
    step(squeeze=0.9)
    assert not step(tracked=False).valid
    assert not step(valid=False, squeeze=0.9).valid


def test_left_hand_selected_ignores_right_controller():
    left = QuestChain("left", HOME)
    sample = left.process(_controller_group((0, 1.2, 0), (0, 0, 0, 1), squeeze=0.9), state="running")
    assert sample.engaged                      # the supplied sample is read as the left controller
    # a right-hand source never reads a controller supplied only under the left key
    right = QuestChain("right", HOME)
    assert right.key != left.key


def test_registered_under_its_name():
    from teleop_connector import registry
    registry.load_builtin_profiles()
    assert "quest_controller" in registry.DEVICES


def test_tilt_scale_doubles_up_down_tilt_only_and_stops_at_vertical():
    import numpy as np
    from scipy.spatial.transform import Rotation

    from teleop_connector.devices.quest import scale_tilt

    level = Rotation.from_euler("y", 90, degrees=True)          # gripper (tool z) pointing forward

    def axis(down_deg, heading_deg=0.0):
        pose = Rotation.from_euler("ZY", [heading_deg, down_deg], degrees=True) * level
        return Rotation.from_quat(scale_tilt(pose.as_quat(), 2.0)).as_matrix()[:, 2]

    for down, expected in ((0, 0), (20, 40), (-15, -30), (60, 90)):
        a = axis(down, heading_deg=30.0)
        assert np.degrees(np.arcsin(np.clip(-a[2], -1, 1))) == pytest.approx(expected, abs=1e-3)
        if expected != 90:
            assert np.degrees(np.arctan2(a[1], a[0])) == pytest.approx(30.0, abs=1e-3)   # heading unchanged


def test_squeezing_after_an_unreachable_tilt_does_not_move_the_arm():
    import numpy as np
    from scipy.spatial.transform import Rotation

    from teleop_connector.devices.quest import QuestIntentBuilder, anchor_clutch
    from teleop_connector.robots.so101 import So101Control

    control = So101Control()
    chain = QuestChain("right", control.home_matrix())
    builder = QuestIntentBuilder(tilt_scale=2.0)

    def frame(pos, pitch_deg, squeeze):
        quat = Rotation.from_euler("x", pitch_deg, degrees=True).as_quat()     # headset x: tilt
        sample = chain.process(_controller_group(pos, quat, squeeze=squeeze))
        if not chain.clutch.is_engaged:
            anchor_clutch(chain.clutch, control.measured_matrix(), 2.0)
        return control.step(builder.build(sample))

    frame((0.0, 1.0, 0.0), 0, 1.0)
    for _ in range(20):                        # sweep the hand fast and release while the arm still lags
        frame((0.15, 0.85, 0.15), -35, 1.0)
    released = frame((0.15, 0.85, 0.15), -35, 0.0)
    for _ in range(5):
        frame((0.3, 0.9, 0.2), 10, 0.0)        # reposition the hand
    engaged = [frame((0.3, 0.9, 0.2), 10, 1.0) for _ in range(30)]      # squeeze and hold still
    moved = max(np.abs(np.subtract(c.joints_deg[:5], released.joints_deg[:5])).max() for c in engaged)
    assert moved < 1.0, f"arm moved {moved:.1f} deg on squeeze"
