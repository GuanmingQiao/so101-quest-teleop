"""Session control: the run state every input shares, and the keys that change it.

States follow Isaac Capture: `stopped`, `paused`, `running`. The arm moves only while `running`.
`resets` counts reset requests, so each reader notices a new one without consuming it.
Sources of events: device buttons (see `devices/`) and the keyboard here.
"""
from __future__ import annotations

import logging
import os
import select
import sys
from typing import Callable

log = logging.getLogger(__name__)

STATES = ("stopped", "paused", "running")
# The same letters as Isaac Lab's teleop scripts. A foot pedal that types them works unchanged.
KEYS = {"b": "start", "p": "pause", "r": "reset"}


class Session:
    def __init__(self, state: str = "running", report: Callable[[str], None] | None = None):
        if state not in STATES:
            raise ValueError(f"unknown session state {state!r}")
        self.state = state
        self.resets = 0
        self.report = report or (lambda message: log.warning(message))

    @property
    def running(self) -> bool:
        return self.state == "running"

    def _to(self, state: str) -> None:
        if state != self.state:
            self.report(f"session: {self.state} -> {state}")
            self.state = state

    def start(self) -> None:
        self._to("running")

    def pause(self) -> None:
        if self.state == "running":
            self._to("paused")

    def toggle(self) -> None:
        """One press of a run button: stopped -> paused -> running -> paused."""
        self._to({"stopped": "paused", "paused": "running", "running": "paused"}[self.state])

    def stop(self) -> None:
        self._to("stopped")

    def reset(self) -> None:
        self.report("session: reset")
        self.resets += 1


class KeyboardControls:
    """Single key presses in the connector's terminal, read without blocking.

    Needs an interactive terminal; without one it does nothing and says so. Ctrl+C still stops the
    program, because the terminal is put in cbreak mode, not raw mode.
    """

    def __init__(self, session: Session, stream=None):
        self.session = session
        self.stream = sys.stdin if stream is None else stream
        self._saved = None
        self._fd: int | None = None

    def start(self) -> bool:
        try:
            fd = self.stream.fileno()
        except (AttributeError, OSError, ValueError):
            fd = None
        if fd is None or not os.isatty(fd):
            log.warning("no terminal: keyboard session controls are not available")
            return False
        import termios
        import tty

        self._saved = termios.tcgetattr(fd)
        tty.setcbreak(fd)
        self._fd = fd
        log.info("keys in this terminal: B start, P pause, R reset, Ctrl+C stop")
        return True

    def handle(self, text: str) -> None:
        for char in text.lower():
            action = KEYS.get(char)
            if action:
                getattr(self.session, action)()

    def poll(self) -> None:
        if self._fd is None:
            return
        while select.select([self._fd], [], [], 0)[0]:
            data = os.read(self._fd, 64)
            if not data:
                return
            self.handle(data.decode(errors="ignore"))

    def close(self) -> None:
        if self._fd is not None and self._saved is not None:
            import termios

            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._saved)
        self._fd = None
