"""Running day and night. launchctl is never called here: a recorded stand-in answers."""

from __future__ import annotations

import plistlib
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from helix.always_on import AlwaysOn, AlwaysOnError, Job, engine
from helix.cli import main


class FakeLaunchctl:
    def __init__(self, code: int = 0, out: str = "") -> None:
        self.calls: list[list[str]] = []
        self.code, self.out = code, out

    def __call__(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(args))
        return subprocess.CompletedProcess(args, self.code, self.out, "no such domain")


@pytest.fixture(autouse=True)
def _mac(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("helix.always_on.on_a_mac", lambda: True)


def test_the_engine_restarts_itself_and_can_never_be_live(tmp_path: Path) -> None:
    job = engine(tmp_path / "data", 47620, "~/a,~/b")
    job = Job(job.name, job.command, job.folder, job.log, {**job.env, "HELIX_MODE": "live"})
    sheet = plistlib.loads(job.plist())
    assert sheet["KeepAlive"] is True and sheet["RunAtLoad"] is True
    assert sheet["EnvironmentVariables"]["HELIX_MODE"] == "paper"
    assert sheet["EnvironmentVariables"]["HELIX_LIVE_TESTS"] == "~/a,~/b"
    words = sheet["ProgramArguments"]
    assert words[:2] == ["/usr/bin/caffeinate", "-is"]
    assert words[words.index("--host") + 1] == "127.0.0.1"


def test_adding_twice_replaces_and_removing_stops(tmp_path: Path) -> None:
    ctl = FakeLaunchctl(out="\tpid = 4242\n")
    keeper = AlwaysOn(tmp_path, ctl)
    job = Job("demo", (sys.executable, "-V"), tmp_path / "work", tmp_path / "log")
    keeper.add(job)
    assert [c[0] for c in ctl.calls] == ["bootstrap"]
    keeper.add(job)
    assert [c[0] for c in ctl.calls] == ["bootstrap", "bootout", "bootstrap"]
    assert keeper.status() == {"demo": 4242}
    ctl.out = "state = waiting"
    assert keeper.status() == {"demo": None}
    assert keeper.remove("demo") is True
    assert ctl.calls[-1][0] == "bootout" and keeper.status() == {}
    assert keeper.remove("demo") is False


def test_what_cannot_work_is_refused_and_leaves_nothing(tmp_path: Path) -> None:
    keeper = AlwaysOn(tmp_path, FakeLaunchctl(code=5))
    with pytest.raises(AlwaysOnError, match="refused"):
        keeper.add(Job("demo", (sys.executable,), tmp_path, tmp_path / "log"))
    with pytest.raises(AlwaysOnError, match="no program"):
        keeper.add(Job("demo", ("/not/here",), tmp_path, tmp_path / "log"))
    with pytest.raises(AlwaysOnError, match="letters"):
        keeper.remove("../escape")
    assert list(tmp_path.glob("*.plist")) == []


def test_it_says_so_when_this_is_not_a_mac(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("helix.always_on.on_a_mac", lambda: False)
    with pytest.raises(AlwaysOnError, match="Mac"):
        AlwaysOn(tmp_path, FakeLaunchctl()).add(engine(tmp_path, 1))


def test_the_commands(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ctl = FakeLaunchctl(out="\tpid = 7\n")
    monkeypatch.setattr("helix.cli.AlwaysOn", lambda: AlwaysOn(tmp_path, ctl))
    assert main(["always-on", "engine", "--data-dir", str(tmp_path / "d"), "--port", "1"]) == 0
    add = ["always-on", "add", "test-x", "--folder", str(tmp_path), "--env", "A=1"]
    assert main([*add, "--", sys.executable, "-V"]) == 0
    sheet = plistlib.loads((tmp_path / "app.skaith.test-x.plist").read_bytes())
    assert sheet["ProgramArguments"][2:] == [sys.executable, "-V"]
    assert sheet["EnvironmentVariables"] == {"A": "1", "HELIX_MODE": "paper"}
    capsys.readouterr()
    assert main(["always-on", "status"]) == 0
    assert "engine" in (said := capsys.readouterr().out) and "test-x" in said
    assert main(["always-on", "remove", "test-x"]) == 0
    assert main(["always-on", "remove", "test-x"]) == 1
    assert main([*add, "--", "/not/here"]) == 1
