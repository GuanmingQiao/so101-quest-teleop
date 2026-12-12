"""Scene and input files, and which combinations can run."""
import dataclasses

import pytest

from helpers import SCENES
from teleop_connector import catalog
from teleop_connector.catalog import CatalogError

PAD, HAND, LEADER = (SCENES.input(n) for n in ("xr_controller", "xr_hand", "so101_leader"))


def test_every_scene_names_known_inputs_and_has_a_usable_view():
    for scene in SCENES.scenes.values():
        accepted = catalog.accepted_inputs(SCENES, scene)
        assert accepted, scene.name
        for name in accepted:
            assert catalog.usable_views(scene, SCENES.inputs[name]), (scene.name, name)
        assert set(scene.tasks) <= set(SCENES.inputs)
        assert set(scene.record_tasks) <= set(scene.tasks)
        if scene.record_tasks:
            assert scene.step_hz


def test_nothing_is_marked_verified_without_a_hardware_run():
    assert [s.name for s in SCENES.scenes.values() if s.verified] == []


def test_unknown_names_list_the_available_ones():
    with pytest.raises(CatalogError, match="seeed-vials"):
        SCENES.scene("vials")
    with pytest.raises(CatalogError, match="so101_leader"):
        SCENES.input("leader")


def test_refusals_say_what_would_work():
    with pytest.raises(CatalogError, match="it accepts: xr_controller"):
        catalog.check_combination(SCENES, SCENES.scene("g1-locomanipulation"), LEADER, "headset")
    with pytest.raises(CatalogError, match="use: headset"):
        catalog.check_combination(SCENES, SCENES.scene("so101-stack"), PAD, "desktop")
    with pytest.raises(CatalogError, match="cannot record"):
        catalog.check_combination(SCENES, SCENES.scene("franka-stack"), PAD, "headset", record=True)
    with pytest.raises(CatalogError, match="available: headset, desktop"):
        catalog.check_combination(SCENES, SCENES.scene("seeed-vials"), PAD, "window")
    leader_only = dataclasses.replace(SCENES.scene("so101-stack"),
                                      record_tasks={"so101_leader": "Teleop-Stack-Cube-SO101-Joint-Teleop-Cameras-v0"})
    with pytest.raises(CatalogError, match="cannot record with xr_controller; it can with: so101_leader"):
        catalog.check_combination(SCENES, leader_only, PAD, "headset", record=True)
    catalog.check_combination(SCENES, SCENES.scene("so101-stack"), LEADER, "desktop", record=True)
    catalog.check_combination(SCENES, SCENES.scene("seeed-vials"), HAND, "desktop", record=True)


@pytest.mark.parametrize("folder, text, message", [
    ("scenes", 'description = "x"\n', "runtime"),
    ("scenes", 'runtime = "isaaclab"\ndescription = "x"\n', "missing tasks"),
    ("scenes", 'runtime = "isaaclab"\ndescription = "x"\ntasks = {}\nrobot = "so101"\n', "unknown keys"),
    ("inputs", 'description = "x"\n', "missing needs_headset"),
    ("inputs", 'description = "x"\nneeds_headset = false\ncolour = 1\n', "unknown keys colour"),
    ("inputs", 'description = \n', "bad.toml"),
])
def test_broken_files_name_the_problem(tmp_path, folder, text, message):
    (tmp_path / folder).mkdir()
    (tmp_path / folder / "bad.toml").write_text(text)
    with pytest.raises(CatalogError, match=message):
        catalog.load(tmp_path)
