"""Recreate scenes/so101_vials_sorting_vr.usd: the sorting scene plus the VR viewpoint anchor.

Run with the connector venv: .venv/bin/python scripts/make_vr_scene.py
Overwrites the existing VR copy. Edit TRANSLATE to move the operator's starting position.
"""
import sys
from pathlib import Path

from pxr import Gf, Usd, UsdGeom

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from teleop_connector.paths import seeed_project

SCENES = seeed_project() / "scenes"
TRANSLATE = (0.0, 0.8, -0.8)  # metres: behind the robot, floor below the table
ROTATE_Z_DEG = 180.0

stage = Usd.Stage.Open(str(SCENES / "so101_vials_sorting.usda"))
anchor = UsdGeom.Xform.Define(stage, "/World/ViewAnchor")
anchor.AddTranslateOp().Set(Gf.Vec3d(*TRANSLATE))
anchor.AddRotateZOp().Set(ROTATE_Z_DEG)
target = SCENES / "so101_vials_sorting_vr.usd"
# Written next to the original so that its relative asset paths still resolve.
stage.GetRootLayer().Export(str(target))
print(f"wrote {target}")
