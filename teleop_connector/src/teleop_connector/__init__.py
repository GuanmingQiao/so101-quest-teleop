"""Connector from input devices to the Seeed SO-101 Isaac Sim project.

Nothing in this package imports Isaac Capture, LeRobot or a GPU library when
it is imported. Those are loaded only by the pieces that need them
(`devices.xr_controller`, `robots.kinematics`), so the control path runs in tests on
any machine.
"""
