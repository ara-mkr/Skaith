"""Automated strategy search that charges itself for every idea it tries.

The winner is picked on the earliest 75% of unsealed history only. The later 25% is used once, to
check that single choice. All attempts are logged, so the deflated Sharpe ratio and the overfitting
probability in the winner's report reflect how hard we looked.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
import polars as pl
from pydantic import BaseModel, Field, ValidationError

from helix.backtest.engine import prepare_panel
from helix.data.history import is_crypto
from helix.fsio import atomic_write_text
from helix.research.catalog import UNIVERSES
from helix.research.evidence import (
    VALIDATION_FRACTION,
    EvidenceLab,
    compute_stats,
    make_config,
    simulate,
)
from helix.research.spec import StrategySpec
from helix.validation.statistics import expected_max_sharpe, probability_of_backtest_overfitting

Progress = Callable[[float, str], None]
Matrix = npt.NDArray[np.float64]


class SearchGoal(BaseModel):
    """What the user wants and how many ideas the search may try."""

    universe_id: str | None = "cross_asset"
    symbols: list[str] | None = None
    min_sharpe: float = Field(default=0.7, ge=0.0, le=3.0)
    max_drawdown: float = Field(default=0.25, gt=0.0, le=0.9)
    attempts: int = Field(default=40, ge=8, le=200)
    seed: int = 1
    objective: Literal["sharpe", "growth"] = "sharpe"

    def resolve(self) -> tuple[list[str], str]:
        if self.symbols:
            bench = "BTC/USD" if is_crypto(self.symbols[0].upper()) else "SPY"
            return self.symbols, bench
        for u in UNIVERSES:
            if u.id == self.universe_id:
                return u.symbols, u.benchmark
        raise ValueError(f"Unknown universe: {self.universe_id}")


class Rehearsal(BaseModel):
    """What following this search would have returned, choosing with past data only.

    Every quarter the best idea so far is picked, and only its *next* quarter counts. That tests the
    act of picking winners, which is what an AI space does, and not just the final pick.
    """

    dates: list[datetime]
    returns: list[float]
    growth: float
    sharpe: float
    max_drawdown: float
    benchmark_growth: float
    switches: int


class SearchResult(BaseModel):
    id: str
    created_at: datetime
    goal: SearchGoal
    symbols: list[str]
    attempts: list[dict[str, Any]]
    luck_sharpe: float
    pbo: float | None
    winner_run_id: str | None
    met_goal: bool
    summary: str
    rehearsal: Rehearsal | None = None


@dataclass(frozen=True, slots=True)
class Entry:
    """An idea written by someone, competing against the generated ones."""

    spec: StrategySpec
    author: str


_LEARN_BARS = 504  # two years before the first pick
_REPICK_BARS = 63
SWITCH_COST = {False: 0.0005, True: 0.0035}  # one full trade, stocks and crypto


def rehearse(
    returns: Matrix,
    benchmark: Matrix,
    dates: list[datetime],
    *,
    bars_per_year: int,
    max_drawdown: float,
    switch_cost: float,
) -> Rehearsal | None:
    """Replay the search through history. `returns` has one column per idea."""
    n = returns.shape[0]
    if n < _LEARN_BARS + _REPICK_BARS:
        return None
    out = np.zeros(n - _LEARN_BARS)
    held, switches = -1, 0
    for at in range(_LEARN_BARS, n, _REPICK_BARS):
        past = returns[:at]  # nothing from `at` onward may influence this pick
        equity = np.cumprod(1.0 + past, axis=0)
        fall = (equity / np.maximum.accumulate(np.maximum(equity, 1.0), axis=0) - 1.0).min(axis=0)
        scores = growth_floor(past, bars_per_year)
        scores[fall < -max_drawdown] = -np.inf
        pick = int(np.argmax(scores))
        if not np.isfinite(scores[pick]) or scores[pick] <= 0:
            pick = -1  # nothing worth holding: stay in cash
        block = slice(at, min(at + _REPICK_BARS, n))
        chunk = returns[block, pick].copy() if pick >= 0 else np.zeros(block.stop - at)
        if pick != held:
            switches += 1
            chunk[0] -= switch_cost
        out[at - _LEARN_BARS : block.stop - _LEARN_BARS] = chunk
        held = pick
    when = dates[_LEARN_BARS:]
    mine = compute_stats(out, when, bars_per_year)
    other = compute_stats(benchmark[_LEARN_BARS:], when, bars_per_year)
    return Rehearsal(
        dates=when,
        returns=[round(float(r), 7) for r in out],
        growth=mine.cagr,
        sharpe=mine.sharpe,
        max_drawdown=mine.max_drawdown,
        benchmark_growth=other.cagr,
        switches=switches,
    )


def growth_floor(returns: Matrix, bars_per_year: int) -> Matrix:
    """Yearly compound growth minus one standard error, per column.

    Ranking by raw growth rewards the luckiest gambler. Taking off the uncertainty prefers ideas
    that grew steadily enough for the growth to be believable.
    """
    logs = np.log1p(np.maximum(returns, -0.99))
    n = logs.shape[0]
    growth = logs.mean(axis=0) * bars_per_year
    error = logs.std(axis=0, ddof=1) * np.sqrt(bars_per_year) / np.sqrt(n / bars_per_year)
    out: Matrix = np.asarray(growth - error, dtype=np.float64)
    return out


def _ind(name: str, window: int | None = None, mult: float = 1.0) -> dict[str, Any]:
    out: dict[str, Any] = {"indicator": name, "multiplier": mult}
    if window:
        out["window"] = window
    return out


def _cond(left: dict[str, Any], op: str, right: Any) -> dict[str, Any]:
    return {"left": left, "op": op, "right": right}


def propose(symbols: list[str], benchmark: str, rng: np.random.Generator) -> StrategySpec:
    """Draw one idea from coarse grids of textbook building blocks."""

    def pick(*options: Any) -> Any:
        return options[int(rng.integers(len(options)))]

    kinds = ["trend", "breakout", "pullback", "zscore"]
    if len(symbols) >= 4:
        kinds += ["rotation", "rotation"]
    kind = pick(*kinds)
    price = _ind("price")
    exits: dict[str, Any] = {}
    rebalance = "daily"
    if kind == "trend":
        slow = pick(50, 100, 150, 200)
        fast = pick(None, 10, 20, 50)
        left = price if not fast or fast >= slow else _ind("sma", fast)
        buffer = pick(1.0, 0.98)
        signal: dict[str, Any] = {
            "kind": "rules",
            "entry": [_cond(left, "above", _ind("sma", slow))],
            "exit": [_cond(left, "below", _ind("sma", slow, buffer))],
        }
        name = f"Trend: {'price' if left is price else f'{fast}-day'} over {slow}-day average"
    elif kind == "breakout":
        hi, lo = pick(20, 55, 100, 200), pick(10, 20, 50)
        signal = {
            "kind": "rules",
            "entry": [_cond(price, "above", _ind("highest", hi))],
            "exit": [_cond(price, "below", _ind("lowest", lo))],
        }
        name = f"Breakout: {hi}-day high, exit {lo}-day low"
    elif kind == "pullback":
        n, level, trend = pick(2, 3, 5), pick(5.0, 10.0, 20.0, 30.0), pick(None, 100, 200)
        entry = [_cond(_ind("rsi", n), "below", level)]
        if trend:
            entry.append(_cond(price, "above", _ind("sma", trend)))
        signal = {
            "kind": "rules",
            "entry": entry,
            "exit": [_cond(_ind("rsi", n), "above", pick(50.0, 65.0, 80.0))],
        }
        exits["max_hold_bars"] = pick(5, 10, 20)
        name = f"Pullback: RSI({n}) under {level:g}" + (
            f" above {trend}-day average" if trend else ""
        )
    elif kind == "zscore":
        n, z = pick(10, 20, 50), pick(-1.0, -1.5, -2.0)
        signal = {
            "kind": "rules",
            "entry": [
                _cond(_ind("zscore", n), "below", z),
                _cond(price, "above", _ind("sma", 200)),
            ],
            "exit": [_cond(_ind("zscore", n), "above", pick(0.0, 0.5))],
        }
        name = f"Dip buying: {n}-day z-score under {z:g}"
    else:
        looks = pick([63], [126], [252], [63, 126, 252], [21, 63, 126])
        top = pick(*[k for k in (1, 2, 3, 4) if k < len(symbols)])
        signal = {
            "kind": "rotation",
            "scores": [{"lookback": x} for x in looks],
            "skip": pick(0, 0, 21),
            "top_k": top,
            "min_score": pick(0.0, 0.0, None),
        }
        rebalance = pick("weekly", "monthly", "monthly")
        name = f"Rotation: top {top} by {'/'.join(map(str, looks))}-day return, {rebalance}"
    sizing: dict[str, Any] = {"method": pick("equal", "inverse_vol"), "vol_window": pick(20, 60)}
    if rng.random() < 0.4:
        sizing["target_volatility"] = pick(0.10, 0.15) if benchmark == "SPY" else pick(0.3, 0.5)
    extras = ["risk-weighted"] if sizing["method"] == "inverse_vol" else []
    if "target_volatility" in sizing:
        extras.append(f"{sizing['target_volatility']:.0%} volatility cap")
    raw: dict[str, Any] = {
        "name": name,
        "thesis": "Found by automated search.",
        "universe": symbols,
        "benchmark": benchmark,
        "signal": signal,
        "sizing": sizing,
        "exits": exits,
        "rebalance": rebalance,
    }
    if rng.random() < 0.35:
        raw["regime"] = {
            "symbol": benchmark,
            "conditions": [_cond(price, "above", _ind("sma", pick(100, 200)))],
        }
        extras.append("market filter")
    raw["name"] = ", ".join([name, *extras])[:80]
    return StrategySpec.model_validate(raw)


class StrategySearch:
    """Runs a goal-driven search and stores its full record."""

    def __init__(self, data_dir: Path, lab: EvidenceLab) -> None:
        self.dir = Path(data_dir) / "research" / "searches"
        self.lab = lab

    def run(
        self,
        goal: SearchGoal,
        *,
        progress: Progress | None = None,
        entries: list[Entry] | None = None,
        on_idea: Callable[[dict[str, Any]], None] | None = None,
        exclude: set[str] | None = None,
    ) -> SearchResult:
        """Try ideas in-sample, choose one, then evaluate that one in full."""
        tell = progress or (lambda _f, _m: None)
        symbols, benchmark = goal.resolve()
        rng = np.random.default_rng(goal.seed)
        ideas: dict[str, StrategySpec] = {}
        authors: dict[str, str] = {}
        for entry in entries or []:
            if set(entry.spec.symbols()) - {*symbols, benchmark}:
                raise ValueError("An idea may only trade the symbols being searched")
            ideas.setdefault(entry.spec.fingerprint(), entry.spec)
            authors.setdefault(entry.spec.fingerprint(), entry.author)
        for _ in range(goal.attempts * 20):
            if len(ideas) >= goal.attempts:
                break
            try:
                spec = propose(symbols, benchmark, rng)
            except ValidationError:
                continue
            if spec.fingerprint() not in (exclude or set()):
                ideas.setdefault(spec.fingerprint(), spec)
        specs = list(ideas.values())

        tell(0.01, "Loading price history")
        everything = list(dict.fromkeys(s for spec in specs for s in spec.symbols()))
        bars, _ = self.lab.history.panel(everything)
        # Ideas on fewer symbols can have an earlier seal. The earliest one binds everybody.
        cutoff = min(self.lab.holdout_cutoff(spec, bars) for spec in specs)
        research = bars.filter(pl.col("event_time") < cutoff)
        panel = prepare_panel(research, make_config(specs[0]))
        bpy = panel.bars_per_year

        # A common start makes every candidate's return series comparable bar by bar.
        listed = research.group_by("symbol").agg(pl.col("event_time").min())
        common: datetime = listed["event_time"].max()  # type: ignore[assignment]
        dates = [d for d in panel.timestamps if d >= common]
        begin = dates[min(260, len(dates) // 4)]
        window = [d for d in dates if d >= begin]
        boundary = window[int(len(window) * (1 - VALIDATION_FRACTION))]

        rows: list[dict[str, Any]] = []
        series: list[Matrix] = []
        full: list[Matrix] = []
        market: Matrix | None = None
        when: list[datetime] = []
        for i, spec in enumerate(specs):
            tell(0.03 + 0.62 * i / len(specs), f"Idea {i + 1} of {len(specs)}: {spec.name}")
            try:
                run = simulate(spec, panel, start=begin)
            except ValueError:
                continue
            cut = next((k for k, d in enumerate(run.dates) if d >= boundary), len(run.dates))
            stats = compute_stats(run.returns[:cut], run.dates[:cut], bpy)
            self.lab.record_trial(spec, run.returns[:cut])
            series.append(run.returns[:cut])
            full.append(run.returns)
            if market is None or run.benchmark.size < market.size:
                market, when = run.benchmark, run.dates
            rows.append(
                {
                    "author": authors.get(spec.fingerprint(), "generator"),
                    "score": float(growth_floor(run.returns[:cut, None], bpy)[0]),
                    "name": spec.name,
                    "kind": spec.signal.kind,
                    "fingerprint": spec.fingerprint(),
                    "sharpe": stats.sharpe,
                    "cagr": stats.cagr,
                    "max_drawdown": stats.max_drawdown,
                    "in_bounds": stats.max_drawdown >= -goal.max_drawdown,
                }
            )
            if on_idea is not None:
                on_idea(rows[-1])
        if len(rows) < 2:
            raise ValueError(
                "No idea could be tested on these symbols; there is too little history"
            )

        length = min(s.size for s in series)
        matrix = np.column_stack([s[-length:] for s in series])
        pbo = (
            probability_of_backtest_overfitting(matrix, n_blocks=8).pbo if len(rows) >= 8 else None
        )
        luck = expected_max_sharpe(len(rows), 1.0 / max(length - 1, 1)) * float(np.sqrt(bpy))

        order = sorted(
            range(len(rows)),
            key=lambda k: (
                not rows[k]["in_bounds"],
                -rows[k]["score" if goal.objective == "growth" else "sharpe"],
            ),
        )
        rehearsal = None
        if market is not None:
            size = min(f.size for f in full)
            rehearsal = rehearse(
                np.column_stack([f[-size:] for f in full]),
                market[-size:],
                when[-size:],
                bars_per_year=bpy,
                max_drawdown=goal.max_drawdown,
                switch_cost=2 * SWITCH_COST[is_crypto(symbols[0])],
            )
        best = rows[order[0]]
        for rank, k in enumerate(order, start=1):
            rows[k]["rank"] = rank
        rows.sort(key=lambda r: r["rank"])
        winner_id: str | None = None
        met = False
        if best["sharpe"] > 0:
            report = self.lab.evaluate(
                ideas[best["fingerprint"]],
                pbo=pbo,
                progress=lambda f, m: tell(0.66 + 0.33 * f, f"Testing the winner: {m.lower()}"),
            )
            winner_id = report.id
            later = report.validation
            met = (
                best["in_bounds"]
                and best["sharpe"] >= goal.min_sharpe
                and later.sharpe >= goal.min_sharpe * 0.5
                and later.max_drawdown >= -goal.max_drawdown
                and report.verdict.grade in {"promising", "strong"}
            )
            summary = (
                f"Tried {len(rows)} ideas. The best scored a Sharpe of {best['sharpe']:.2f} where "
                f"it was chosen and {later.sharpe:.2f} on the later data. Pure luck across this "
                f"many tries would reach about {luck:.2f}. "
                + (
                    "It meets your goal."
                    if met
                    else "It does not meet your goal, so treat it as a lead and not a strategy."
                )
            )
        else:
            summary = f"Tried {len(rows)} ideas and none made money after costs on these symbols."
        result = SearchResult(
            id=f"s-{datetime.now(tz=UTC):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:4]}",
            created_at=datetime.now(tz=UTC),
            goal=goal,
            symbols=symbols,
            attempts=rows,
            luck_sharpe=luck,
            pbo=pbo,
            winner_run_id=winner_id,
            met_goal=met,
            summary=summary,
            rehearsal=rehearsal,
        )
        atomic_write_text(self.dir / f"{result.id}.json", result.model_dump_json())
        tell(1.0, "Done")
        return result

    def get(self, search_id: str) -> SearchResult:
        path = self.dir / f"{Path(search_id).name}.json"
        if not path.exists():
            raise KeyError(f"No such search: {search_id}")
        return SearchResult.model_validate_json(path.read_text(encoding="utf-8"))

    def list_searches(self, limit: int = 30) -> list[dict[str, Any]]:
        if not self.dir.exists():
            return []
        out: list[dict[str, Any]] = []
        for path in sorted(self.dir.glob("*.json"), reverse=True)[:limit]:
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["attempts"] = len(raw["attempts"])
            raw.pop("rehearsal", None)  # long, and the list does not show it
            out.append(raw)
        return out
