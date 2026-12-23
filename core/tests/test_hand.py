"""Trading by hand: honest fills, exits that work, and warnings nobody can miss."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from helix.audit.log import AuditLog
from helix.data.history import DataUnavailableError, HistoryStore, Quote
from helix.domain.trading import OrderSide
from helix.hand import book as book_module
from helix.hand.book import HandBook, NoAccountError, UnseenWarningsError
from helix.hand.coach import Coach
from helix.hand.drawings import DrawingBoard
from helix.hand.models import Exits, HandAccount, HandFill, Position, Ticket
from helix.hand.rules import (
    MarketFacts,
    estimate_spread,
    exit_warnings,
    market_facts,
    order_warnings,
    problems,
)
from helix.hand.trades import finished_trades
from helix.notify import NotificationCenter
from helix.risk.kill_switch import KillSwitch
from helix.risk.limits import RiskLimits
from helix.spaces.booking import book_fill
from tests.test_evidence import noise_fetcher

NOW = datetime(2026, 3, 9, 14, 0, tzinfo=UTC)  # a Monday, 10:00 in New York
CALM = MarketFacts(day_value=5e9, day_range=0.01, spread=0.0)


class Market:
    """A clock and a price feed under the test's control."""

    def __init__(self, path: Path) -> None:
        self.path, self.now = path, NOW
        self.price: dict[str, float] = {"SPY": 100.0, "QQQ": 50.0, "BTC/USD": 1000.0}
        self.quoted_at: datetime | None = None
        self.audit = AuditLog(path)
        self.kill = KillSwitch(path, audit_log=self.audit)
        self.book = self.boot()

    def boot(self) -> HandBook:
        return HandBook(
            self.path,
            history=HistoryStore(self.path, fetcher=noise_fetcher(), clock=lambda: self.now),
            quote=self.quote,
            audit=self.audit,
            kill_switch=self.kill,
            notices=NotificationCenter(self.path, clock=lambda: self.now),
            clock=lambda: self.now,
        )

    def quote(self, symbol: str, _age: timedelta) -> Quote | None:
        if symbol not in self.price:
            return None
        return Quote(symbol, self.price[symbol], self.quoted_at or self.now, "test")

    def tick(self, minutes: float = 1, **prices: float) -> HandAccount:
        self.now += timedelta(minutes=minutes)
        self.price.update(prices)
        self.book.tick()
        return self.book.get()

    def buy(self, symbol: str = "SPY", quantity: float = 10, **exits: float) -> HandAccount:
        ticket = Ticket(symbol=symbol, side="buy", quantity=quantity, **exits)
        seen = [w.id for w in self.book.preview(ticket).warnings]
        return self.book.place(ticket, seen)

    def sell(self, symbol: str = "SPY", quantity: float = 10) -> HandAccount:
        return self.book.place(Ticket(symbol=symbol, side="sell", quantity=quantity), [])


@pytest.fixture
def market(tmp_path: Path) -> Market:
    made = Market(tmp_path)
    made.book.open(10_000)
    return made


# Fills -------------------------------------------------------------------------------------


def test_nothing_works_before_an_account_is_started(tmp_path: Path) -> None:
    book = Market(tmp_path).book
    assert not book.started
    book.tick()
    assert book.cancel_waiting() == 0 and book.sell_everything() == 0
    with pytest.raises(NoAccountError):
        book.get()


def test_an_order_fills_only_at_a_price_struck_after_it(market: Market) -> None:
    placed = market.buy(stop=95, target=120)
    assert placed.orders and not placed.positions
    market.quoted_at = market.now  # the feed has not moved on since the decision
    waiting = market.tick()
    assert waiting.orders[0].note == "Waiting for the next price"
    market.quoted_at = None
    done = market.tick(SPY=101.0)
    assert not done.orders and done.fills[0].price == 101.0
    held = done.positions["SPY"]
    assert (held.quantity, held.average_price, held.stop, held.target) == (10, 101.0, 95, 120)
    assert done.cash == pytest.approx(10_000 - 1010 - done.fills[0].cost)
    assert done.fills[0].cost > 0


