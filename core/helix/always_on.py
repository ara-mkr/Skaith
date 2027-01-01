"""Keeps a program running day and night on a Mac: started at sign-in, and again whenever it ends.

A program started from a terminal or a chat ends with it. One that launchd owns does not. While it
runs, `caffeinate` stops the Mac from falling asleep by itself. Closing the lid still does, unless
the Mac is charging with a screen attached.
"""

from __future__ import annotations

import os
import plistlib
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from helix.fsio import atomic_write_bytes

PREFIX = "app.skaith."
_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,40}")
Run = Callable[[Sequence[str]], "subprocess.CompletedProcess[str]"]


class AlwaysOnError(RuntimeError):
    """Said to the person as it is."""


@dataclass(frozen=True)
class Job:
    name: str
    command: Sequence[str]
    folder: Path
    log: Path
    env: Mapping[str, str] = field(default_factory=dict)

    @property
    def label(self) -> str:
        if not _NAME.fullmatch(self.name):
            raise AlwaysOnError("Use small letters, digits and hyphens for the name")
        return PREFIX + self.name

    def plist(self) -> bytes:
        # Nothing that runs unattended may buy with real money, whatever else was asked for.
        env = {**self.env, "HELIX_MODE": "paper"}
        return plistlib.dumps(
            {
                "Label": self.label,
                "ProgramArguments": ["/usr/bin/caffeinate", "-is", *self.command],
                "WorkingDirectory": str(self.folder),
                "EnvironmentVariables": env,
                "RunAtLoad": True,
                "KeepAlive": True,
                "ThrottleInterval": 30,
                "ExitTimeOut": 60,
                "StandardOutPath": str(self.log),
                "StandardErrorPath": str(self.log),
            }
        )


def on_a_mac() -> bool:
    return sys.platform == "darwin"


def engine(data_dir: Path, port: int, live_tests: str = "") -> Job:
    """Skaith's own engine without its window."""
    data = data_dir.expanduser().resolve()
    command = (sys.executable, "-m", "uvicorn", "helix.api.main:app")
    return Job(
        name="engine",
        command=(*command, "--host", "127.0.0.1", "--port", str(port), "--no-access-log"),
        folder=data,
        log=data / "always-on.log",
        env={
            "HELIX_DATA_DIR": str(data),
            "HELIX_LIVE_TESTS": live_tests,
            # Where the AI subscriptions' own programs live. launchd starts with almost no path.
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        },
    )


def _launchctl(args: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["/bin/launchctl", *args], capture_output=True, text=True, timeout=90, check=False
    )


class AlwaysOn:
    def __init__(self, agents: Path | None = None, run: Run = _launchctl) -> None:
        self._agents = agents or Path.home() / "Library" / "LaunchAgents"
        self._run = run
        self._domain = f"gui/{os.getuid()}" if hasattr(os, "getuid") else ""

    def _file(self, label: str) -> Path:
        return self._agents / f"{label}.plist"

    def add(self, job: Job) -> Path:
        """Start it now and at every sign-in. Adding it again replaces it."""
        if not on_a_mac():
            raise AlwaysOnError("This works on a Mac. On a server, use docker compose instead")
        if not shutil.which(job.command[0]):
            raise AlwaysOnError(f"There is no program at {job.command[0]}")
        job.folder.mkdir(parents=True, exist_ok=True)
        file = self._file(job.label)
        if file.exists():
            self._run(["bootout", f"{self._domain}/{job.label}"])
        atomic_write_bytes(file, job.plist(), mode=0o600)
        done = self._run(["bootstrap", self._domain, str(file)])
        if done.returncode:
            file.unlink(missing_ok=True)
            raise AlwaysOnError(f"macOS refused to start it: {done.stderr.strip()}")
        return file

    def remove(self, name: str) -> bool:
        """Stop it for good. Its records stay. False when there was nothing to stop."""
        label = Job(name, (), Path(), Path()).label
        file = self._file(label)
        if not file.exists():
            return False
        self._run(["bootout", f"{self._domain}/{label}"])
        file.unlink()
        return True

    def status(self) -> dict[str, int | None]:
        """Each job and its process, or None when it is not running at the moment."""
        out: dict[str, int | None] = {}
        for file in sorted(self._agents.glob(f"{PREFIX}*.plist")):
            said = self._run(["print", f"{self._domain}/{file.stem}"]).stdout
            pid = re.search(r"^\s*pid = (\d+)$", said, re.MULTILINE)
            out[file.stem.removeprefix(PREFIX)] = int(pid[1]) if pid else None
        return out
