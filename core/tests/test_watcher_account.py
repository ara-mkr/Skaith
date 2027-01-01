"""Patterns, and the simulated account that trades on them by itself."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from helix.audit.log import AuditLog
from helix.eye.book import Book
from helix.eye.sources import Source, when
from tests.test_copilot_and_search import ScriptedModel
from tests.test_watcher import ATOM, RSS, START, World, notes, says


def test_clues_from_different_places_are_joined_over_days(tmp_path: Path) -> None:
    sources = (Source("a", "Paper A", "News", "one"), Source("b", "Fair", "Science", "two"))
    faint = {"symbols": [], "lean": 0, "theme": "battery startups"}
    model = ScriptedModel(
        notes(faint), notes({**faint, "symbols": ["ALB"], "lean": 1}), says({"clues": [1, 2]})
    )
    w = World(tmp_path, model, sources=sources)
    w.pages = {"one": RSS, "two": b"<rss/>"}
    w.eye.round(force=True)
    assert len(model.seen) == 1 and w.eye.topics() == []  # one faint clue is no pattern yet
    w.at(START + timedelta(days=1))
    w.pages["two"] = ATOM
    w.eye.round(force=True)
    top = w.eye.topics()[0]
    assert (top["name"], top["sources"], len(top["clues"])) == ("battery startups", 2, 2)
    assert "(2 sources)" in model.seen[2][1].content
    assert {p.source for p in w.eye.calls[0].proof} == {"a", "b"}
    per_source = {s["id"]: s["record"]["calls"] for s in w.eye.view()["sources"]}
    assert per_source == {"a": 1, "b": 1}  # both get the credit, or the blame
    w.at(START + timedelta(days=16))
    w.pages["two"] = RSS.replace(b"Student", b"Teacher")
    model.replies = [{"clues": []}]
    w.eye.round(force=True)
    assert w.eye.clues == []  # two weeks later they are forgotten


def test_old_articles_are_not_news(tmp_path: Path) -> None:
    dated = b"<rss><item><title>%s</title><pubDate>%s</pubDate></item></rss>"
    w = World(tmp_path, None)
    w.pages["one"] = dated % (b"Archive", b"Mon, 01 Jun 2026 10:00:00 GMT")
    assert w.eye.round(force=True)["new"] == 0
    w.pages["one"] = dated % (b"Today", b"Mon, 04 Jan 2027 09:00:00 GMT")
    assert w.eye.round(force=True)["new"] == 1
    assert when("2027-01-04T09:00:00Z") and when("gibberish") is None


def trading(tmp_path: Path, *replies: Any, **kw: Any) -> World:
    w = World(tmp_path, ScriptedModel(*replies), **kw)
    w.at(START)  # SPY has a fresh price, so the account opens
    w.eye.round(force=True)
    return w


def test_it_trades_by_itself_and_ends_back_in_spy(tmp_path: Path) -> None:
    w = trading(tmp_path, notes(), says({}))
    book = w.eye.book
    assert book.started_at and book.equity() == pytest.approx(10_000 * 0.9995)
    w.at(START + timedelta(minutes=6), ALB=110.0)
    w.eye.round()
    bought = book.positions[0]
    assert bought.symbol == "ALB" and bought.paid == 110.0
    # One percent of the account for each point of strength.
    assert bought.quantity * 110 == pytest.approx(0.03 * 10_000, rel=0.01)
    w.at(START + timedelta(days=2, minutes=12), ALB=121.0)
    w.eye.round()
    assert book.positions == [] and [x.side for x in book.trades] == ["buy", "sell"]
    gain = book.equity() - book.benchmark()
    assert gain == pytest.approx(300 * 0.10, rel=0.05)
    assert book.trades[-1].profit == pytest.approx(gain, abs=0.5)
    fills = [e for e in AuditLog(tmp_path).read_all(category="order") if e.action == "fill"]
    assert [f.payload["side"] for f in fills] == ["buy", "sell"]
    assert World(tmp_path, None).eye.book.equity() == pytest.approx(book.equity())


def test_a_position_is_cut_at_its_stop(tmp_path: Path) -> None:
    w = trading(tmp_path, notes(), says({"days": 20}))
    w.at(START + timedelta(minutes=6))
    w.eye.round()
    w.at(START + timedelta(minutes=12), ALB=91.0)
    w.eye.round()
    assert w.eye.book.positions == [] and "Fell 8%" in w.eye.book.trades[-1].why
    assert w.eye.calls[0].state == "open"  # the call itself is still scored at its end


def test_it_stops_buying_when_told_to_or_far_behind(tmp_path: Path) -> None:
    w = trading(tmp_path, notes(), says({}), halted=lambda: True)
    w.at(START + timedelta(minutes=6))
    w.eye.round()
    assert w.eye.calls[0].state == "open" and w.eye.book.trades == []  # all trading is stopped
    book = Book(started_at=START, home_shares=17.9, home_price=500.0, yard_shares=20.0)
    assert book.buy(w.eye.calls[0], 100.0, START, trusted=False) is None
    assert "behind" in book.stopped
    w.eye.book = book
    w.eye.let_trade(False)
    assert book.stopped
    w.eye.let_trade(True)
    assert not book.stopped


def test_size_is_limited_whatever_the_model_says(tmp_path: Path) -> None:
    call = trading(tmp_path, notes(), says({"strength": 5})).eye.calls[0]
    book = Book(started_at=START, home_shares=20.0, home_price=500.0, yard_shares=20.0)
    for i in range(30):
        book.buy(call.model_copy(update={"symbol": f"S{i}"}), 100.0, START, trusted=True)
    assert max(p.quantity * p.price for p in book.positions) <= 1000.01
    assert book.active() <= 0.6 * 10_000 + 1 and len(book.positions) >= 6
    assert book.buy(call.model_copy(update={"symbol": "SPY"}), 1.0, START, trusted=True) is None
    assert Book().equity() == 10_000


def test_one_bad_row_does_not_cost_the_rest(tmp_path: Path) -> None:
    messy = notes({"note": "x" * 500}, {"lean": 9}, {"item": 2, "theme": "y" * 90})
    w = World(tmp_path, ScriptedModel(messy, says({"days": 99}, {"why": "z" * 900})))
    w.eye.round(force=True)
    assert [len(c.note) for c in w.eye.clues] == [160, 7] and len(w.eye.clues[1].theme) == 40
    assert [len(c.why) for c in w.eye.calls] == [300]
