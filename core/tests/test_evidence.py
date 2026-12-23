"""Evidence reports: sealed data stays sealed, attempts are counted, noise does not pass."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from helix.data.history import HistoryStore, RawHistory
from helix.research.catalog import CATALOG
from helix.research.evidence import EvidenceLab, compute_stats, neighbours
from helix.research.spec import StrategySpec
from helix.validation.holdout import HoldoutAlreadyUsedError

NOW = datetime(2026, 3, 7, 12, 0, tzinfo=UTC)


def noise_fetcher(n: int = 3000, *, seed: int = 0, shock_last: int = 0):  # type: ignore[no-untyped-def]
    """Driftless random prices: there is nothing here to find."""

    def fetch(symbol: str) -> RawHistory:
        rng = np.random.default_rng([seed, *symbol.encode()])
        rets = rng.normal(0.0, 0.01, n)
        if shock_last:
            rets[-shock_last:] = 0.02
        close = 100 * np.exp(np.cumsum(rets))
        open_ = np.concatenate([[100.0], close[:-1]])
        first = datetime(2026, 3, 6, 14, 30, tzinfo=UTC) - timedelta(days=n - 1)
        return RawHistory(
            timestamps=[int((first + timedelta(days=i)).timestamp()) for i in range(n)],
            opens=open_.tolist(),
            highs=(np.maximum(open_, close) * 1.002).tolist(),
            lows=(np.minimum(open_, close) * 0.998).tolist(),
            closes=close.tolist(),
            volumes=[1e7] * n,
            adj_closes=close.tolist(),
            source="test",
        )

    return fetch


def lab(path: Path, **kw: int) -> EvidenceLab:
    return EvidenceLab(path, HistoryStore(path, fetcher=noise_fetcher(**kw), clock=lambda: NOW))


def test_noise_is_not_mistaken_for_an_edge(tmp_path: Path) -> None:
    report = lab(tmp_path).evaluate(CATALOG["rsi2_pullback"])
    assert report.verdict.grade in {"fail", "weak"}
    assert report.end < report.holdout_start
    assert report.in_sample.years + report.validation.years == pytest.approx(
        report.strategy.years, abs=0.05
    )


def test_changing_sealed_prices_cannot_change_a_research_report(tmp_path: Path) -> None:
    spec = CATALOG["trend_200"]
    a = lab(tmp_path / "a").evaluate(spec)
    b = lab(tmp_path / "b", shock_last=500).evaluate(spec)
    same = {"strategy", "benchmark", "checks", "curve", "trades", "perturbations", "holdout_start"}
    assert a.model_dump(include=same) == b.model_dump(include=same)
    assert a.data_fingerprint != b.data_fingerprint


def test_holdout_opens_once_per_idea_even_if_renamed(tmp_path: Path) -> None:
    desk = lab(tmp_path)
    spec = CATALOG["trend_200"]
    first = desk.evaluate(spec)
    opened = desk.open_holdout(first.id)
    assert opened.holdout is not None
    assert opened.holdout.start >= first.holdout_start
    assert desk.get(first.id).holdout == opened.holdout
    again = desk.evaluate(spec.model_copy(update={"name": "New name, same idea"}))
    with pytest.raises(HoldoutAlreadyUsedError):
        desk.open_holdout(again.id)


def test_seal_date_never_moves_as_new_bars_arrive(tmp_path: Path) -> None:
    spec = CATALOG["trend_200"]
    before = lab(tmp_path).evaluate(spec)
    later = NOW + timedelta(days=400)
    store = HistoryStore(tmp_path / "x", fetcher=noise_fetcher(3400), clock=lambda: later)
    after = EvidenceLab(tmp_path, store).evaluate(spec)
    assert after.holdout_start == before.holdout_start


def test_attempts_are_counted_once_per_distinct_idea(tmp_path: Path) -> None:
    desk = lab(tmp_path)
    spec = CATALOG["trend_200"]
    assert desk.evaluate(spec).trials == 1
    assert desk.evaluate(spec).trials == 1
    changed = spec.model_copy(update={"rebalance": "weekly"})
    assert desk.evaluate(changed).trials == 2
    # Every run is kept, including the bad ones.
    assert len(desk.list_runs()) == 3


def test_listed_runs_carry_a_line_with_both_ends_and_its_dates(tmp_path: Path) -> None:
    desk = lab(tmp_path)
    report = desk.evaluate(CATALOG["trend_200"])
    row = desk.list_runs()[0]
    first, last = report.curve[0], report.curve[-1]
    assert len(row["spark"]) == len(row["benchmark_spark"]) == 40
    assert (row["spark"][0], row["spark"][-1]) == (first["strategy"], last["strategy"])
    assert row["benchmark_spark"][-1] == last["benchmark"]
    assert (row["seen_from"], row["seen_to"]) == (first["date"], last["date"])
    assert row["benchmark"] == report.spec.benchmark
    # The list never shows anything from the sealed period.
    assert row["seen_to"] < report.holdout_start.date().isoformat()


def test_reports_are_reproducible(tmp_path: Path) -> None:
    desk = lab(tmp_path)
    skip = {"id", "created_at", "elapsed_seconds"}
    one = desk.evaluate(CATALOG["trend_200"]).model_dump(exclude=skip)
    two = desk.evaluate(CATALOG["trend_200"]).model_dump(exclude=skip)
    assert one == two


def test_too_little_shared_history_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="three years"):
        lab(tmp_path, n=500).evaluate(CATALOG["trend_200"])


def test_neighbours_move_one_parameter_and_stay_valid() -> None:
    spec = CATALOG["trend_200"]
    found = dict(neighbours(spec))
    assert len(found) == 6  # two averages and one 2% band, each up and down
    assert all(isinstance(s, StrategySpec) and s != spec for s in found.values())
    band = [s for label, s in found.items() if "buffer" in label]
    assert sorted(s.signal.exit[0].right.multiplier for s in band) == pytest.approx(  # type: ignore[union-attr]
        [0.976, 0.984]
    )


def test_stats_match_hand_calculation() -> None:
    dates = [datetime(2020, 1, 1, tzinfo=UTC) + timedelta(days=i) for i in range(4)]
    stats = compute_stats(np.array([0.10, -0.50, 0.20, 0.10]), dates, 252)
    assert stats.total_return == pytest.approx(1.1 * 0.5 * 1.2 * 1.1 - 1)
    assert stats.max_drawdown == pytest.approx(-0.5)
    assert stats.worst_day == -0.5
    assert stats.longest_drawdown_days == 3
