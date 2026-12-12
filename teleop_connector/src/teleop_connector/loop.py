"""The control loop: read an intent, run robot control, send the command.

One `tick()` is one control step; `run_forever()` calls it at a fixed rate (60 Hz).
Behaviour required by the spec:
- Missing, untracked or invalid input holds the last command, and the command is
  still sent every tick.
- If input stays lost for `grace_s` or longer while the clutch was held, the clutch
  must be released and engaged again before the arm moves (the operator's hand may be
  somewhere else). Shorter dropouts carry on by themselves; the device's clutch
  re-latches on recovery, so the arm does not jump.
- A source without a clutch (a leader arm) lost for that long pauses the session instead; the
  operator starts it again.
- A source that disconnects is reported once; the arm holds.
- Reset (device button or session) goes home within the robot's step limits.
"""
from __future__ import annotations

import dataclasses
import logging
import os
import time
from typing import Callable

from .interfaces import InputSource, RobotControl, Sink
from .intents import ArmCommand
from .session import Session

log = logging.getLogger(__name__)


class Controller:
    def __init__(self, source: InputSource, robot: RobotControl, sink: Sink, report: Callable[[str], None] | None = None,
                 status_every: int = 0, grace_s: float = 0.0, clock: Callable[[], float] = time.monotonic,
                 session: Session | None = None, poll: Callable[[], None] = lambda: None):
        """`session`: the shared run state (running when not given). `poll`: called first in
        every tick, to read the keyboard."""
        self.source = source
        self.robot = robot
        self.sink = sink
        self.report = report or (lambda message: log.warning(message))
        self.session = session or Session("running", report=self._say)
        self.poll = poll
        self._seen_resets = self.session.resets
        self.has_clutch = getattr(source, "has_clutch", True)
        self.last: ArmCommand = robot.home
        self.events: list[str] = []
        self._engaged_last = False
        self._need_release = False
        self.grace_s, self.clock = grace_s, clock
        self._lost_at: float | None = None    # when input was lost with the clutch held
        self._input_ok = True
        self._connected_reported = True
        self.status_every = status_every      # log a status line every N ticks (0 = never)
        self._ticks = 0
        path = os.environ.get("TELEOP_COMMAND_LOG")   # per-tick log for diagnosis
        self._cmd_log = open(path, "w") if path else None
        if self._cmd_log:
            joints = ",".join(robot.home.names)
            self._cmd_log.write(f"t,engaged,usable,{joints},tip_z,tip_x,wanted_z,pos_z,windup_z\n")

    def _say(self, message: str) -> None:
        self.events.append(message)
        self.report(message)

    def tick(self) -> ArmCommand:
        self.poll()
        connected = self.source.connected
        if not connected and self._connected_reported:
            self._say("input device disconnected: holding the arm's position")
        if connected and not self._connected_reported:
            self._say("input device connected")
        self._connected_reported = connected

        intent = self.source.read() if connected else None
        usable = intent is not None and intent.valid
        if usable != self._input_ok and connected:
            self._say("input recovered" if usable else "input lost or invalid: holding the arm's position")
        self._input_ok = usable if connected else self._input_ok

        reset = self.session.resets != self._seen_resets or bool(usable and intent.reset)
        self._seen_resets = self.session.resets
        engaged = False
        if not usable:
            if self._engaged_last:
                self._lost_at = self.clock()
            self._engaged_last = False
            if self._lost_at is not None and not self.has_clutch and self.clock() - self._lost_at >= self.grace_s:
                self._lost_at = None
                if self.session.running:
                    self.session.pause()
                    self._say("input lost: paused. Start again when it is back (B)")
        elif self._lost_at is not None:
            if self.has_clutch and self.clock() - self._lost_at >= self.grace_s:
                self._need_release = True       # the hand may have moved while we could not see it
                if intent.engaged:
                    self._say("tracking was lost too long: release the grip and squeeze again")
            self._lost_at = None
        if reset:
            self._say("reset: returning to the home pose")
            command = self.robot.reset(wait_for_release=self.has_clutch)
            self._engaged_last = False
        elif not usable:
            command = self.robot.hold()
        else:
            if self._need_release:
                if intent.engaged:
                    intent = dataclasses.replace(intent, engaged=False)
                else:
                    self._need_release = False
            if not self.session.running:
                intent = dataclasses.replace(intent, engaged=False)
            command = self.robot.step(intent)
            engaged = self._engaged_last = intent.engaged
        self.last = command
        self.sink.send(command, engaged=engaged)
        self._ticks += 1
        if self._cmd_log:
            m = getattr(self.robot, "measured_pose", None)
            tip = m()[0] if m else (float("nan"),) * 3
            d = getattr(self.robot, "debug", {}) or {}
            row = [time.monotonic(), float(engaged), float(usable), *command.joints_deg, tip[2], tip[0],
                   d.get("wanted_z", float("nan")), d.get("pos_z", float("nan")), d.get("windup_z", float("nan"))]
            self._cmd_log.write(",".join(f"{v:.5f}" for v in row) + "\n")
        if self.status_every and self._ticks % self.status_every == 0:
            log.info("status: input=%s engaged=%s joints=%s", "ok" if usable else "none", engaged,
                     [round(v, 1) for v in command.joints_deg])
        return command

    def run(self, ticks: int) -> list[ArmCommand]:
        return [self.tick() for _ in range(ticks)]

    def run_forever(self, hz: float = 60.0, should_stop: Callable[[], bool] = lambda: False,
                    clock=time.monotonic, sleep=time.sleep) -> None:
        """Fixed-rate loop on a running clock. A stall longer than a quarter of a second is not caught up."""
        period = 1.0 / hz
        next_time = clock()
        while not should_stop():
            self.tick()
            next_time += period
            delay = next_time - clock()
            if delay > 0:
                sleep(delay)
            elif delay < -0.25:
                next_time = clock()
