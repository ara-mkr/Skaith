"""Tests for Phase 9 promotion gate enforcement, 10% live ramp, and API endpoint."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from helix.api.main import create_app
from helix.audit import AuditLog
from helix.config import Settings
from helix.execution import PromotionCriteria, PromotionInput, evaluate_promotion_gate


def _passing_input(**overrides: object) -> PromotionInput:
    base: dict[str, object] = {
        "strategy_id": "ts_momentum",
        "version": "v1",
        "oos_sharpe_after_costs": 1.35,
        "dsr": 0.97,
        "pbo": 0.18,
        "holdout_passed": True,
        "holdout_logged": True,
        "mc_p95_drawdown": 0.14,
        "paper_trading_days": 35,
        "paper_in_expected_range": True,
        "user_signed_off": True,
        "live_days_in_range": 0,
    }
    base.update(overrides)
    return PromotionInput(**base)  # type: ignore[arg-type]


def test_promotion_gate_enforces_every_single_criterion(tmp_path: Path) -> None:
    audit = AuditLog(tmp_path)
    passed = evaluate_promotion_gate(_passing_input(), audit_log=audit)
    assert passed.passed is True
    assert passed.recommended_size_fraction == 0.10
    assert passed.stage == "live_ramp_10pct"

    scaled = evaluate_promotion_gate(_passing_input(live_days_in_range=30), PromotionCriteria())
    assert scaled.passed is True
    assert scaled.recommended_size_fraction == 1.0
    assert scaled.stage == "live_full"

    failures = [
        {"oos_sharpe_after_costs": 0.8},
        {"dsr": 0.80},
        {"pbo": 0.45},
        {"holdout_passed": False},
        {"holdout_logged": False},
        {"mc_p95_drawdown": 0.35},
        {"paper_trading_days": 20},
        {"paper_in_expected_range": False},
        {"user_signed_off": False},
    ]
    for override in failures:
        rep = evaluate_promotion_gate(_passing_input(**override))
        assert rep.passed is False, f"Expected failure for {override}"
        assert rep.recommended_size_fraction == 0.0
        assert rep.stage == "paper"

    assert len(audit.read_all(category="promotion")) == 1


def test_promotion_api_endpoint(tmp_path: Path) -> None:
    client = TestClient(
        create_app(
            Settings(
                _env_file=None,  # type: ignore[call-arg]
                helix_data_dir=tmp_path,
                database_url="sqlite:///:memory:",
            )
        )
    )
    resp = client.post("/api/v1/promotion/evaluate", json=_passing_input().model_dump())
    assert resp.status_code == 200
    body = resp.json()
    assert body["passed"] is True
    assert body["recommended_size_fraction"] == 0.10
