"""Text to speech with Kokoro-82M, on this computer. One voice: a British man."""

from __future__ import annotations

import io
import json
import re
import threading
import wave
from pathlib import Path
from typing import Any

import numpy as np

from helix.voice.pronounce import Pronouncer

RATE = 24_000
_MOST_SOUNDS = 400  # Kokoro reads at most 510 at a time
_VOLUME = 1.5
Samples = np.ndarray[Any, np.dtype[np.float32]]
_EDGE = 0.004  # quieter than this at either end counts as silence


def sentences(text: str) -> list[str]:
    """Cut text into pieces that can be spoken one after another."""
    found = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9$\"'])|\n+", text.strip())
    return [s.strip() for s in found if re.search(r"\w", s)]


class Speaker:
    """Loads the model on first use and turns one sentence at a time into sound."""

    def __init__(self, model: Path, voice: Path, symbols: Path, words: Pronouncer) -> None:
        self._model = model
        self._words = words
        self._style = np.fromfile(voice, dtype="<f4").reshape(-1, 1, 256)
        vocab = json.loads(symbols.read_text(encoding="utf-8"))["model"]["vocab"]
        self._ids: dict[str, int] = vocab
        self._session: Any = None
        self._lock = threading.Lock()

    def load(self) -> None:
        with self._lock:
            if self._session is None:
                self._session = session(self._model)

    def sound(self, text: str, *, speed: float = 1.0) -> Samples:
        """The text as samples between -1 and 1 at 24 kHz."""
        self.load()
        parts = [self._speak(p, speed) for p in _chunks(self._words(text))]
        return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)

    def _speak(self, sounds: str, speed: float) -> Samples:
        ids = [self._ids[c] for c in sounds if c in self._ids]
        with self._lock:
            (audio, *_) = self._session.run(
                None,
                {
                    "input_ids": np.array([[0, *ids, 0]], dtype=np.int64),
                    "style": self._style[min(len(ids), len(self._style) - 1)],
                    "speed": np.array([speed], dtype=np.float32),
                },
            )
        return trim(crisp(np.asarray(audio, dtype=np.float32).reshape(-1)))


def session(model: Path) -> Any:
    """Open a model with few threads, so that talking never stalls the rest of the computer."""
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 4
    options.log_severity_level = 3
    return onnxruntime.InferenceSession(
        str(model), sess_options=options, providers=["CPUExecutionProvider"]
    )


def _chunks(sounds: str) -> list[str]:
    """Split very long sentences at a comma or a space."""
    out = []
    while len(sounds) > _MOST_SOUNDS:
        head = sounds[:_MOST_SOUNDS]
        cut = max(head.rfind(","), head.rfind(";")) + 1 or head.rfind(" ") or _MOST_SOUNDS
        out.append(sounds[:cut])
        sounds = sounds[cut:].strip()
    return [*out, sounds] if sounds else out


def crisp(audio: Samples) -> Samples:
    """Lift the consonants a little (4 dB above 4 kHz) and bring the voice to a steady volume."""
    if not len(audio):
        return audio
    spectrum = np.fft.rfft(audio)
    at = np.fft.rfftfreq(len(audio), 1 / RATE)
    lift = 1.0 + 0.58 * np.clip((at - 1_500) / 2_500, 0.0, 1.0)
    out = np.fft.irfft(spectrum * lift, len(audio)) * _VOLUME
    return np.tanh(out).astype(np.float32)  # rounds off a rare peak instead of clipping it


def trim(audio: Samples) -> Samples:
    """Cut long silence at both ends, and fade the edges so that nothing clicks."""
    loud = np.flatnonzero(np.abs(audio) > _EDGE)
    if not len(loud):
        return audio[:0]
    start, end = max(0, int(loud[0]) - RATE // 50), min(len(audio), int(loud[-1]) + RATE // 6)
    out = audio[start:end].copy()
    fade = min(len(out) // 2, RATE // 200)
    if fade:
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        out[:fade] *= ramp
        out[-fade:] *= ramp[::-1]
    return out


def to_wav(audio: Samples) -> bytes:
    """16-bit mono WAV, which every browser can play."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(RATE)
        out.writeframes((np.clip(audio, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return buf.getvalue()
