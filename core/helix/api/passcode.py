"""Local passcode protecting real-money and limit-loosening actions, with lockout."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from helix.api.auth import hash_password, verify_password
from helix.fsio import atomic_write_text

MAX_FAILURES = 5
LOCK_SECONDS = 15 * 60


class PasscodeError(PermissionError):
    """Wrong, missing or temporarily locked passcode. The message is safe to show."""


class Passcode:
    """Argon2-hashed passcode. Failure counts persist, so restarting does not reset a lockout."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / "passcode.json"
        self._lock = threading.Lock()

    def _load(self) -> dict[str, object]:
        if not self.path.exists():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}

    def _save(self, data: dict[str, object]) -> None:
        atomic_write_text(self.path, json.dumps(data), mode=0o600)

    @property
    def is_set(self) -> bool:
        return bool(self._load().get("hash"))

    def check(self, attempt: str) -> None:
        """Raise `PasscodeError` unless `attempt` is right and the lock is open."""
        with self._lock:
            data = self._load()
            if not data.get("hash"):
                raise PasscodeError("Set a passcode in Settings first")
            until = float(str(data.get("locked_until", 0)))
            if time.time() < until:
                minutes = int((until - time.time()) // 60) + 1
                raise PasscodeError(f"Too many wrong tries. Try again in {minutes} minutes")
            if verify_password(attempt, str(data["hash"])):
                if data.get("failures"):
                    self._save({"hash": data["hash"]})
                return
            failures = int(str(data.get("failures", 0))) + 1
            data["failures"] = failures
            if failures >= MAX_FAILURES:
                data["failures"], data["locked_until"] = 0, time.time() + LOCK_SECONDS
            self._save(data)
        raise PasscodeError("That passcode is not right")

    def set(self, new: str, current: str = "") -> None:
        """Create or change the passcode. Changing needs the current one."""
        if len(new) < 8:
            raise ValueError("Use at least 8 characters")
        if self.is_set:
            self.check(current)
        with self._lock:
            self._save({"hash": hash_password(new)})
