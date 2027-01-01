"""The race between models must be fair: the same news, none lost, and a coin that knows nothing."""

from __future__ import annotations

import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
race = pytest.importorskip("trials.watch_race")

from helix.data.history import Quote  # noqa: E402
from helix.eye.sources import Item  # noqa: E402
from tests.test_copilot_and_search import ScriptedModel  # noqa: E402

OPEN = datetime(2027, 1, 4, 15, 0, tzinfo=UTC)  # a Monday, in market hours


def item(name: str, at: datetime) -> Item:
    return Item(id=name, source="paper", title=f"Headline {name}", seen_at=at)


def racer(tmp_path: Path, name: str, monkeypatch: pytest.MonkeyPatch, model: Any = None) -> Any:
    monkeypatch.setitem(race.MODELS, "scripted", (lambda: model, "scripted"))
    news = race.Watcher(
        tmp_path / "news", choose_model=lambda: None,
        quote=lambda s: Quote(s, 100.0, OPEN, "test"), audit=race.AuditLog(tmp_path),
    )  # fmt: skip
    made = race.Racer(tmp_path, name, news, news._quote)
    made.now = OPEN
    made._clock = lambda: made.now
    return made


def test_news_that_comes_while_it_thinks_is_kept_for_next_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    nothing = {"clues": []}
    model = ScriptedModel(nothing, nothing)
    w = racer(tmp_path, "scripted", monkeypatch, model)
    w._news.items = [item("one", OPEN - timedelta(minutes=5))]
    w.round()
    # Read before the model was asked, but handed over after it.
    w._news.items.append(item("two", OPEN - timedelta(seconds=30)))
    w.now += timedelta(hours=1)
    w.round()
    assert "Headline one" in model.seen[0][1].content
    assert "Headline two" in model.seen[1][1].content
    assert "Headline one" not in model.seen[1][1].content


def test_it_thinks_less_when_the_market_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = racer(tmp_path, "coin", monkeypatch)
    w.now = datetime(2027, 1, 2, 15, tzinfo=UTC)  # a Saturday
    assert w.round()["calls"] > 0
    w.now += timedelta(hours=2)
    assert w.round()["calls"] == 0
    w.now += timedelta(hours=2)
    before = len(w.calls)
    w.round()
    assert len(w.calls) >= before and w.state.last_thought == w.now


def test_the_coin_needs_no_news_and_repeats_from_the_same_seed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, two = (racer(tmp_path / x, "coin", monkeypatch) for x in "ab")
    for w in (one, two):
        w._toss(random.Random(7))  # noqa: S311
    picks = [(c.symbol, c.direction, c.days, c.strength) for c in one.calls]
    assert len(picks) == 3 and picks == [
        (c.symbol, c.direction, c.days, c.strength) for c in two.calls
    ]
    assert len(set(race.LARGE)) == len(race.LARGE)


def test_everyone_starts_with_the_same_simulated_money(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    w = racer(tmp_path, "coin", monkeypatch)
    w.round()
    row = race.line("coin", w)
    assert w.state.on and w.state.trades and row["scored"] == 0
    assert row["value"] == pytest.approx(10_000, rel=0.001)
    assert row["against_spy"] == pytest.approx(0, abs=1e-6)
