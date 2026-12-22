"""Tests for features, labels, all 8 strategies, LightGBM meta-model, regime model, and ensemble."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from helix.backtest import ALPACA_EQUITY_COSTS, BacktestConfig, BacktestEngine, compute_metrics
from helix.domain.trading import Signal
from helix.features import (
    amihud_illiquidity,
    bollinger_zscore,
    cross_sectional_rank,
    cross_sectional_zscore,
    latest_sentiment_as_of,
    order_book_imbalance,
    realized_volatility,
    relative_spread_bps,
    rolling_return,
    rsi,
    sector_neutralize,
    sma,
    vix_term_structure_scale,
    vol_target_scale,
    volume_zscore,
)
from helix.labels import forward_returns, meta_labels, triple_barrier_labels
from helix.ml import MetaModelTrainer, ModelRegistry
from helix.strategies import (
    CrossSectionalMomentumStrategy,
    CryptoMomentumCarryStrategy,
    KalmanHedgeFilter,
    MeanReversionStrategy,
    MLMetaSizingStrategy,
    PairsStatArbStrategy,
    RegimeModel,
    TimeSeriesMomentumStrategy,
    VolatilityOverlayStrategy,
    basis_signal,
    combine_signals,
    compute_ensemble_weights,
    engle_granger_stat,
    funding_carry_signal,
)


def _make_universe(n_days: int = 420, seed: int = 42) -> pl.DataFrame:
    rng = np.random.default_rng(seed)
    start = datetime(2020, 1, 2, tzinfo=UTC)
    times = [start + timedelta(days=i) for i in range(n_days)]
    symbols = ["SPY", "QQQ", "TLT", "GLD"]
    frames = []
    # Also create a cointegrated companion for SPY -> SPY2
    common = np.cumsum(rng.normal(0.0003, 0.01, size=n_days))
    for i, sym in enumerate(symbols):
        rets = rng.normal(0.0003, 0.011, size=n_days)
        if sym == "SPY":
            closes = 100.0 * np.exp(common)
        else:
            closes = (80.0 + i * 15.0) * np.exp(np.cumsum(rets))
        opens = np.concatenate([[closes[0]], closes[:-1]])
        frames.append(
            pl.DataFrame(
                {
                    "symbol": [sym] * n_days,
                    "event_time": times,
                    "open": opens,
                    "high": np.maximum(opens, closes) * 1.005,
                    "low": np.minimum(opens, closes) * 0.995,
                    "close": closes,
                    "volume": np.full(n_days, 2_000_000.0),
                }
            )
        )
    # Cointegrated pair leg
    spy2 = 100.0 * np.exp(common + rng.normal(0.0, 0.004, size=n_days))
    spy2_open = np.concatenate([[spy2[0]], spy2[:-1]])
    frames.append(
        pl.DataFrame(
            {
                "symbol": ["IVV"] * n_days,
                "event_time": times,
                "open": spy2_open,
                "high": np.maximum(spy2_open, spy2) * 1.005,
                "low": np.minimum(spy2_open, spy2) * 0.995,
                "close": spy2,
                "volume": np.full(n_days, 2_000_000.0),
            }
        )
    )
    return pl.concat(frames, how="vertical")


def test_features_and_labels() -> None:
    closes = np.linspace(100.0, 140.0, 50)
    vols = np.linspace(1000.0, 1500.0, 50)
    assert rolling_return(closes, 10) is not None
    assert rsi(closes, 14) == 100.0
    assert bollinger_zscore(closes, 20) is not None
    assert sma(closes, 10) is not None
    assert realized_volatility(closes, 20) is not None
    assert volume_zscore(vols, 20) is not None

    zs = cross_sectional_zscore({"A": 1.0, "B": 2.0, "C": 3.0})
    assert zs["B"] == 0.0
    assert cross_sectional_rank({"A": 1.0, "B": 2.0}) == {"A": 0.0, "B": 1.0}
    neut = sector_neutralize({"A": 10.0, "B": 14.0}, {"A": "T", "B": "T"})
    assert neut == {"A": -2.0, "B": 2.0}

    assert vol_target_scale(0.24, target_vol=0.12) == 0.5
    assert vix_term_structure_scale(25.0, 20.0) < 1.0
    assert order_book_imbalance(3.0, 1.0) == 0.5
    assert relative_spread_bps(99.9, 100.1) > 0.0
    assert amihud_illiquidity(0.02, 1_000_000.0) > 0.0

    sent_df = pl.DataFrame(
        {
            "symbol": ["SPY", "SPY"],
            "known_time": [
                datetime(2024, 1, 1, tzinfo=UTC),
                datetime(2024, 1, 5, tzinfo=UTC),
            ],
            "sentiment": [0.8, -0.9],
            "relevance": [0.5, 1.0],
        }
    )
    assert latest_sentiment_as_of(sent_df, "SPY", as_of=datetime(2024, 1, 2, tzinfo=UTC)) == 0.4
    assert latest_sentiment_as_of(None, "SPY", as_of=datetime(2024, 1, 2, tzinfo=UTC)) == 0.0

    fwd = forward_returns(closes, 5)
    assert np.isfinite(fwd[0]) and np.isnan(fwd[-1])
    events = triple_barrier_labels(closes, max_holding_bars=5, pt_mult=1.5, sl_mult=1.5)
    assert events and all(ev.label in {-1, 0, 1} for ev in events)
    ml = meta_labels(events, {ev.entry_index: 1 for ev in events})
    assert ml and all(y in {0, 1} for _, y in ml)


def test_all_rule_strategies_run_cleanly_in_engine() -> None:
    bars = _make_universe(n_days=350, seed=19)
    engine = BacktestEngine(BacktestConfig(initial_cash=100_000.0, cost_model=ALPACA_EQUITY_COSTS))

    strategies = [
        TimeSeriesMomentumStrategy(["SPY", "QQQ", "TLT", "GLD"], lookbacks=(21, 63, 126)),
        CrossSectionalMomentumStrategy(
            ["SPY", "QQQ", "TLT", "GLD"],
            sector_map={"SPY": "EQ", "QQQ": "EQ", "TLT": "FI", "GLD": "CM"},
            lookback=126,
            skip_bars=21,
        ),
        MeanReversionStrategy(["SPY", "QQQ"], trend_window=50),
        PairsStatArbStrategy("IVV", "SPY", z_window=25, entry_z=1.5),
        VolatilityOverlayStrategy("SPY", vix_front_symbol="GLD", vix_3m_symbol="TLT"),
        CryptoMomentumCarryStrategy(
            ["SPY", "QQQ"],
            funding_rates={"SPY": 0.12},
            basis_bps_map={"SPY": 50.0},
        ),
    ]
    for strat in strategies:
        res = engine.run(bars, strat, benchmark_symbol="SPY")
        m = compute_metrics(res)
        assert len(res.equity_curve) == 350
        assert np.isfinite(m.sharpe)

    # Check Kalman and Engle-Granger helpers directly.
    rng = np.random.default_rng(7)
    x = np.cumsum(rng.normal(0.0, 1.0, size=120)) + 100.0
    y = 1.5 * x + rng.normal(0.0, 0.5, size=120)
    beta, _alpha, tstat = engle_granger_stat(y, x)
    assert abs(beta - 1.5) < 0.2
    assert tstat < -2.0
    kf = KalmanHedgeFilter()
    b_est, _, _ = kf.update(100.0, 150.0)
    assert np.isfinite(b_est)
    assert funding_carry_signal(0.10) > 0.0
    assert basis_signal(101.0, 100.0) > 0.0


def test_ml_meta_model_registry_regime_and_ensemble(tmp_path: Path) -> None:
    rng = np.random.default_rng(99)
    n = 120
    features = rng.normal(0.0, 1.0, size=(n, 4))
    logits = 1.2 * features[:, 0] - 0.8 * features[:, 1]
    labels = (logits + rng.normal(0.0, 0.5, size=n) > 0.0).astype(np.int64)
    base = datetime(2023, 1, 1, tzinfo=UTC)
    starts = [base + timedelta(days=i) for i in range(n)]
    ends = [s + timedelta(days=3) for s in starts]

    trainer = MetaModelTrainer(
        feature_names=["ret_5", "ret_20", "vol_20", "vol_z"],
        n_splits=4,
        num_boost_round=30,
    )
    metrics = trainer.fit_purged_cv(features, labels, starts, ends)
    assert metrics.oof_auc is not None and metrics.oof_auc > 0.65
    assert set(metrics.shap_importance.keys()) == {"ret_5", "ret_20", "vol_20", "vol_z"}

    registry = ModelRegistry(tmp_path)
    entry = registry.save(model_id="meta_lgb", version="v1", trainer=trainer, metrics=metrics)
    loaded, loaded_meta = registry.load("meta_lgb", "v1")
    assert loaded_meta.model_id == entry.model_id
    assert len(registry.list_models()) == 1
    assert loaded.predict_proba(features[:2]).shape == (2,)

    # Wrap a primary strategy with MLMetaSizingStrategy inside the backtest engine.
    bars = _make_universe(n_days=220, seed=5)
    primary = MeanReversionStrategy(["SPY"], trend_window=30, rsi_entry=35.0)
    wrapped = MLMetaSizingStrategy(primary, loaded, prob_threshold=0.4)
    res = BacktestEngine(BacktestConfig(cost_model=ALPACA_EQUITY_COSTS)).run(bars, wrapped)
    assert len(res.equity_curve) == 220

    # RegimeModel + ensemble weight capping.
    reg_feats = np.vstack(
        [
            rng.normal([1.5, -1.0, 0.8], 0.3, size=(30, 3)),
            rng.normal([0.0, 0.0, 0.5], 0.3, size=(30, 3)),
            rng.normal([-1.5, 1.5, 0.2], 0.3, size=(30, 3)),
        ]
    )
    regime_model = RegimeModel(n_components=3, random_state=42).fit(reg_feats)
    pred = regime_model.predict(np.array([-1.6, 1.6, 0.15]))
    assert pred.regime == "risk_off"

    weights = compute_ensemble_weights(
        {
            "ts_momentum": 3.0,
            "xs_momentum_12_1": 0.5,
            "mean_reversion_rsi2": 0.5,
            "pairs_stat_arb": 0.5,
        },
        regime="risk_on",
        max_strategy_weight=0.35,
    )
    assert max(weights.values()) <= 0.35 + 1e-9
    assert sum(weights.values()) == pytest.approx(1.0)

    combined = combine_signals(
        {
            "ts_momentum": [Signal("SPY", base, 1.0, "ts_momentum")],
            "pairs_stat_arb": [Signal("SPY", base, -0.5, "pairs_stat_arb")],
        },
        weights,
    )
    assert -1.0 <= combined["SPY"] <= 1.0
