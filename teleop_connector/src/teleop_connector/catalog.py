"""Scenes and inputs, described by TOML files in `catalog/`, and which combinations can run.

Adding a scene is adding a file. Adding an input is adding a device module and a file.
"""
from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import registry

CATALOG_DIR = Path(__file__).resolve().parents[2] / "catalog"
VIEWS = ("headset", "desktop")
RUNTIMES = ("isaaclab", "external")


class CatalogError(Exception):
    """A scene or input description is wrong, or a combination cannot run."""


@dataclass(frozen=True)
class Input:
    name: str
    description: str
    needs_headset: bool
    needs_cloudxr: bool = True
    plugin: str | None = None
    needs_port: bool = False
    hidden: bool = False


@dataclass(frozen=True)
class Scene:
    name: str
    description: str
    runtime: str
    verified: tuple[str, ...] = ()          # "input:view" pairs run on hardware (DEVLOG.md)
    # isaaclab
    tasks: Mapping[str, str] = field(default_factory=dict)           # input -> task
    record_tasks: Mapping[str, str] = field(default_factory=dict)    # input -> task with cameras
    args: tuple[str, ...] = ()
    callback: str | None = None
    step_hz: int | None = None               # control steps per second, needed to record
    # external
    robot: str | None = None
    robot_options: Mapping[str, Any] = field(default_factory=dict)
    transport: str | None = None
    endpoint: Mapping[str, Any] = field(default_factory=dict)
    views: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    cwd: str | None = None
    needs: tuple[str, ...] = ()
    record: str | None = None               # "scene": the scene program records itself
    record_args: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    record_note: str | None = None
    setup: str | None = None                # how to create a missing file of the scene
    save: Mapping[str, str] = field(default_factory=dict)            # log patterns: queued, done

    @property
    def can_record(self) -> bool:
        return bool(self.record_tasks) if self.runtime == "isaaclab" else self.record == "scene"


_SCENE_KEYS = {
    "isaaclab": {"description", "runtime", "verified", "tasks", "record_tasks", "args", "callback", "step_hz"},
    "external": {"description", "runtime", "verified", "robot", "robot_options", "transport", "endpoint", "views",
                 "cwd", "needs", "record", "record_args", "record_note", "save", "setup"},
}
_REQUIRED = {"isaaclab": ("description", "tasks"),
             "external": ("description", "robot", "transport", "endpoint", "views")}


def _read(path: Path) -> dict[str, Any]:
    try:
        return tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise CatalogError(f"{path}: {exc}") from exc


def load_input(path: Path) -> Input:
    data = _read(path)
    unknown = sorted(set(data) - {"description", "needs_headset", "needs_cloudxr", "plugin", "needs_port", "hidden"})
    missing = [k for k in ("description", "needs_headset") if k not in data]
    if unknown or missing:
        raise CatalogError(f"{path}: " + "; ".join(
            ([f"unknown keys {', '.join(unknown)}"] if unknown else []) + ([f"missing {', '.join(missing)}"] if missing else [])))
    return Input(name=path.stem, **data)


def load_scene(path: Path) -> Scene:
    data = _read(path)
    runtime = data.get("runtime")
    if runtime not in RUNTIMES:
        raise CatalogError(f"{path}: runtime must be one of {', '.join(RUNTIMES)}")
    unknown = sorted(set(data) - _SCENE_KEYS[runtime])
    missing = [k for k in _REQUIRED[runtime] if k not in data]
    if unknown:
        raise CatalogError(f"{path}: unknown keys for a {runtime} scene: {', '.join(unknown)}")
    if missing:
        raise CatalogError(f"{path}: missing {', '.join(missing)}")
    for view in data.get("views", {}):
        if view not in VIEWS:
            raise CatalogError(f"{path}: unknown view {view!r}; use {', '.join(VIEWS)}")
        if not data["views"][view].get("command"):
            raise CatalogError(f"{path}: view {view!r} has no command")
    for key in ("verified", "args", "needs"):
        if key in data:
            data[key] = tuple(data[key])
    if "record_args" in data:
        data["record_args"] = {k: tuple(v) for k, v in data["record_args"].items()}
    return Scene(name=path.stem, **data)


@dataclass(frozen=True)
class Catalog:
    scenes: Mapping[str, Scene]
    inputs: Mapping[str, Input]

    def scene(self, name: str) -> Scene:
        if name not in self.scenes:
            raise CatalogError(f"unknown scene {name!r}; available: {', '.join(sorted(self.scenes))}")
        return self.scenes[name]

    def input(self, name: str) -> Input:
        if name not in self.inputs:
            visible = sorted(n for n, i in self.inputs.items() if not i.hidden)
            raise CatalogError(f"unknown input {name!r}; available: {', '.join(visible)}")
        return self.inputs[name]


def load(directory: Path = CATALOG_DIR) -> Catalog:
    directory = Path(directory)
    return Catalog(
        scenes={p.stem: load_scene(p) for p in sorted((directory / "scenes").glob("*.toml"))},
        inputs={p.stem: load_input(p) for p in sorted((directory / "inputs").glob("*.toml"))},
    )


def accepted_inputs(catalog: Catalog, scene: Scene) -> list[str]:
    """Inputs that can drive this scene, whatever the view."""
    if scene.runtime == "isaaclab":
        return sorted(n for n in scene.tasks if n in catalog.inputs)
    registry.load_builtin_profiles()
    robot = registry.ROBOTS.get(scene.robot)
    if robot is None:
        raise CatalogError(f"scene {scene.name}: unknown robot {scene.robot!r}; available: {', '.join(sorted(registry.ROBOTS))}")
    return sorted(n for n in catalog.inputs
                  if n in registry.DEVICES and registry.DEVICES[n].kind in robot.accepts)


def usable_views(scene: Scene, input_: Input) -> list[str]:
    if scene.runtime == "isaaclab":
        # Without the headset view Isaac Lab opens no XR session, so there is no headset to read.
        return ["headset"] if input_.needs_headset else ["headset", "desktop"]
    return [v for v in VIEWS if v in scene.views]


def check_combination(catalog: Catalog, scene: Scene, input_: Input, view: str, record: bool = False) -> None:
    """Raise CatalogError, saying what would work, when this combination cannot run."""
    if view not in VIEWS:
        raise CatalogError(f"unknown view {view!r}; available: {', '.join(VIEWS)}")
    accepted = accepted_inputs(catalog, scene)
    if input_.name not in accepted:
        shown = [n for n in accepted if not catalog.inputs[n].hidden]
        raise CatalogError(f"scene {scene.name} does not accept the input {input_.name}; it accepts: {', '.join(shown)}")
    views = usable_views(scene, input_)
    if view not in views:
        raise CatalogError(f"{input_.name} with scene {scene.name} cannot use the {view} view; use: {', '.join(views)}")
    if record:
        if not scene.can_record:
            raise CatalogError(f"scene {scene.name} cannot record: it has no recording cameras or recorder")
        if scene.runtime == "isaaclab" and input_.name not in scene.record_tasks:
            raise CatalogError(f"scene {scene.name} cannot record with {input_.name}; "
                               f"it can with: {', '.join(sorted(scene.record_tasks))}")
