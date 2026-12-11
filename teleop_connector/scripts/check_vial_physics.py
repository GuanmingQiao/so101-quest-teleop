"""Headless check: vials stay out of the rack, and a gripped vial stays gripped.

Run with Isaac Sim's Python, with no other simulator open:

    ~/isaacsim/python.sh teleop_connector/scripts/check_vial_physics.py

The default variant, ``current``, is the Seeed checkout as it is on disk: the
scene's physics values, and the grasp assist unless ``so101_teleop.py`` says
``ASSIST_ENABLED = False``. The exit code is 1 if any check on ``current``
fails. Other variants change one thing at a time, in memory only; no project
file is written. The command filter and the assist copy ``so101_teleop.py``.
A full run of one variant takes about seven minutes. Several variants run one
after another, each in its own process: Isaac Sim keeps memory across reloaded
stages, enough to run the machine out of RAM.
"""

import argparse
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

OFF = {"assist": None}
FIX = {**OFF, "jaw_force": 0.3}
CHANGES = {
    "current": {},
    # the grasp assist and the jaw force limit, alone and together
    "assist_off": OFF,
    "jaw_0.3": {"jaw_force": 0.3},
    "assist_off+jaw_0.3": FIX,
    # one more change on top of assist_off, to see what else matters
    "assist_off+jaw_0.2": {**OFF, "jaw_force": 0.2},
    "assist_off+jaw_0.5": {**OFF, "jaw_force": 0.5},
    "assist_off+jaw_1": {**OFF, "jaw_force": 1.0},
    "assist_off+no_impulse_cap": {**OFF, "impulse": 1e30},
    "assist_off+depenetration_3": {**OFF, "depen": 3.0},
    "assist_off+no_angular_damping": {**OFF, "angdamp": 0.05},
    "assist_off+finger_hulls": {**OFF, "finger_approx": "convexDecomposition"},
    "assist_off+gpu_dynamics": {**OFF, "gpu": True},
    # other candidate fixes
    "assist_off+jaw_0.3+no_cap": {**FIX, "impulse": 1e30},
    "joint_assist+jaw_0.3+no_cap": {
        "assist": "joint", "jaw_force": 0.3, "impulse": 1e30, "reach": "axis"},
}
TESTS = ("pick", "place", "side", "top", "nudge")
# Pass marks. Scripted grasps sometimes land a finger on the vial, so "pick"
# does not demand every case.
MIN_PICK_FRACTION = 0.8
MIN_PLACE_FRACTION = 0.8
MAX_RACK_PENETRATION_MM = 5.0

parser = argparse.ArgumentParser(description=__doc__)
# Runs under Isaac Sim's Python, so it reads SO101_WORKSPACE itself instead of importing teleop_connector.paths.
workspace = Path(os.environ.get("SO101_WORKSPACE") or Path.home()).expanduser()
parser.add_argument("--project", type=Path, default=workspace / "rebot-arm-dli-isaacsim")
parser.add_argument("--scene", default="scenes/so101_vials_sorting.usda")
parser.add_argument("--variants", nargs="+", default=["current"], choices=list(CHANGES))
parser.add_argument("--tests", nargs="+", default=list(TESTS), choices=TESTS)
parser.add_argument("--out", type=Path, help="append one JSON line per case")
args = parser.parse_args()

if len(args.variants) > 1:
    base = [sys.executable, __file__, "--project", str(args.project), "--scene", args.scene,
            "--tests", *args.tests, *(["--out", str(args.out)] if args.out else [])]
    codes = [subprocess.call([*base, "--variants", variant]) for variant in args.variants]
    sys.exit(1 if any(codes) else 0)

teleop_source = (args.project / "scripts/so101_teleop.py").read_text()
flag = re.search(r"^ASSIST_ENABLED\s*=\s*(True|False)", teleop_source, re.MULTILINE)
ASSIST_IN_PROJECT = "teleport" if flag is None or flag.group(1) == "True" else None

from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})

import numpy as np  # noqa: E402
import omni.usd  # noqa: E402
from isaacsim.core.api import World  # noqa: E402
from isaacsim.core.prims import SingleArticulation, SingleRigidPrim  # noqa: E402
from isaacsim.core.utils.types import ArticulationAction  # noqa: E402
from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdPhysics  # noqa: E402

