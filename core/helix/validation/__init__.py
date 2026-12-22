"""Validation and anti-overfitting toolkit exported by `helix.validation`."""

from helix.validation.cpcv import (
    FoldSplit,
    combinatorial_purged_kfold_splits,
    purged_kfold_splits,
)
from helix.validation.holdout import (
    HoldoutAccessRecord,
    HoldoutAlreadyUsedError,
    HoldoutGuard,
    HoldoutViolationError,
)
from helix.validation.regimes import RegimeStats, analyze_regimes
from helix.validation.robustness import (
    MonteCarloResult,
    Percentiles,
    PerturbationReport,
    block_bootstrap_monte_carlo,
    parameter_perturbation_check,
    trade_bootstrap_monte_carlo,
)
from helix.validation.statistics import (
    DSRResult,
    PBOResult,
    deflated_sharpe_ratio,
    expected_max_sharpe,
    probabilistic_sharpe_ratio,
    probability_of_backtest_overfitting,
    sample_moments,
)
from helix.validation.trials import TrialRecord, TrialRegistry, hash_params
from helix.validation.walk_forward import (
    WalkForwardResult,
    WalkForwardWindow,
    run_walk_forward,
)

__all__ = [
    "DSRResult",
    "FoldSplit",
    "HoldoutAccessRecord",
    "HoldoutAlreadyUsedError",
    "HoldoutGuard",
    "HoldoutViolationError",
    "MonteCarloResult",
    "PBOResult",
    "Percentiles",
    "PerturbationReport",
    "RegimeStats",
    "TrialRecord",
    "TrialRegistry",
    "WalkForwardResult",
    "WalkForwardWindow",
    "analyze_regimes",
    "block_bootstrap_monte_carlo",
    "combinatorial_purged_kfold_splits",
    "deflated_sharpe_ratio",
    "expected_max_sharpe",
    "hash_params",
    "parameter_perturbation_check",
    "probabilistic_sharpe_ratio",
    "probability_of_backtest_overfitting",
    "purged_kfold_splits",
    "run_walk_forward",
    "sample_moments",
    "trade_bootstrap_monte_carlo",
]