def test_stocks_wait_for_the_market_and_old_prices_are_not_used(market: Market) -> None:
    market.now = datetime(2026, 3, 7, 15, 0, tzinfo=UTC)  # Saturday
    assert market.buy(stop=95).orders[0].note == "Waiting for the market to open"
    assert market.tick().orders[0].note == "Waiting for the market to open"
    market.now = NOW
    market.quoted_at = NOW - timedelta(minutes=40)
    assert market.tick().orders[0].note == "Waiting for a current price"
    market.quoted_at = None
    assert market.tick().positions
    del market.price["QQQ"]
    with pytest.raises(DataUnavailableError):
        market.buy("QQQ")


def test_an_order_waits_when_the_feed_goes_quiet_and_can_be_cancelled(market: Market) -> None:
    order = market.buy(stop=95).orders[0]
    del market.price["SPY"]
    assert market.tick().orders[0].note == "Waiting for a price"
    assert market.book.cancel(order.id).orders == []
    with pytest.raises(ValueError, match="already"):
        market.book.cancel(order.id)


def test_a_stop_sells_at_the_price_seen_not_the_price_hoped_for(market: Market) -> None:
    market.buy(stop=95, target=120)
    market.tick()
    assert market.tick(SPY=95.01).positions
    after = market.tick(SPY=91.0)
    assert not after.positions
    assert (after.fills[-1].reason, after.fills[-1].price) == ("stop", 91.0)
    assert finished_trades(after.fills)[0].ended_by == "stop"


def test_a_target_never_pays_more_than_was_asked(market: Market) -> None:
    market.buy(stop=95, target=120)
    market.tick()
    fill = market.tick(SPY=130.0).fills[-1]
    assert (fill.reason, fill.price) == ("target", 120)


def test_exits_ignore_prices_from_before_they_were_set_and_closed_markets(market: Market) -> None:
    market.buy(stop=95)
    market.tick()
    market.quoted_at = market.now - timedelta(seconds=1)
    assert market.tick(SPY=80.0).positions, "that price is older than the stop"
    market.quoted_at = None
    market.now = datetime(2026, 3, 7, 15, 0, tzinfo=UTC)
    assert market.tick(SPY=80.0).positions
    market.now = NOW + timedelta(hours=1)
    assert not market.tick(SPY=80.0).positions


def test_selling_part_keeps_the_exits_and_the_rest_can_follow(market: Market) -> None:
    market.buy(stop=95, target=120)
    market.tick()
    market.sell(quantity=4)
    part = market.tick(SPY=105.0)
    assert part.positions["SPY"].quantity == pytest.approx(6)
    assert part.positions["SPY"].stop == 95
    with pytest.raises(ValueError, match="at most"):
        market.sell(quantity=7)
    market.sell(quantity=6)
    with pytest.raises(ValueError, match="hold no"):
        market.sell(quantity=1)
    assert not market.tick().positions
    trades = finished_trades(market.book.get().fills)
    assert len(trades) == 1 and trades[0].quantity == pytest.approx(10)


def test_the_kill_switch_stops_buying_but_never_selling(market: Market) -> None:
    market.buy(stop=95)
    market.tick()
    market.buy("QQQ", stop=45)
    market.kill.trigger("test")
    assert market.tick().orders[0].note == "Held back: the kill switch is on"
    with pytest.raises(ValueError, match="stopped"):
        market.buy("QQQ", stop=45)
    assert market.book.cancel_waiting() == 1
    assert market.book.sell_everything() == 1
    assert not market.tick().positions


def test_damaged_files_never_stop_the_app_and_are_kept(market: Market) -> None:
    assert market.tick().fills == []
    folder = market.path / "hand"
    for name in ("account.json", "drawings.json", "coach.json"):
        (folder / name).write_text("{broken", encoding="utf-8")
    again = market.boot()
    assert not again.started
    again.open(100)
    (kept,) = folder.glob("closed-*.json")
    assert kept.read_text(encoding="utf-8") == "{broken"
    assert DrawingBoard(market.path).on("SPY") == []
    coach = Coach(
        market.path,
        board=DrawingBoard(market.path),
        audit=market.audit,
        choose_provider=lambda: None,
        over_budget=lambda _: False,
        name=lambda: "Sol",
    )
    assert coach.messages() == []


def test_a_buy_is_trimmed_to_the_cash_there_is(market: Market) -> None:
    market.buy(quantity=100, stop=95)
    done = market.tick(SPY=110.0)
    assert done.cash >= -1e-6
    assert done.positions["SPY"].quantity < 100


