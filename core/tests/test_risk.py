"""Portfolio, deterministic risk engine (100% branch coverage), fuzzing, and kill-switch tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from helix.api.main import create_app
from helix.audit import AuditLog
from helix.cli import main
from helix.config import Settings
from helix.domain.trading import Order, OrderSide, OrderType
from helix.portfolio import (
    apply_exposure_caps,
    apply_rebalance_band,
    fractional_kelly_cap,
    risk_parity_weights,
    vol_target_weights,
)
from helix.risk import KillSwitch, RiskEngine, RiskLimits, RiskState

NOW = datetime(2026, 6, 1, 15, 0, tzinfo=UTC)


def _order(
    symbol: str = "SPY",
    side: OrderSide = OrderSide.BUY,
    qty: float = 10.0,
    cid: str = "",
    limit_price: float | None = None,
    stop_price: float | None = None,
) -> Order:
    return Order(
        order_id="o1",
        client_order_id=cid,
        symbol=symbol,
        side=side,
        order_type=OrderType.LIMIT if limit_price is not None else OrderType.MARKET,
        quantity=qty,
        limit_price=limit_price,
        stop_price=stop_price,
        created_at=NOW,
    )


def _state(equity: float = 100_000.0, **kwargs: object) -> RiskState:
    return RiskState(
        equity=equity,
        day_start_equity=kwargs.pop("day_start_equity", equity),  # type: ignore[arg-type]
        peak_equity=kwargs.pop("peak_equity", equity),  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )


def test_portfolio_construction_helpers() -> None:
    assert vol_target_weights({}, 0.1) == {}
    assert vol_target_weights({"SPY": 0.0}, 0.1) == {"SPY": 0.0}
    vt = vol_target_weights({"SPY": 0.6, "QQQ": 0.4}, 0.24, target_vol=0.12, max_leverage=1.0)
    assert sum(abs(v) for v in vt.values()) == pytest.approx(0.5)

    assert risk_parity_weights({}) == {}
    rp = risk_parity_weights({"A": 0.10, "B": 0.20})
    assert rp["A"] == pytest.approx(2.0 / 3.0)

    assert fractional_kelly_cap(0.0, 2.0) == 0.0
    assert fractional_kelly_cap(0.2, 1.0) == 0.0
    assert fractional_kelly_cap(0.9, 10.0, fraction=1.0) == pytest.approx(0.2225)
    assert fractional_kelly_cap(0.999, 100.0, fraction=1.0) <= 0.25

    capped = apply_exposure_caps(
        {"AAPL": 0.5, "MSFT": 0.5, "XOM": 0.1},
        sector_map={"AAPL": "TECH", "MSFT": "TECH", "XOM": "ENERGY"},
        max_asset_weight=0.30,
        max_sector_weight=0.40,
    )
    assert capped["AAPL"] + capped["MSFT"] == pytest.approx(0.40)

    banded = apply_rebalance_band({"SPY": 0.10}, {"SPY": 0.11, "QQQ": 0.05}, band=0.02)
    assert banded == {"SPY": 0.10, "QQQ": 0.05}


def test_risk_engine_all_branches_100_pct(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    ks = KillSwitch(tmp_path, audit_log=audit)
    limits = RiskLimits(
        max_position_pct=0.20,
        max_order_notional=15_000.0,
        max_gross_exposure_pct=0.50,
        max_net_exposure_pct=0.40,
        max_leverage=0.45,
        max_daily_loss_pct=0.02,
        max_drawdown_pct=0.10,
        max_orders_per_minute=2,
        fat_finger_pct=0.05,
        max_data_age_seconds=60.0,
        restricted_symbols=frozenset({"GME"}),
        enforce_trading_hours=True,
        market_open_utc_hour=14,
        market_close_utc_hour=21,
    )
    engine = RiskEngine(limits, ks, audit_log=audit)
    # Also test engine with audit_log=None and kill_switch without audit_log.
    ks_plain = KillSwitch(tmp_path / "plain")
    assert ks_plain.is_halted() is False
    engine_plain = RiskEngine(RiskLimits(), ks_plain)

    # Approve path (with and without client_order_id + plain engine).
    st_ok = _state()
    assert (
        engine.evaluate(
            _order(qty=10.0, cid="cid-1"), st_ok, reference_price=100.0, data_timestamp=NOW, now=NOW
        ).approved
        is True
    )
    assert (
        engine_plain.evaluate(
            _order(qty=10.0), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).approved
        is True
    )

    # Duplicate client order ID.
    assert (
        engine.evaluate(
            _order(qty=10.0, cid="cid-1"), st_ok, reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "duplicate_client_order_id"
    )

    # Rate limit exceeded (st_ok already has 1; add 2nd, reject 3rd).
    assert (
        engine.evaluate(
            _order(qty=10.0, cid="cid-2"), st_ok, reference_price=100.0, data_timestamp=NOW, now=NOW
        ).approved
        is True
    )
    assert (
        engine.evaluate(
            _order(qty=10.0, cid="cid-3"), st_ok, reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "order_rate_limit_exceeded"
    )

    # Invalid equity / price / quantity.
    assert (
        engine.evaluate(
            _order(qty=0.0), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "invalid_equity_price_or_quantity"
    )

    # Restricted symbol.
    assert (
        engine.evaluate(
            _order(symbol="GME"), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "restricted_symbol"
    )

    # Outside trading hours.
    after_hours = NOW.replace(hour=22)
    assert (
        engine.evaluate(
            _order(), _state(), reference_price=100.0, data_timestamp=after_hours, now=after_hours
        ).reason
        == "outside_trading_hours"
    )

    # Stale data.
    assert (
        engine.evaluate(
            _order(),
            _state(),
            reference_price=100.0,
            data_timestamp=NOW - timedelta(seconds=120),
            now=NOW,
        ).reason
        == "stale_data"
    )

    # Fat-finger check (limit and stop).
    assert (
        engine.evaluate(
            _order(limit_price=200.0), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "fat_finger_price_check"
    )
    assert (
        engine.evaluate(
            _order(stop_price=99.0), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).approved
        is True
    )

    # Max order notional.
    assert (
        engine.evaluate(
            _order(qty=200.0), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "max_order_notional_exceeded"
    )

    # Max position %.
    assert (
        engine.evaluate(
            _order(qty=100.0),
            _state(positions_value={"SPY": 15_000.0}),
            reference_price=100.0,
            data_timestamp=NOW,
            now=NOW,
        ).reason
        == "max_position_pct_exceeded"
    )

    # Max gross exposure (using sell side to exercise SELL branch too).
    assert (
        engine.evaluate(
            _order(symbol="TLT", side=OrderSide.SELL, qty=100.0),
            _state(positions_value={"A": 20_000.0, "B": 25_000.0}),
            reference_price=100.0,
            data_timestamp=NOW,
            now=NOW,
        ).reason
        == "max_gross_exposure_exceeded"
    )

    # Max leverage (gross 0.48 <= 0.50 gross limit, > 0.45 leverage limit).
    assert (
        engine.evaluate(
            _order(symbol="TLT", qty=100.0),
            _state(positions_value={"A": 19_000.0, "B": 19_000.0}),
            reference_price=100.0,
            data_timestamp=NOW,
            now=NOW,
        ).reason
        == "max_leverage_exceeded"
    )

    # Max net exposure (gross 0.42 <= 0.45 leverage, net 0.42 > 0.40 net limit).
    assert (
        engine.evaluate(
            _order(symbol="TLT", qty=100.0),
            _state(positions_value={"A": 16_000.0, "B": 16_000.0}),
            reference_price=100.0,
            data_timestamp=NOW,
            now=NOW,
        ).reason
        == "max_net_exposure_exceeded"
    )

    # Daily loss limit (without hitting 10% drawdown or peak_equity=0).
    assert (
        engine.evaluate(
            _order(),
            _state(equity=97_000.0, day_start_equity=100_000.0, peak_equity=100_000.0),
            reference_price=100.0,
            data_timestamp=NOW,
            now=NOW,
        ).reason
        == "max_daily_loss_exceeded"
    )

    # Zero day_start_equity / peak_equity skips loss & dd checks cleanly.
    assert (
        engine.evaluate(
            _order(),
            _state(equity=100_000.0, day_start_equity=0.0, peak_equity=0.0),
            reference_price=100.0,
            data_timestamp=NOW,
            now=NOW,
        ).approved
        is True
    )

    # Max drawdown triggers persistent kill switch.
    dd_dec = engine.evaluate(
        _order(),
        _state(equity=89_000.0, day_start_equity=89_000.0, peak_equity=100_000.0),
        reference_price=100.0,
        data_timestamp=NOW,
        now=NOW,
    )
    assert dd_dec.reason == "max_drawdown_exceeded" and dd_dec.triggered_kill_switch is True
    assert ks.is_halted() is True
    # Subsequent orders blocked by kill switch.
    assert (
        engine.evaluate(
            _order(), _state(), reference_price=100.0, data_timestamp=NOW, now=NOW
        ).reason
        == "kill_switch_halted"
    )

    # Reset requires exact confirmation phrase.
    with pytest.raises(ValueError, match="RESET"):
        ks.reset("nope")
    ks.reset("RESET")
    assert ks.is_halted() is False

    # Reconciliation mismatch triggers kill switch.
    rec_dec = engine.evaluate(
        _order(),
        _state(reconciliation_mismatch=True),
        reference_price=100.0,
        data_timestamp=NOW,
        now=NOW,
    )
    assert rec_dec.reason == "reconciliation_mismatch" and rec_dec.triggered_kill_switch is True
    ks_plain.trigger("plain_test", cancel_all_fn=lambda: 2, flatten_fn=lambda: 1, flatten=True)
    assert ks_plain.is_halted() is True
    ks_plain.reset("RESET")


@settings(max_examples=80, deadline=None)
@given(
    orders=st.lists(
        st.tuples(
            st.sampled_from(["SPY", "QQQ", "TLT", "GME"]),
            st.sampled_from([OrderSide.BUY, OrderSide.SELL]),
            st.floats(min_value=0.1, max_value=1000.0, allow_nan=False, allow_infinity=False),
            st.floats(min_value=10.0, max_value=500.0, allow_nan=False, allow_infinity=False),
        ),
        min_size=1,
        max_size=40,
    )
)
def test_hypothesis_random_order_streams_never_breach_limits(
    tmp_path_factory: pytest.TempPathFactory,
    orders: list[tuple[str, OrderSide, float, float]],
) -> None:
    """Property: accepted random order streams never breach configured risk caps."""
    tmp = tmp_path_factory.mktemp("fuzz")
    limits = RiskLimits(
        max_position_pct=0.20,
        max_order_notional=15_000.0,
        max_gross_exposure_pct=0.80,
        max_net_exposure_pct=0.80,
        max_leverage=0.80,
        max_orders_per_minute=100,
        restricted_symbols=frozenset({"GME"}),
    )
    engine = RiskEngine(limits, KillSwitch(tmp))
    state = _state(equity=100_000.0)

    for idx, (sym, side, qty, price) in enumerate(orders):
        order = _order(symbol=sym, side=side, qty=qty, cid=f"fz-{idx}")
        dec = engine.evaluate(order, state, reference_price=price, data_timestamp=NOW, now=NOW)
        if dec.approved:
            assert sym != "GME"
            notional = qty * price
            assert notional <= limits.max_order_notional + 1e-6
            delta = notional if side is OrderSide.BUY else -notional
            state.positions_value[sym] = state.positions_value.get(sym, 0.0) + delta
            gross = sum(abs(v) for v in state.positions_value.values())
            net = sum(state.positions_value.values())
            assert abs(state.positions_value[sym]) / state.equity <= limits.max_position_pct + 1e-6
            assert gross / state.equity <= limits.max_gross_exposure_pct + 1e-6
            assert abs(net) / state.equity <= limits.max_net_exposure_pct + 1e-6


def test_kill_switch_cli_and_api_end_to_end(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["kill", "--reason", "smoke", "--flatten", "--data-dir", str(tmp_path)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["halted"] is True

    # Persists across new KillSwitch instance (simulating restart).
    assert KillSwitch(tmp_path).is_halted() is True

    assert main(["kill-reset", "--confirm", "bad", "--data-dir", str(tmp_path)]) == 1
    assert main(["kill-reset", "--confirm", "RESET", "--data-dir", str(tmp_path)]) == 0
    capsys.readouterr()

    client = TestClient(
        create_app(
            Settings(
                _env_file=None,  # type: ignore[call-arg]
                helix_data_dir=tmp_path,
                database_url="sqlite:///:memory:",
            )
        )
    )
    assert client.get("/api/v1/risk/status").json()["halted"] is False
    assert (
        client.post("/api/v1/risk/kill", json={"reason": "ui_test", "flatten": True}).json()[
            "halted"
        ]
        is True
    )
    assert client.post("/api/v1/risk/reset", json={"confirmation": "wrong"}).status_code == 400
    assert (
        client.post("/api/v1/risk/reset", json={"confirmation": "RESET"}).json()["halted"] is False
    )
