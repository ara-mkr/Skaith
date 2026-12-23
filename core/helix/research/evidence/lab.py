from __future__ import annotations

import hashlib
import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl

from helix import __version__
from helix.backtest.costs import CostModel
from helix.backtest.engine import prepare_panel
from helix.data.history import HistoryStore
from helix.fsio import atomic_write_text
from helix.research.catalog import survivorship_warning
from helix.research.evidence.checks import _checks
from helix.research.evidence.constants import HOLDOUT_FRACTION, VALIDATION_FRACTION, Array, Progress
from helix.research.evidence.models import EvidenceReport, HoldoutOutcome
from helix.research.evidence.neighbours import neighbours
from helix.research.evidence.sections import _by_period, _curve, _stress, _trade_details
from helix.research.evidence.simulate import Run, cost_model_for, make_config, scale_costs, simulate
from helix.research.evidence.stats import _regress, compute_stats
from helix.research.evidence.timing import timing_test
from helix.research.evidence.verdict import _verdict
from helix.research.spec import StrategySpec
from helix.validation.holdout import HoldoutGuard
from helix.validation.robustness import block_bootstrap_monte_carlo
from helix.validation.statistics import deflated_sharpe_ratio, sample_moments
from helix.validation.trials import TrialRegistry


def _evenly(points: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """At most `count` points, evenly spaced, always with the first and the last."""
    if len(points) <= count:
        return points
    return [points[round(i * (len(points) - 1) / (count - 1))] for i in range(count)]


class EvidenceLab:
    """Runs evaluations and keeps every result, including the bad ones."""

    def __init__(self, data_dir: Path, history: HistoryStore) -> None:
        self.data_dir = Path(data_dir)
        self.history = history
        self.runs_dir = self.data_dir / "research" / "runs"
        self.registry = TrialRegistry(self.data_dir / "research")
        self.guard = HoldoutGuard(self.data_dir / "research", holdout_fraction=HOLDOUT_FRACTION)
        self._pins = self.data_dir / "research" / "holdout_pins.json"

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
                line = _evenly(raw["curve"], 40)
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
                        "benchmark": raw["spec"]["benchmark"],
                        "spark": [p["strategy"] for p in line],
                        "benchmark_spark": [p["benchmark"] for p in line],
                        "seen_from": line[0]["date"] if line else None,
                        "seen_to": line[-1]["date"] if line else None,
                    }
                )
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return rows
