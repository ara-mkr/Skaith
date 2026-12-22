"""Shared fixtures: tests never touch the real data directory or the network."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolated_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HELIX_DATA_DIR", str(tmp_path / "helix-data"))
    monkeypatch.setenv("HELIX_ENABLE_FREE_FEEDS", "false")
    monkeypatch.setenv("HELIX_ENABLE_LIVE_OLLAMA", "0")
    monkeypatch.setenv("HELIX_ENABLE_PLANS", "0")
