"""Make hosts/scenes/so101_table.usda: the SO-101 on a plain table with a block to pick up.

    teleop_connector/.venv/bin/python hosts/make_table_scene.py

The arm model is referenced from the Seeed project where it is, not copied, and is placed as in the
vial scene, so the same joint conventions apply. Run again if the Seeed project moves.
"""
from __future__ import annotations

import sys
from pathlib import Path

from pxr import Gf, Usd, UsdGeom, UsdLux, UsdPhysics

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "teleop_connector" / "src"))
from teleop_connector.paths import seeed_project  # noqa: E402

OUTPUT = Path(__file__).resolve().parent / "scenes" / "so101_table.usda"
# As the Seeed scene builder places it: table top at z = 0, the arm reaching towards world -Y.
ROBOT_POSITION = Gf.Vec3d(-0.0208, 0.45, -0.0301)


def box(stage, path: str, centre, size, colour, *, mass: float | None = None):
    cube = UsdGeom.Cube.Define(stage, path)
    cube.CreateSizeAttr(1.0)
    cube.AddTranslateOp().Set(Gf.Vec3d(*centre))
    cube.AddScaleOp().Set(Gf.Vec3f(*size))
    cube.CreateDisplayColorAttr([Gf.Vec3f(*colour)])
    UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
    if mass is not None:
        UsdPhysics.RigidBodyAPI.Apply(cube.GetPrim())
        UsdPhysics.MassAPI.Apply(cube.GetPrim()).CreateMassAttr(mass)


def build(asset: Path, output: Path = OUTPUT) -> Path:
    if not asset.is_file():
        raise SystemExit(f"arm model not found: {asset} (clone the Seeed project and `git lfs pull`)")
    output.parent.mkdir(parents=True, exist_ok=True)
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    stage.SetDefaultPrim(UsdGeom.Xform.Define(stage, "/World").GetPrim())
    UsdPhysics.Scene.Define(stage, "/World/physicsScene")
    UsdLux.DomeLight.Define(stage, "/World/DomeLight").CreateIntensityAttr(900.0)
    # The table's top is at z = 0: the foot of the arm's base stands on it, and so does the block.
    box(stage, "/World/Floor", (0.0, 0.3, -0.795), (4.0, 4.0, 0.05), (0.25, 0.25, 0.27))
    box(stage, "/World/Table", (0.0, 0.3, -0.025), (0.8, 0.6, 0.05), (0.55, 0.45, 0.32))
    box(stage, "/World/Block", (0.0, 0.20, 0.026), (0.025, 0.025, 0.05), (0.85, 0.15, 0.1), mass=0.02)

    robot = UsdGeom.Xform.Define(stage, "/World/Robot")
    robot.GetPrim().GetReferences().AddReference(str(asset.resolve()))
    robot.ClearXformOpOrder()
    robot.AddTranslateOp().Set(ROBOT_POSITION)
    # The asset pins its base to the world with a fixed joint; move that anchor to where the arm is.
    joint = stage.GetPrimAtPath("/World/Robot/root_joint")
    if not joint.IsValid():
        raise SystemExit(f"{asset} has no root_joint; it is not the model this script knows")
    position1 = joint.GetAttribute("physics:localPos1").Get()
    rotation1 = joint.GetAttribute("physics:localRot1").Get()
    joint.GetAttribute("physics:localPos0").Set(Gf.Vec3f(Gf.Vec3d(position1) + ROBOT_POSITION))
    joint.GetAttribute("physics:localRot0").Set(Gf.Quatf(rotation1))

    # Where a headset view starts: behind the arm, facing the way it reaches.
    anchor = UsdGeom.Xform.Define(stage, "/World/ViewAnchor")
    anchor.AddTranslateOp().Set(Gf.Vec3d(0.0, 0.8, -0.8))
    anchor.AddRotateZOp().Set(180.0)
    camera = UsdGeom.Camera.Define(stage, "/World/ViewCamera")
    camera.AddTranslateOp().Set(Gf.Vec3d(0.0, 1.05, 0.40))
    camera.AddRotateZOp().Set(180.0)     # turn round to look towards -Y ...
    camera.AddRotateXOp().Set(60.0)      # ... and down
    camera.CreateFocalLengthAttr(20.0)
    stage.GetRootLayer().Export(str(output))
    return output


if __name__ == "__main__":
    asset = seeed_project() / "assets" / "so101" / "SO-ARM101-USD-NO-CAMERA.usd"
    print(f"wrote {build(asset)}")
