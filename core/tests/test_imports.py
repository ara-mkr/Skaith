"""Every module must import on its own, whatever is imported first."""

from __future__ import annotations

import subprocess
import sys

import pytest

PACKAGES = [
    "helix.ai.copilot",
    "helix.backtest",
    "helix.features.panel",
    "helix.live",
    "helix.ml",
    "helix.research.evidence",
    "helix.risk",
    "helix.spaces",
    "helix.strategies",
    "helix.validation",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports_first(name: str) -> None:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", f"import {name}"], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr[-600:]
