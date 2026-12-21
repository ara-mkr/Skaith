"""Fernet-encrypted server-side secret settings store. Plaintext is NEVER returned."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

from cryptography.fernet import Fernet


def _derive_fernet(secret_key: str) -> Fernet:
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


class EncryptedSettingsStore:
    """Persists API keys encrypted with Fernet and exposes only boolean status flags."""

    def __init__(self, data_dir: Path, secret_key: str) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "secrets.enc.json"
        self._secret_key = secret_key

    def _fernet(self) -> Fernet:
        if len(self._secret_key.strip()) < 16:
            raise ValueError("HELIX_SECRET_KEY (>= 16 chars) is required to encrypt secrets")
        return _derive_fernet(self._secret_key)

    def _load_raw(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        data = json.loads(self.path.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}

    def set_secret(self, name: str, value: str) -> None:
        """Encrypt and persist a secret by key name."""
        key = name.strip().upper()
        if not key:
            raise ValueError("Secret name cannot be empty")
        data = self._load_raw()
        if not value.strip():
            data.pop(key, None)
        else:
            token = self._fernet().encrypt(value.strip().encode("utf-8")).decode("ascii")
            data[key] = token
        self.path.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")

    def configured_flags(self, names: list[str]) -> dict[str, bool]:
        """Return only non-secret booleans indicating whether each key is stored."""
        data = self._load_raw()
        return {name.upper(): name.upper() in data for name in names}