DT = 1.0 / 120.0
ARM = ("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll")
VIALS = [f"/World/Objects/Vial{i}" for i in (1, 2, 3)]
FINGERS = ("/World/Robot/gripper/collisions", "/World/Robot/jaw/collisions")
TABLE_Z = -0.0032
TIP = -0.017  # lowest point of the vial in its own frame
CAP = 0.099
RACK_X = (0.10, 0.22)
RACK_Y = (0.16, 0.28)
RACK_TOP = 0.079
SLOT = np.array([0.19, 0.19])  # reachable with the gripper either way round
CORRIDOR = (0.03, 0.055, 0.08, 0.105)
JAW_OPEN = 45.0
JAW_FULL_OPEN = 70.0  # the connector's open command; the assist lets go above 56
UP = np.array([0.0, 0.0, 1.0])


def qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return np.array([
        w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
        w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
        w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
    ])


def qinv(q):
    return np.array([q[0], -q[1], -q[2], -q[3]])


def qrot(q, v):
    return qmul(qmul(q, np.array([0.0, *v])), qinv(q))[1:]


def axis_angle(axis, angle):
    return np.array([math.cos(angle / 2), *(math.sin(angle / 2) * np.asarray(axis, float))])


class Rig:
    def __init__(self, change):
        self.cfg = {"assist": ASSIST_IN_PROJECT, **change}
        World.clear_instance()
        omni.usd.get_context().open_stage(str(args.project / args.scene))
        for _ in range(3):
            app.update()
        self.stage = omni.usd.get_context().get_stage()
        self.apply_changes()
        # World() as so101_teleop.py creates it.
        self.world = World(stage_units_in_meters=1.0, physics_dt=DT, rendering_dt=DT)
        context = self.world.get_physics_context()
        if self.cfg.get("gpu"):
            context.enable_gpu_dynamics(True)
            context.set_broadphase_type("GPU")
        self.robot = self.world.scene.add(SingleArticulation("/World/Robot/base", name="r"))
        self.vials = [SingleRigidPrim(p, name=f"v{i}") for i, p in enumerate(VIALS)]
        self.world.reset()
        self.robot.initialize()
        for vial in self.vials:
            vial.initialize()
        self.vial = self.vials[0]
        names = list(self.robot.dof_names)
        self.order = [names.index(n) for n in (*ARM, "Jaw")]
        limits = self.robot.dof_properties
        self.lo = np.asarray(limits["lower"], float)[self.order]
        self.hi = np.asarray(limits["upper"], float)[self.order]
        self.controller = self.robot.get_articulation_controller()
        self.link = self.robot._articulation_view.get_link_index("gripper")
        self.read_frames()
        mesh = UsdGeom.Mesh(self.stage.GetPrimAtPath(VIALS[0] + "/collider"))
        self.vial_points = np.asarray(mesh.GetPointsAttr().Get(), float) + [0, 0, 0.00014645]
        self.physics = {"gpu_dynamics": bool(context.is_gpu_dynamics_enabled()),
                        "assist": self.cfg["assist"]}

    def apply_changes(self):
        c, stage = self.cfg, self.stage
        for path in VIALS:
            body = PhysxSchema.PhysxRigidBodyAPI.Apply(stage.GetPrimAtPath(path))
            if "impulse" in c:
                body.CreateMaxContactImpulseAttr(c["impulse"])
            if "depen" in c:
                body.CreateMaxDepenetrationVelocityAttr(c["depen"])
            if "angdamp" in c:
                body.CreateAngularDampingAttr(c["angdamp"])
        if "jaw_force" in c:
            jaw = stage.GetPrimAtPath("/World/Robot/joints/Jaw")
            UsdPhysics.DriveAPI(jaw, "angular").GetMaxForceAttr().Set(c["jaw_force"])
        if "finger_approx" in c:
            for path in FINGERS:
                UsdPhysics.MeshCollisionAPI(
                    stage.GetPrimAtPath(path)).GetApproximationAttr().Set(c["finger_approx"])

    # -- kinematics, the same chain as so101_teleop._fk ------------------------
    def read_frames(self):
        def quat(v):
            return np.array([v.GetReal(), *v.GetImaginary()], float)

        self.frames = []
        for name in ARM:
            joint = self.stage.GetPrimAtPath(f"/World/Robot/joints/{name}")
            get = lambda a: joint.GetAttribute(a).Get()  # noqa: E731
            self.frames.append((
                np.array(get("physics:localPos0"), float), quat(get("physics:localRot0")),
                np.array(get("physics:localPos1"), float), quat(get("physics:localRot1"))))
        ops = UsdGeom.Xformable(self.stage.GetPrimAtPath("/World/Robot")).GetOrderedXformOps()
        self.base_pos = np.array(ops[0].Get(), float)
        self.base_quat = quat(ops[1].Get())

    def fk(self, arm):
        pos, quat = self.base_pos.copy(), self.base_quat.copy()
        for value, (p0, r0, p1, r1) in zip(arm, self.frames):
            pos = pos + qrot(quat, p0)
            quat = qmul(qmul(quat, r0), axis_angle((0, 0, 1), value))
            r1i = qinv(r1)
            pos = pos + qrot(quat, -qrot(r1i, p1))
            quat = qmul(quat, r1i)
        return pos, quat

    def ik(self, point, local, tilt, sign, lying_axis=None, seed=None):
        """Joint angles that put gripper-frame `local` at world `point`.

        `tilt` is how far the tool points below level. With `lying_axis` the
        fingers close across that horizontal vial axis; without it the closing
        direction is level and `sign` says which way gripper Y points.
        """
        def residual(a):
            p, q = self.fk(a)
            x, y, tool = qrot(q, [1, 0, 0]), qrot(q, [0, 1, 0]), qrot(q, [0, 0, -1])
            r = [*(p + qrot(q, local) - point), 0.1 * (tool[2] + math.sin(tilt))]
            if lying_axis is None:
                r += [0.1 * x[2], 0.1 * min(0.0, sign * y[2])]
            else:
                r += [0.1 * float(x @ lying_axis), 0.02 * x[2],
                      0.1 * min(0.0, sign * float(y @ lying_axis))]
            return np.array(r)

        def solve(a, iterations):
            a = np.clip(a, self.lo[:5], self.hi[:5])
            for _ in range(iterations):
                r = residual(a)
                if np.linalg.norm(r) < 2e-4:
                    break
                jac = np.array([(residual(a + 1e-5 * e) - r) / 1e-5 for e in np.eye(5)]).T
                step = np.linalg.solve(jac.T @ jac + 1e-6 * np.eye(5), jac.T @ r)
                a = np.clip(a - step, self.lo[:5], self.hi[:5])
            return a, float(np.linalg.norm(residual(a)))

        if seed is not None:
            return solve(seed, 15)
        rng = np.random.default_rng(1)
        best = None
        for _ in range(20):
            a, error = solve(rng.uniform(self.lo[:5], self.hi[:5]), 40)
            if error < 0.002:
                return a, error
            if best is None or error < best[1]:
                best = (a, error)
        return best

    # -- state -----------------------------------------------------------------
    def link_pose(self):
        raw = self.robot._articulation_view._physics_view.get_link_transforms()
        if hasattr(raw, "numpy"):
            raw = raw.numpy()
        t = np.asarray(raw, float)[0, self.link]
        return t[:3], np.array([t[6], t[3], t[4], t[5]])

    def jaw_deg(self):
        value = self.robot.get_joint_positions(joint_indices=[self.order[5]])[0]
        return round(math.degrees(float(value)), 1)

    def vial_pose(self):
        p, q = self.vial.get_world_pose()
        return np.asarray(p, float), np.asarray(q, float) / np.linalg.norm(q)

    def on_axis(self, z):
        p, q = self.vial_pose()
        return p + qrot(q, [0, 0, z])

    def points_world(self):
        p, (w, x, y, z) = self.vial_pose()
        r = np.array([
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        return self.vial_points @ r.T + p

    def held(self, local):
        gp, gq = self.link_pose()
        at = gp + qrot(gq, local)
        gap = min(float(np.linalg.norm(self.on_axis(z) - at)) for z in np.linspace(TIP, CAP, 59))
        return bool(gap < 0.03 and self.points_world()[:, 2].min() > TABLE_Z + 0.02)

    # -- control, copying the teleop command filter and grasp assist -----------
    def reset(self):
        self.attached = None
        self.assist_enabled = True
        if self.stage.GetPrimAtPath("/World/AssistJoint").IsValid():
            self.stage.RemovePrim("/World/AssistJoint")
        collider = self.stage.GetPrimAtPath(VIALS[0] + "/collider")
        if collider.HasAPI(UsdPhysics.FilteredPairsAPI):
            UsdPhysics.FilteredPairsAPI(collider).CreateFilteredPairsRel().SetTargets([])
        self.world.reset()
        self.steps = 0
        for k, vial in enumerate(self.vials[1:]):  # park the other two
            vial.set_world_pose(position=np.array([-0.28, 0.08 + 0.09 * k, 0.02]))

    def teleport(self, arm, jaw_deg):
        self.command = np.r_[arm, math.radians(jaw_deg)]
        self.target = self.command.copy()
        self.robot.set_joint_positions(self.command, joint_indices=self.order)
        self.robot.set_joint_velocities(np.zeros(6), joint_indices=self.order)

    def place_vial(self, position, orientation=(1.0, 0.0, 0.0, 0.0)):
        self.vial.set_world_pose(position=np.asarray(position, float),
                                 orientation=np.asarray(orientation, float))
        self.vial.set_linear_velocity(np.zeros(3))
        self.vial.set_angular_velocity(np.zeros(3))

    def step(self):
        if self.steps % 2 == 0:  # 60 Hz commands, as from the connector
            error = self.target[:5] - self.command[:5]
            alpha = np.where(np.abs(error) >= math.radians(1.0), 0.9, 0.5)
            limit = math.radians(20.0)
            self.command[:5] += alpha * np.clip(error, -limit, limit)
            limit = math.radians(25.0)
            self.command[5] += 0.6 * float(np.clip(self.target[5] - self.command[5], -limit, limit))
        self.controller.apply_action(ArticulationAction(
            joint_positions=self.command, joint_indices=np.array(self.order)))
        self.update_assist()
        self.world.step(render=False)
        if self.attached is not None and self.cfg["assist"] == "teleport":
            gp, gq = self.link_pose()
            rel_p, rel_q = self.attached
            self.place_vial(gp + qrot(gq, rel_p), qmul(gq, rel_q))
        self.steps += 1

    def wait(self, steps):
        for _ in range(steps):
            self.step()

    def update_assist(self):
        if not self.cfg["assist"] or not self.assist_enabled:
            return
        raw = (math.degrees(self.target[5]) + 10.0) / 110.0 * 100.0
        if self.attached is not None:
            if raw >= 60.0:
                self.attached = None
                if self.stage.GetPrimAtPath("/World/AssistJoint").IsValid():
                    self.stage.RemovePrim("/World/AssistJoint")
                collider = self.stage.GetPrimAtPath(VIALS[0] + "/collider")
                UsdPhysics.FilteredPairsAPI(collider).CreateFilteredPairsRel().SetTargets([])
            return
        if raw > 30.0:
            return
        gp, gq = self.link_pose()
        samples = [gp + qrot(gq, [0, 0, -o]) for o in CORRIDOR]
        p, q = self.vial_pose()
        points = [p]
        if self.cfg.get("reach") == "axis":
            points = [p + qrot(q, [0, 0, z]) for z in np.linspace(0.0, 0.08, 9)]
        if min(float(np.linalg.norm(a - s)) for a in points for s in samples) > 0.045:
            return
        rel_p = qrot(qinv(gq), p - gp)
        rel_q = qmul(qinv(gq), q)
        self.attached = (rel_p, rel_q)
        pairs = UsdPhysics.FilteredPairsAPI.Apply(
            self.stage.GetPrimAtPath(VIALS[0] + "/collider"))
        pairs.CreateFilteredPairsRel().SetTargets([Sdf.Path(x) for x in FINGERS])
        if self.cfg["assist"] == "joint":
            joint = UsdPhysics.FixedJoint.Define(self.stage, "/World/AssistJoint")
            joint.CreateBody0Rel().SetTargets([Sdf.Path("/World/Robot/gripper")])
            joint.CreateBody1Rel().SetTargets([Sdf.Path(VIALS[0])])
            joint.CreateLocalPos0Attr(Gf.Vec3f(*map(float, rel_p)))
            joint.CreateLocalRot0Attr(Gf.Quatf(float(rel_q[0]), *map(float, rel_q[1:])))
            joint.CreateLocalPos1Attr(Gf.Vec3f(0, 0, 0))
            joint.CreateLocalRot1Attr(Gf.Quatf(1, 0, 0, 0))
            joint.CreateExcludeFromArticulationAttr(True)

    def move(self, local, tilt, sign, axis, seed, begin, goal, seconds, watch=None):
        count = max(1, int(seconds / DT))
        for i in range(count):
            if i % 4 == 0:
                wanted = begin + (goal - begin) * min(1.0, (i + 4) / count)
                seed, _ = self.ik(wanted, local, tilt, sign, axis, seed)
                self.target[:5] = seed
            self.step()
            if watch is not None:
                watch()
        return seed

    def squeeze(self, hold_pose=None):
        """Pull the trigger fully.

        With `hold_pose`, the vial is kept still until the jaw is about to
        touch it, as a vial that cannot stand by itself needs.
        """
        for i in range(60):
            self.target[5] = math.radians(JAW_OPEN * (1 - min(1, (i + 1) / 40)))
            self.step()
            if hold_pose is not None and self.attached is None and self.jaw_deg() > 16.0:
                self.place_vial(hold_pose)

    # -- scenarios ---------------------------------------------------------------
    def pick_up(self, xy, yaw, along, side, depth, signs=(1, -1)):
        """Pick a vial lying on the table from above and lift it 9 cm.

        `along` is the grip position on the vial axis: 0 near the tip, 0.08
        near the cap. Returns None if the arm cannot reach the pose.
        """
        self.reset()
        self.teleport(np.zeros(5), JAW_OPEN)
        lying = qmul(axis_angle(UP, math.radians(yaw)), axis_angle((0, 1, 0), math.pi / 2))
        self.place_vial([*xy, TABLE_Z + 0.0175], lying)
        self.wait(180)
        settled, q = self.vial_pose()
        direction = qrot(q, [0, 0, 1])
        axis = np.array([direction[0], direction[1], 0.0]) / np.linalg.norm(direction[:2])
        grasp = settled + direction * along
        local = np.array([side, 0.0, -depth])
        above = grasp + 0.07 * UP
        tilt = math.radians(75)
        for sign in signs:
            arm, error = self.ik(above, local, tilt, sign, axis)
            _, error_low = self.ik(grasp, local, tilt, sign, axis, arm)
            if max(error, error_low) < 0.006:
                break
        else:
            return None
        self.teleport(arm, JAW_OPEN)
        seed = self.move(local, tilt, sign, axis, arm, above, grasp, 1.0)
        self.wait(30)
        self.squeeze()
        jaw = self.jaw_deg()
        up = grasp + 0.09 * UP
        seed = self.move(local, tilt, sign, axis, seed, grasp, up, 1.0)
        self.wait(60)
        return {"local": local, "tilt": tilt, "sign": sign, "axis": axis, "seed": seed,
                "up": up, "jaw_deg": jaw, "lifted": self.held(local)}

    def pick(self, **case):
        state = self.pick_up(**case)
        if state is None:
            return {"unreachable": True}
        side = state["up"] + 0.05 * state["axis"]
        pose = (state["local"], state["tilt"], state["sign"], state["axis"])
        seed = state["seed"]
        for _ in range(2):  # quick back-and-forth
            seed = self.move(*pose, seed, state["up"], side, 0.2)
            seed = self.move(*pose, seed, side, state["up"], 0.2)
        self.wait(60)
        return {"ok": self.held(state["local"]), "lifted": state["lifted"],
                "jaw_deg": state["jaw_deg"]}

    def place(self, along, offset):
        """Pick up, turn the vial upright, release it over a rack slot."""
        state = self.pick_up((-0.07, 0.19), 0, along, 0.0, 0.088)
        if state is None:
            return {"unreachable": True}
        if not state["lifted"]:
            return {"ok": False, "why": "not lifted"}
        local, sign = state["local"], state["sign"]
        target = SLOT + [offset, 0.0]
        high = np.array([*target, 0.17])
        for tilt in (0.0, math.radians(20)):
            arm, error = self.ik(high, local, tilt, sign)
            if error < 0.006:
                break
        else:
            return {"unreachable": True}
        start = self.command[:5].copy()
        for i in range(240):  # turn upright and travel over 2 s
            self.target[:5] = start + (arm - start) * min(1.0, (i + 1) / 220)
            self.step()
        self.wait(60)
        if not self.held(local):
            return {"ok": False, "why": "lost while turning upright"}
        # Aim like an operator would: correct for how the vial sits in the grip.
        tip, top = self.on_axis(TIP), self.on_axis(CAP)
        point = high.copy()
        point[:2] += target - tip[:2]
        seed = self.move(local, tilt, sign, None, arm, high, point, 0.5)
        self.wait(30)
        tip = self.on_axis(TIP)
        lower = point - max(0.0, tip[2] - 0.045) * UP
        seed = self.move(local, tilt, sign, None, seed, point, lower, 1.5)
        self.wait(30)
        lean = math.degrees(math.acos(min(1.0, (top - tip)[2] / (CAP - TIP))))
        self.target[5] = math.radians(JAW_FULL_OPEN)
        self.wait(60)
        seed = self.move(local, tilt, sign, None, seed, lower, lower + 0.07 * UP, 1.0)
        self.wait(240)
        tip, top = self.on_axis(TIP), self.on_axis(CAP)
        tilt_end = math.degrees(math.acos(max(-1.0, min(1.0, (top - tip)[2] / (CAP - TIP)))))
        off = float(np.linalg.norm(tip[:2] - SLOT))
        return {"ok": bool(off < 0.022 and tip[2] < 0.04 and tilt_end < 25),
                "lean_in_grip_deg": round(lean, 1), "tip_off_slot_mm": round(1000 * off, 1),
                "tip_height_mm": round(1000 * float(tip[2]), 1), "tilt_deg": round(tilt_end, 1)}

    def carry_into_rack(self, kind, grip_height, seconds):
        """Carry an upright held vial into the rack's side wall or onto its top."""
        self.reset()
        start = np.array([0.0, 0.22])
        local = np.array([0.006, 0.0, -0.085])
        tilt = math.radians(30)
        offset = grip_height * UP
        here = np.array([*start, TABLE_Z]) + offset
        for sign in (1, -1):
            arm, error = self.ik(here, local, tilt, sign)
            if error < 0.004:
                break
        else:
            return {"unreachable": True}
        self.teleport(arm, JAW_OPEN)
        upright = np.array([*start, TABLE_Z - TIP + 0.0005])
        self.place_vial(upright)
        self.squeeze(hold_pose=upright)  # the vial cannot stand by itself
        self.wait(30)
        deepest = [0.0]

        def watch():
            pts = self.points_world()
            pts = pts[(pts[:, 1] > RACK_Y[0]) & (pts[:, 1] < RACK_Y[1])]
            if kind == "side":
                pts = pts[pts[:, 2] < RACK_TOP - 0.002]
                depth = pts[:, 0].max() - RACK_X[0] if len(pts) else 0.0
            else:
                pts = pts[(pts[:, 0] > RACK_X[0]) & (pts[:, 0] < RACK_X[1])]
                depth = RACK_TOP - pts[:, 2].min() if len(pts) else 0.0
            deepest[0] = max(deepest[0], float(depth))

        # (vial-tip point to reach, seconds, whether to measure penetration)
        if kind == "side":
            path = [((*start, 0.048), 1.0, False), ((0.125, 0.22, 0.048), seconds, True),
                    ((0.125, 0.22, 0.048), 0.5, True)]
        else:
            path = [((*start, 0.10), 1.0, False), ((0.16, 0.22, 0.10), 1.5, False),
                    ((0.16, 0.22, 0.055), seconds, True), ((0.16, 0.22, 0.055), 0.5, True)]
        seed = arm
        for k, (goal, duration, measure) in enumerate(path):
            if k == 1 and not (self.held(local) or self.attached is not None):
                return {"not_carried": True}
            goal = np.asarray(goal) + offset
            seed = self.move(local, tilt, sign, None, seed, here, goal, duration,
                             watch if measure else None)
            here = goal
        mm = 1000 * deepest[0]
        return {"ok": mm <= MAX_RACK_PENETRATION_MM, "into_rack_mm": round(mm, 1),
                "assisted": self.attached is not None}

    def nudge(self, height, seconds):
        """Push a lying vial into the rack wall with the closed gripper."""
        self.reset()
        self.teleport(np.zeros(5), 0.0)
        lying = qmul(axis_angle(UP, math.pi / 2), axis_angle((0, 1, 0), math.pi / 2))
        self.place_vial([0.075, 0.19, TABLE_Z + 0.0175], lying)
        self.assist_enabled = False  # keep it unattached while it settles
        self.wait(180)
        self.assist_enabled = True
        axis = np.array([0.0, 1.0, 0.0])
        local = np.array([0.0, 0.0, -0.09])
        tilt = math.radians(75)
        start = np.array([0.035, 0.22, TABLE_Z + height])
        end = np.array([0.11, 0.22, TABLE_Z + height])
        for sign in (1, -1):
            arm, error = self.ik(start, local, tilt, sign, axis)
            if error < 0.006:
                break
        self.teleport(arm, 0.0)
        deepest = [0.0]

        def watch():
            pts = self.points_world()
            pts = pts[(pts[:, 2] < RACK_TOP - 0.002)
                      & (pts[:, 1] > RACK_Y[0]) & (pts[:, 1] < RACK_Y[1])]
            if len(pts):
                deepest[0] = max(deepest[0], float(pts[:, 0].max() - RACK_X[0]))

        seed = self.move(local, tilt, sign, axis, arm, start, end, seconds, watch)
        self.move(local, tilt, sign, axis, seed, end, end, 0.5, watch)
        mm = 1000 * deepest[0]
        return {"ok": mm <= MAX_RACK_PENETRATION_MM, "into_rack_mm": round(mm, 1),
                "assisted": self.attached is not None}


def cases(name):
    if name == "pick":
        for xy in ((-0.07, 0.19), (-0.11, 0.25)):
            for yaw in (0, 60, 120):
                for along in (0.0, 0.02, 0.055, 0.08):  # near the tip ... near the cap
                    for side, depth in ((0.0, 0.083), (0.008, 0.093)):
                        yield {"xy": xy, "yaw": yaw, "along": along, "side": side, "depth": depth}
    elif name == "place":
        for along in (0.04, 0.055, 0.07):
            for offset in (-0.004, 0.0, 0.004):
                yield {"along": along, "offset": offset}
    elif name in ("side", "top"):
        for grip_height in (0.055, 0.065, 0.075):
            for seconds in (2.0, 0.5):
                yield {"grip_height": grip_height, "seconds": seconds}
    elif name == "nudge":
        for height in (0.025, 0.04):
            for seconds in (2.0, 0.5):
                yield {"height": height, "seconds": seconds}


def run(rig, name, case):
    if name in ("side", "top"):
        return rig.carry_into_rack(name, **case)
    return getattr(rig, name)(**case)


def summarise(name, results):
    done = [r for r in results if "ok" in r]
    good = sum(r["ok"] for r in done)
    if name in ("pick", "place"):
        mark = MIN_PICK_FRACTION if name == "pick" else MIN_PLACE_FRACTION
        passed = bool(done) and good >= mark * len(done)
        text = f"{good}/{len(done)} {'kept' if name == 'pick' else 'seated in the slot'}"
        if name == "pick" and done:
            jaws = sorted(r["jaw_deg"] for r in done)
            text += f", median jaw after closing {jaws[len(jaws) // 2]} deg"
    else:
        passed = bool(done) and good == len(done)
        text = f"deepest {max((r['into_rack_mm'] for r in done), default=0)} mm into the rack"
    unreachable = sum("unreachable" in r for r in results)
    dropped = sum("not_carried" in r for r in results)
    if unreachable:
        text += f" ({unreachable} unreachable)"
    if dropped:
        text += f" ({dropped} not carried)"
        passed = passed and dropped <= len(results) // 4
    return passed, text


failed = []
try:
    for variant in args.variants:
        rig = Rig(CHANGES[variant])
        print(f"[variant] {variant} {rig.physics}", flush=True)
        for name in args.tests:
            results = []
            for case in cases(name):
                result = run(rig, name, case)
                results.append(result)
                if args.out:
                    with args.out.open("a") as handle:
                        row = {"variant": variant, "test": name, **case, **result}
                        handle.write(json.dumps(row) + "\n")
            passed, text = summarise(name, results)
            print(f"[result] {variant:28} {name:6} {'PASS' if passed else 'FAIL'}  {text}",
                  flush=True)
            if variant == "current" and not passed:
                failed.append(name)
        rig.world.stop()
    if "current" in args.variants:
        print(f"[verdict] current: {'FAIL ' + ', '.join(failed) if failed else 'PASS'}", flush=True)
except Exception:
    import traceback

    traceback.print_exc()
    failed.append("error")
    print("[verdict] ERROR", flush=True)
finally:
    # app.close() ends the process with status 0, so exit before it can.
    if failed:
        sys.stdout.flush()
        import os

        os._exit(1)
    app.close()
