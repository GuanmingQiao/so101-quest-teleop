"""Session control: states, keyboard, and what the loop does with them."""
import io

import pytest

from teleop_connector.devices.simulated import SimulatedSource, end_effector_line, joint_ramp
from teleop_connector.intents import ArmCommand, EndEffectorIntent, JointIntent
from teleop_connector.loop import Controller
from teleop_connector.session import KeyboardControls, Session
from teleop_connector.sinks import RecordingSink


def quiet(state="running"):
    return Session(state, report=lambda m: None)


def test_toggle_walks_stopped_paused_running_paused():
    s = quiet("stopped")
    seen = []
    for _ in range(3):
        s.toggle()
        seen.append(s.state)
    assert seen == ["paused", "running", "paused"]


def test_keys_start_pause_and_reset():
    s = quiet("paused")
    keys = KeyboardControls(s)
    keys.handle("b")
    assert s.state == "running"
    keys.handle("xP")
    assert s.state == "paused"
    keys.handle("r")
    assert s.resets == 1


def test_keyboard_without_a_terminal_does_nothing():
    keys = KeyboardControls(quiet(), stream=io.StringIO())
    assert keys.start() is False
    keys.poll()
    keys.close()


def run(source, control, session, ticks, **kwargs):
    source.start()
    sink = RecordingSink()
    Controller(source, control, sink, session=session, report=lambda m: None, **kwargs).run(ticks)
    return sink


def test_a_paused_session_holds_while_the_input_moves(control):
    sink = run(SimulatedSource(joint_ramp("shoulder_pan", 0, 20, 10), has_clutch=False), control, quiet("paused"), 10)
    assert all(c == control.home for c in sink.sent) and not any(sink.engaged_flags)


def test_pressing_start_lets_a_leader_move_the_arm(control):
    session = quiet("paused")
    source = SimulatedSource(joint_ramp("shoulder_pan", 0, 20, 10), has_clutch=False)
    source.start()
    sink = RecordingSink()
    keys, ticks = KeyboardControls(session), []

    def poll():
        ticks.append(None)
        if len(ticks) == 4:
            keys.handle("b")

    Controller(source, control, sink, session=session, report=lambda m: None, poll=poll).run(10)
    pans = [c.joints_deg[0] for c in sink.sent]
    assert pans[:3] == [0.0, 0.0, 0.0] and pans[-1] > 0


def test_start_far_from_the_leader_pose_ramps_there(control):
    far = [JointIntent({"shoulder_pan": 60.0})] * 40
    sink = run(SimulatedSource(far, has_clutch=False), control, quiet(), 40)
    pans = [c.joints_deg[0] for c in sink.sent]
    assert max(b - a for a, b in zip([0.0] + pans, pans)) <= control.s.max_joint_step_deg + 1e-9
    assert pans[-1] == 60.0


def test_keyboard_reset_goes_home_and_a_clutch_input_must_release(control):
    session = quiet()
    line = end_effector_line((0.2, 0.0, 0.1), (1, 0, 0), 200, step_m=0.001)
    source = SimulatedSource(line)
    source.start()
    sink = RecordingSink()
    controller = Controller(source, control, sink, session=session, report=lambda m: None)
    controller.run(20)
    session.reset()
    controller.run(100)
    assert sink.sent[-1] == control.home                      # still squeezing: stays home


def test_losing_an_input_without_a_clutch_pauses_until_start(control):
    session = quiet()
    script = joint_ramp("shoulder_pan", 0, 8, 4) + [None] * 70 + [JointIntent({"shoulder_pan": 40.0})] * 5
    source = SimulatedSource(script, has_clutch=False)
    source.start()
    sink = RecordingSink()
    now, said = [0.0], []
    controller = Controller(source, control, sink, session=session, report=said.append, grace_s=1.0, clock=lambda: now[0])
    for _ in range(len(script)):
        controller.tick()
        now[0] += 1 / 60 + 1e-9
    assert session.state == "paused"
    assert sink.sent[-1] == sink.sent[3]
    assert any("Start again" in m for m in said)


def test_a_brief_dropout_of_a_leader_carries_on(control):
    session = quiet()
    script = joint_ramp("shoulder_pan", 0, 8, 4) + [None] * 5 + [JointIntent({"shoulder_pan": 20.0})] * 5
    sink = run(SimulatedSource(script, has_clutch=False), control, session, len(script), grace_s=1.0)
    assert session.state == "running" and sink.sent[-1].joints_deg[0] == 20.0


class TwoJointRobot:
    """A robot unlike the SO-101: the loop and a recording transport need nothing more than this."""

    def __init__(self):
        self.home = ArmCommand((0.0, 0.0), ("slide", "turn"))
        self.last = self.home

    def hold(self):
        return self.last

    def reset(self, wait_for_release=True):
        self.last = self.home
        return self.last

    def step(self, intent):
        if intent.engaged:
            self.last = ArmCommand(tuple(intent.joints_deg[n] for n in self.home.names), self.home.names)
        return self.last


def test_a_robot_with_a_different_joint_count_works_unchanged():
    script = [JointIntent({"slide": 1.0, "turn": 2.0})] * 3
    sink = run(SimulatedSource(script, has_clutch=False), TwoJointRobot(), quiet(), 3)
    assert sink.sent[-1].as_dict() == {"slide": 1.0, "turn": 2.0}
