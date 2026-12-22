"""Tests for live gate, brokers, idempotent order manager, reconciliation, alerts, and live loop."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from helix.audit import AuditLog
from helix.domain.trading import Order, OrderSide, OrderStatus, OrderType
from helix.execution import (
    LIVE_CONFIRMATION_PHRASE,
    AlertDispatcher,
    AlpacaBroker,
    CcxtBroker,
    LiveTradingLockedError,
    OrderManager,
    PaperSimBroker,
    assert_live_allowed,
    evaluate_live_gate,
    make_client_order_id,
    reconcile_positions,
)
from helix.live import TradingLoop
from helix.risk import KillSwitch, RiskEngine, RiskLimits, RiskState

NOW = datetime(2026, 6, 1, 15, 0, tzinfo=UTC)


def _order(symbol: str = "SPY", qty: float = 10.0, cid: str = "") -> Order:
    return Order(
        order_id="o1",
        client_order_id=cid,
        symbol=symbol,
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=qty,
        created_at=NOW,
    )


def test_live_gate_requires_all_three_conditions() -> None:
    assert (
        evaluate_live_gate(
            helix_mode="paper", promotion_passed=True, confirmation_text=LIVE_CONFIRMATION_PHRASE
        ).allowed
        is False
    )
    assert (
        evaluate_live_gate(
            helix_mode="live", promotion_passed=False, confirmation_text=LIVE_CONFIRMATION_PHRASE
        ).allowed
        is False
    )
    assert (
        evaluate_live_gate(
            helix_mode="live", promotion_passed=True, confirmation_text="yes"
        ).allowed
        is False
    )
    ok = evaluate_live_gate(
        helix_mode="live", promotion_passed=True, confirmation_text=LIVE_CONFIRMATION_PHRASE
    )
    assert ok.allowed is True and ok.effective_mode == "live"

    with pytest.raises(LiveTradingLockedError):
        assert_live_allowed(
            helix_mode="paper", promotion_passed=True, confirmation_text=LIVE_CONFIRMATION_PHRASE
        )

    with pytest.raises(LiveTradingLockedError):
        AlpacaBroker("k", "s", paper=False, live_gate_unlocked=False)
    with pytest.raises(LiveTradingLockedError):
        CcxtBroker("binance", sandbox=False, live_gate_unlocked=False)


def test_paper_alpaca_and_ccxt_broker_adapters() -> None:
    paper = PaperSimBroker(100_000.0)
    paper.set_market_price("SPY", 500.0)
    o = _order("SPY", 10.0, cid="same-cid")
    first = paper.submit(o)
    dup = paper.submit(_order("SPY", 10.0, cid="same-cid"))
    assert first.status is OrderStatus.FILLED
    assert dup.order_id == first.order_id
    assert len(list(paper.stream_fills())) == 1
    assert paper.positions()[0].quantity == 10.0
    assert paper.account().equity == pytest.approx(100_000.0)
    assert paper.flatten_all() == 1
    assert paper.positions() == []

    # Fake Alpaca client
    class FakeAlpaca:
        def submit_order(self, req: object) -> SimpleNamespace:
            return SimpleNamespace(id="alp-1")

        def cancel_order_by_id(self, oid: str) -> None:
            assert oid == "alp-1"

        def get_all_positions(self) -> list[SimpleNamespace]:
            return [
                SimpleNamespace(symbol="SPY", qty="5", avg_entry_price="400", current_price="410")
            ]

        def get_account(self) -> SimpleNamespace:
            return SimpleNamespace(equity="10000", cash="8000", buying_power="8000")

    alp = AlpacaBroker("k", "s", paper=True, client=FakeAlpaca())
    assert alp.submit(_order("SPY", 5.0)).order_id == "alp-1"
    assert alp.cancel("alp-1") is True
    assert alp.positions()[0].quantity == 5.0
    assert alp.account().is_paper is True

    # Fake ccxt exchange
    class FakeCcxt:
        def create_order(self, **kwargs: object) -> dict[str, object]:
            return {"id": "cx-1"}

        def cancel_order(self, oid: str) -> None:
            assert oid == "cx-1"

        def fetch_balance(self) -> dict[str, dict[str, float]]:
            return {"total": {"BTC": 0.5, "ETH": 0.0}, "free": {"USDT": 5000.0}}

    cx = CcxtBroker("binance", sandbox=True, exchange=FakeCcxt())
    assert cx.submit(_order("BTC/USDT", 0.5)).order_id == "cx-1"
    assert cx.cancel("cx-1") is True
    assert cx.positions()[0].symbol == "BTC"
    assert cx.account().cash == 5000.0


def test_order_manager_retries_restart_idempotency_and_reconciliation(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    ks = KillSwitch(tmp_path, audit_log=audit)
    paper = PaperSimBroker(100_000.0)
    paper.set_market_price("SPY", 100.0)
    risk = RiskEngine(
        RiskLimits(max_position_pct=0.50, max_order_notional=50_000.0), ks, audit_log=audit
    )

    # First submit via flaky wrapper succeeds on attempt 2.
    attempts = {"n": 0}

    class FlakyBroker:
        name = "flaky"
        is_paper = True

        def submit(self, order: Order) -> Order:
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise ConnectionError("transient")
            return paper.submit(order)

        def cancel(self, order_id: str) -> bool:
            return paper.cancel(order_id)

        def positions(self) -> list[object]:
            return paper.positions()

        def account(self) -> object:
            return paper.account()

        def stream_fills(self) -> object:
            return paper.stream_fills()

    sleeps: list[float] = []
    cid = make_client_order_id("ts_mom", "SPY", "buy", NOW)
    om = OrderManager(
        tmp_path,
        FlakyBroker(),  # type: ignore[arg-type]
        risk,
        audit_log=audit,
        sleep_fn=sleeps.append,
    )
    rs = RiskState(equity=100_000.0, day_start_equity=100_000.0, peak_equity=100_000.0)
    res1 = om.submit_order(
        _order("SPY", 10.0, cid=cid), rs, reference_price=100.0, data_timestamp=NOW, now=NOW
    )
    assert res1["status"] == "filled"
    assert attempts["n"] == 2 and sleeps == [0.25]

    # Simulated crash + restart: new OrderManager instance loads persisted state; zero duplicates!
    om2 = OrderManager(tmp_path, paper, risk, audit_log=audit)
    res2 = om2.submit_order(
        _order("SPY", 10.0, cid=cid), rs, reference_price=100.0, data_timestamp=NOW, now=NOW
    )
    assert res2 == res1
    assert paper.positions()[0].quantity == 10.0

    # Illegal state transition raises ValueError.
    with pytest.raises(ValueError, match="Illegal order transition"):
        om2.transition(cid, OrderStatus.NEW)

    # Matching reconciliation passes cleanly; mismatch halts and alerts.
    delivered: list[str] = []
    alerts = AlertDispatcher(sink=delivered.append)
    assert (
        reconcile_positions({"SPY": 10.0}, paper, ks, audit_log=audit, alerts=alerts).matched
        is True
    )
    assert ks.is_halted() is False

    mismatch = reconcile_positions({"SPY": 0.0}, paper, ks, audit_log=audit, alerts=alerts)
    assert mismatch.matched is False and mismatch.drift == {"SPY": 10.0}
    assert ks.is_halted() is True
    assert len(delivered) == 1


def test_trading_loop_and_remote_alerts(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    ks = KillSwitch(tmp_path, audit_log=audit)
    paper = PaperSimBroker(100_000.0)
    paper.set_market_price("SPY", 100.0)
    risk = RiskEngine(RiskLimits(), ks, audit_log=audit)
    om = OrderManager(tmp_path, paper, risk, audit_log=audit)

    loop = TradingLoop(
        broker=paper,
        order_manager=om,
        kill_switch=ks,
        order_producer=lambda ts: [(_order("SPY", 10.0, cid=f"tick-{ts.minute}"), 100.0, ts)],
        ledger_positions_fn=lambda: {p.symbol: p.quantity for p in paper.positions()},
    )
    summary = loop.run_tick(now=NOW)
    assert summary.halted is False and summary.orders_approved == 1
    assert summary.reconciliation.matched is True

    # Remote Telegram & webhook alert delivery via MockTransport.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        dispatcher = AlertDispatcher(
            telegram_bot_token="dummy",
            telegram_chat_id="123",
            webhook_url="https://hooks.example.com/alert",
            client=client,
        )
        assert dispatcher.send("test alert") == ["telegram", "webhook"]
