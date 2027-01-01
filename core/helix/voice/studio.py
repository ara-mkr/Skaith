"""Speaking and listening as one service, ready when the voice files are."""

from __future__ import annotations

import importlib.util
import ipaddress
import threading
from pathlib import Path

from helix.voice.hear import Listener, from_pcm
from helix.voice.pack import VoicePack
from helix.voice.pronounce import Pronouncer
from helix.voice.say import Samples, Speaker, to_wav


class VoiceNotReadyError(RuntimeError):
    """The voice files are not on this computer yet."""


class VoiceStudio:
    def __init__(self, data_dir: Path) -> None:
        self.pack = VoicePack(data_dir)
        self._lock = threading.Lock()
        self._speaker: Speaker | None = None
        self._listener: Listener | None = None

    @property
    def possible(self) -> bool:
        """Whether this build of the app can run the models at all."""
        return importlib.util.find_spec("onnxruntime") is not None

    def _ready(self) -> None:
        if not self.possible or self.pack.state().status != "ready":
            raise VoiceNotReadyError("Set up voice first")

    def warm(self) -> None:
        """Load both models ahead of the first question."""
        self._speak().load()
        self._hear().load()

    def _speak(self) -> Speaker:
        self._ready()
        with self._lock:
            if self._speaker is None:
                at = self.pack.path
                words = Pronouncer.load(at("words-gold.json"), at("words-silver.json"))
                self._speaker = Speaker(
                    at("voice.onnx"), at("voice-george.bin"), at("voice-symbols.json"), words
                )
            return self._speaker

    def _hear(self) -> Listener:
        self._ready()
        with self._lock:
            if self._listener is None:
                at = self.pack.path
                self._listener = Listener(
                    at("hear-encoder.onnx"), at("hear-decoder.onnx"), at("hear-words.json")
                )
            return self._listener

    def say(self, text: str) -> bytes:
        return to_wav(self._speak().sound(text))

    def hear(self, pcm: bytes) -> str:
        return self.hear_sound(from_pcm(pcm))

    def hear_sound(self, sound: Samples) -> str:
        return self._hear().words(sound)

    def remove(self) -> None:
        with self._lock:
            self.pack.remove()
            self._speaker = self._listener = None


def on_this_computer(client: str, host: str, forwarded: bool) -> bool:
    """True only when the page and the engine share a computer, so that sound never travels."""
    if forwarded:
        return False
    names = (client, host.rsplit(":", 1)[0].strip("[]") if host else "")
    return all(_is_local(n) for n in names)


def _is_local(name: str) -> bool:
    if name == "localhost":
        return True
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False
