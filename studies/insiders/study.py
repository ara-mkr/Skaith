"""Does buying what insiders bought beat an index fund? Rules in README.md, written first.

python -m studies.insiders.study check    made-up prices with a known answer
python -m studies.insiders.study choose   2006 to 2016 only
python -m studies.insiders.study open     2017 to 2026, once, for what was chosen
"""

from __future__ import annotations

import json
import sys
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np
from studies.insiders.collect import DATA

HERE = Path(__file__).resolve().parent
LAST_CHOOSING = "2016-12-31"
LENGTHS = (5, 20, 60)
VERSIONS = ("all", "chief", "cluster", "big")
COST = 0.0025
FEWEST = 10
EPOCH = date(1970, 1, 1)
KINDS_OF_LUCK = (("any", False), ("same trouble", True))


class Prices(NamedTuple):
    days: np.ndarray
    open: np.ndarray  # with splits and dividends
    close: np.ndarray
    raw: np.ndarray  # as it was on the day
    dollars: np.ndarray


class Event(NamedTuple):
    day: int
    company: str
    ticker: str
    kinds: frozenset[str]


def number(iso: str) -> int:
    return (date.fromisoformat(iso) - EPOCH).days


def load(ticker: str) -> Prices | None:
    path = DATA / "prices" / f"{ticker}.npz"
    if not path.exists():
        return None
    z = np.load(path)
    o, c, adj, v = z["table"].astype(float)
    ok = (o > 0) & (c > 0) & (adj > 0)
    days, o, c, adj, v = z["days"][ok], o[ok], c[ok], adj[ok], np.nan_to_num(v[ok])
    if len(days) < 80:
        return None
    later = np.ones(len(days))
    for when, ratio in z["splits"]:
        later[days < when] *= ratio
    return Prices(days, o * adj / c, adj, c * later, c * v)


def events(until: str | None, since: str | None = None) -> tuple[list[Event], dict[str, int]]:
    """Filing days worth following, and why the others were left out."""
    rows = json.loads((DATA / "events.json").read_text())
    rows = [r for r in rows if (until is None or r["filed"] <= until)]
    people: dict[str, list[tuple[int, str]]] = defaultdict(list)
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        people[r["cik"]] += [(number(r["filed"]), w) for w in r["who"]]
        groups[r["cik"], r["filed"]].append(r)
    why: dict[str, int] = defaultdict(int)
    kept: dict[str, Prices | None] = {}
    out = []
    for (cik, filed), g in sorted(groups.items(), key=lambda kv: kv[0][1]):
        value = sum(r["value"] for r in g)
        if value < 50_000 or (since and filed < since):
            continue
        ticker, now = g[0]["ticker"], number(filed)
        if ticker not in kept:
            kept[ticker] = load(ticker)
        p = kept[ticker]
        if p is None:
            why["no prices"] += 1
            continue
        t = bisect_right(p.days, number(g[0]["traded"])) - 1
        if t < 0 or number(g[0]["traded"]) - p.days[t] > 7 or not 0.8 <= g[0]["price"] / p.raw[t] <= 1.25:
            why["another company or a wrong price"] += 1
            continue
        i = bisect_right(p.days, now) - 1  # the last close before the purchase
        if i < 40 or p.raw[i] < 5 or np.median(p.dollars[max(0, i - 59) : i + 1]) < 1e6:
            why["too small, cheap or new"] += 1
            continue
        kinds = {"all"}
        kinds |= {"chief"} if any(r["chief"] for r in g) else set()
        kinds |= {"big"} if value >= 500_000 else set()
        recent = {w for d, w in people[cik] if now - 30 <= d <= now}
        kinds |= {"cluster"} if len(recent) >= 2 else set()
        why["used"] += 1
        out.append(Event(now, cik, ticker, frozenset(kinds)))
    return out, dict(why)


