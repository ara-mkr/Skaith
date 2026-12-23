"""Speech to text with Moonshine, on this computer. Nothing it hears is kept."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

import numpy as np

from helix.voice.say import Samples, session

RATE = 16_000
LONGEST = 30  # seconds
_START, _END = 1, 2
_LAYERS, _HEADS, _SIZE = 8, 8, 52


class Listener:
    """Loads both halves of the model on first use."""

    def __init__(self, encoder: Path, decoder: Path, tokenizer: Path) -> None:
        self._paths = (encoder, decoder)
        self._tokenizer = tokenizer
        self._sessions: tuple[Any, Any] | None = None
        self._words: dict[int, str] = {}
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            if self._sessions is None:
                vocab = json.loads(self._tokenizer.read_text(encoding="utf-8"))
                self._words = {i: w for w, i in vocab["model"]["vocab"].items()}
                encoder, decoder = self._paths
                self._sessions = session(encoder), session(decoder)

    def words(self, audio: Samples) -> str:
        """What was said in up to half a minute of 16 kHz sound."""
        audio = level(audio[: RATE * LONGEST])
        if len(audio) < RATE // 10:
            return ""
        self.load()
        assert self._sessions is not None  # noqa: S101 - set by load
        with self._lock:
            return self._text(self._decode(*self._sessions, audio))

    def _decode(self, encoder: Any, decoder: Any, audio: Samples) -> list[int]:
        (hidden, *_) = encoder.run(None, {"input_values": audio[None, :]})
        names = [
            f"past_key_values.{i}.{part}.{kind}"
            for i in range(_LAYERS)
            for part in ("decoder", "encoder")
            for kind in ("key", "value")
        ]
        past = {n: np.zeros((1, _HEADS, 0, _SIZE), dtype=np.float32) for n in names}
        token, out = _START, [_START]
        # People say about 3 words a second; a model that goes on far longer is stuck.
        for step in range(int(len(audio) / RATE * 6.5) + 8):
            logits, *present = decoder.run(
                None,
                {
                    "input_ids": np.array([[token]], dtype=np.int64),
                    "encoder_hidden_states": hidden,
                    "use_cache_branch": np.array([step > 0]),
                    **past,
                },
            )
            token = int(np.argmax(logits[0, -1]))
            if token == _END:
                break
            out.append(token)
            for name, value in zip(names, present, strict=True):
                if step == 0 or ".decoder." in name:  # the sound itself does not change
                    past[name] = value
        return out[1:]

    def _text(self, tokens: list[int]) -> str:
        raw = bytearray()
        for t in tokens:
            piece = self._words.get(t, "")
            if m := re.fullmatch(r"<0x([0-9A-F]{2})>", piece):
                raw.append(int(m[1], 16))
            elif not re.fullmatch(r"<.*>", piece):
                raw += piece.replace("\u2581", " ").encode()
        return raw.decode("utf-8", errors="ignore").strip()


def level(audio: Samples) -> Samples:
    """Bring quiet speech up to a normal volume. Near-silence is returned empty."""
    if not len(audio):
        return audio
    peak = float(np.percentile(np.abs(audio), 99.5))
    if peak < 0.002:
        return audio[:0]
    louder: Samples = np.clip(audio * min(0.7 / peak, 30.0), -1.0, 1.0).astype(np.float32)
    return louder


def from_pcm(raw: bytes) -> Samples:
    """16-bit little-endian mono samples, as the page sends them."""
    if len(raw) % 2:
        raise ValueError("That is not 16-bit sound")
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
