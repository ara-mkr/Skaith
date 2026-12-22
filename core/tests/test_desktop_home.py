"""The desktop app: where records are found, and how big its window opens."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    source = Path(__file__).parents[2] / "desktop" / "helix_app.py"
    spec = importlib.util.spec_from_file_location("desktop_app", source)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.delenv("HELIX_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    return module


@pytest.mark.parametrize(
    ("platform", "base", "first"),
    [
        ("darwin", "Library/Application Support", "Helix"),
        ("linux", ".local/share", "helix"),
        ("win32", "AppData/Local", "Helix"),
    ],
)
def test_older_records_are_used_where_they_are(
    app: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    platform: str,
    base: str,
    first: str,
) -> None:
    monkeypatch.setattr(app.sys, "platform", platform)
    home = tmp_path / base
    assert app.data_home() == home / "Skaith"
    (home / "quAIntitative").mkdir(parents=True)
    assert app.data_home() == home / "quAIntitative"
    # 1.1.0 preferred the oldest folder, so a computer with both has its records there.
    (home / first).mkdir()
    assert app.data_home() == home / first


def test_the_window_fits_the_screen(app: ModuleType) -> None:
    roomy = app.window_shape((1920, 1040))
    assert (roomy["width"], roomy["height"], roomy["maximized"]) == (1380, 880, False)
    # A 1366 x 768 laptop at 125% has less room than even the usual smallest size.
    small = app.window_shape((1093, 574))
    assert (small["width"], small["height"], small["maximized"]) == (1093, 574, True)
    assert small["min_size"] == (900, 574)