def follow(chosen: list[Event], length: int, prices: dict[str, Prices], index: Prices) -> dict[str, object]:
    """Every day the average of the open positions over the index, and what each position made."""
    total: dict[int, float] = defaultdict(float)
    held: dict[int, int] = defaultdict(int)
    each, busy = [], dict[str, int]()
    place = {int(d): k for k, d in enumerate(index.days)}
    for e in chosen:
        p = prices[e.ticker]
        i = bisect_right(p.days, e.day)
        if i >= len(p.days) or p.days[i] - e.day > 7 or busy.get(e.company, -1) >= p.days[i]:
            continue
        last = min(i + length, len(p.days)) - 1
        busy[e.company] = int(p.days[last])
        made = base = 1.0
        for j in range(i, last + 1):
            k = place.get(int(p.days[j]))
            if k is None or (k == 0 and j > i):
                continue
            mine = p.close[j] / (p.open[j] if j == i else p.close[j - 1]) - 1
            fund = index.close[k] / (index.open[k] if j == i else index.close[k - 1]) - 1
            mine = min(mine, 1.0)  # a doubling in one day is more often a wrong price than a gain
            mine -= COST * ((j == i) + (j == last))
            total[int(p.days[j])] += mine - fund
            held[int(p.days[j])] += 1
            made, base = made * (1 + mine), base * (1 + fund)
        each.append(made - base)
    months: dict[str, float] = defaultdict(float)
    if not held:
        return {"positions": 0, "t": 0.0}
    lo, hi = min(held), max(held)
    for d in index.days[bisect_left(index.days, lo) : bisect_right(index.days, hi)]:
        month = (EPOCH.fromordinal(EPOCH.toordinal() + int(d))).isoformat()[:7]
        months[month] += total[int(d)] / held[int(d)] if held.get(int(d), 0) >= FEWEST else 0.0
    m = np.array(list(months.values()))
    years: dict[str, float] = defaultdict(float)
    for month, r in months.items():
        years[month[:4]] += r
    return {
        "positions": len(each),
        "each": round(float(np.mean(each)), 5),
        "middle": round(float(np.median(each)), 5),
        "won": round(float(np.mean(np.array(each) > 0)), 3),
        "a_year": round(float(m.mean() * 12), 4),
        "t": round(float(m.mean() / m.std(ddof=1) * np.sqrt(len(m))), 2) if len(m) > 2 and m.std() else 0.0,
        "years": {y: round(r, 3) for y, r in years.items()},
        "months": dict(months),
    }


def survivors() -> dict[str, Prices]:
    names = [f.stem for f in (DATA / "prices").glob("*.npz") if f.stem not in {"IWM", "SPY"}]
    return {n: p for n in sorted(names) if (p := load(n))}


def luck(
    chosen: list[Event], length: int, prices: dict[str, Prices], index: Prices, draws: int = 40, alike: bool = False
) -> dict[str, object]:
    """The same days and the same limits, other companies. What survivors make without any insider."""
    real = follow(chosen, length, prices, index)
    everyone = survivors()
    names = list(everyone)
    fit: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
    for n, p in everyone.items():  # every tenth day is enough to know whether it is large enough
        at = np.arange(60, len(p.days), 10)
        good = [p.raw[i] >= 5 and np.median(p.dollars[i - 59 : i + 1]) >= 1e6 for i in at]
        moved = [p.close[i] / p.close[max(0, i - 120)] - 1 for i in at]
        fit[n] = (p.days[at], np.array(good, dtype=bool), np.array(moved))

    def before(e: Event) -> float:
        p = prices[e.ticker]
        i = bisect_right(p.days, e.day) - 1
        return float(p.close[i] / p.close[max(0, i - 120)] - 1)

    dice = np.random.default_rng(2027)
    runs = []
    for _ in range(draws):
        other = []
        for e in chosen:
            want = before(e) if alike else 0.0
            for _ in range(2000 if alike else 200):
                n = names[dice.integers(len(names))]
                days, good, moved = fit[n]
                i = bisect_right(days, e.day) - 1
                if (
                    n != e.ticker
                    and i >= 0
                    and e.day - days[i] <= 20
                    and good[i]
                    and (not alike or abs(moved[i] - want) <= 0.1)
                ):
                    other.append(e._replace(company=n, ticker=n))
                    break
        runs.append(follow(other, length, everyone, index))
    mean = {m: float(np.mean([r["months"].get(m, 0.0) for r in runs])) for m in real["months"]}
    gap = np.array([real["months"][m] - mean[m] for m in real["months"]])
    return {
        "real_a_year": real["a_year"],
        "random_a_year": round(float(np.mean([r["a_year"] for r in runs])), 4),
        "random_each": round(float(np.mean([r["each"] for r in runs])), 5),
        "real_each": real["each"],
        "gap_a_year": round(float(gap.mean() * 12), 4),
        "gap_t": round(float(gap.mean() / gap.std(ddof=1) * np.sqrt(len(gap))), 2),
        "beaten": sum(real["a_year"] > r["a_year"] for r in runs),
        "draws": draws,
        "matched": round(sum(r["positions"] for r in runs) / draws / real["positions"], 2),
    }