def test_what_cannot_be_filled_is_dropped_with_a_reason(
    market: Market, monkeypatch: pytest.MonkeyPatch
) -> None:
    market.buy(quantity=99, stop=95)
    market.buy("QQQ", quantity=1.5, stop=45)
    gapped = market.tick(SPY=110.0)
    assert not gapped.orders and "QQQ" not in gapped.positions
    assert "no cash left" in gapped.events[-1].text

    market.sell(quantity=5)
    after = market.tick(SPY=90.0)
    assert not after.positions and not after.orders, "the stop sold it before the order could"
    assert "nothing left" in after.events[-1].text

    monkeypatch.setattr(book_module, "HAND_LIMITS", RiskLimits(max_order_notional=5.0))
    market.buy(quantity=1, stop=85)
    refused = market.tick()
    assert "larger than the desk allows" in refused.events[-1].text and not refused.positions


def test_missing_history_leaves_warnings_out(market: Market) -> None:
    market.buy(stop=95)
    market.tick()
    good = market.book.history.get

    def get(symbol: str) -> object:
        if symbol == "SPY":
            raise DataUnavailableError("offline")
        return good(symbol)

    market.book.history.get = get  # type: ignore[method-assign,assignment]
    assert market.book.facts("SPY") == MarketFacts()
    facts = market.book.facts("QQQ")
    assert facts.day_value and facts.moves_with == {}


