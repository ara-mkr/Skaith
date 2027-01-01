"""Do stocks that jump on their results keep rising? Rules in README.md, written first.

python -m studies.earnings.study hours    at what time of day reports come, to see that the clock is right
python -m studies.earnings.study check    a jump must never be earned itself
python -m studies.earnings.study choose   2005 to 2016 only
python -m studies.earnings.study open     2017 to 2026, once, for what was chosen
"""

from __future__ import annotations

import json
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import NamedTuple
from zoneinfo import ZoneInfo

import numpy as np
from studies.earnings.collect import DATA
from studies.insiders.study import EPOCH, Event, Prices, follow, load

HERE = Path(__file__).resolve().parent
NEW_YORK = ZoneInfo("America/New_York")
LENGTHS = (5, 20, 60)
VERSIONS = ("up5", "up10", "busy", "twice")
SPLIT = (datetime(2017, 1, 1).date() - EPOCH).days
DRAWS = 40
LUCK = (("any report", False), ("same trouble", True))


class Report(NamedTuple):
    day: int  # the session that reacted; bought at the next opening
    company: str
    ticker: str
    jump: float
    kinds: frozenset[str]
    before: float  # what it had done in the 120 sessions before


def local(at: str) -> datetime:
    return datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(NEW_YORK)


def reactions(company: str, ticker: str, dates: list[str], p: Prices, index: Prices, why: Counter) -> list[Report]:
    out: list[Report] = []
    counted, jumped_before = -1000, False
    for at in dates:
        when = local(at)
        first = (when.date() - EPOCH).days + (when.time() >= time(9, 30))
        if first - counted < 45:
            continue
        i = bisect_left(p.days, first)
        if i >= len(p.days) or p.days[i] - first > 5:
            why["no price that day"] += 1
            continue
        k = bisect_left(index.days, p.days[i])
        if i < 61 or k >= len(index.days) or index.days[k] != p.days[i] or k < 1:
            why["too new"] += 1
            continue
        counted = first
        usual = float(np.median(p.dollars[i - 60 : i]))
        jump = (p.close[i] / p.close[i - 1] - 1) - (index.close[k] / index.close[k - 1] - 1)
        last, jumped_before = jumped_before, jump > 0
        if p.raw[i - 1] < 5 or usual < 1e6:
            why["too small or cheap"] += 1
            continue
        why["used"] += 1
        kinds = {"any"}
        if jump >= 0.05:
            kinds |= {"up5"}
            kinds |= {"up10"} if jump >= 0.10 else set()
            kinds |= {"busy"} if p.dollars[i] >= 3 * usual else set()
            kinds |= {"twice"} if last else set()
        before = float(p.close[i - 1] / p.close[max(0, i - 121)] - 1)
        out.append(Report(int(p.days[i]), company, ticker, float(jump), frozenset(kinds), before))
    return out


def everything(early: bool) -> tuple[list[Report], dict[str, Prices], dict[str, int]]:
    index, why = load("IWM"), Counter()
    found, prices = [], {}
    for cik, c in json.loads((DATA / "reports.json").read_text()).items():
        p = load(c["ticker"]) if c["at"] else None
        if p is None:
            continue
        mine = reactions(cik, c["ticker"], c["at"], p, index, why)
        mine = [r for r in mine if (r.day < SPLIT) == early]
        if mine:
            prices[c["ticker"]] = p
            found += mine
    return sorted(found), prices, dict(why)


def as_events(reports: list[Report]) -> list[Event]:
    return [Event(r.day, r.company, r.ticker, r.kinds) for r in reports]


def luck(chosen: list[Report], pool: list[Report], length: int, prices: dict[str, Prices], index: Prices, alike: bool) -> dict:
    """Others that reported in the same ten days, whatever their price did."""
    real = follow(as_events(chosen), length, prices, index)
    days = [r.day for r in pool]
    past = np.array([r.before for r in pool])
    dice = np.random.default_rng(2027)
    options = []
    for r in chosen:
        lo, hi = bisect_left(days, r.day - 5), bisect_right(days, r.day + 5)
        fits = np.arange(lo, hi)
        if alike:
            fits = fits[np.abs(past[lo:hi] - r.before) <= 0.1]
        options.append([int(k) for k in fits if pool[k].company != r.company])
    runs = []
    for _ in range(DRAWS):
        other = [pool[o[dice.integers(len(o))]] for o in options if o]
        runs.append(follow(as_events(sorted(other)), length, prices, index))
    gap = np.array([v - np.mean([x["months"].get(m, 0.0) for x in runs]) for m, v in real["months"].items()])
    out = {
        "others_a_year": round(float(np.mean([x["a_year"] for x in runs])), 4),
        "others_each": round(float(np.mean([x["each"] for x in runs])), 5),
        "gap_a_year": round(float(gap.mean() * 12), 4),
        "gap_t": round(float(gap.mean() / gap.std(ddof=1) * np.sqrt(len(gap))), 2),
        "beaten": int(sum(real["a_year"] > x["a_year"] for x in runs)),
    }
    return {**out, "ok": out["gap_t"] >= 2 and out["beaten"] >= 38}