def try_luck() -> None:
    chosen = json.loads((HERE / "chosen.json").read_text())
    version, _, length = chosen["best"].partition("-")
    found, _ = events(LAST_CHOOSING)
    prices = {t: p for t in {e.ticker for e in found} if (p := load(t))}
    mine = [e for e in found if version in e.kinds]
    out = {n: luck(mine, int(length), prices, load("IWM"), alike=a) for n, a in KINDS_OF_LUCK}
    (HERE / "luck.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def choose() -> None:
    found, why = events(LAST_CHOOSING)
    print("filing days:", why)
    prices = {t: p for t in {e.ticker for e in found} if (p := load(t))}
    iwm, spy = load("IWM"), load("SPY")
    rows = {}
    for version in VERSIONS:
        mine = [e for e in found if version in e.kinds]
        for length in LENGTHS:
            r = follow(mine, length, prices, iwm)
            r["spy_a_year"] = follow(mine, length, prices, spy)["a_year"]
            rows[f"{version}-{length}"] = {k: v for k, v in r.items() if k != "months"}
            print(f"{version:8}{length:>3} days {r['positions']:>6} bought  each {r['each']:+.2%}  middle {r['middle']:+.2%}"
                  f"  won {r['won']:.0%}  a year {r['a_year']:+.1%}  t {r['t']:+.2f}  over SPY {r['spy_a_year']:+.1%}", flush=True)  # fmt: skip
    best = max(rows, key=lambda k: rows[k]["t"])
    (HERE / "chosen.json").write_text(
        json.dumps({"best": best, "go": rows[best]["t"] >= 2, "left_out": why, "rows": rows}, indent=1)
    )
    print("chosen:", best, "goes on" if rows[best]["t"] >= 2 else "ends here")


def open_locked() -> None:
    chosen = json.loads((HERE / "chosen.json").read_text())
    done = HERE / "opened.json"
    if not chosen["go"] or done.exists():
        raise SystemExit("The locked years stay locked" if not chosen["go"] else "They were opened already")
    version, _, length = chosen["best"].partition("-")
    found, why = events(None, since="2017-01-01")
    prices = {t: p for t in {e.ticker for e in found} if (p := load(t))}
    mine = [e for e in found if version in e.kinds]
    out = {n: follow(mine, int(length), prices, load(n)) for n in ("IWM", "SPY")}
    ahead = sum(r > 0 for r in out["IWM"]["years"].values())
    clean = sum(r for y, r in out["IWM"]["years"].items() if y >= "2022")
    chance = {n: luck(mine, int(length), prices, load("IWM"), alike=a) for n, a in KINDS_OF_LUCK}
    for r in out.values():
        r.pop("months")
    rules = {
        "over IWM with t of 2": out["IWM"]["a_year"] > 0 and out["IWM"]["t"] >= 2,
        "over SPY": out["SPY"]["a_year"] > 0,
        "ahead in 6 of 10 years": ahead >= 6,
        "better than random survivors": chance["any"]["gap_t"] >= 2 and chance["any"]["beaten"] >= 38,
        "better than survivors in the same trouble": chance["same trouble"]["gap_t"] >= 2
        and chance["same trouble"]["beaten"] >= 38,
        "above zero from 2022 on": clean > 0,
    }
    result = {
        "best": chosen["best"],
        "passed": all(rules.values()),
        "rules": rules,
        "left_out": why,
        **out,
        "chance": chance,
    }
    done.write_text(json.dumps(result, indent=1, default=bool))
    print(json.dumps(result, indent=1, default=bool))


def check() -> None:
    """Forty companies that gain 0.1% a day over the index for 20 days after a filing, then nothing."""
    days = np.arange(15000, 15000 + 900)
    flat = Prices(days, np.ones(900), np.ones(900), np.ones(900), np.ones(900))
    dice = np.random.default_rng(1)
    prices, found = {}, []
    for c in range(40):
        gain = np.zeros(900)
        for at in range(100, 860, 70):
            gain[at + 1 : at + 21] = 0.001
            found.append(Event(int(days[at]), str(c), str(c), frozenset({"all"})))
        close = np.cumprod(1 + gain + dice.normal(0, 1e-6, 900))
        prices[str(c)] = Prices(days, np.concatenate([[1.0], close[:-1]]), close, close, close)
    found.sort()
    r = follow(found, 20, prices, flat)
    want = 1.001**20 * (1 - 2 * COST) - 1
    assert abs(r["each"] - want) < 2e-4, (r["each"], want)
    nothing = follow([e._replace(day=e.day + 25) for e in found], 20, prices, flat)
    assert abs(nothing["each"] + 2 * COST) < 2e-4, nothing["each"]  # only the costs are left
    early = follow([e._replace(day=e.day - 1) for e in found], 20, prices, flat)
    assert early["each"] < r["each"]  # one day early catches one day less, so nothing is seen ahead
    print("the sums are right:", r["each"], nothing["each"], early["each"])


if __name__ == "__main__":
    {"check": check, "choose": choose, "luck": try_luck, "open": open_locked}[sys.argv[1]]()