def test_the_watcher_keeps_going_after_an_error(
    market: Market, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    twice = threading.Event()

    def tick() -> None:
        calls.append(1)
        if len(calls) >= 2:
            twice.set()
        raise RuntimeError("feed broke")

    monkeypatch.setattr(market.book, "tick", tick)
    market.book.start(0.001)
    market.book.start(0.001)
    assert twice.wait(5)
    market.book.stop()
    market.book.stop()
    assert market.book._thread is None


def test_an_account_survives_a_restart_and_a_fresh_start_keeps_the_old_file(
    market: Market,
) -> None:
    market.buy(stop=95)
    before = market.tick()
    again = market.boot()
    assert again.get() == before
    assert again.open(500).cash == 500
    assert len(list(again.path.parent.glob("closed-*.json"))) == 1


# Warnings are shown first --------------------------------------------------------------------


def test_an_order_with_unseen_warnings_is_not_sent(market: Market) -> None:
    risky = Ticket(symbol="SPY", side="buy", quantity=60)
    with pytest.raises(UnseenWarningsError) as caught:
        market.book.place(risky, [])
    assert {"no_stop", "too_big"} <= {w.id for w in caught.value.warnings}
    assert market.book.get().orders == []
    sent = market.book.place(risky, [w.id for w in caught.value.warnings])
    assert "no_stop" in sent.orders[0].warnings, "the choice is kept for the feedback later"


def test_moving_a_stop_away_needs_a_second_look(market: Market) -> None:
    market.buy(stop=95, target=120)
    market.tick()
    with pytest.raises(UnseenWarningsError):
        market.book.set_exits("SPY", Exits(stop=80), [])
    moved = market.book.set_exits("SPY", Exits(stop=80), ["stop_widened"])
    assert (moved.positions["SPY"].stop, moved.positions["SPY"].target) == (80, None)
    assert market.book.set_exits("SPY", Exits(stop=90), []).positions["SPY"].stop == 90
    with pytest.raises(ValueError, match="below the current price"):
        market.book.set_exits("SPY", Exits(stop=101), [])
    with pytest.raises(ValueError, match="hold no"):
        market.book.set_exits("QQQ", Exits(stop=1), [])


# Each rule -----------------------------------------------------------------------------------


def account(**changes: object) -> HandAccount:
    base = {"capital": 10_000.0, "cash": 10_000.0, "created_at": NOW}
    return HandAccount.model_validate({**base, **changes})


def holding(quantity: float, average: float, **more: float) -> Position:
    return Position(
        quantity=quantity, average_price=average, opened_at=NOW, exits_set_at=NOW, **more
    )


def fill(side: str, quantity: float, price: float, minutes_ago: float, **more: object) -> HandFill:
    at = NOW - timedelta(minutes=minutes_ago)
    base = {
        "id": "x", "symbol": "SPY", "side": side, "quantity": quantity, "price": price,
        "cost": 0.0, "filled_at": at, "decided_at": at, "decision_price": price, "equity": 10_000.0,
    }  # fmt: skip
    return HandFill.model_validate({**base, **more})


def warned(
    acct: HandAccount, facts: MarketFacts = CALM, price: float = 100.0, **ticket: object
) -> dict[str, str]:
    body = {"symbol": "SPY", "side": "buy", "quantity": 10.0, "stop": 97.0, "target": 110.0}
    order = Ticket.model_validate({**body, **ticket})
    return {w.id: w.level for w in order_warnings(order, acct, price, facts, NOW)}


def test_an_empty_account_and_an_empty_trade_say_nothing() -> None:
    assert warned(account(cash=0.0)) == {}
    costs = {"cash": 100.0, "held": 0.0, "average": 0.0, "costs": None}
    assert book_fill(OrderSide.BUY, 0.001, 100.0, **costs) is None  # type: ignore[arg-type]
    assert book_fill(OrderSide.SELL, 1.0, 100.0, **costs) is None  # type: ignore[arg-type]


def test_a_sensible_order_and_any_sale_get_no_warning() -> None:
    assert warned(account()) == {}
    own = account(cash=0.0, positions={"SPY": holding(100, 100)})
    assert warned(own, side="sell") == {}


def test_size_of_the_position_counts_what_is_already_held() -> None:
    assert warned(account(), quantity=25) == {}
    assert warned(account(), quantity=26) == {"too_big": "caution"}
    assert warned(account(), quantity=51)["too_big"] == "high"
    own = account(cash=8_000.0, positions={"SPY": holding(20, 100)}, prices={"SPY": 100.0})
    assert warned(own, quantity=10) == {"too_big": "caution"}


def test_risk_is_measured_to_the_stop() -> None:
    assert warned(account(), stop=None) == {"no_stop": "high"}
    assert warned(account(), quantity=20, stop=90.0) == {}
    assert warned(account(), quantity=20, stop=89.0, target=120.0) == {"risk_too_high": "caution"}
    assert warned(account(), quantity=20, stop=70.0, target=140.0) == {"risk_too_high": "high"}
    assert warned(account(), target=102.0) == {"poor_reward": "caution"}
    assert warned(account(), stop=99.9) == {"stop_too_close": "caution"}
    kept = account(cash=9_000.0, positions={"SPY": holding(10, 100, stop=97.0)})
    assert "no_stop" not in warned(kept, stop=None, quantity=5)


def test_adding_to_a_loser() -> None:
    own = account(cash=9_000.0, positions={"SPY": holding(10, 100)}, prices={"SPY": 90.0})
    assert "adding_to_loser" in warned(own, price=90.0, stop=88.0)
    own.prices["SPY"] = 99.9
    assert "adding_to_loser" not in warned(own, price=99.9)


def test_trading_too_often_counts_only_the_persons_own_orders() -> None:
    mine = [fill("buy", 1, 100, m) for m in (5, 10, 20, 30)]
    assert "too_often" not in warned(account(fills=mine))
    assert "too_often" not in warned(account(fills=[*mine, fill("sell", 1, 100, 2, reason="stop")]))
    assert "too_often" in warned(account(fills=[*mine, fill("sell", 1, 100, 2)]))
    slow = [fill("buy", 1, 100, 65 + 100 * i) for i in range(12)]
    assert "too_often" in warned(account(fills=slow))


def test_straight_after_a_loss() -> None:
    lost = [fill("buy", 10, 100, 60), fill("sell", 10, 95, 10)]
    assert "after_loss" in warned(account(fills=lost))
    assert "after_loss" not in warned(account(fills=[lost[0], fill("sell", 10, 95, 31)]))
    assert "after_loss" not in warned(account(fills=[lost[0], fill("sell", 10, 105, 10)]))


def test_thin_trading_and_wide_spreads() -> None:
    thin = MarketFacts(day_value=1_000_000.0, spread=0.01)
    assert warned(account(), thin) == {"low_liquidity": "caution", "wide_spread": "caution"}
    awful = MarketFacts(day_value=10_000.0, spread=0.03)
    assert warned(account(), awful) == {"low_liquidity": "high", "wide_spread": "high"}
    assert warned(account(), MarketFacts()) == {}, "unknown is left out, never guessed"
    assert "low_liquidity" in warned(account(), MarketFacts(day_value=0.0))


def test_positions_that_move_together() -> None:
    twins = MarketFacts(day_value=5e9, moves_with={"QQQ": 0.95, "DIA": 0.9, "GLD": 0.1})
    own = {"QQQ": holding(10, 100), "GLD": holding(10, 100)}
    assert warned(account(cash=8_000.0, positions=own), twins) == {}
    own["DIA"] = holding(10, 100)
    assert warned(account(cash=7_000.0, positions=own), twins) == {"moves_together": "caution"}
    heavy = {"QQQ": holding(60, 100)}
    found = warned(account(cash=4_000.0, positions=heavy), twins)
    assert found["moves_together"] == "high"


def test_changing_exits_warns_only_when_more_can_be_lost() -> None:
    held = holding(10, 100, stop=95.0)
    assert exit_warnings(held, Exits(stop=96), 100, 10_000) == []
    assert exit_warnings(holding(10, 100), Exits(), 100, 10_000) == []
    assert exit_warnings(held, Exits(), 100, 10_000)[0].id == "stop_removed"
    wider = exit_warnings(held, Exits(stop=90), 100, 10_000)[0]
    assert "$100.00" in wider.text and "$50.00" in wider.text


def test_impossible_orders_are_refused_with_a_reason() -> None:
    def why(**ticket: object) -> str:
        body = {"symbol": "SPY", "side": "buy", "quantity": 10.0}
        return " ".join(problems(Ticket.model_validate({**body, **ticket}), account(), 100.0))

    assert why() == ""
    assert "stop must be below" in why(stop=100.0)
    assert "target must be above" in why(target=99.0)
    assert "you have $10,000.00" in why(quantity=101)
    assert "at least $1" in why(quantity=0.001)


# Market facts --------------------------------------------------------------------------------


def frame(spread: float, seed: int = 1, days: int = 120) -> pl.DataFrame:
    """Bars built from a fine random walk whose trades alternate between bid and ask."""
    rng = np.random.default_rng(seed)
    steps = rng.normal(0, 0.01 / np.sqrt(390), (days, 390))
    mid = 100 * np.exp(np.cumsum(steps.ravel())).reshape(days, 390)
    seen = mid * (1 + spread / 2 * rng.choice([-1, 1], (days, 390)))
    return pl.DataFrame(
        {
            "event_time": [NOW - timedelta(days=days - i) for i in range(days)],
            "high": seen.max(axis=1),
            "low": seen.min(axis=1),
            "close": seen[:, -1],
            "volume": np.full(days, 1e6),
        }
    )


def test_the_spread_estimate_tells_wide_from_narrow() -> None:
    assert estimate_spread(frame(0.0)) < 0.003
    assert estimate_spread(frame(0.03)) == pytest.approx(0.03, abs=0.008)
    assert estimate_spread(frame(0.03, days=10)) == 0.0


def test_facts_come_from_closed_bars() -> None:
    one = frame(0.0)
    facts = market_facts(one, {"TWIN": one, "OTHER": frame(0.0, seed=9), "NEW": one.tail(20)})
    assert facts.day_value == pytest.approx(float(one["close"].tail(20).mean()) * 1e6)
    assert facts.moves_with["TWIN"] == pytest.approx(1.0)
    assert abs(facts.moves_with["OTHER"]) < 0.4
    assert "NEW" not in facts.moves_with, "too little shared history to say anything"
    flat = one.with_columns(close=pl.lit(5.0))
    assert market_facts(flat, {"TWIN": one}).moves_with == {}


# Finished trades -----------------------------------------------------------------------------


def test_a_round_trip_counts_costs_risk_and_averaging_down() -> None:
    fills = [
        fill("buy", 10, 100, 60, stop=95.0, cost=1.0, warnings=["too_big"]),
        fill("buy", 10, 90, 50, cost=1.0, warnings=["adding_to_loser", "too_big"]),
        fill("sell", 5, 92, 40, cost=1.0),
        fill("sell", 15, 94, 30, cost=1.0, reason="target"),
        fill("buy", 1, 100, 20),
    ]
    (trade,) = finished_trades(fills)
    assert trade.pnl == pytest.approx(5 * 92 + 15 * 94 - 1900 - 4)
    assert (trade.entry, trade.exit) == (95.0, 93.5)
    assert trade.risked == 50.0 and trade.multiple == pytest.approx(trade.pnl / 50)
    assert trade.added_while_losing == 1 and trade.ended_by == "target"
    assert trade.warnings == ["too_big", "adding_to_loser"]
    assert trade.held_seconds == 1800
