from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from helix.research.spec import StrategySpec
from helix.validation.robustness import MonteCarloResult


class Stats(BaseModel):
    """Return and risk summary of one return series. Cash earns 0%, risk-free rate is 0%."""

    total_return: float
    cagr: float
    volatility: float
    sharpe: float
    sortino: float
    max_drawdown: float
    calmar: float
    worst_day: float
    longest_drawdown_days: int
    years: float


class Check(BaseModel):
    """One pass/fail test, with enough words for a non-specialist to follow it."""

    id: str
    label: str
    passed: bool
    critical: bool
    value: str
    threshold: str
    why: str


class Verdict(BaseModel):
    grade: Literal["fail", "weak", "promising", "strong"]
    headline: str
    summary: str


class HoldoutOutcome(BaseModel):
    """Result of the single permitted look at sealed data."""

    opened_at: datetime
    start: datetime
    end: datetime
    strategy: Stats
    benchmark: Stats
    passed: bool
    summary: str
    curve: list[dict[str, Any]]


class EvidenceReport(BaseModel):
    """Self-contained, reproducible record of one strategy evaluation."""

    id: str
    created_at: datetime
    engine_version: str
    strategy_id: str | None
    spec: StrategySpec
    spec_fingerprint: str
    family: str
    rules: list[str]
    data: list[dict[str, Any]]
    data_fingerprint: str
    cost_model: str
    warnings: list[str]
    start: datetime
    validation_start: datetime
    holdout_start: datetime
    end: datetime
    strategy: Stats
    benchmark: Stats
    in_sample: Stats
    validation: Stats
    beta: float
    alpha_annual: float
    alpha_t_stat: float
    exposure: float
    turnover_annual: float
    total_costs: float
    trade_count: int
    hit_rate: float
    profit_factor: float
    avg_hold_days: float
    curve: list[dict[str, Any]]
    yearly: list[dict[str, Any]]
    monthly: list[dict[str, Any]]
    stress: list[dict[str, Any]]
    contributions: list[dict[str, Any]]
    trades: list[dict[str, Any]]
    dsr: float
    trials: int
    pbo: float | None
    timing_p_value: float | None
    perturbations: list[dict[str, Any]]
    cost_stress: list[dict[str, Any]]
    monte_carlo: MonteCarloResult
    checks: list[Check]
    verdict: Verdict
    holdout: HoldoutOutcome | None = None
    elapsed_seconds: float
