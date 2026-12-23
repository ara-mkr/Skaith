"""Voice: pronunciation, the wake name, checked downloads, and staying on this computer."""

from __future__ import annotations

import hashlib
import io
import os
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from helix.voice import pack as pack_module
from helix.voice.hear import from_pcm, level
from helix.voice.pack import FILES, TOTAL, VoiceFile, VoicePack
from helix.voice.pronounce import (
    Pronouncer,
    number_words,
    ordinal_words,
    sound_out,
    spell_out,
    year_words,
)
from helix.voice.say import RATE, _chunks, crisp, sentences, to_wav, trim
from helix.voice.studio import on_this_computer
from helix.voice.wake import after_wake
from tests.test_api_research import client_for

# Pronunciation --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("n", "words"),
    [
        (0, "zero"), (13, "thirteen"), (45, "forty five"), (100, "one hundred"),
        (120, "one hundred and twenty"), (1005, "one thousand and five"),
        (45_521, "forty five thousand five hundred and twenty one"),
        (2_000_000, "two million"), (-7, "minus seven"), (3 * 10**12, "three trillion"),
    ],
)  # fmt: skip
def test_numbers_are_said_the_british_way(n: int, words: str) -> None:
    assert number_words(n) == words


def test_ordinals_and_years() -> None:
    assert [ordinal_words(n) for n in (1, 2, 12, 20, 21, 30, 4)] == [
        "first", "second", "twelfth", "twentieth", "twenty first", "thirtieth", "fourth",
    ]  # fmt: skip
    assert [year_words(n) for n in (2008, 2026, 1905, 1900, 2000)] == [
        "two thousand and eight", "twenty twenty six", "nineteen oh five", "nineteen hundred",
        "two thousand",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("$45.20", "forty five dollars and twenty cents"),
        ("$1", "one dollar"),
        ("$0.50", "fifty cents"),
        ("$45,521.61", "forty five thousand five hundred and twenty two dollars"),
        ("-$20", "minus twenty dollars"),
        ("$1.2M", "one point two million dollars"),
        ("$0.00012", "zero point zero zero zero one two dollars"),
        ("-3.2%", "minus three point two percent"),
        ("21 Oct 2026", "the twenty first of October twenty twenty six"),
        ("2026-01-05", "the fifth of January twenty twenty six"),
        ("at 14:05", "at fourteen oh five"),
        ("BTC/USD vs. SPY", "Bitcoin versus SPY"),
        ("1,234, then", "one thousand two hundred and thirty four, then"),
        ("**bold** & new", "bold and new"),
    ],
)
def test_figures_and_symbols_become_words(text: str, said: str) -> None:
    assert spell_out(text) == said


SMALL = Pronouncer(
    {
        "close": {"DEFAULT": "klˈQs", "VERB": "klˈQz"},
        "position": "pəzˈɪʃᵊn", "trade": "tɹˈAd", "stop": "stˈɒp", "wear": "wˈɛː",
        "draw": "dɹˈɔː", "down": "dˈWn", "try": "tɹˈI", "box": "bˈɒks", "S": "ˈɛs", "P": "pˈiː",
        "Y": "wˈI", "use": {"DEFAULT": "jˈuːz", "NOUN": "jˈuːs"}, "quick": "kwˈɪk", "is": "ɪz",
    },
    {"apple": "ˈapᵊl"},
)  # fmt: skip


def test_words_take_the_reading_that_fits() -> None:
    assert SMALL.word("close", before="to", following="the") == "klˈQz"
    assert SMALL.word("close", before="is", following="to") == "klˈQs"
    assert SMALL("Close the position.") == "klˈQz ðə pəzˈɪʃᵊn."
    assert SMALL.word("use", before="the", following="is") == "jˈuːs"
    assert SMALL("the apple").startswith("ði "), "the changes before a vowel"
    assert SMALL("to trade") == "tə tɹˈAd"


def test_endings_compounds_tickers_and_strangers() -> None:
    said = {
        "trades": "tɹˈAdz", "stops": "stˈɒps", "boxes": "bˈɒksɪz", "tries": "tɹˈIz",
        "traded": "tɹˈAdɪd", "stopped": "stˈɒpt", "tried": "tɹˈId", "trading": "tɹˈAdɪŋ",
        "wearing": "wˈɛːɹɪŋ", "quickly": "kwˈɪkli", "drawdown": "dɹˈɔːdˌWn",
        "SPY": "ˈɛs pˈiː wˈI", "position's": "pəzˈɪʃᵊnz",
    }  # fmt: skip
    assert {w: SMALL.word(w) for w in said} == said
    assert sound_out("blade") == "blˈAd" and sound_out("sheet") == "ʃˈiːt"
    assert sound_out("zz") == "z"


