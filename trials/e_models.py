"""Phase E: the same question to different AIs, then the same judge for every answer.

ask MODEL     collect answers (kept, so it can be stopped and resumed)
judge N       grade all answers as the app would, then follow the strategies forward
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from helix.ai.providers.adapters import OllamaProvider
from helix.ai.providers.subscription import ChatGPTPlanProvider, ClaudePlanProvider
from helix.missions import keeper as keeper_module
from helix.missions.models import NewMission
from helix.research.spec import StrategySpec
from trials.b_calibration import ideas, judge
from trials.blind import Blind
from trials.data import MARKETS, frame
from trials.log import RESULTS, record, save
from trials.more_models import CHATGPT, CLAUDE, FREE, router
from trials.pool import each
from trials.replay import Panels, Plan, Replay, _install

ANSWERS = RESULTS / "e_answers.jsonl"
MODELS: dict[str, tuple[Any, str]] = {
    "chatgpt-strong": (ChatGPTPlanProvider, "gpt-6.3-astra"),
    "chatgpt-cheap": (ChatGPTPlanProvider, "gpt-6-luna"),
    "qwen-4b": (OllamaProvider, "qwen3.5:4b"),
    "qwen-2b": (OllamaProvider, "qwen3.5:2b"),
    **{name: (ChatGPTPlanProvider, model) for name, model in CHATGPT.items()},
    **{name: (ClaudePlanProvider, model) for name, model in CLAUDE.items()},
    **{name: (router, model) for name, model in FREE.items()},
}
YEARS = [2012, 2016, 2019, 2022]  # asked on 31 December, followed for up to three years
BLIND_REPEATS, OPEN_REPEATS = 5, 2


def kept() -> list[dict[str, Any]]:
    if not ANSWERS.exists():
        return []
    return [json.loads(line) for line in ANSWERS.read_text().splitlines()]


def answered(row: dict[str, Any]) -> bool:
    """An unreadable reply is an answer, and a bad one. No reply at all is not."""
    return not row["problem"] or row["problem"] == "Its reply could not be read"


def ask(name: str) -> None:
    kind, model = MODELS[name]
    done = {(r["model"], r["year"], r["mode"], r["repeat"]) for r in kept() if answered(r)}
    missed = 0
    plan = [
        (y, mode, k) for k in range(BLIND_REPEATS) for y in YEARS for mode in ("blind", "open")
        if mode == "blind" or k < OPEN_REPEATS
    ]  # fmt: skip
    for year, mode, k in plan:
        if (name, year, mode, k) in done:
            continue
        if any(r.get("dollars") for r in kept()):
            sys.exit("Stopped: an answer cost money, and only free ones are allowed")
        inner = kind(timeout_seconds=600.0)
        provider = Blind(inner, seed=year * 10 + k) if mode == "blind" else inner
        world = Replay(Plan(start=date(year, 12, 31)), team=[(provider, model)])
        world.now = datetime(year, 12, 31, 23, 0, tzinfo=UTC)
        usage: list[Any] = []
        world.keeper._charge = lambda _m, r, u=usage: u.append(r)  # type: ignore[method-assign]
        real = keeper_module.write_together
        got: list[Any] = []

        def spy(*a: Any, got: list[Any] = got, real: Any = real, **kw: Any) -> Any:
            got.extend(real(*a, **kw))
            return got

        keeper_module.write_together = spy
        t0 = time.perf_counter()
        try:  # the shipped code gathers the facts and asks; nothing is tested yet
            m = world.keeper.create(NewMission(name="Trial", capital=1000.0))
            world.keeper._write(world.keeper.get(m.id), list(MARKETS), lambda _f, _t: None)
        finally:
            keeper_module.write_together = real
        shutil.rmtree(world.dir, ignore_errors=True)
        w = got[0]
        row = {
            "at": datetime.now(tz=UTC).isoformat(timespec="seconds"),
            "model": name, "exact_model": model, "year": year, "mode": mode, "repeat": k,
            "seconds": round(time.perf_counter() - t0, 1), "calls": len(usage),
            "tokens_in": sum(u.input_tokens for u in usage),
            "tokens_out": sum(u.output_tokens for u in usage),
            "dollars": sum(u.cost_usd or 0.0 for u in usage),
            "view": w.view, "problem": w.problem,
            "specs": [[mk, s.model_dump(mode="json")] for mk, s in w.specs],
            "refused": w.refused,
        }  # fmt: skip
        if mode == "blind":
            leaked = [
                s for s in ("SPY", "BTC", "EFA", "XLK", str(year)) if s in provider.last_prompt
            ]
            row["leaked"] = leaked
        with ANSWERS.open("a") as f:
            f.write(json.dumps(row) + "\n")
        record("E", f"ask {name} {year} {mode} {k}", "error" if w.problem else "done",
               valid=len(w.specs), refused=len(w.refused), seconds=row["seconds"])  # fmt: skip
        print(
            name, year, mode, k, row["seconds"], "s", len(w.specs), "valid", w.problem, flush=True
        )
        missed = 0 if answered(row) else missed + 1
        if missed == 3:
            sys.exit("Three questions in a row got no reply. Run it again later to go on.")


def whole(raw: dict[str, Any]) -> StrategySpec | None:
    """The first answers were saved without defaults, which dropped the signal's `kind`.

    Its fields say which it was. An empty one is "hold everything" when the universe is too small to
    rank or the model described it in words; otherwise it could also be a ranking on defaults, and
    None is returned rather than a guess.
    """
    signal = dict(raw.get("signal", {}))
    if "kind" not in signal:
        if "entry" in signal:
            signal["kind"] = "rules"
        elif "scores" in signal:
            signal["kind"] = "rotation"
        elif signal:
            signal["kind"] = "learned_rank"
        elif len(raw["universe"]) < 5 or raw.get("thesis"):
            signal["kind"] = "allocation"
        else:
            return None
    return StrategySpec.model_validate({**raw, "signal": signal})


def grade(job: tuple[int, str, str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    year, market, who, specs = job
    panels = Panels(frame, "real")
    _install(panels, seed=year)
    pairs = [(who, StrategySpec.model_validate(raw)) for raw in specs]
    return judge(market, datetime(year, 12, 31, 23, 0, tzinfo=UTC), pairs, panels)


def judge_all(workers: int) -> None:
    """Each answer has its own lab: the app's luck check hardens with every idea tried there.

    The generator's ideas from phase B go through in twos, as many as an AI sends per market.
    """
    groups: dict[tuple[int, str, str], list[dict[str, Any]]] = {}
    left_out: dict[str, int] = {}
    for r in kept():
        for market, raw in r["specs"]:
            spec = whole(raw)
            if spec is None or spec.signal.kind == "learned_rank":
                why = "unclear" if spec is None else "learned ranking"  # retrains at every step
                left_out[f"{r['model']} {why}"] = left_out.get(f"{r['model']} {why}", 0) + 1
                continue
            who = f"{r['model']}|{r['mode']}|{r['repeat']}"
            groups.setdefault((r["year"], market, who), []).append(spec.model_dump(mode="json"))
    for year in YEARS:
        for market in MARKETS:
            made = [s for who, s in ideas(market, year, 24) if who == "generated"]
            for k in range(0, len(made), 2):
                groups[year, market, f"generator|none|{k // 2}"] = [
                    s.model_dump(mode="json") for s in made[k : k + 2]
                ]
    # Answers never change and each has its own lab, so earlier scores stand.
    path = RESULTS / "e_judged.json"
    rows = json.loads(path.read_text()) if path.exists() else []
    known = {(r["year"], r["market"], r["author"]) for r in rows}
    jobs = [(*key, specs) for key, specs in sorted(groups.items()) if key not in known]
    print(len(jobs), "new answers to judge, left out:", left_out, flush=True)
    rows += [r for part in each(grade, jobs, workers) for r in part]
    rows.sort(key=lambda r: (r["year"], r["market"], r["author"], r["fingerprint"]))
    save("e_judged", rows)
    record("E", "judge all answers", "done", judged=len(rows), left_out=left_out)
    print(len(rows), "judged")


if __name__ == "__main__":
    Path(RESULTS).mkdir(exist_ok=True)
    if sys.argv[1] == "ask":
        ask(sys.argv[2])
    else:
        judge_all(int(sys.argv[2]))
