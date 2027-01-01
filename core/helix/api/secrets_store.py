"""Fernet-encrypted server-side secret settings store. Plaintext is NEVER returned."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import secrets
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr

from helix.config import Settings
from helix.fsio import atomic_write_text

logger = logging.getLogger(__name__)
LOCAL_KEY_FILENAME = ".helix_secret"
_HIDDEN = ("SECRET", "OAUTH_TOKEN", "USER_AGENT")  # the last one holds an email address


def _derive_fernet(secret_key: str) -> Fernet:
    digest = hashlib.sha256(secret_key.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


class EncryptedSettingsStore:
    """Persists API keys encrypted with Fernet. Shows whether a key is saved and how it ends."""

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
        atomic_write_text(self.path, json.dumps(data, indent=2, sort_keys=True), mode=0o600)

    def configured_flags(self, names: list[str]) -> dict[str, bool]:
        """Return only non-secret booleans indicating whether each key is stored."""
        data = self._load_raw()
        return {name.upper(): name.upper() in data for name in names}

    def endings(self, names: list[str]) -> dict[str, str]:
        """The last four characters of each saved key, to tell one key from another.

        Left out for secrets and sign-in tokens, and for anything so short that four characters
        would give it away.
        """
        shown = [n for n in names if not any(w in n.upper() for w in _HIDDEN)]
        return {k: v[-4:] for k, v in self.load_secrets(shown).items() if len(v) >= 16}

    def load_secrets(self, names: list[str]) -> dict[str, str]:
        """Decrypt stored keys for server-side use only. Unreadable entries are skipped."""
        data = self._load_raw()
        out: dict[str, str] = {}
        for name in names:
            token = data.get(name.upper())
            if token is None:
                continue
            try:
                out[name.upper()] = self._fernet().decrypt(token.encode("ascii")).decode("utf-8")
            except (InvalidToken, ValueError):
                logger.warning("Stored %s cannot be decrypted with the current key", name.upper())
        return out


def ensure_secret_key(settings: Settings) -> Settings:
    """Guarantee a strong secret key, creating an owner-only local key file when none is set."""
    if settings.helix_secret_key.get_secret_value().strip():
        return settings
    path = Path(settings.helix_data_dir) / LOCAL_KEY_FILENAME
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
    else:
        key = secrets.token_urlsafe(48)
        atomic_write_text(path, key, mode=0o600)
    return settings.model_copy(update={"helix_secret_key": SecretStr(key)})


def with_stored_secrets(settings: Settings, names: list[str]) -> Settings:
    """Overlay encrypted keys saved in the app onto settings; environment values win."""
    store = EncryptedSettingsStore(
        settings.helix_data_dir, settings.helix_secret_key.get_secret_value()
    )
    update: dict[str, SecretStr | str] = {}
    for name, value in store.load_secrets(names).items():
        field = name.lower()
        current = getattr(settings, field, None)
        if isinstance(current, SecretStr) and not current.get_secret_value().strip():
            update[field] = SecretStr(value)
        elif current == "":
            update[field] = value
    return settings.model_copy(update=update) if update else settings
