"""Tests for the quAIntitative CLI scaffold."""

from __future__ import annotations

import json

import pytest

from helix import __version__
from helix.cli import main


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    """`helix version` prints the package version and exits 0."""
    code = main(["version"])
    out = capsys.readouterr().out.strip()
    assert code == 0
    assert out == f"helix-quant {__version__}"


def test_cli_status(capsys: pytest.CaptureFixture[str]) -> None:
    """`helix status` prints JSON status without secrets."""
    code = main(["status"])
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["version"] == __version__
    assert data["mode"] in {"paper", "live"}
    assert "features" in data
