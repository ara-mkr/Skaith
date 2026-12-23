"""Evidence report: runs a strategy on real history and tries hard to prove it wrong."""

from helix.research.evidence.constants import (
    HOLDOUT_FRACTION,
    INITIAL_CASH,
    STRESS_PERIODS,
    VALIDATION_FRACTION,
    Array,
    Progress,
)
from helix.research.evidence.lab import EvidenceLab
from helix.research.evidence.models import Check, EvidenceReport, HoldoutOutcome, Stats, Verdict
from helix.research.evidence.neighbours import neighbours
from helix.research.evidence.simulate import Run, cost_model_for, make_config, scale_costs, simulate
from helix.research.evidence.stats import compute_stats
from helix.research.evidence.timing import timing_test

__all__ = [
    "HOLDOUT_FRACTION",
    "INITIAL_CASH",
    "STRESS_PERIODS",
    "VALIDATION_FRACTION",
    "Array",
    "Check",
    "EvidenceLab",
    "EvidenceReport",
    "HoldoutOutcome",
    "Progress",
    "Run",
    "Stats",
    "Verdict",
    "compute_stats",
    "cost_model_for",
    "make_config",
    "neighbours",
    "scale_costs",
    "simulate",
    "timing_test",
]
