"""Phase C with AI: whole spaces in the past, with ChatGPT writing ideas and vetoing every week.

run     five one-year spaces with ChatGPT, one after another, and their twins without AI
read    each space against its twin

Every answer is kept, so a stopped run picks up where it was without asking again. A model that
cannot answer stops the run: carrying on would quietly test the app without AI.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import re
import sys
import time
from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import date
from typing import Any

import numpy as np

from helix.ai.providers.base import LLMResponse, Message
from helix.ai.providers.subscription import SubscriptionError
from trials.analyse import fall, one_run, returns_of
from trials.blind import Blind
from trials.c_replay import key, load, run_all, starts
from trials.e_models import MODELS
from trials.log import record, save
from trials.pool import RUNS
from trials.replay import Plan, Replay

MODEL = "chatgpt-cheap"
PICKED = [8, 23, 38, 53]  # of the 60 start dates of phase C, evenly spread; names and dates hidden
RECENT = date(2025, 12, 22)  # the last year there is, with nothing hidden
GIVEN_AWAY = re.compile(r"\b(?:SPY|QQQ|IWM|XLK|TLT|GLD|BTC|ETH|SOL|(?:19|20)\d\d-\d\d-\d\d)\b")


class ModelGone(BaseException):
    """Not an Exception, so the app's own safety nets cannot turn it into a round without AI."""


@dataclass
class Kept:
    """Remembers answers on disk by the exact question."""

    inner: Any
    name: str

    def __post_init__(self) -> None:
        self.provider_name, self.default_model = self.inner.provider_name, self.inner.default_model
        self.path = RUNS / f"ai_{self.name}.jsonl"
        rows = self.path.read_text().splitlines() if self.path.exists() else []
        self.known = {(r["asked"], r["nth"]): r["reply"] for r in map(json.loads, rows)}
        self.times: Counter[str] = Counter()
        self.asked = self.given_away = self.tokens = 0

    def complete(self, messages: list[Message], schema: Any = None, **kw: Any) -> LLMResponse:
        text = "\n".join(f"{m.role}: {m.content}" for m in messages)
        self.given_away += bool(GIVEN_AWAY.search(text))
        asked = hashlib.sha256(text.encode()).hexdigest()[:24]
        self.times[asked] += 1
        spot = (asked, self.times[asked])
        if spot not in self.known:
            reply = asdict(self._ask(messages, schema, **kw))
            with self.path.open("a") as f:
                f.write(json.dumps({"asked": asked, "nth": spot[1], "reply": reply}) + "\n")
            self.known[spot] = reply
        self.asked += 1
        out = LLMResponse(**self.known[spot])
        self.tokens += out.input_tokens + out.output_tokens
        return out

    def _ask(self, messages: list[Message], schema: Any, **kw: Any) -> LLMResponse:
        for wait in (60, 300, None):
            try:
                return self.inner.complete(messages, schema, **kw)  # type: ignore[no-any-return]
            except SubscriptionError as exc:
                print("no answer:", exc, flush=True)
                if wait is None or "limit" in str(exc).lower():
                    raise ModelGone(str(exc)) from exc
                time.sleep(wait)
        raise AssertionError


def plans() -> list[Plan]:
    dates = starts()
    hidden = [Plan(start=dates[i], years=1.0, seed=i + 1, team=f"{MODEL} blind") for i in PICKED]
    return [Plan(start=RECENT, years=1.0, seed=61, team=f"{MODEL} open"), *hidden]


def one(plan: Plan) -> None:
    kind, model = MODELS[MODEL]
    asker = Kept(kind(timeout_seconds=600.0), key(plan))
    provider = Blind(asker, seed=plan.seed) if plan.team.endswith("blind") else asker
    world = Replay(plan, team=[(provider, model)])
    decide, rounds = world.keeper._decide, []

    def spy(mission_id: str, *a: Any) -> Any:
        out = decide(mission_id, *a)
        c = world.keeper._missions[mission_id].cycles[-1]
        mine = [i for i in c.ideas if i.author not in {"generator", "textbook"}]
        rounds.append({
            "at": c.at.isoformat(), "ai_ideas": len(mine), "notes": c.notes,
            "refused": sum(i.status == "rejected" and not i.fingerprint for i in mine),
            "vetoed": c.vetoed, "chosen": c.chosen, "decided_by": c.decided_by,
            "winners": [[r.market, r.author, r.winner, r.passed] for r in c.markets],
        })  # fmt: skip
        print(plan.start, len(rounds), c.at.date(), len(mine), "ideas", c.chosen, flush=True)
        return out

    world.keeper._decide = spy  # type: ignore[method-assign]
    label = f"ai {plan.team} {plan.start}"
    try:
        out = world.run()
    except ModelGone as exc:
        record("C", label, "error", key=key(plan), error=str(exc), answers=asker.asked)
        sys.exit(f"Stopped, to be resumed: {exc}")
    out |= {"ai_rounds": rounds, "asked": asker.asked, "given_away": asker.given_away,
            "tokens": asker.tokens}  # fmt: skip
    (RUNS / f"{key(plan)}.json.gz").write_bytes(gzip.compress(json.dumps(out).encode(), mtime=0))
    record(
        "C", label, "done", key=key(plan), growth=round(out["value"][-1] / plan.capital - 1, 4),
        status=out["status"], funded=len(out["sleeves"]), asked=asker.asked,
        given_away=asker.given_away, tokens=asker.tokens, seconds=out["seconds"],
    )  # fmt: skip


def read() -> None:
    rows = []
    for plan in plans():
        ai, twin = load(plan), load(replace(plan, team="none"))
        if ai is None or twin is None:
            print(plan.start, "not finished")
            continue
        (_, a), (_, b) = returns_of(ai), returns_of(twin)
        rounds, x, y = ai["ai_rounds"], one_run(ai), one_run(twin)
        ours = {i[2] for r in rounds for i in r["winners"] if i[1] not in {"generator", "textbook"}}
        rows.append({
            "start": plan.start, "team": plan.team, "ai": x["growth"], "no_ai": y["growth"],
            "spy": x["spy_growth"], "ai_fall": fall(a), "no_ai_fall": fall(b),
            "rounds": len(rounds), "ai_ideas": sum(r["ai_ideas"] for r in rounds),
            "refused": sum(r["refused"] for r in rounds),
            "rounds_without_ideas": sum(not r["ai_ideas"] for r in rounds),
            "ai_first_places": sum(
                i[1] not in {"generator", "textbook", ""} for r in rounds for i in r["winners"]),
            "ai_passed": sum(
                i[3] and i[1] not in {"generator", "textbook"} for r in rounds
                for i in r["winners"]),
            "vetoes": sum(len(r["vetoed"]) for r in rounds),
            "funded": [s["name"] for s in ai["sleeves"]],
            "funded_by_ai": [s["name"] for s in ai["sleeves"] if s["name"] in ours],
            "funded_twin": [s["name"] for s in twin["sleeves"]],
            "asked": ai["asked"], "given_away": ai["given_away"], "tokens": ai["tokens"],
        })  # fmt: skip
        print(json.dumps(rows[-1], default=str, indent=1))
    gaps = np.array([r["ai"] - r["no_ai"] for r in rows])
    print("AI minus no AI:", gaps.round(4), "mean", gaps.mean() if len(gaps) else None)
    save("c_ai", {"rows": rows, "gaps": gaps.tolist()})


if __name__ == "__main__":
    if sys.argv[1] == "read":
        read()
    else:
        run_all("C", [replace(p, team="none") for p in plans()], 1)
        for plan in plans():
            if load(plan) is None:
                one(plan)
