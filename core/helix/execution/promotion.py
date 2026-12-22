"""Enforced promotion gate checklist governing paper -> live graduation and 10% ramp."""

from __future__ import annotations

from pydantic import BaseModel, Field

from helix.audit import AuditLog


class PromotionCriteria(BaseModel):
    """Configurable thresholds required before moving a strategy to live capital."""

    min_oos_sharpe: float = 1.0
    min_dsr: float = Field(default=0.95, ge=0.0, le=1.0)
    max_pbo: float = Field(default=0.30, ge=0.0, le=1.0)
    max_mc_p95_drawdown: float = Field(default=0.20, gt=0.0, le=1.0)
    min_paper_trading_days: int = Field(default=30, ge=1)
    initial_live_size_fraction: float = Field(default=0.10, gt=0.0, le=1.0)
    scale_up_live_days: int = Field(default=30, ge=1)


class PromotionInput(BaseModel):
    """Measured validation, holdout, Monte Carlo, paper-trading, and sign-off inputs."""

    strategy_id: str
    version: str = "v1"
    oos_sharpe_after_costs: float
    dsr: float
    pbo: float
    holdout_passed: bool
    holdout_logged: bool
    mc_p95_drawdown: float  # positive magnitude, e.g. 0.14 for -14% DD
    paper_trading_days: int
    paper_in_expected_range: bool
    user_signed_off: bool
    live_days_in_range: int = 0


class PromotionReport(BaseModel):
    """Explicit checklist evaluation and recommended live sizing ramp."""

    strategy_id: str
    version: str
    checks: dict[str, bool]
    passed: bool
    recommended_size_fraction: float
    stage: str


def evaluate_promotion_gate(
    inputs: PromotionInput,
    criteria: PromotionCriteria | None = None,
    *,
    audit_log: AuditLog | None = None,
) -> PromotionReport:
    """Evaluate all 6 mandatory promotion checks. Live starts at ~10% size."""
    crit = criteria or PromotionCriteria()
    checks = {
        "oos_sharpe_after_costs": inputs.oos_sharpe_after_costs >= crit.min_oos_sharpe,
        "deflated_sharpe": inputs.dsr >= crit.min_dsr,
        "pbo_limit": inputs.pbo <= crit.max_pbo,
        "holdout_once_passed": inputs.holdout_passed and inputs.holdout_logged,
        "mc_p95_drawdown": abs(inputs.mc_p95_drawdown) <= crit.max_mc_p95_drawdown,
        "paper_trading_30d": (
            inputs.paper_trading_days >= crit.min_paper_trading_days
            and inputs.paper_in_expected_range
        ),
        "user_sign_off": inputs.user_signed_off,
    }
    passed = all(checks.values())
    if not passed:
        size_frac = 0.0
        stage = "paper"
    elif inputs.live_days_in_range >= crit.scale_up_live_days:
        size_frac = 1.0
        stage = "live_full"
    else:
        size_frac = crit.initial_live_size_fraction
        stage = "live_ramp_10pct"

    report = PromotionReport(
        strategy_id=inputs.strategy_id,
        version=inputs.version,
        checks=checks,
        passed=passed,
        recommended_size_fraction=size_frac,
        stage=stage,
    )
    if audit_log is not None:
        audit_log.append(
            category="promotion",
            action="evaluate",
            payload=report.model_dump(mode="json"),
        )
    return report
