"""One version number, written in several files. The release checks only the first of them."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from helix import __version__

ROOT = Path(__file__).parents[2]


def test_every_file_names_the_same_version() -> None:
    project = tomllib.loads((ROOT / "core" / "pyproject.toml").read_text(encoding="utf-8"))
    core = tomllib.loads((ROOT / "core" / "uv.lock").read_text(encoding="utf-8"))
    web = json.loads((ROOT / "web" / "package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    locked = next(p["version"] for p in core["package"] if p["name"] == "helix-quant")
    found = {
        "core/pyproject.toml": project["project"]["version"],
        "core/uv.lock": locked,
        "web/package.json": web["version"],
        "web/package-lock.json": lock["version"],
        "web/package-lock.json, first package": lock["packages"][""]["version"],
    }
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
    assert found == dict.fromkeys(found, __version__)