# Sound ----------------------------------------------------------------------------------------


def test_speech_is_cut_into_sentences_and_long_ones_into_pieces() -> None:
    assert sentences("One. Two is $3.50. Go!\nEnd") == ["One.", "Two is $3.50.", "Go!", "End"]
    assert sentences(" ... ") == []
    long = "ab, " * 300
    pieces = _chunks(long.strip())
    assert len(pieces) > 1 and all(len(p) <= 400 for p in pieces)
    assert _chunks("") == []


def test_sound_is_trimmed_never_clipped_and_playable() -> None:
    tone = np.sin(np.arange(RATE) * 0.2).astype(np.float32)
    quiet = np.zeros(RATE, dtype=np.float32)
    cut = trim(np.concatenate([quiet, tone, quiet]))
    assert RATE < len(cut) < RATE * 1.3 and abs(cut[0]) < 0.01
    assert len(trim(quiet)) == 0 and len(crisp(quiet[:0])) == 0
    assert np.abs(crisp(tone * 5)).max() <= 1.0
    with wave.open(io.BytesIO(to_wav(cut))) as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (RATE, 1, 2)


def test_incoming_sound_is_levelled_and_silence_is_dropped() -> None:
    loud = level(np.sin(np.arange(16_000) * 0.1).astype(np.float32) * 0.05)
    assert 0.6 < np.abs(loud).max() <= 1.0
    assert len(level(np.zeros(16_000, dtype=np.float32))) == 0
    assert from_pcm(b"\x00\x40")[0] == 0.5
    with pytest.raises(ValueError, match="16-bit"):
        from_pcm(b"\x00")


# The name -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("heard", "name", "rest"),
    [
        ("Hey, Sol, how am I doing?", "Sol", "how am I doing?"),
        ("Hey soul, draw the levels.", "Sol", "draw the levels"),
        ("Hey Quinn, what's my risk?", "Qwen", "what's my risk?"),
        ("Hey deep seek, show me the trend.", "DeepSeek", "show me the trend"),
        ("Hey Jarvis.", "Jarvis", ""),
        ("Um, hey John, stop", "John", "stop"),
        ("Hey Mister Robot go", "Mister Robot", "go"),
        ("Hey there, how are you?", "Sol", None),
        ("Hey so what", "Sol", None),
        ("Hey, when are we going", "Qwen", None),
        ("I told Sol to wait", "Sol", None),
        ("Hey John", "Jarvis", None),
        ("Hey", "Sol", None),
        ("", "Sol", None),
        ("Hey what", "!!", None),
    ],
)
def test_the_wake_name(heard: str, name: str, rest: str | None) -> None:
    assert after_wake(heard, name) == rest


# Files ----------------------------------------------------------------------------------------


def one_file(body: bytes = b"voice") -> VoiceFile:
    return VoiceFile("a.bin", "https://x/a", len(body), hashlib.sha256(body).hexdigest())


def fetched(body: bytes) -> Any:
    def fetch(url: str) -> Iterator[bytes]:
        yield from (body[:2], body[2:])

    return fetch


def run(pack: VoicePack) -> VoicePack:
    pack.start()
    pack.wait(10)
    return pack


def test_every_file_is_pinned_to_a_version_and_a_checksum() -> None:
    for f in FILES:
        assert len(f.sha256) == 64 and f.url.startswith("https://") and "/main/" not in f.url
    assert 100e6 < TOTAL < 250e6
    assert not any("espeak" in f.url for f in FILES)


def test_nothing_is_fetched_until_asked_and_files_are_kept(tmp_path: Path) -> None:
    pack = VoicePack(tmp_path, files=(one_file(),), fetch=fetched(b"voice"))
    assert pack.state().status == "missing" and not (tmp_path / "voice").exists()
    assert run(pack).state().status == "ready"
    assert pack.start().status == "ready"
    again = VoicePack(tmp_path, files=(one_file(),), fetch=fetched(b"wrong"))
    assert again.state().status == "ready" and again.path("a.bin").read_bytes() == b"voice"
    again.remove()
    assert again.state().status == "missing" and not again.path("a.bin").exists()


@pytest.mark.parametrize("body", [b"vOice", b"voi", b"voice and more"])
def test_a_changed_file_is_thrown_away(tmp_path: Path, body: bytes) -> None:
    pack = run(VoicePack(tmp_path, files=(one_file(),), fetch=fetched(body)))
    assert pack.state().status == "failed" and "checksum" in pack.state().error
    assert list((tmp_path / "voice").iterdir()) == []


