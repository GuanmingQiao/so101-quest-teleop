import pytest

from teleop_connector.devices.simulated import SimulatedSource, end_effector_line, joint_ramp
from teleop_connector.intents import ArmCommand, EndEffectorIntent, JointIntent
from teleop_connector.loop import Controller
from teleop_connector.robots.so101 import ALL_JOINTS
from teleop_connector.sinks import RecordingSink


def run(source, control, ticks):
    source.start()
    sink = RecordingSink()
    Controller(source, control, sink).run(ticks)
    return sink


def test_end_effector_script_drives_arm(control):
    sink = run(SimulatedSource(end_effector_line((0.2, 0.0, 0.1), (1, 0, 0), 10, step_m=0.002)), control, 10)
    assert len(sink.sent) == 10
    xs = [c.joints_deg[0] for c in sink.sent]  # LinearKinematics: joint 0 follows tip x
    assert xs == sorted(xs) and xs[-1] > xs[0]
    assert all(sink.engaged_flags)


def test_joint_script_drives_arm(control):
    sink = run(SimulatedSource(joint_ramp("shoulder_pan", 0, 10, 5)), control, 5)
    assert sink.sent[-1].joints_deg[0] == 10.0


def test_missing_and_invalid_input_hold_and_keep_sending(control):
    script = end_effector_line((0.2, 0, 0.1), (1, 0, 0), 3) + [
        None, EndEffectorIntent((9, 9, 9), (0, 0, 0, 1), 0.0, True, valid=False), None]
    sink = run(SimulatedSource(script), control, 6)
    assert len(sink.sent) == 6                       # one command per tick, always
    assert sink.sent[3] == sink.sent[2] == sink.sent[4] == sink.sent[5]
    assert sink.engaged_flags[3:] == [False, False, False]


def test_source_ending_keeps_sending_held_command(control):
    source = SimulatedSource(joint_ramp("shoulder_pan", 0, 6, 2))
    source.start()
    sink = RecordingSink()
    controller = Controller(source, control, sink)
    controller.run(5)
    assert not source.connected
    assert [c.joints_deg[0] for c in sink.sent][-3:] == [6.0] * 3


# ---- Task 4.3 -------------------------------------------------------------------
def test_tracking_loss_requires_release_and_reengage(control):
    line = end_effector_line((0.2, 0.0, 0.1), (1, 0, 0), 4, step_m=0.002)
    far = EndEffectorIntent((0.2, 0.3, 0.1), (0, 0, 0, 1), 0.0, True)          # hand elsewhere, still squeezing
    released = EndEffectorIntent((0.2, 0.3, 0.1), (0, 0, 0, 1), 0.0, False)
    script = line + [None] + [far, far] + [released] + [far]
    sink = run(SimulatedSource(script), control, len(script))
    held = sink.sent[3]
    assert sink.sent[4] == held                       # lost: held
    assert sink.sent[5] == held and sink.sent[6] == held   # recovered but still squeezing: still held
    assert sink.sent[7] == held                       # released: held
    assert sink.sent[8] != held                       # engaged again: moves


def test_disconnect_is_reported_once_and_the_arm_holds(control):
    messages = []
    source = SimulatedSource(joint_ramp("shoulder_pan", 0, 6, 3))
    source.start()
    sink = RecordingSink()
    controller = Controller(source, control, sink, report=messages.append)
    controller.run(8)
    assert sum("disconnected" in m for m in messages) == 1
    assert [c.joints_deg[0] for c in sink.sent][-4:] == [6.0] * 4
    assert len(sink.sent) == 8


def test_invalid_input_is_reported_on_loss_and_on_recovery(control):
    messages = []
    script = joint_ramp("shoulder_pan", 0, 2, 2) + [None, None] + joint_ramp("shoulder_pan", 2, 4, 2)
    source = SimulatedSource(script)
    source.start()
    controller = Controller(source, control, RecordingSink(), report=messages.append)
    controller.run(len(script))
    assert len(messages) == 3                                   # lost, recovered, and what to do about it
    assert "lost" in messages[0] and "recovered" in messages[1] and "squeeze again" in messages[2]


def test_reset_goes_home_within_step_limit_even_while_engaged(control):
    script = joint_ramp("shoulder_pan", 0, 20, 20)
    script += [JointIntent({}, reset=True)] + [JointIntent({"shoulder_pan": 30.0}, engaged=True)] * 8
    sink = run(SimulatedSource(script), control, len(script))
    pans = [c.joints_deg[0] for c in sink.sent]
    after_reset = pans[len(joint_ramp("shoulder_pan", 0, 20, 20)):]
    assert max(abs(a - b) for a, b in zip(pans, pans[1:])) <= 4.0 + 1e-9
    assert after_reset == sorted(after_reset, reverse=True) and after_reset[-1] == 0.0   # straight home, old motion ignored


def test_run_forever_sends_at_the_requested_rate():
    class Clock:
        t = 0.0
        def now(self): return self.t
        def sleep(self, d): self.t += d
    class Robot:
        home = ArmCommand((0, 0, 0, 0, 0, 70.0), ALL_JOINTS)
        def hold(self): return self.home
    clock, stops = Clock(), []
    sink = RecordingSink()
    class Src:
        connected = True
        def read(self): return None
    controller = Controller(Src(), Robot(), sink, report=lambda m: None)
    controller.run_forever(60.0, should_stop=lambda: len(sink.sent) >= 120, clock=clock.now, sleep=clock.sleep)
    assert len(sink.sent) == 120 and clock.t == pytest.approx(120 / 60.0, abs=1e-6)


@pytest.mark.parametrize("lost_ticks, resumes", [(6, True), (59, True), (60, False), (200, False)])
def test_short_tracking_dropouts_need_no_resqueeze(control, lost_ticks, resumes):
    line = end_effector_line((0.2, 0.0, 0.1), (1, 0, 0), 4, step_m=0.002)
    onward = EndEffectorIntent((0.2, 0.3, 0.1), (0, 0, 0, 1), 0.0, True)      # still squeezing after recovery
    script = line + [None] * lost_ticks + [onward] * 3
    source = SimulatedSource(script)
    source.start()
    sink = RecordingSink()
    now = [0.0]
    controller = Controller(source, control, sink, grace_s=1.0, clock=lambda: now[0])
    for _ in range(len(script)):
        controller.tick()
        now[0] += 1 / 60 + 1e-9                       # the first lost tick is time zero, so 60 ticks = 1 s
    held = sink.sent[3]
    assert all(c == held for c in sink.sent[4:4 + lost_ticks])        # always held while lost
    assert (sink.sent[-1] != held) is resumes
