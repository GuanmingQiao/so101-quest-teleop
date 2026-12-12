"""Hand tracking input with synthetic hands, through the real Isaac Capture clutch."""
import numpy as np
import pytest

pytest.importorskip("isaaccapture")

from teleop_connector.devices.xr_hand import (INDEX_TIP, MIDDLE_TIP, PALM, THUMB_TIP, Hand, HandGestures,
                                              HandProcessor)
from teleop_connector.session import Session

HOME = np.eye(4)
HOME[:3, 3] = [0.30, 0.0, 0.20]


def hand(palm=(0.2, 1.2, -0.3), index=0.10, middle=0.10, quat=(0, 0, 0, 1), untracked=()):
    """A hand with the given thumb-to-index and thumb-to-middle distances in metres."""
    positions = np.zeros((26, 3))
    positions[:] = palm
    positions[INDEX_TIP] = np.add(palm, (index, 0, 0))
    positions[MIDDLE_TIP] = np.add(palm, (0, middle, 0))
    positions[THUMB_TIP] = palm
    orientations = np.tile(np.array(quat, float), (26, 1))
    valid = np.ones(26, bool)
    valid[list(untracked)] = False
    return Hand(positions, orientations, valid)


OPEN, CLUTCH, RESET = hand(), hand(index=0.01), hand(middle=0.01)


def rig(side="right"):
    session = Session("running", report=lambda m: None)
    processor = HandProcessor(side, HOME, lambda: HOME, session)

    def step(driving, other=OPEN):
        left, right = (other, driving) if side == "right" else (driving, other)
        return processor.process(left, right)

    return step, session


def test_no_clutch_pinch_no_motion():
    step, _ = rig()
    step(hand())
    out = step(hand(palm=(0.2, 1.2, -0.5)))
    assert not out.engaged and np.allclose(out.position, HOME[:3, 3], atol=1e-5)


def test_pinch_engages_without_a_jump_and_motion_is_relative():
    step, _ = rig()
    first = step(hand(), CLUTCH)
    assert first.engaged and first.valid and np.allclose(first.position, HOME[:3, 3], atol=1e-5)
    moved = step(hand(palm=(0.2, 1.2, -0.4)), CLUTCH)                      # 10 cm forward
    assert np.allclose(np.array(moved.position) - HOME[:3, 3], [0.1, 0, 0], atol=1e-5)
    released = step(hand(palm=(0.5, 1.0, 0.0)), OPEN)
    assert not released.engaged and np.allclose(released.position, moved.position, atol=1e-5)


def test_gripper_follows_the_driving_hand_pinch():
    step, _ = rig()
    assert step(hand(index=0.08)).gripper == 0.0
    assert step(hand(index=0.05)).gripper == pytest.approx(0.5, abs=0.05)
    assert step(hand(index=0.02)).gripper == pytest.approx(1.0, abs=0.01)
    assert step(hand(index=0.0, untracked=[INDEX_TIP])).gripper == pytest.approx(1.0, abs=0.01)   # kept


def test_middle_pinch_resets_once():
    step, _ = rig()
    assert [step(OPEN, other).reset for other in (OPEN, RESET, RESET, OPEN, RESET)] == [False, True, False, False, True]


def test_keyboard_reset_is_left_to_the_loop():
    step, session = rig()
    step(OPEN)
    session.reset()
    assert not step(OPEN).reset          # the loop sees session.resets itself; the sample must not reset again


def test_pinch_has_hysteresis_and_wins_over_reset():
    gestures = HandGestures(pinch_on_m=0.02, pinch_off_m=0.035)
    squeeze = lambda d: gestures.update(OPEN, hand(index=d)).squeeze
    assert [squeeze(d) for d in (0.03, 0.019, 0.03, 0.036, 0.03)] == [0.0, 1.0, 1.0, 0.0, 0.0]
    both = gestures.update(OPEN, hand(index=0.01, middle=0.01))
    assert both.squeeze == 1.0 and not both.reset_held


def test_lost_hands():
    step, _ = rig()
    step(hand(), CLUTCH)
    assert not step(None, CLUTCH).valid                      # driving hand gone
    assert not step(hand(untracked=[PALM]), CLUTCH).valid    # palm not tracked
    assert not step(hand(), None).engaged                    # clutch hand gone


def test_left_hand_drives_when_chosen():
    step, _ = rig("left")
    step(hand(), CLUTCH)
    out = step(hand(palm=(0.2, 1.3, -0.3)), CLUTCH)                       # 10 cm up
    assert np.allclose(np.array(out.position) - HOME[:3, 3], [0, 0, 0.1], atol=1e-5)


def test_thresholds_are_checked():
    with pytest.raises(ValueError):
        HandGestures(pinch_on_m=0.04, pinch_off_m=0.03)
    with pytest.raises(ValueError):
        HandGestures(gripper_closed_m=0.08, gripper_open_m=0.08)
