"""Evidence report: runs a strategy on real history and tries hard to prove it wrong.

The newest 20% of history is sealed. Research never reads it; it can be opened once per idea.
Everything before it is split into an in-sample part and a later validation part.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import polars as pl
from pydantic import BaseModel, ValidationError

from helix import __version__
from helix.backtest.costs import ALPACA_EQUITY_COSTS, RETAIL_CRYPTO_COSTS, CostModel
from helix.backtest.engine import BacktestConfig, BacktestEngine, BacktestResult, prepare_panel
from helix.data.history import HistoryStore
from helix.fsio import atomic_write_text
from helix.research.catalog import survivorship_warning
from helix.research.spec import LearnedRank, StrategySpec
from helix.research.strategy import SpecStrategy
from helix.validation.holdout import HoldoutGuard
from helix.validation.robustness import MonteCarloResult, block_bootstrap_monte_carlo
from helix.validation.statistics import deflated_sharpe_ratio, sample_moments
from helix.validation.trials import TrialRegistry

Array = npt.NDArray[np.float64]
Progress = Callable[[float, str], None]

HOLDOUT_FRACTION = 0.20
VALIDATION_FRACTION = 0.25  # of the unsealed part
INITIAL_CASH = 100_000.0
_CURVE_POINTS = 700

STRESS_PERIODS: tuple[tuple[str, str, str], ...] = (
    ("Dot-com crash", "2000-03-24", "2002-10-09"),
    ("Financial crisis", "2007-10-09", "2009-03-09"),
    ("Euro debt scare", "2011-05-02", "2011-10-03"),
    ("2015-16 slump", "2015-08-10", "2016-02-11"),
    ("Q4 2018 selloff", "2018-09-20", "2018-12-24"),
    ("Covid crash", "2020-02-19", "2020-03-23"),
    ("2022 bear market", "2022-01-03", "2022-10-12"),
)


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


# -- statistics ----------------------------------------------------------------------------------


def compute_stats(returns: Array, dates: list[datetime], bars_per_year: int) -> Stats:
    """Summary statistics of simple per-bar returns; `dates[i]` is the date of `returns[i]`."""
    if returns.size < 2:
        zero = dict.fromkeys(Stats.model_fields, 0.0)
        return Stats.model_validate({**zero, "longest_drawdown_days": 0})
    equity = np.cumprod(1.0 + returns)
    years = max((dates[-1] - dates[0]).days / 365.25, 1 / 365.25)
    total = float(equity[-1] - 1.0)
    cagr = float(equity[-1] ** (1.0 / years) - 1.0) if equity[-1] > 0 else -1.0
    std = float(np.std(returns, ddof=1))
    mean = float(np.mean(returns))
    down = float(np.sqrt(np.mean(np.minimum(returns, 0.0) ** 2)))
    root = math.sqrt(bars_per_year)
    peak = np.maximum.accumulate(np.concatenate([[1.0], equity]))[1:]
    dd = equity / peak - 1.0
    longest, since = 0, dates[0]
    for i, d in enumerate(dates):
        if dd[i] >= -1e-12:
            since = d
        else:
            longest = max(longest, (d - since).days)
    max_dd = float(dd.min())
    return Stats(
        total_return=total,
        cagr=cagr,
        volatility=std * root,
        sharpe=mean / std * root if std > 1e-12 else 0.0,
        sortino=mean / down * root if down > 1e-12 else 0.0,
        max_drawdown=max_dd,
        calmar=cagr / abs(max_dd) if max_dd < -1e-12 else 0.0,
        worst_day=float(returns.min()),
        longest_drawdown_days=longest,
        years=years,
    )


def _compound(returns: Array) -> float:
    return float(np.prod(1.0 + returns) - 1.0)


def _regress(y: Array, x: Array, bars_per_year: int) -> tuple[float, float, float]:
    """Return (beta, annual alpha, alpha t-statistic) of y on x."""
    var = float(np.var(x, ddof=1))
    if var <= 1e-16 or y.size < 30:
        return 0.0, 0.0, 0.0
    beta = float(np.cov(y, x, ddof=1)[0, 1] / var)
    alpha = float(np.mean(y) - beta * np.mean(x))
    resid = y - alpha - beta * x
    se = math.sqrt(
        float(np.sum(resid**2))
        / (y.size - 2)
        * (1 / y.size + float(np.mean(x)) ** 2 / (var * (y.size - 1)))
    )
    return beta, alpha * bars_per_year, alpha / se if se > 1e-16 else 0.0


# -- running -------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Run:
    """One simulation reduced to what the report needs, trimmed to its active period."""

    dates: list[datetime]
    returns: Array
    benchmark: Array
    weights: Array  # decided at the close of dates[i]
    symbols: list[str]
    result: BacktestResult


class _DelayedStrategy(SpecStrategy):
    """Trades one bar later than planned, to see how much depends on perfect punctuality."""

    def on_bar(self, ctx: Any, bars: Any) -> list[Any]:
        previous = dict(self.state.targets)
        self.decide(ctx.data, ctx.now)
        self.weight_log.append((ctx.now, previous))
        ctx.submit_targets(previous, min_trade=self.spec.min_trade, strategy_name=self.name)
        return []


def cost_model_for(spec: StrategySpec) -> CostModel:
    return RETAIL_CRYPTO_COSTS if spec.crypto else ALPACA_EQUITY_COSTS


def scale_costs(model: CostModel, factor: float) -> CostModel:
    return replace(
        model,
        name=f"{model.name} x{factor:g}",
        per_share_commission=model.per_share_commission * factor,
        taker_fee_bps=model.taker_fee_bps * factor,
        maker_fee_bps=model.maker_fee_bps * factor,
        sec_fee_rate=model.sec_fee_rate * factor,
        spread_bps=model.spread_bps * factor,
        impact_k=model.impact_k * factor,
    )


def make_config(spec: StrategySpec, costs: CostModel | None = None) -> BacktestConfig:
    return BacktestConfig(
        initial_cash=INITIAL_CASH,
        cost_model=costs or cost_model_for(spec),
        allow_short=False,
        clip_buys_to_cash=True,
    )


def simulate(
    spec: StrategySpec,
    panel: Any,
    *,
    costs: CostModel | None = None,
    delayed: bool = False,
    start: datetime | None = None,
) -> Run:
    """Backtest `spec`, keeping only bars from its first possible decision (or `start`) onward."""
    strategy = _DelayedStrategy(spec) if delayed else SpecStrategy(spec)
    result = BacktestEngine(make_config(spec, costs)).run(panel, strategy)
    dates = [p.timestamp for p in result.equity_curve]
    if not strategy.weight_log:
        raise ValueError("Not enough history for this strategy to make a single decision")
    symbols = [s for s in panel.symbols if s in spec.universe]
    cols = {s: i for i, s in enumerate(symbols)}
    weights = np.zeros((len(dates), len(symbols)))
    offset = len(dates) - len(strategy.weight_log)
    for i, (_, row) in enumerate(strategy.weight_log):
        for sym, w in row.items():
            weights[offset + i, cols[sym]] = w

    closes = panel._fill("closes")
    listed = np.all(np.isfinite(closes[:, [panel.sym_to_idx[s] for s in spec.symbols()]]), axis=1)
    first = max(offset, int(np.argmax(listed)) if listed.any() else len(dates))
    if isinstance(spec.signal, LearnedRank) and weights.any():
        first = max(first, int(np.argmax(weights.any(axis=1))))  # no model exists before this
    if start is not None:
        first = max(first, next((i for i, d in enumerate(dates) if d >= start), len(dates)) - 1)
    if len(dates) - first < 60:
        raise ValueError("Not enough history after the warm-up period to judge this strategy")
    equity = np.array([p.equity for p in result.equity_curve[first:]])
    bench = closes[first:, panel.sym_to_idx[spec.benchmark]]
    return Run(
        dates=dates[first + 1 :],
        returns=equity[1:] / equity[:-1] - 1.0,
        benchmark=bench[1:] / bench[:-1] - 1.0,
        weights=weights[first:-1],
        symbols=symbols,
        result=result,
    )


def timing_test(run: Run, panel: Any, *, draws: int = 1000, seed: int = 11) -> float:
    """P-value for "the same positions, held at random other times, would have done as well".

    Positions are shifted in time as one block, which keeps their exposure, turnover and
    persistence and destroys only their alignment with subsequent returns.
    """
    closes = panel._fill("closes")[:, [panel.sym_to_idx[s] for s in run.symbols]]
    n = len(run.returns)
    rets = closes[-n:] / closes[-n - 1 : -1] - 1.0
    if n < 260 or not np.any(run.weights):
        return 1.0

    def score(weights: Array) -> float:
        pnl = np.einsum("ij,ij->i", weights, rets)
        std = pnl.std()
        return float(pnl.mean() / std) if std > 1e-12 else 0.0

    actual = score(run.weights)
    shifts = np.random.default_rng(seed).integers(21, n - 21, size=draws)
    better = sum(score(np.roll(run.weights, int(k), axis=0)) >= actual for k in shifts)
    return (better + 1) / (draws + 1)


_TUNABLE = {
    "window", "lookback", "skip", "top_k", "stop_loss", "take_profit", "trailing_stop",
    "max_hold_bars", "target_volatility", "vol_window", "multiplier", "min_score", "right",
    "horizon",
}  # fmt: skip


def neighbours(spec: StrategySpec, pct: float = 0.20) -> list[tuple[str, StrategySpec]]:
    """Every valid spec that differs from `spec` by moving one numeric parameter by +/-pct."""
    raw = spec.model_dump(mode="json")
    slow = isinstance(spec.signal, LearnedRank)
    found: list[tuple[str, StrategySpec]] = []

    def visit(node: Any, path: tuple[str | int, ...]) -> None:
        items = node.items() if isinstance(node, dict) else enumerate(node)
        for key, value in items:
            here = (*path, key)
            if isinstance(value, dict | list):
                visit(value, here)
            elif (
                key in _TUNABLE
                and isinstance(value, int | float)
                and not isinstance(value, bool)
                and value != 0
                and not (key == "multiplier" and value == 1.0)
                and not (key == "vol_window" and not _uses_vol(spec))
                and not (slow and key not in {"horizon", "top_k"})
            ):
                for sign in (-1, 1):
                    moved: float
                    if key == "multiplier":  # 0.98 means "2% below": perturb the 2%, not the 98%
                        moved = 1.0 + (value - 1.0) * (1 + sign * pct)
                    elif isinstance(value, int):
                        step = max(1, round(abs(value) * pct))
                        moved = value + sign * step
                    else:
                        moved = value * (1 + sign * pct)
                    clone = json.loads(json.dumps(raw))
                    target = clone
                    for part in here[:-1]:
                        target = target[part]
                    target[here[-1]] = moved
                    try:
                        candidate = StrategySpec.model_validate(clone)
                    except ValidationError:
                        continue
                    label = f"{_label(here)}: {value:g} to {moved:.4g}"
                    found.append((label, candidate))

    visit(raw, ())
    return found


def _uses_vol(spec: StrategySpec) -> bool:
    return spec.sizing.method == "inverse_vol" or spec.sizing.target_volatility is not None


_NAMES = {
    "top_k": "number held",
    "lookback": "look-back days",
    "window": "days",
    "skip": "skipped days",
    "vol_window": "volatility days",
    "multiplier": "buffer",
    "right": "threshold",
    "min_score": "minimum score",
    "max_hold_bars": "longest hold",
}


def _label(path: tuple[str | int, ...]) -> str:
    """Name a setting the way a person would: "sell rule 1 days", "number held"."""
    section = {"entry": "buy rule", "exit": "sell rule", "scores": "momentum", "regime": "filter"}
    prefix = " ".join(section[str(p)] for p in path if str(p) in section)
    number = next((f" {int(p) + 1}" for p in reversed(path) if isinstance(p, int)), "")
    name = _NAMES.get(str(path[-1]), str(path[-1]).replace("_", " "))
    text = f"{prefix}{number} {name}" if prefix else name
    return text[0].upper() + text[1:]


# -- the lab -------------------------------------------------------------------------------------


class EvidenceLab:
    """Runs evaluations and keeps every result, including the bad ones."""

    def __init__(self, data_dir: Path, history: HistoryStore) -> None:
        self.data_dir = Path(data_dir)
        self.history = history
        self.runs_dir = self.data_dir / "research" / "runs"
        self.registry = TrialRegistry(self.data_dir / "research")
        self.guard = HoldoutGuard(self.data_dir / "research", holdout_fraction=HOLDOUT_FRACTION)
        self._pins = self.data_dir / "research" / "holdout_pins.json"

    # Sealed holdout ------------------------------------------------------------------------

    def holdout_cutoff(self, spec: StrategySpec, bars: pl.DataFrame) -> datetime:
        """Seal date for this universe, fixed the first time the universe is studied."""
        key = ",".join(sorted(spec.universe))
        pins: dict[str, str] = (
            json.loads(self._pins.read_text(encoding="utf-8")) if self._pins.exists() else {}
        )
        if key not in pins:
            first_dates = bars.group_by("symbol").agg(pl.col("event_time").min())
            common: datetime = first_dates["event_time"].max()  # type: ignore[assignment]
            days = bars.filter(pl.col("event_time") >= common)["event_time"].unique().sort()
            if len(days) < 750:
                raise ValueError(
                    "These symbols share less than three years of history, which is too little "
                    "to test a daily strategy"
                )
            pins[key] = days[int(len(days) * (1 - HOLDOUT_FRACTION))].isoformat()
            atomic_write_text(self._pins, json.dumps(pins, indent=2, sort_keys=True))
        return datetime.fromisoformat(pins[key])

    def record_trial(self, spec: StrategySpec, returns: Array) -> None:
        """Count this idea as an attempt. Re-running the same logic is not a new attempt."""
        params = {"fingerprint": spec.fingerprint()}
        known = {t.params.get("fingerprint") for t in self.registry.load_trials(spec.family())}
        if params["fingerprint"] not in known:
            per_period_sharpe, _, _ = sample_moments(returns)
            self.registry.log_trial(
                strategy_family=spec.family(),
                params=dict(params),
                sharpe=per_period_sharpe,
                bars=int(returns.size),
            )

    def returns_of(self, spec: StrategySpec) -> Run:
        """Plain backtest on unsealed history, for callers that need the daily returns."""
        bars, _ = self.history.panel(spec.symbols())
        research = bars.filter(pl.col("event_time") < self.holdout_cutoff(spec, bars))
        return simulate(spec, prepare_panel(research, make_config(spec)))

    # Full evaluation -----------------------------------------------------------------------

    def evaluate(
        self,
        spec: StrategySpec,
        *,
        strategy_id: str | None = None,
        pbo: float | None = None,
        progress: Progress | None = None,
        save: bool = True,
    ) -> EvidenceReport:
        """Produce the evidence report on unsealed history only."""
        t0 = time.perf_counter()
        tell = progress or (lambda _f, _m: None)
        tell(0.02, "Loading price history")
        bars, metas = self.history.panel(spec.symbols())
        cutoff = self.holdout_cutoff(spec, bars)
        research = bars.filter(pl.col("event_time") < cutoff)
        config = make_config(spec)
        panel = prepare_panel(research, config)
        bpy = panel.bars_per_year

        tell(0.08, "Running the backtest")
        run = simulate(spec, panel)
        n = run.returns.size
        split = int(n * (1 - VALIDATION_FRACTION))
        overall = compute_stats(run.returns, run.dates, bpy)
        bench = compute_stats(run.benchmark, run.dates, bpy)
        in_sample = compute_stats(run.returns[:split], run.dates[:split], bpy)
        validation = compute_stats(run.returns[split:], run.dates[split:], bpy)
        self.record_trial(spec, run.returns)

        family_trials = self.registry.load_trials(spec.family())
        spread = self.registry.sharpe_variance(spec.family()) if len(family_trials) >= 5 else None
        dsr = deflated_sharpe_ratio(
            run.returns, num_trials=len(family_trials), trial_sr_variance=spread
        )

        tell(0.2, "Checking whether the timing beats luck")
        timing = None if spec.signal.kind == "allocation" else timing_test(run, panel)

        variants = neighbours(spec)
        perturbed: list[dict[str, Any]] = []
        for i, (label, variant) in enumerate(variants):
            tell(0.25 + 0.45 * i / max(len(variants), 1), f"Nudging {label}")
            try:
                v = simulate(variant, panel, start=run.dates[0])
            except ValueError:
                continue
            perturbed.append(
                {"change": label, "sharpe": compute_stats(v.returns, v.dates, bpy).sharpe}
            )

        stressed: list[dict[str, Any]] = []
        base_costs = cost_model_for(spec)
        scenarios: list[tuple[str, CostModel, bool]] = [
            ("No costs", scale_costs(base_costs, 0.0), False),
            ("Normal costs", base_costs, False),
            ("Double costs", scale_costs(base_costs, 2.0), False),
            ("Triple costs", scale_costs(base_costs, 3.0), False),
            ("One day late", base_costs, True),
        ]
        for i, (label, model, delayed) in enumerate(scenarios):
            tell(0.72 + 0.04 * i, f"Stress test: {label.lower()}")
            s = simulate(spec, panel, costs=model, delayed=delayed, start=run.dates[0])
            st = compute_stats(s.returns, s.dates, bpy)
            stressed.append({"scenario": label, "sharpe": st.sharpe, "cagr": st.cagr})

        tell(0.93, "Simulating alternative histories")
        monte = block_bootstrap_monte_carlo(
            run.returns, block_size=21, n_simulations=500, bars_per_year=bpy
        )
        beta, alpha, alpha_t = _regress(run.returns, run.benchmark, bpy)
        details = _trade_details(run, spec)
        checks = _checks(
            spec=spec,
            overall=overall,
            bench=bench,
            in_sample=in_sample,
            validation=validation,
            trades=details["trade_count"],
            dsr=dsr.dsr,
            trials=len(family_trials),
            pbo=pbo,
            timing=timing,
            perturbed=perturbed,
            stressed=stressed,
            monte=monte,
            alpha_t=alpha_t,
        )
        bias = survivorship_warning(spec.universe)
        warnings = [bias] if bias else []
        warnings += [
            f"{m.symbol}: prices could not be refreshed; data ends {m.last_bar:%d %b %Y}."
            for m in metas
            if m.stale
        ]
        digest = hashlib.sha256("|".join(sorted(m.fingerprint for m in metas)).encode())
        report = EvidenceReport(
            id=f"{datetime.now(tz=UTC):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:6]}",
            created_at=datetime.now(tz=UTC),
            engine_version=__version__,
            strategy_id=strategy_id,
            spec=spec,
            spec_fingerprint=spec.fingerprint(),
            family=spec.family(),
            rules=spec.describe(),
            data=[m.model_dump(mode="json") for m in metas],
            data_fingerprint=digest.hexdigest()[:16],
            cost_model=base_costs.name,
            warnings=warnings,
            start=run.dates[0],
            validation_start=run.dates[split],
            holdout_start=cutoff,
            end=run.dates[-1],
            strategy=overall,
            benchmark=bench,
            in_sample=in_sample,
            validation=validation,
            beta=beta,
            alpha_annual=alpha,
            alpha_t_stat=alpha_t,
            curve=_curve(run),
            yearly=_by_period(run, lambda d: (d.year, 0)),
            monthly=_by_period(run, lambda d: (d.year, d.month)),
            stress=_stress(run),
            dsr=dsr.dsr,
            trials=len(family_trials),
            pbo=pbo,
            timing_p_value=timing,
            perturbations=perturbed,
            cost_stress=stressed,
            monte_carlo=monte,
            checks=checks,
            verdict=_verdict(checks),
            elapsed_seconds=round(time.perf_counter() - t0, 2),
            **details,
        )
        if save:
            self._write(report)
        tell(1.0, "Done")
        return report

    def open_holdout(self, run_id: str) -> EvidenceReport:
        """Use the single permitted look at the sealed data for this strategy's logic."""
        report = self.get(run_id)
        spec = report.spec
        bars, _ = self.history.panel(spec.symbols())
        cutoff = report.holdout_start

        def evaluator(_sealed: pl.DataFrame) -> tuple[HoldoutOutcome, dict[str, object]]:
            # Indicators need earlier bars to warm up; only returns after the seal are scored.
            panel = prepare_panel(bars, make_config(spec))
            run = simulate(spec, panel, start=cutoff)
            mine = compute_stats(run.returns, run.dates, panel.bars_per_year)
            other = compute_stats(run.benchmark, run.dates, panel.bars_per_year)
            floor = 0.5 * report.strategy.sharpe
            passed = mine.sharpe > 0 and mine.sharpe >= floor and report.strategy.sharpe > 0
            summary = (
                f"On data it had never seen, Sharpe was {mine.sharpe:.2f} against "
                f"{report.strategy.sharpe:.2f} in research. "
                + (
                    "The result held up."
                    if passed
                    else "It lost more than half its quality, so research got lucky."
                )
            )
            outcome = HoldoutOutcome(
                opened_at=datetime.now(tz=UTC),
                start=run.dates[0],
                end=run.dates[-1],
                strategy=mine,
                benchmark=other,
                passed=passed,
                summary=summary,
                curve=_curve(run),
            )
            return outcome, {"sharpe": mine.sharpe, "cagr": mine.cagr, "passed": passed}

        outcome = self.guard.evaluate_holdout_once(
            strategy_id=report.family,
            version=report.spec_fingerprint,
            full_bars=bars,
            evaluator=evaluator,
            cutoff=cutoff,
        )
        updated = report.model_copy(update={"holdout": outcome})
        self._write(updated)
        return updated

    # Storage -------------------------------------------------------------------------------

    def _write(self, report: EvidenceReport) -> None:
        atomic_write_text(self.runs_dir / f"{report.id}.json", report.model_dump_json())

    def get(self, run_id: str) -> EvidenceReport:
        path = self.runs_dir / f"{Path(run_id).name}.json"
        if not path.exists():
            raise KeyError(f"No such run: {run_id}")
        return EvidenceReport.model_validate_json(path.read_text(encoding="utf-8"))

    def list_runs(self, limit: int = 200) -> list[dict[str, Any]]:
        """Newest first. Unreadable files are skipped rather than hiding all the others."""
        if not self.runs_dir.exists():
            return []
        rows: list[dict[str, Any]] = []
        for path in sorted(self.runs_dir.glob("*.json"), reverse=True)[:limit]:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                rows.append(
                    {
                        "id": raw["id"],
                        "created_at": raw["created_at"],
                        "name": raw["spec"]["name"],
                        "kind": raw["spec"]["signal"]["kind"],
                        "universe": raw["spec"]["universe"],
                        "strategy_id": raw["strategy_id"],
                        "spec_fingerprint": raw["spec_fingerprint"],
                        "grade": raw["verdict"]["grade"],
                        "headline": raw["verdict"]["headline"],
                        "sharpe": raw["strategy"]["sharpe"],
                        "cagr": raw["strategy"]["cagr"],
                        "max_drawdown": raw["strategy"]["max_drawdown"],
                        "benchmark_sharpe": raw["benchmark"]["sharpe"],
                        "checks_passed": sum(c["passed"] for c in raw["checks"]),
                        "checks_total": len(raw["checks"]),
                        "holdout": (raw["holdout"] or {}).get("passed"),
                        "spark": [
                            p["strategy"] for p in raw["curve"][:: max(1, len(raw["curve"]) // 40)]
                        ],
                    }
                )
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return rows


# -- report pieces -------------------------------------------------------------------------------


def _curve(run: Run) -> list[dict[str, Any]]:
    mine, other = np.cumprod(1 + run.returns), np.cumprod(1 + run.benchmark)
    dd = mine / np.maximum.accumulate(np.maximum(mine, 1.0)) - 1
    dd_other = other / np.maximum.accumulate(np.maximum(other, 1.0)) - 1
    gross = run.weights.sum(axis=1)
    keep = sorted({*range(0, mine.size, max(1, mine.size // _CURVE_POINTS)), mine.size - 1})
    return [
        {
            "date": run.dates[i].date().isoformat(),
            "strategy": round(float(mine[i]), 5),
            "benchmark": round(float(other[i]), 5),
            "drawdown": round(float(dd[i]), 5),
            "benchmark_drawdown": round(float(dd_other[i]), 5),
            "exposure": round(float(gross[i]), 4),
        }
        for i in keep
    ]


def _by_period(run: Run, key: Callable[[datetime], tuple[int, int]]) -> list[dict[str, Any]]:
    groups: dict[tuple[int, int], list[int]] = {}
    for i, d in enumerate(run.dates):
        groups.setdefault(key(d), []).append(i)
    return [
        {
            "year": year,
            "month": month or None,
            "strategy": round(_compound(run.returns[idx]), 5),
            "benchmark": round(_compound(run.benchmark[idx]), 5),
        }
        for (year, month), idx in sorted(groups.items())
    ]


def _stress(run: Run) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name, start, end in STRESS_PERIODS:
        lo, hi = (datetime.fromisoformat(x).replace(tzinfo=UTC) for x in (start, end))
        idx = [i for i, d in enumerate(run.dates) if lo < d <= hi]
        if len(idx) >= 15 and run.dates[0] <= lo:
            out.append(
                {
                    "name": name,
                    "start": start,
                    "end": end,
                    "strategy": _compound(run.returns[idx]),
                    "benchmark": _compound(run.benchmark[idx]),
                }
            )
    return out


def _trade_details(run: Run, spec: StrategySpec) -> dict[str, Any]:
    trades = [t for t in run.result.trades if t.exit_time >= run.dates[0]]
    wins = sum(t.net_pnl for t in trades if t.net_pnl > 0)
    losses = -sum(t.net_pnl for t in trades if t.net_pnl < 0)
    pnl: dict[str, float] = dict.fromkeys(run.symbols, 0.0)
    counts: dict[str, int] = dict.fromkeys(run.symbols, 0)
    for t in trades:
        pnl[t.symbol] += t.net_pnl
        counts[t.symbol] += 1
    years = max((run.dates[-1] - run.dates[0]).days / 365.25, 0.01)
    equity = {p.timestamp: p.equity for p in run.result.equity_curve}
    traded = sum(
        f.notional / equity[f.timestamp] for f in run.result.fills if f.timestamp >= run.dates[0]
    )
    return {
        "exposure": float(run.weights.sum(axis=1).mean()),
        "turnover_annual": traded / 2 / years,
        "total_costs": run.result.cost_breakdown["total"],
        "trade_count": len(trades),
        "hit_rate": sum(t.net_pnl > 0 for t in trades) / len(trades) if trades else 0.0,
        "profit_factor": min(wins / losses, 999.0) if losses > 0 else (999.0 if wins else 0.0),
        "avg_hold_days": (
            sum(t.holding_seconds for t in trades) / len(trades) / 86_400 if trades else 0.0
        ),
        "contributions": [
            {"symbol": s, "pnl": round(pnl[s], 2), "trades": counts[s]}
            for s in sorted(run.symbols, key=lambda s: -pnl[s])
        ],
        "trades": [
            {
                "symbol": t.symbol,
                "entry_date": t.entry_time.date().isoformat(),
                "exit_date": t.exit_time.date().isoformat(),
                "entry_price": round(t.entry_price, 4),
                "exit_price": round(t.exit_price, 4),
                "quantity": round(t.quantity, 6),
                "net_pnl": round(t.net_pnl, 2),
                "return": round(t.exit_price / t.entry_price - 1, 5),
                "days": round(t.holding_seconds / 86_400),
            }
            for t in trades[-250:][::-1]
        ],
    }


def _checks(
    *,
    spec: StrategySpec,
    overall: Stats,
    bench: Stats,
    in_sample: Stats,
    validation: Stats,
    trades: int,
    dsr: float,
    trials: int,
    pbo: float | None,
    timing: float | None,
    perturbed: list[dict[str, Any]],
    stressed: list[dict[str, Any]],
    monte: MonteCarloResult,
    alpha_t: float,
) -> list[Check]:
    min_years = 4.0 if spec.crypto else 8.0
    by_name = {row["scenario"]: row["sharpe"] for row in stressed}
    median = float(np.median([p["sharpe"] for p in perturbed])) if perturbed else overall.sharpe
    worst = min((p["sharpe"] for p in perturbed), default=overall.sharpe)
    drawdown = -monte.max_drawdown.p05
    checks = [
        Check(
            id="history",
            label="Enough history",
            passed=overall.years >= min_years,
            critical=False,
            value=f"{overall.years:.1f} years",
            threshold=f"at least {min_years:.0f} years",
            why="Short histories cover too few market conditions to mean much.",
        ),
        Check(
            id="trades",
            label="Enough trades",
            passed=trades >= 30,
            critical=False,
            value=f"{trades:,}",
            threshold="at least 30",
            why="A handful of trades can look brilliant by accident.",
        ),
        Check(
            id="sharpe",
            label="Return for the risk, after costs",
            passed=overall.sharpe >= 0.5,
            critical=True,
            value=f"Sharpe {overall.sharpe:.2f}",
            threshold="at least 0.50",
            why="Sharpe is yearly return divided by yearly volatility.",
        ),
        Check(
            id="benchmark",
            label=f"Better risk-adjusted than holding {spec.benchmark}",
            passed=overall.sharpe > bench.sharpe,
            critical=True,
            value=f"{overall.sharpe:.2f} vs {bench.sharpe:.2f}",
            threshold="higher than the benchmark",
            why="If simply holding the market does as well, the strategy adds nothing.",
        ),
        Check(
            id="alpha",
            label="The edge is statistically clear",
            passed=alpha_t >= 2.0,
            critical=False,
            value=f"t = {alpha_t:.1f}",
            threshold="2.0 or higher",
            why=(
                "Return left over after removing market exposure, in units of its own uncertainty. "
                "Below 2 it could easily be noise."
            ),
        ),
        Check(
            id="validation",
            label="Still works in the later period",
            passed=validation.sharpe > 0 and validation.sharpe >= 0.5 * in_sample.sharpe,
            critical=True,
            value=f"{validation.sharpe:.2f} later vs {in_sample.sharpe:.2f} earlier",
            threshold="keeps at least half",
            why="Edges found by accident usually fade as soon as the period changes.",
        ),
        Check(
            id="dsr",
            label="Not explained by trying many ideas",
            passed=dsr >= 0.95,
            critical=False,
            value=f"{dsr:.1%} after {trials} attempt{'s' if trials != 1 else ''}",
            threshold="at least 95%",
            why=(
                "The deflated Sharpe ratio is the chance the edge is real, given how many variants "
                "were tried on these symbols."
            ),
        ),
        Check(
            id="perturbation",
            label="Survives small parameter changes",
            passed=worst > 0 and median >= 0.7 * overall.sharpe,
            critical=True,
            value=f"worst {worst:.2f}, median {median:.2f}",
            threshold="median keeps 70%, none below 0",
            why="A real effect does not vanish when a setting moves by 20%.",
        ),
        Check(
            id="costs",
            label="Survives double trading costs",
            passed=by_name["Double costs"] > 0 and by_name["Double costs"] >= 0.7 * overall.sharpe,
            critical=True,
            value=f"Sharpe {by_name['Double costs']:.2f}",
            threshold="keeps at least 70%",
            why="Real fills are often worse than modelled ones.",
        ),
        Check(
            id="delay",
            label="Survives trading one day late",
            passed=by_name["One day late"] > 0 and by_name["One day late"] >= 0.5 * overall.sharpe,
            critical=False,
            value=f"Sharpe {by_name['One day late']:.2f}",
            threshold="keeps at least half",
            why="Missed or late orders happen. The idea should not depend on perfect timing.",
        ),
        Check(
            id="drawdown",
            label="Bearable worst case",
            passed=drawdown <= 0.35,
            critical=False,
            value=f"-{drawdown:.0%}",
            threshold="no worse than -35%",
            why="In 1 of 20 reshuffled histories the drop from the peak was at least this deep.",
        ),
    ]
    if timing is not None:
        checks.append(
            Check(
                id="timing",
                label="Timing beats luck",
                passed=timing <= 0.05,
                critical=False,
                value=f"p = {timing:.3f}",
                threshold="0.05 or lower",
                why=(
                    "How often the same positions, moved to random other dates, did at least as "
                    "well."
                ),
            )
        )
    if pbo is not None:
        checks.append(
            Check(
                id="pbo",
                label="Picking the winner was not overfitting",
                passed=pbo <= 0.30,
                critical=True,
                value=f"{pbo:.0%}",
                threshold="30% or lower",
                why=(
                    "How often the best candidate in one half of history was below average in "
                    "the other half."
                ),
            )
        )
    return checks


def _verdict(checks: list[Check]) -> Verdict:
    failed = [c for c in checks if not c.passed]
    critical = [c for c in failed if c.critical]
    names = ", ".join(c.label.lower() for c in failed[:3])
    if not failed:
        return Verdict(
            grade="strong",
            headline="Passes every check",
            summary=(
                "Good enough to open the sealed data and start paper trading. "
                "Past results still do not guarantee future ones."
            ),
        )
    if not critical and len(failed) <= 2:
        return Verdict(
            grade="promising",
            headline="Promising, with open questions",
            summary=f"Core checks hold. Still failing: {names}. Paper trade before believing it.",
        )
    if len(critical) <= 1 and len(failed) <= 4:
        return Verdict(
            grade="weak",
            headline="Weak evidence",
            summary=f"Failing: {names}. Do not put money behind this version.",
        )
    return Verdict(
        grade="fail",
        headline="Does not hold up",
        summary=f"Fails {len(failed)} of {len(checks)} checks, including: {names}.",
    )
