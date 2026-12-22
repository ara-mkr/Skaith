"""The voice files: fetched once, after the person agrees, and checked before they are used."""

from __future__ import annotations

import hashlib
import logging
import shutil
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel

logger = logging.getLogger(__name__)

_KOKORO = (
    "https://huggingface.co/onnx-community/Kokoro-82M-v1.0-ONNX/resolve/"
    "1939ad2a8e416c0acfeecc08a694d14ef25f2231"
)
_MOONSHINE = (
    "https://huggingface.co/onnx-community/moonshine-base-ONNX/resolve/"
    "b1e9b6aae3c3c7298f10c3798393fdf38e8fbbad"
)
_MISAKI = (
    "https://raw.githubusercontent.com/hexgrad/misaki/"
    "fba1236595f2d2bf21d414ba6e57d25256afada3/misaki/data"
)


@dataclass(frozen=True, slots=True)
class VoiceFile:
    name: str
    url: str
    size: int
    sha256: str


FILES = (
    VoiceFile(
        "voice.onnx",
        f"{_KOKORO}/onnx/model_q8f16.onnx",
        86_033_585,
        "04c658aec1b6008857c2ad10f8c589d4180d0ec427e7e6118ceb487e215c3cd0",
    ),
    VoiceFile(
        "voice-george.bin",
        f"{_KOKORO}/voices/bm_george.bin",
        522_240,
        "c4b235a4c1f2cd3b939fed08b899ce9385638b763f7b73a59616c4fc9bd6c9bc",
    ),
    VoiceFile(
        "voice-symbols.json",
        f"{_KOKORO}/tokenizer.json",
        3_497,
        "77a02c8e164413299b4b4c403b14f8e0e1c1b727db4d46a09d6327b861060a34",
    ),
    VoiceFile(
        "words-gold.json",
        f"{_MISAKI}/gb_gold.json",
        2_838_552,
        "29e62f4b60261c88f7f3c2c7811ca3825978948090b72d2b27d565b729282f71",
    ),
    VoiceFile(
        "words-silver.json",
        f"{_MISAKI}/gb_silver.json",
        3_663_898,
        "48131e2d92ccc41655f4543e87e0f938e71463eb5a54be7f0693bb712ebb6bce",
    ),
    VoiceFile(
        "hear-encoder.onnx",
        f"{_MOONSHINE}/onnx/encoder_model_int8.onnx",
        20_488_801,
        "4edb38db96b52ddee5a3b25d2211bb6394f9a9a2d95f67bce0e8c861da018a4d",
    ),
    VoiceFile(
        "hear-decoder.onnx",
        f"{_MOONSHINE}/onnx/decoder_model_merged_int8.onnx",
        42_427_261,
        "45febab0347ffbe1326459e092ae20a2cfda10ca33ab018b3c299247284de61b",
    ),
    VoiceFile(
        "hear-words.json",
        f"{_MOONSHINE}/tokenizer.json",
        3_761_754,
        "7b913404bdd039af4756783218af4440bc07fb7d6d8258d677e34f95b3ec416f",
    ),
)
TOTAL = sum(f.size for f in FILES)


class PackState(BaseModel):
    status: Literal["missing", "downloading", "ready", "failed"]
    done: int = 0
    total: int = TOTAL
    error: str = ""


class PackError(RuntimeError):
    """A download failed. The message is safe to show."""


Fetch = Callable[[str], Iterator[bytes]]


def _from_web(url: str) -> Iterator[bytes]:
    with (
        httpx.Client(timeout=30.0, follow_redirects=True) as client,
        client.stream("GET", url) as resp,
    ):
        resp.raise_for_status()
        yield from resp.iter_bytes(1 << 18)


class VoicePack:
    """Keeps the files in the data folder and says how far a download has got."""

    def __init__(
        self,
        data_dir: Path,
        *,
        files: tuple[VoiceFile, ...] = FILES,
        fetch: Fetch = _from_web,
    ) -> None:
        self.dir = Path(data_dir) / "voice"
        self.files = files
        self._fetch = fetch
        self._lock = threading.Lock()
        self._state = PackState(status="missing", total=sum(f.size for f in files))
        self._thread: threading.Thread | None = None
        if all(self._whole(f) for f in files):
            self._state.status, self._state.done = "ready", self._state.total

    def _whole(self, f: VoiceFile) -> bool:
        path = self.dir / f.name  # its checksum was compared before it got this name
        return path.exists() and path.stat().st_size == f.size

    def path(self, name: str) -> Path:
        return self.dir / name

    def state(self) -> PackState:
        with self._lock:
            return self._state.model_copy()

    def _tell(self, **changes: object) -> None:
        with self._lock:
            self._state = self._state.model_copy(update=changes)

    def start(self) -> PackState:
        """Begin the download in the background, unless it is running or finished."""
        with self._lock:
            if self._state.status in {"downloading", "ready"}:
                return self._state.model_copy()
            self._state = self._state.model_copy(
                update={"status": "downloading", "done": 0, "error": ""}
            )
        self._thread = threading.Thread(target=self._run, name="helix-voice-pack", daemon=True)
        self._thread.start()
        return self.state()

    def wait(self, timeout: float) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            missing = sum(f.size for f in self.files if not self._whole(f))
            if shutil.disk_usage(self.dir).free < missing * 1.2:
                raise PackError("There is not enough free space on this computer")
            done = 0
            for f in self.files:
                if not self._whole(f):
                    self._get(f, done)
                done += f.size
                self._tell(done=done)
            self._tell(status="ready")
        except PackError as exc:
            self._tell(status="failed", error=str(exc))
        except (httpx.HTTPError, OSError) as exc:
            logger.warning("Voice download failed: %s", type(exc).__name__)
            self._tell(status="failed", error="The download stopped. Check your connection")

    def _get(self, f: VoiceFile, before: int) -> None:
        part = self.dir / f"{f.name}.part"
        digest, size = hashlib.sha256(), 0
        try:
            with part.open("wb") as out:
                for block in self._fetch(f.url):
                    size += len(block)
                    if size > f.size:
                        break
                    digest.update(block)
                    out.write(block)
                    self._tell(done=before + size)
            if size != f.size or digest.hexdigest() != f.sha256:
                raise PackError("A voice file did not match its checksum and was thrown away")
            part.replace(self.dir / f.name)
        finally:
            part.unlink(missing_ok=True)

    def remove(self) -> None:
        """Delete the files to free the space."""
        if self.state().status == "downloading":
            raise ValueError("Wait for the download to finish first")
        for f in self.files:
            (self.dir / f.name).unlink(missing_ok=True)
        self._tell(status="missing", done=0, error="")
