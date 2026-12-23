"""The desktop window opens where it was left, and its menus name commands the interface has."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

ROOT = Path(__file__).parents[2]


def load(name: str, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, ROOT / "desktop" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, module)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    return load("helix_app", monkeypatch)


def save(home: Path, **state: object) -> None:
    (home / "window.json").write_text(json.dumps(state), encoding="utf-8")


def test_first_launch_uses_the_default_size(app: ModuleType, tmp_path: Path) -> None:
    assert app.saved_size(tmp_path) == {"width": 1380, "height": 880}


def test_window_returns_to_its_size(app: ModuleType, tmp_path: Path) -> None:
    save(tmp_path, width=1100, height=720)
    assert app.saved_size(tmp_path) == {"width": 1100, "height": 720}


def test_window_is_never_smaller_than_the_minimum(app: ModuleType, tmp_path: Path) -> None:
    save(tmp_path, width=10, height=10)
    assert app.saved_size(tmp_path) == {"width": 900, "height": 600}


@pytest.mark.parametrize("text", ["", "[]", "{", '{"width": "wide"}', '{"frame": "1 2 3 4"}'])
def test_damaged_file_does_not_stop_the_app(app: ModuleType, tmp_path: Path, text: str) -> None:
    (tmp_path / "window.json").write_text(text, encoding="utf-8")
    assert app.saved_size(tmp_path) == {"width": 1380, "height": 880}


@pytest.mark.parametrize(
    ("system", "saved"),
    [("darwin", {"frame": "1 2 3 4"}), ("linux", {"width": 1100, "height": 720})],
)
def test_closing_saves_the_window(
    app: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, system: str, saved: object
) -> None:
    native = SimpleNamespace(stringWithSavedFrame=lambda: "1 2 3 4")
    monkeypatch.setattr(app.sys, "platform", system)
    app.remember_window(tmp_path, SimpleNamespace(width=1100, height=720, native=native))
    assert json.loads((tmp_path / "window.json").read_text(encoding="utf-8")) == saved


def test_every_menu_entry_has_a_command_behind_it(monkeypatch: pytest.MonkeyPatch) -> None:
    menus = load("menus", monkeypatch)
    items = [i for _, entries in menus.MENUS for i in entries if i] + [menus.SETTINGS]
    web = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "web").glob("[acl]*/**/*.ts*"))
    known = set(re.findall(r'useCommand\(\s*"([a-z-]+)"', web))
    places = set(re.findall(r'href: "(/[a-z]*)", label', web))
    native = (ROOT / "desktop" / "helix_app.py").read_text(encoding="utf-8")
    for item in items:
        kind, _, rest = item.command.partition(":")
        if kind == "go":
            assert rest in places, item
        elif kind == "app":
            assert f'"{item.command}"' in native, item
        else:
            assert item.command in known, item


def test_no_two_menu_entries_share_a_shortcut(monkeypatch: pytest.MonkeyPatch) -> None:
    menus = load("menus", monkeypatch)
    keys = [(i.key, i.shift) for _, entries in menus.MENUS for i in entries if i and i.key]
    assert len(keys) == len(set(keys))
