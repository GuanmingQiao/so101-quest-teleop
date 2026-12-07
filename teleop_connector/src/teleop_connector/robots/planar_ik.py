"""Direct (closed-form) inverse kinematics for an arm shaped like the SO-101 (design D5).

The arm is a base turn (pan), three joints bending in one vertical plane (lift, elbow, wrist flex) and a
wrist roll about the tool. That shape has an exact solution, so there is no iteration to get stuck or to
oscillate. Forward kinematics stays with the supplied model (LeRobot); the link lengths used here are
fitted from it, so nothing is typed in by hand.

Priority when a pose cannot be met exactly (5 joints cannot meet every pose):
position first, then the gripper's up/down tilt as close as possible, then twist. Heading follows position.
"""
from __future__ import annotations

import cmath
import math

import numpy as np
from scipy.spatial.transform import Rotation

from .kinematics import Kinematics

SWITCH_DEG = 30.0


class PlanarArmIK:
    def __init__(self, model: Kinematics, lower_deg, upper_deg):
        """`model` gives fk in URDF degrees; limits are URDF degrees for the five arm joints."""
        self.model = model
        self.lower, self.upper = np.radians(lower_deg), np.radians(upper_deg)
        self._fit()
        self._lo, self._hi = self.lower[1:4].tolist(), self.upper[1:4].tolist()

    def fk(self, joints_deg: np.ndarray) -> np.ndarray:
        return self.model.fk(joints_deg)

    def _fit(self) -> None:
        # Pan axis: the tip moves on a circle about it when only pan changes.
        pts = np.array([self.model.fk(np.array([p, 0, 0, 0, 0.0]))[:2, 3] for p in (-60.0, 0.0, 60.0)])
        a = 2 * (pts[1:] - pts[0])
        b = (pts[1:] ** 2).sum(1) - (pts[0] ** 2).sum()
        self.axis = np.linalg.solve(a, b)
        # In the vertical plane, with t = running sum of lift, elbow, wrist flex:
        #   r + iz = base + v1 e^(-i t1) + v2 e^(-i t2) + v3 e^(-i t3), linear in the unknowns.
        rng = np.random.default_rng(0)
        rows, out = [], []
        for _ in range(40):
            q = rng.uniform(-45, 45, 3)
            tip = self.model.fk(np.array([0, *q, 0.0]))[:3, 3]
            rows.append([1, *np.exp(-1j * np.cumsum(np.radians(q)))])
            out.append((tip[0] - self.axis[0]) + 1j * tip[2])
        sol = np.linalg.lstsq(np.array(rows), np.array(out), rcond=None)[0]
        residual = np.abs(np.array(rows) @ sol - np.array(out)).max()
        if residual > 0.002:
            raise ValueError(f"the model is not a planar three-joint arm (fit error {residual * 1000:.1f} mm)")
        self.base, self.v1, self.v2, self.v3 = (complex(v) for v in sol)
        # Sense of pan: +pan turns the tip clockwise or anticlockwise seen from above.
        ahead = self.model.fk(np.array([30.0, 0, 0, 0, 0]))[:2, 3] - self.axis
        self.pan_sign = math.copysign(1.0, ahead[1])

    def _plane(self, point: complex, tilt: float, elbow_sign: float):
        """lift, elbow, wrist flex (radians) putting the tip at `point` with the tool at `tilt` (up +),
        or None if out of reach."""
        total = -tilt
        wrist = point - self.base - self.v3 * cmath.exp(-1j * total)
        l1, l2, d = abs(self.v1), abs(self.v2), abs(wrist)
        c = (d * d - l1 * l1 - l2 * l2) / (2 * l1 * l2)
        if abs(c) > 1.0 + 1e-9:
            return None
        bend = elbow_sign * math.acos(max(-1.0, min(1.0, c)))       # angle from link 1 to link 2
        first = cmath.phase(wrist) - math.atan2(l2 * math.sin(bend), l1 + l2 * math.cos(bend))
        t1 = _wrap(cmath.phase(self.v1) - first)                          # v1 e^(-i t1) points along `first`
        t2 = _wrap(cmath.phase(self.v2) - (first + bend))
        q = np.array([t1, _wrap(t2 - t1), _wrap(total - t2)])
        return q

    def _within(self, q: np.ndarray) -> bool:
        return all(lo - 1e-6 <= v <= hi + 1e-6 for v, lo, hi in zip(q.tolist(), self._lo, self._hi))

    def ik(self, joints_deg: np.ndarray, pose: np.ndarray) -> np.ndarray:
        now = np.radians(joints_deg)
        position, rot = pose[:3, 3], pose[:3, :3]
        axis = rot[:, 2]                                               # the gripper points along tool z
        wanted_tilt = math.atan2(float(axis[2]), math.hypot(float(axis[0]), float(axis[1])))

        # The tool tip sits a few millimetres off the roll axis, so solve, set the roll, then correct once
        # for where that roll puts the tip.
        offset = np.zeros(3)
        out = None
        for _ in range(3):
            aim_at = position - offset
            rel = aim_at[:2] - self.axis
            pan = self.pan_sign * math.atan2(rel[1], rel[0])
            pan = min(self.upper[0], max(self.lower[0], pan))
            heading = np.array([math.cos(self.pan_sign * pan), math.sin(self.pan_sign * pan)])
            aim = float(rel @ heading) + 1j * float(aim_at[2])
            q = self._reach(aim, wanted_tilt, now[1:4])
            if q is None:
                return np.asarray(joints_deg, float).copy()
            out = np.degrees([pan, *q, 0.0])
            flat = self.model.fk(out)
            local = Rotation.from_matrix(flat[:3, :3].T @ rot).as_quat()    # swing-twist about the tool axis
            roll = _wrap(-2 * math.atan2(local[2], local[3]))               # +roll turns about tool -z
            out[4] = math.degrees(min(self.upper[4], max(self.lower[4], roll)))
            offset = self.model.fk(out)[:3, 3] - flat[:3, 3]
        return out

    def _reach(self, point: complex, wanted_tilt: float, now: np.ndarray):
        q = self._solve_plane(point, wanted_tilt, now)
        if q is not None:
            return q
        centre = self.base + 0.05                                      # out of reach: pull the target in
        low, high = 0.3, 1.0
        q = self._solve_plane(centre + (point - centre) * low, wanted_tilt, now)
        if q is None:
            return None
        for _ in range(7):
            mid = 0.5 * (low + high)
            closer = self._solve_plane(centre + (point - centre) * mid, wanted_tilt, now)
            if closer is None:
                high = mid
            else:
                low, q = mid, closer
        return q

    def _solve_plane(self, point: complex, wanted_tilt: float, now: np.ndarray):
        """Tilt as close to the wanted one as each elbow shape allows. The shape the arm is in now is
        kept unless the other one is better by more than `SWITCH_DEG`, so the elbow does not swing over
        for a small gain."""
        straight = float(np.angle(self.v2) - np.angle(self.v1))        # elbow value with the links in line
        current = math.copysign(1.0, _wrap(straight - float(now[1])))
        best = None
        for elbow in (current, -current):
            found = self._nearest_tilt(point, wanted_tilt, elbow)
            if found is None:
                continue
            cost = found[0] + (0.0 if elbow == current else math.radians(SWITCH_DEG))
            if best is None or cost < best[0]:
                best = (cost, found[1])
        return None if best is None else best[1]

    def _nearest_tilt(self, point: complex, wanted: float, elbow: float):
        """(tilt error, joints) for one elbow shape, or None if it cannot reach the point at any tilt."""
        def at(tilt):
            if abs(tilt) > math.pi / 2 + 1e-9:
                return None
            q = self._plane(point, tilt, elbow)
            return q if q is not None and self._within(q) else None

        step = math.radians(3.0)
        q = at(wanted)
        if q is not None:
            return 0.0, q
        for n in range(1, 61):
            for direction in (1.0, -1.0):
                good = wanted + direction * n * step
                q = at(good)
                if q is None:
                    continue
                bad = good - direction * step
                for _ in range(8):                                     # close in on the limit
                    mid = 0.5 * (good + bad)
                    closer = at(mid)
                    if closer is None:
                        bad = mid
                    else:
                        good, q = mid, closer
                return abs(good - wanted), q
        return None


def _wrap(angle: float) -> float:
    return float((angle + math.pi) % (2 * math.pi) - math.pi)
