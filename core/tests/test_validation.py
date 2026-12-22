"""Tests and Phase 3 anti-overfitting acceptance checks."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from helix.backtest import ZERO_COSTS, BacktestConfig, BacktestEngine, compute_metrics
from helix.domain.trading import OrderSide, Signal
from helix.strategies.base import BarSlice, Context
from helix.validation import (
    HoldoutAlreadyUsedError,
    HoldoutGuard,
    HoldoutViolationError,
    TrialRegistry,
    analyze_regimes,
    block_bootstrap_monte_carlo,
    combinatorial_purged_kfold_splits,
    deflated_sharpe_ratio,
    parameter_perturbation_check,
    probability_of_backtest_overfitting,
    purged_kfold_splits,
    run_walk_forward,
    trade_bootstrap_monte_carlo,
)


def _make_trending_universe(n_assets: int = 12, n_days: int = 900, seed: int = 7) -> pl.DataFrame:
    """Create synthetic multi-asset bars with slow-moving persistent drift regimes."""
    rng = np.random.default_rng(seed)
    start = datetime(2018, 1, 2, tzinfo=UTC)
    times = [start + timedelta(days=i) for i in range(n_days)]
    frames = []
    for a in range(n_assets):
        # Persistent AR(1) drift yields realistic cross-sectional/time-series momentum.
        drift = np.zeros(n_days)
        val = rng.normal(0.0, 0.001)
        for t in range(n_days):
            val = 0.992 * val + rng.normal(0.0, 0.00025)
            drift[t] = val
        rets = drift + rng.normal(0.0002, 0.010, size=n_days)
        closes = 100.0 * np.exp(np.cumsum(rets))
        opens = np.concatenate([[100.0], closes[:-1]])
        frames.append(
            pl.DataFrame(
                {
                    "symbol": [f"ETF{a:02d}"] * n_days,
                    "event_time": times,
                    "open": opens,
                    "high": np.maximum(opens, closes) * 1.005,
                    "low": np.minimum(opens, closes) * 0.995,
                    "close": closes,
                    "volume": np.full(n_days, 10_000_000.0),
                }
            )
        )
    return pl.concat(frames, how="vertical")


class _SimpleMomentumStrategy:
    """12-1 style cross-sectional momentum benchmark."""

    def __init__(
        self,
        symbols: list[str],
        *,
        lookback: int = 252,
        skip: int = 21,
        top_k: int = 4,
        rebal_every: int = 21,
    ) -> None:
        self.name = f"mom_{lookback}_{skip}"
        self._symbols = symbols
        self._lookback = lookback
        self._skip = skip
        self._top_k = top_k
        self._rebal_every = rebal_every
        self._step = 0

    def warmup_bars(self) -> int:
        return self._lookback + 1

    def on_bar(self, ctx: Context, bars: BarSlice) -> list[Signal]:
        self._step += 1
        if (self._step - 1) % self._rebal_every != 0:
            return []
        hist = ctx.data.get(self._symbols, as_of=ctx.now, lookback=self._lookback)
        scores: list[tuple[float, str, float]] = []
        for sym in self._symbols:
            col = hist.filter(pl.col("symbol") == sym)["close"].to_numpy()
            if col.size < self._lookback:
                continue
            ret_12_1 = float(col[-self._skip - 1] / col[0] - 1.0)
            scores.append((ret_12_1, sym, float(col[-1])))
        if not scores:
            return []
        scores.sort(reverse=True)
        selected = {sym for _, sym, _ in scores[: self._top_k]}
        price_map = {sym: px for _, sym, px in scores}
        target_dollars = (ctx.equity * 0.95) / max(len(selected), 1)
        for sym in self._symbols:
            cur_qty = ctx.position_qty(sym)
            if sym not in selected and cur_qty > 0.0:
                ctx.submit_order(sym, OrderSide.SELL, cur_qty, strategy_name=self.name)
            elif sym in selected:
                desired_qty = math.floor(target_dollars / price_map[sym])
                delta = desired_qty - cur_qty
                if delta > 0.0:
                    ctx.submit_order(sym, OrderSide.BUY, delta, strategy_name=self.name)
                elif delta < 0.0:
                    ctx.submit_order(sym, OrderSide.SELL, abs(delta), strategy_name=self.name)
        return [Signal(s, ctx.now, 1.0, self.name) for s in sorted(selected)]


def test_overfit_random_100_variants_flagged_by_dsr_or_pbo() -> None:
    """Acceptance: best of 100 random noise variants MUST be flagged (DSR<0.5 or PBO>0.5)."""
    rng = np.random.default_rng(2026)
    returns_mat = rng.normal(0.0, 0.01, size=(500, 100))
    sharpes = np.mean(returns_mat, axis=0) / np.std(returns_mat, axis=0, ddof=1)
    best_idx = int(np.argmax(sharpes))

    dsr_res = deflated_sharpe_ratio(
        returns_mat[:, best_idx],
        num_trials=100,
        trial_sr_variance=float(np.var(sharpes, ddof=1)),
    )
    pbo_res = probability_of_backtest_overfitting(returns_mat, n_blocks=8)
    assert dsr_res.dsr < 0.5 or pbo_res.pbo > 0.5


def test_robust_12_1_momentum_benchmark_passes_and_perturbation_stable() -> None:
    """Acceptance: 12-1 momentum across broad universe passes DSR/PBO & +/-20% stability."""
    bars = _make_trending_universe(n_assets=12, n_days=900, seed=11)
    symbols = [f"ETF{i:02d}" for i in range(12)]
    engine = BacktestEngine(BacktestConfig(initial_cash=100_000.0, cost_model=ZERO_COSTS))

    def eval_lookback(params: dict[str, float | int]) -> float:
        res = engine.run(
            bars,
            _SimpleMomentumStrategy(
                symbols,
                lookback=int(params["lookback"]),
                skip=int(params["skip"]),
            ),
        )
        return compute_metrics(res).sharpe

    pert = parameter_perturbation_check(
        {"lookback": 252, "skip": 21}, eval_lookback, perturbation_pct=0.20
    )
    assert pert.baseline_sharpe > 0.0
    assert pert.passed is True

    # Build a returns matrix of the 12-1 family vs clearly weak random noise baselines.
    base_res = engine.run(bars, _SimpleMomentumStrategy(symbols, lookback=252, skip=21))
    eq = np.array([pt.equity for pt in base_res.equity_curve], dtype=np.float64)
    mom_rets = eq[1:] / eq[:-1] - 1.0
    rng = np.random.default_rng(123)
    variants = np.column_stack(
        [
            mom_rets,
            rng.normal(0.0, 0.01, size=(mom_rets.size, 3)),
        ]
    )
    dsr_res = deflated_sharpe_ratio(mom_rets, num_trials=4)
    pbo_res = probability_of_backtest_overfitting(variants, n_blocks=8)
    assert dsr_res.dsr >= 0.5
    assert pbo_res.pbo <= 0.5


def test_holdout_guard_seals_and_logs_single_access(tmp_path: Path) -> None:
    bars = _make_trending_universe(n_assets=1, n_days=100, seed=1)
    guard = HoldoutGuard(tmp_path, holdout_fraction=0.20)
    research = guard.research_slice(bars)
    assert research.height == 80
    guard.assert_no_holdout_leak(research, bars)

    with pytest.raises(HoldoutViolationError):
        guard.assert_no_holdout_leak(bars, bars)

    score = guard.evaluate_holdout_once(
        strategy_id="mom",
        version="v1",
        full_bars=bars,
        evaluator=lambda df: (df.height, {"rows": df.height}),
    )
    assert score == 20
    assert guard.has_been_used("mom", "v1") is True
    assert len(guard.load_access_log()) == 1

    with pytest.raises(HoldoutAlreadyUsedError):
        guard.evaluate_holdout_once(
            strategy_id="mom",
            version="v1",
            full_bars=bars,
            evaluator=lambda df: (df.height, {"rows": df.height}),
        )


def test_trial_registry_auto_counts_and_variance(tmp_path: Path) -> None:
    reg = TrialRegistry(tmp_path)
    assert reg.trial_count() == 0
    assert reg.sharpe_variance() == 0.0
    reg.log_trial(strategy_family="mom", params={"lookback": 100}, sharpe=0.5, bars=250)
    reg.log_trial(strategy_family="mom", params={"lookback": 200}, sharpe=1.5, bars=250)
    reg.log_trial(strategy_family="mr", params={"rsi": 2}, sharpe=-0.2, bars=250)
    assert reg.trial_count() == 3
    assert reg.trial_count("mom") == 2
    assert reg.sharpe_variance("mom") == pytest.approx(0.5)


def test_purged_kfold_and_cpcv_have_no_interval_overlap() -> None:
    base = datetime(2024, 1, 1, tzinfo=UTC)
    starts = [base + timedelta(days=i) for i in range(60)]
    ends = [s + timedelta(days=3) for s in starts]

    folds = list(purged_kfold_splits(starts, ends, n_splits=5, embargo_pct=0.05))
    assert len(folds) == 5
    for fold in folds:
        assert set(fold.train_indices.tolist()).isdisjoint(set(fold.test_indices.tolist()))
        for tr_i in fold.train_indices:
            for te_i in fold.test_indices:
                # No overlapping label intervals allowed.
                assert ends[int(tr_i)] < starts[int(te_i)] or starts[int(tr_i)] > ends[int(te_i)]

    cpcv = list(combinatorial_purged_kfold_splits(starts, ends, n_groups=6, n_test_groups=2))
    assert len(cpcv) == 15  # C(6, 2)


def test_walk_forward_monte_carlo_and_regimes() -> None:
    bars = _make_trending_universe(n_assets=1, n_days=300, seed=5)

    def factory(_train_df: pl.DataFrame) -> tuple[_SimpleMomentumStrategy, dict[str, object]]:
        return (
            _SimpleMomentumStrategy(["ETF00"], lookback=30, skip=5, top_k=1, rebal_every=10),
            {"lookback": 30},
        )

    wf = run_walk_forward(bars, strategy_factory=factory, train_bars=100, test_bars=50)
    assert len(wf.windows) == 4
    assert len(wf.oos_equity) == 200

    rets = np.array(wf.oos_returns, dtype=np.float64)
    mc_block = block_bootstrap_monte_carlo(rets, block_size=10, n_simulations=100)
    assert mc_block.total_return.p05 <= mc_block.total_return.p50 <= mc_block.total_return.p95

    mc_trade = trade_bootstrap_monte_carlo(
        np.array([0.02, -0.01, 0.03, -0.005, 0.01]), n_simulations=100
    )
    assert mc_trade.sharpe.p05 <= mc_trade.sharpe.p95

    bench = np.random.default_rng(1).normal(0.0005, 0.01, size=rets.size)
    regimes = analyze_regimes(rets, bench)
    assert {"bull", "bear", "sideways", "high_vol", "low_vol"} == set(regimes.keys())
