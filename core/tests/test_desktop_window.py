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


@pytest.mark.parametrize("sound", [False, True])
def test_notices_are_silent_unless_asked(
    app: ModuleType, monkeypatch: pytest.MonkeyPatch, sound: bool
) -> None:
    ran: list[tuple[list[str], dict[str, str]]] = []

    def run(command: list[str], **more: object) -> SimpleNamespace:
        ran.append((command, more.get("env") or {}))  # type: ignore[arg-type]
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(app.subprocess, "run", run)
    monkeypatch.setattr(app.shutil, "which", lambda name: f"/usr/bin/{name}")
    title, body = 'Core "up"', "end run"
    app.notify_macos(title, body, sound=sound)
    app.notify_linux(title, body, sound=sound)
    app.notify_windows(title, body, sound=sound)
    (mac, _), (linux, _), (windows, told) = ran
    assert ("sound name" in mac[2]) is sound
    assert any("sound-name" in part for part in linux) is sound
    assert ("'silent'" in windows[-1]) is not sound
    # What a notice says is never part of a script.
    assert mac[-2:] == [title, body] and title not in mac[2]
    assert told["SKAITH_TITLE"] == title and title not in windows[-1]


def test_the_corner_shows_what_is_new_and_no_amounts(app: ModuleType) -> None:
    wants = SimpleNamespace(menu_bar=False)
    total = {"spaces": 1, "equity": 9_900.0, "day_pnl": -100.0}
    services = SimpleNamespace(
        notices=SimpleNamespace(unread=lambda: 3, preferences=wants),
        desk=SimpleNamespace(summary=lambda: total),
        kill_switch=SimpleNamespace(is_halted=lambda: False),
    )
    assert app.corner(services) == ("3", None)
    wants.menu_bar = True
    assert app.corner(services) == ("3", "\u22121.00%")
    total.update(day_pnl=-0.01)
    assert app.corner(services) == ("3", "0.00%")
    total.update(spaces=0, equity=0.0, day_pnl=0.0)
    services.notices.unread = lambda: 0
    assert app.corner(services) == ("", "Skaith")
    services.kill_switch.is_halted = lambda: True
    services.notices.unread = lambda: 120
    assert app.corner(services) == ("99+", "Stopped")
