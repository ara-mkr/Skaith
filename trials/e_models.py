"""Phase E: the same question to different AIs, then the same judge for every answer.

ask MODEL     collect answers (kept, so it can be stopped and resumed)
judge N       grade all answers as the app would, then follow the strategies forward
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from helix.ai.providers.adapters import OllamaProvider
from helix.ai.providers.subscription import ChatGPTPlanProvider
from helix.missions import keeper as keeper_module
from helix.missions.models import NewMission
from helix.research.spec import StrategySpec
from trials.b_calibration import judge
from trials.blind import Blind
from trials.data import MARKETS, frame
from trials.log import RESULTS, record, save
from trials.replay import Panels, Plan, Replay, _install

ANSWERS = RESULTS / "e_answers.jsonl"
MODELS = {
    "chatgpt-strong": (ChatGPTPlanProvider, "gpt-6.3-astra"),
    "chatgpt-cheap": (ChatGPTPlanProvider, "gpt-6-luna"),
    "qwen-4b": (OllamaProvider, "qwen3.5:4b"),
    "qwen-2b": (OllamaProvider, "qwen3.5:2b"),
}
YEARS = [2012, 2016, 2019, 2022]  # asked on 31 December, followed for up to three years
BLIND_REPEATS, OPEN_REPEATS = 5, 2


def kept() -> list[dict[str, Any]]:
    if not ANSWERS.exists():
        return []
    return [json.loads(line) for line in ANSWERS.read_text().splitlines()]


def ask(name: str) -> None:
    kind, model = MODELS[name]
    done = {(r["model"], r["year"], r["mode"], r["repeat"]) for r in kept() if not r["problem"]}
    plan = [
        (y, mode, k) for k in range(BLIND_REPEATS) for y in YEARS for mode in ("blind", "open")
        if mode == "blind" or k < OPEN_REPEATS
    ]  # fmt: skip
    for year, mode, k in plan:
        if (name, year, mode, k) in done:
            continue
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
            "view": w.view, "problem": w.problem,
            "specs": [[mk, s.model_dump(mode="json", exclude_defaults=True)] for mk, s in w.specs],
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


def grade(job: tuple[int, str, list[tuple[str, dict[str, Any]]]]) -> list[dict[str, Any]]:
    year, market, specs = job
    panels = Panels(frame, "real")
    _install(panels, seed=year)
    pairs = [(who, StrategySpec.model_validate(raw)) for who, raw in specs]
    return judge(market, datetime(year, 12, 31, 23, 0, tzinfo=UTC), pairs, panels)


def judge_all(workers: int) -> None:
    groups: dict[tuple[int, str], dict[str, tuple[str, dict[str, Any]]]] = {}
    for r in kept():
        for market, raw in r["specs"]:
            if StrategySpec.model_validate(raw).signal.kind == "learned_rank":
                continue  # retrains a model at every step; counted, but not followed
            who = f"{r['model']}|{r['mode']}|{r['repeat']}"
            groups.setdefault((r["year"], market), {})[who + json.dumps(raw)] = (who, raw)
    jobs = [(y, m, list(rows.values())) for (y, m), rows in sorted(groups.items())]
    with ProcessPoolExecutor(workers, max_tasks_per_child=3) as pool:
        rows = [r for part in pool.map(grade, jobs) for r in part]
    save("e_judged", rows)
    record("E", "judge all answers", "done", judged=len(rows))
    print(len(rows), "judged")


if __name__ == "__main__":
    Path(RESULTS).mkdir(exist_ok=True)
    if sys.argv[1] == "ask":
        ask(sys.argv[2])
    else:
        judge_all(int(sys.argv[2]))