def test_a_lost_connection_or_a_full_disk_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def offline(url: str) -> Iterator[bytes]:
        raise httpx.ConnectError("x")
        yield b""

    assert (
        "connection" in run(VoicePack(tmp_path, files=(one_file(),), fetch=offline)).state().error
    )
    full = type("Usage", (), {"free": 1})()
    monkeypatch.setattr(pack_module.shutil, "disk_usage", lambda _: full)
    pack = run(VoicePack(tmp_path, files=(one_file(),), fetch=fetched(b"voice")))
    assert "free space" in pack.state().error


# Over HTTP ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("client", "host", "forwarded", "ok"),
    [
        ("127.0.0.1", "127.0.0.1:47615", False, True),
        ("::1", "[::1]:8000", False, True),
        ("127.0.0.1", "localhost:8000", False, True),
        ("127.0.0.1", "localhost", True, False),
        ("192.168.1.5", "localhost", False, False),
        ("127.0.0.1", "trade.example.com", False, False),
        ("", "", False, False),
    ],
)
def test_voice_is_for_this_computer_only(client: str, host: str, forwarded: bool, ok: bool) -> None:
    assert on_this_computer(client, host, forwarded) is ok


def test_voice_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    far = client_for(tmp_path)
    assert far.get("/api/v1/voice").json()["possible"] is False
    assert far.post("/api/v1/voice/hear", content=b"\x00\x00").status_code == 403
    assert far.post("/api/v1/voice/download").status_code == 403

    svc: Any = far.app.state.services  # type: ignore[attr-defined]
    near = TestClient(far.app, base_url="http://127.0.0.1", client=("127.0.0.1", 5000))
    monkeypatch.setattr(type(svc.voice), "possible", property(lambda _: True))
    assert near.get("/api/v1/voice").json()["status"] == "missing"
    assert near.post("/api/v1/voice/hear", content=b"\x00\x00").status_code == 409
    assert near.post("/api/v1/voice/say", json={"text": "Hello"}).status_code == 409
    assert near.post("/api/v1/voice/warm").status_code == 409

    monkeypatch.setattr(svc.voice, "hear", lambda pcm: "Hey coach, how am I doing?")
    monkeypatch.setattr(svc.voice, "say", lambda text: b"RIFF")
    monkeypatch.setattr(svc.voice, "warm", lambda: None)
    got = near.post("/api/v1/voice/hear", content=b"\x00\x00" * 100).json()
    assert got == {"text": "Hey coach, how am I doing?", "called": True, "rest": "how am I doing?"}
    assert near.post("/api/v1/voice/hear", content=b"\x00" * 970_000).status_code == 413
    spoken = near.post("/api/v1/voice/say", json={"text": "Hello"})
    assert spoken.headers["content-type"] == "audio/wav" and spoken.content == b"RIFF"
    assert spoken.headers["permissions-policy"].startswith("camera=(), microphone=(self)")
    assert near.post("/api/v1/voice/warm").json() == {"ready": True}
    svc.voice.pack = VoicePack(tmp_path, files=(one_file(),), fetch=fetched(b"voice"))
    assert near.post("/api/v1/voice/download").status_code == 202
    svc.voice.pack.wait(10)
    assert near.get("/api/v1/voice").json()["status"] == "ready"
    assert near.delete("/api/v1/voice/files").json()["status"] == "missing"
    kept = [p for p in tmp_path.rglob("*") if p.suffix in {".wav", ".pcm", ".webm"}]
    assert kept == [], "sound is never written to disk"


@pytest.mark.skipif(not os.environ.get("HELIX_VOICE_DIR"), reason="needs the voice files")
def test_what_it_says_is_what_it_hears() -> None:
    """Run by hand: HELIX_VOICE_DIR=<data folder> pytest -k says. Uses the real models."""
    from helix.voice.studio import VoiceStudio

    studio = VoiceStudio(Path(os.environ["HELIX_VOICE_DIR"]))
    for line in ("Hey Jarvis, how are my trades going?", "Please draw the important levels."):
        with wave.open(io.BytesIO(studio.say(line))) as f:
            sound = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype(np.float64)
        slow = np.interp(np.arange(0, len(sound), 1.5), np.arange(len(sound)), sound)
        heard = studio.hear(slow.astype("<i2").tobytes()).lower()
        assert "trades going" in heard or "important levels" in heard
        if "jarvis" in line.lower():
            assert after_wake(heard, "Jarvis") is not None
