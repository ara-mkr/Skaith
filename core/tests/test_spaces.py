"""Unit tests for isolated paper-only Quant Spaces, auto-cooldown, and post-mortems."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from helix.api.main import create_app
from helix.audit import AuditLog
from helix.config import Settings
from helix.execution.alerts import AlertDispatcher
from helix.spaces import CreateSpaceRequest, SpaceManager


def _make_bars(prices: list[float]) -> list[dict[str, float]]:
    return [
        {
            "time": 1_700_000_000 + i * 86_400,
            "open": p,
            "high": p,
            "low": p,
            "close": p,
            "volume": 1e6,
        }
        for i, p in enumerate(prices)
    ]


def test_space_isolation_persistence_and_paper_only(tmp_path: Path) -> None:
    mgr = SpaceManager(tmp_path)
    s1 = mgr.create_space(
        CreateSpaceRequest(name="Trend 500", symbols=["SPY"], starting_capital=500.0)
    )
    s2 = mgr.create_space(
        CreateSpaceRequest(name="Crypto 2k", symbols=["BTC/USD"], starting_capital=2_000.0)
    )
    assert s1.mode == "paper" and s2.mode == "paper"
    assert s1.id != s2.id

    # Reload from disk and verify isolation persisted.
    reloaded = SpaceManager(tmp_path)
    assert len(reloaded.list_spaces()) == 2
    assert reloaded.get_space(s1.id).cash == 500.0
    assert reloaded.get_space(s2.id).cash == 2_000.0


def test_loss_streak_triggers_liquidation_alert_cooldown_and_postmortem(tmp_path: Path) -> None:
    alerts_seen: list[str] = []
    # Construct a series that rallies into entry, drops sharply past stop-loss, repeats.
    prices = [100.0] * 62
    # Cycle 1: buy signal -> crash
    prices += [100.0, 102.0, 104.0, 106.0, 108.0, 95.0]
    # Cycle 2: recover -> buy -> crash
    prices += [95.0, 98.0, 101.0, 104.0, 108.0, 92.0]
    prices += [92.0] * 40

    mgr = SpaceManager(
        tmp_path,
        audit_log=AuditLog(tmp_path),
        alerts=AlertDispatcher(sink=alerts_seen.append),
        series_provider={"TST": _make_bars(prices)},
    )
    sp = mgr.create_space(
        CreateSpaceRequest(
            name="Loss Guard Test",
            symbols=["TST"],
            starting_capital=1_000.0,
            risk_profile="aggressive",
            max_loss_streak=1,
            max_drawdown_pct=0.50,
            min_equity_floor_pct=0.0,
        )
    )
    updated = mgr.step_space(sp.id, steps=25)
    assert updated.status == "cooldown"
    assert len(updated.positions) == 0  # Flattened back to cash
    assert len(updated.post_mortems) >= 1
    assert updated.post_mortems[0].analyst_mode == "deterministic_rules"
    assert any("Auto-paused" in msg for msg in alerts_seen)
    assert updated.consecutive_losses >= 1

    # Stepping while in cooldown does nothing.
    cycles_before = updated.cycles_run
    still_paused = mgr.step_space(sp.id, steps=5)
    assert still_paused.cycles_run == cycles_before

    # Manual resume clears cooldown.
    resumed = mgr.toggle_status(sp.id, "running")
    assert resumed.status == "running" and resumed.consecutive_losses == 0


def test_capital_floor_depletes_and_blocks_resume(tmp_path: Path) -> None:
    prices = [100.0] * 62 + [102.0, 105.0, 110.0, 60.0] + [60.0] * 20
    mgr = SpaceManager(tmp_path, series_provider={"DROP": _make_bars(prices)})
    sp = mgr.create_space(
        CreateSpaceRequest(
            name="Floor Test",
            symbols=["DROP"],
            starting_capital=1_000.0,
            risk_profile="aggressive",
            max_loss_streak=10,
            max_drawdown_pct=0.50,
            min_equity_floor_pct=0.90,
        )
    )
    updated = mgr.step_space(sp.id, steps=15)
    assert updated.status == "depleted"
    assert updated.positions == {}
    with pytest.raises(ValueError, match="depleted"):
        mgr.toggle_status(sp.id, "running")
    # Reset restores starting cash and running state.
    reset = mgr.reset_space(sp.id)
    assert reset.status == "running" and reset.cash == 1_000.0


def test_spaces_rest_api_crud_and_step(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        helix_data_dir=tmp_path,
        database_url="sqlite:///:memory:",
    )
    client = TestClient(create_app(settings))

    created = client.post(
        "/api/v1/spaces",
        json={
            "name": "API Sleeve",
            "symbols": ["SPY", "QQQ"],
            "starting_capital": 750.0,
            "risk_profile": "balanced",
            "max_loss_streak": 3,
        },
    )
    assert created.status_code == 200
    sp_id = created.json()["id"]
    assert created.json()["mode"] == "paper"

    listing = client.get("/api/v1/spaces").json()
    assert len(listing["spaces"]) == 1 and listing["total_equity"] == 750.0

    stepped = client.post(f"/api/v1/spaces/{sp_id}/step", json={"steps": 15})
    assert stepped.status_code == 200
    assert stepped.json()["cycles_run"] >= 1

    liq = client.post(f"/api/v1/spaces/{sp_id}/liquidate")
    assert liq.status_code == 200 and liq.json()["positions"] == {}

    reset = client.post(f"/api/v1/spaces/{sp_id}/reset")
    assert reset.status_code == 200 and reset.json()["cash"] == 750.0

    deleted = client.delete(f"/api/v1/spaces/{sp_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/spaces/{sp_id}").status_code == 404