def choose() -> None:
    found, prices, why = everything(early=True)
    print("reports, all years:", why, "| early ones:", len(found))
    iwm, spy = load("IWM"), load("SPY")
    rows = {}
    for version in VERSIONS:
        mine = [r for r in found if version in r.kinds]
        for length in LENGTHS:
            r = follow(as_events(mine), length, prices, iwm)
            r["spy_a_year"] = follow(as_events(mine), length, prices, spy)["a_year"]
            r.pop("months")
            rows[f"{version}-{length}"] = r
            print(f"{version:6}{length:>3} days {r['positions']:>6} bought  each {r['each']:+.2%}  middle {r['middle']:+.2%}"
                  f"  a year {r['a_year']:+.1%}  t {r['t']:+.2f}  over SPY {r['spy_a_year']:+.1%}", flush=True)  # fmt: skip
    best = max(rows, key=lambda k: rows[k]["t"])
    version, _, length = best.partition("-")
    mine = [r for r in found if version in r.kinds]
    chance = {n: luck(mine, found, int(length), prices, iwm, a) for n, a in LUCK}
    go = rows[best]["t"] >= 2 and all(c["ok"] for c in chance.values())
    out = {"best": best, "go": go, "chance": chance, "left_out": why, "rows": rows}
    (HERE / "chosen.json").write_text(json.dumps(out, indent=1, default=bool))
    print("chosen:", best, json.dumps(chance, default=bool), "goes on" if go else "ends here")


def open_locked() -> None:
    chosen, done = json.loads((HERE / "chosen.json").read_text()), HERE / "opened.json"
    if not chosen["go"] or done.exists():
        raise SystemExit("The locked years stay locked" if not chosen["go"] else "They were opened already")
    version, _, length = chosen["best"].partition("-")
    found, prices, _ = everything(early=False)
    mine = [r for r in found if version in r.kinds]
    out = {n: follow(as_events(mine), int(length), prices, load(n)) for n in ("IWM", "SPY")}
    for r in out.values():
        r.pop("months")
    years = out["IWM"]["years"]
    chance = {n: luck(mine, found, int(length), prices, load("IWM"), a) for n, a in LUCK}
    rules = {
        "over IWM with t of 2": out["IWM"]["a_year"] > 0 and out["IWM"]["t"] >= 2,
        "over SPY": out["SPY"]["a_year"] > 0,
        "ahead in 6 of 10 years": sum(r > 0 for r in years.values()) >= 6,
        "better than others that reported": chance["any report"]["ok"],
        "better than others in the same trouble": chance["same trouble"]["ok"],
        "above zero from 2022 on": sum(r for y, r in years.items() if y >= "2022") > 0,
    }
    result = {"best": chosen["best"], "passed": all(rules.values()), "rules": rules, **out, "chance": chance}
    done.write_text(json.dumps(result, indent=1, default=bool))
    print(json.dumps(result, indent=1, default=bool))


def hours() -> None:
    found = json.loads((DATA / "reports.json").read_text())
    seen = Counter(local(at).hour for c in found.values() for at in c["at"])
    print("hour in New York:", {h: seen[h] for h in sorted(seen)})


def check() -> None:
    """A company that jumps 20% on its report and then stands still must earn nothing but the costs."""
    days = np.array([d for d in range(15000, 15600) if (EPOCH + timedelta(days=d)).weekday() < 5])
    n = len(days)
    flat = Prices(days, np.ones(n), np.ones(n), np.full(n, 50.0), np.full(n, 1e8))
    close = np.ones(n)
    close[200:] = 1.2
    opens = close.copy()
    p = Prices(days, opens, close, close * 50, np.full(n, 1e8))
    for hour, which in (("12:00", 199), ("21:30", 199), ("13:00", 200)):  # the evening before, or that morning
        date = (EPOCH + timedelta(days=int(days[which]))).isoformat()
        [r] = reactions("1", "1", [f"{date}T{hour}:00.000Z"], p, flat, Counter())
        want = {("12:00", 199): 0.0, ("21:30", 199): 0.2, ("13:00", 200): 0.2}[hour, which]
        assert abs(r.jump - want) < 1e-9, (hour, which, r.jump)
        if want:
            made = follow(as_events([r]), 20, {"1": p}, flat)["each"]
            assert r.day == days[200] and abs(made + 0.005) < 1e-4, made
    print("a jump is seen and never earned")


if __name__ == "__main__":
    {"check": check, "choose": choose, "open": open_locked, "hours": hours}[sys.argv[1]]()
