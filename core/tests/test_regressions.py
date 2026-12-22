"""Regression tests: each one failed before its fix landed (see docs/DECISIONS.md)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from helix.api.main import create_app
from helix.api.secrets_store import EncryptedSettingsStore
from helix.api.security import SecurityFirewallMiddleware
from helix.audit import AuditLog
from helix.config import Settings
from helix.domain.trading import Order, OrderSide, OrderType
from helix.execution import OrderManager, PaperSimBroker
from helix.live import TradingLoop
from helix.risk import KillSwitch, RiskEngine, RiskLimits
from helix.risk.equity_marks import EquityMarks

NOW = datetime(2026, 3, 2, 15, 0, tzinfo=UTC)


def _order(symbol: str, qty: float, side: OrderSide = OrderSide.BUY, cid: str = "c") -> Order:
    return Order(
        order_id=f"o-{cid}",
        symbol=symbol,
        side=side,
        order_type=OrderType.MARKET,
        quantity=qty,
        created_at=NOW,
        client_order_id=cid,
    )


def _settings(tmp_path: Path, **over: object) -> Settings:
    base: dict[str, object] = {
        "helix_data_dir": tmp_path,
        "helix_secret_key": "k" * 40,
        "database_url": "sqlite:///:memory:",
    }
    return Settings(_env_file=None, **{**base, **over})  # type: ignore[arg-type,call-arg]


def test_paper_broker_average_entry_is_quantity_weighted() -> None:
    broker = PaperSimBroker(100_000.0)
    broker.set_market_price("SPY", 100.0)
    broker.submit(_order("SPY", 10.0, cid="a"))
    broker.set_market_price("SPY", 200.0)
    broker.submit(_order("SPY", 10.0, cid="b"))
    assert broker.positions()[0].avg_entry_price == pytest.approx(150.0)

    # Reducing keeps the entry; crossing through zero restarts it at the new price.
    broker.set_market_price("SPY", 300.0)
    broker.submit(_order("SPY", 5.0, OrderSide.SELL, cid="c"))
    assert broker.positions()[0].avg_entry_price == pytest.approx(150.0)
    broker.submit(_order("SPY", 20.0, OrderSide.SELL, cid="d"))
    pos = broker.positions()[0]
    assert pos.quantity == pytest.approx(-5.0)
    assert pos.avg_entry_price == pytest.approx(300.0)


def test_equity_marks_track_day_start_and_peak_across_restarts(tmp_path: Path) -> None:
    marks = EquityMarks(tmp_path / "marks.json")
    assert marks.update(100.0, NOW) == (100.0, 100.0)
    assert marks.update(120.0, NOW + timedelta(hours=1)) == (100.0, 120.0)
    # A fresh process must remember both marks.
    reloaded = EquityMarks(tmp_path / "marks.json")
    assert reloaded.update(90.0, NOW + timedelta(hours=2)) == (100.0, 120.0)
    # A new UTC day resets only the day-start mark.
    assert reloaded.update(95.0, NOW + timedelta(days=1)) == (95.0, 120.0)


@pytest.mark.parametrize(
    ("drop_to", "limits", "expect_halt"),
    [
        (97.0, RiskLimits(max_position_pct=1.0, max_order_notional=1e6), False),
        (85.0, RiskLimits(max_position_pct=1.0, max_order_notional=1e6), True),
    ],
)
def test_trading_loop_enforces_daily_loss_and_drawdown(
    tmp_path: Path, drop_to: float, limits: RiskLimits, expect_halt: bool
) -> None:
    audit = AuditLog(tmp_path)
    ks = KillSwitch(tmp_path, audit_log=audit)
    broker = PaperSimBroker(100_000.0)
    broker.set_market_price("SPY", 100.0)
    om = OrderManager(tmp_path, broker, RiskEngine(limits, ks, audit_log=audit), audit_log=audit)
    qty = {"n": 900.0}
    loop = TradingLoop(
        broker=broker,
        order_manager=om,
        kill_switch=ks,
        order_producer=lambda ts: [
            (_order("SPY", qty["n"], cid=f"t{ts.isoformat()}"), broker._prices["SPY"], ts)
        ],
        ledger_positions_fn=lambda: {p.symbol: p.quantity for p in broker.positions()},
        equity_marks=EquityMarks(tmp_path / "marks.json"),
    )
    assert loop.run_tick(now=NOW).orders_approved == 1
    broker.set_market_price("SPY", drop_to)
    qty["n"] = 1.0
    later = loop.run_tick(now=NOW + timedelta(minutes=5))
    assert later.orders_approved == 0, "a loss past the daily limit must block new orders"
    # A big enough fall is also a drawdown breach, but the day limit is checked first; on the next
    # day only the drawdown limit is left, and it must trip the persistent kill switch.
    next_day = loop.run_tick(now=NOW + timedelta(days=1))
    assert ks.is_halted() is expect_halt
    assert next_day.orders_approved == (0 if expect_halt else 1)


def test_saved_api_keys_are_actually_used_after_restart(tmp_path: Path) -> None:
    client = TestClient(create_app(_settings(tmp_path)))
    assert client.get("/api/v1/settings").json()["features"]["anthropic"] is False
    client.put("/api/v1/settings/keys", json={"key": "ANTHROPIC_API_KEY", "value": "dummy-val"})
    assert client.get("/api/v1/settings").json()["features"]["anthropic"] is True
    restarted = TestClient(create_app(_settings(tmp_path)))
    assert restarted.get("/api/v1/settings").json()["features"]["anthropic"] is True
    # Clearing the key turns the provider back off.
    restarted.put("/api/v1/settings/keys", json={"key": "ANTHROPIC_API_KEY", "value": ""})
    assert restarted.get("/api/v1/settings").json()["features"]["anthropic"] is False


def test_unreadable_secret_is_ignored_not_fatal(tmp_path: Path) -> None:
    EncryptedSettingsStore(tmp_path, "a" * 40).set_secret("OPENAI_API_KEY", "dummy-val")
    other = EncryptedSettingsStore(tmp_path, "b" * 40)
    assert other.load_secrets(["OPENAI_API_KEY"]) == {}
    assert TestClient(create_app(_settings(tmp_path))).get("/health").status_code == 200


def test_spoofed_forwarded_header_cannot_bypass_allowlist(tmp_path: Path) -> None:
    app = FastAPI()

    @app.get("/api/v1/x")
    def x() -> dict[str, bool]:
        return {"ok": True}

    app.add_middleware(
        SecurityFirewallMiddleware,
        settings=_settings(tmp_path),
        allowed_ips_raw="10.0.0.0/8",
        trusted_proxies_raw="",
    )
    client = TestClient(app, client=("203.0.113.9", 5000))
    assert client.get("/api/v1/x", headers={"X-Forwarded-For": "10.1.2.3"}).status_code == 403


def test_forwarded_header_uses_rightmost_untrusted_hop(tmp_path: Path) -> None:
    app = FastAPI()

    @app.get("/api/v1/x")
    def x() -> dict[str, bool]:
        return {"ok": True}

    app.add_middleware(
        SecurityFirewallMiddleware,
        settings=_settings(tmp_path),
        allowed_ips_raw="198.51.100.0/24",
        trusted_proxies_raw="172.16.0.0/12",
    )
    client = TestClient(app, client=("172.18.0.5", 5000))
    good = {"X-Forwarded-For": "1.1.1.1, 198.51.100.7"}
    spoof = {"X-Forwarded-For": "198.51.100.7, 203.0.113.9"}
    assert client.get("/api/v1/x", headers=good).status_code == 200
    assert client.get("/api/v1/x", headers=spoof).status_code == 403


def test_cross_site_writes_are_blocked(tmp_path: Path) -> None:
    client = TestClient(create_app(_settings(tmp_path)))
    evil = {"Origin": "https://evil.example"}
    assert client.post("/api/v1/risk/kill", json={}, headers=evil).status_code == 403
    ours = {"Origin": "http://localhost:3000"}
    assert client.post("/api/v1/risk/kill", json={}, headers=ours).status_code == 200


def test_unknown_host_header_is_rejected_when_hosts_are_pinned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HELIX_ALLOWED_HOSTS", "127.0.0.1,localhost")
    client = TestClient(create_app(_settings(tmp_path)), base_url="http://127.0.0.1:8000")
    assert client.get("/api/v1/risk/status").status_code == 200
    rebinding = {"Host": "attacker.example"}
    assert client.get("/api/v1/risk/status", headers=rebinding).status_code == 400
