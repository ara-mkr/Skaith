"""The comparison arms: the shipped keeper with one step replaced."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from helix.missions import keeper as keeper_module
from helix.missions.keeper import MissionKeeper
from helix.missions.models import MarketResult, Mission
from helix.missions.odds import Track
from helix.research.search import SearchResult

IDEAS: dict[str, Any] = {}  # every generated strategy by fingerprint; the search keeps only rows


def remember_ideas(propose: Callable[..., Any]) -> Callable[..., Any]:
    def wrapped(symbols: list[str], benchmark: str, rng: Any) -> Any:
        spec = propose(symbols, benchmark, rng)
        IDEAS[spec.fingerprint()] = spec
        return spec

    return wrapped


class NoChecks(MissionKeeper):
    """Always funds the first-placed idea."""

    def _verdict(self, m: Mission, market: Any, result: SearchResult) -> MarketResult:
        out = super()._verdict(m, market, result)
        if out.passed or out.run_id is None:
            return out
        trial = result.rehearsal
        if trial is None:
            return out
        self._store_track(str(out.run_id), Track(trial.dates, trial.returns))
        return out.model_copy(update={"passed": True, "reason": "No checks"})


class RandomPick(MissionKeeper):
    """Funds one of the tried ideas at random, whatever the search or the checks say."""

    draw = np.random.default_rng(0)

    def _verdict(self, m: Mission, market: Any, result: SearchResult) -> MarketResult:
        out = super()._verdict(m, market, result)
        books = {s.fingerprint(): s for s in keeper_module.textbook(market)}
        row = result.attempts[int(self.draw.integers(len(result.attempts)))]
        spec = IDEAS.get(row["fingerprint"]) or books[row["fingerprint"]]
        report, run = self.lab.evaluate(spec), self.lab.returns_of(spec)
        self._store_track(report.id, Track(run.dates, [float(x) for x in run.returns]))
        return out.model_copy(update={
            "winner": row["name"], "author": row["author"], "fingerprint": row["fingerprint"],
            "run_id": report.id, "grade": report.verdict.grade, "passed": True,
            "reason": "Picked at random",
        })  # fmt: skip


ARMS: dict[str, type[MissionKeeper]] = {
    "app": MissionKeeper, "no_checks": NoChecks, "random": RandomPick,
}  # fmt: skip
