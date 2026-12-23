"""Saving files safely while other threads read them."""

from __future__ import annotations

from pathlib import Path

import pytest

from helix import fsio


def test_a_busy_file_is_retried_on_windows_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "state.json"
    fsio.atomic_write_text(target, "old")
    real, tries = Path.replace, 0

    def busy_twice(self: Path, to: Path) -> Path:
        nonlocal tries
        tries += 1
        if tries <= 2:
            raise PermissionError("in use")
        return real(self, to)

    monkeypatch.setattr(Path, "replace", busy_twice)
    monkeypatch.setattr(fsio, "_WINDOWS", False)
    with pytest.raises(PermissionError):
        fsio.atomic_write_text(target, "new")
    assert target.read_text(encoding="utf-8") == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["state.json"]  # nothing half-written stays

    tries = 0
    monkeypatch.setattr(fsio, "_WINDOWS", True)
    fsio.atomic_write_text(target, "new")
    assert tries == 3 and target.read_text(encoding="utf-8") == "new"
