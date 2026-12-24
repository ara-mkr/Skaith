"""The charts on the deep pages, drawn once from site/data.js as plain SVG. Positions are percentages, so text never shrinks."""

import json
from pathlib import Path
from statistics import median

SITE = Path(__file__).resolve().parent.parent
_raw = (SITE / "data.js").read_text()
ROUND = json.loads(_raw[_raw.index("{") : _raw.rindex("}") + 1])
IDEAS = [dict(zip(("name", "kind", "by", "market", "growth", "fall", "sharpe", "state"), i)) for i in ROUND["ideas"]]
REPORTS, CHECKS, ODDS = ROUND["reports"], ROUND["checks"], ROUND["odds"]

# From the same two rounds: yearly growth of choosing a winner each quarter with past data only, against just holding.
HINDSIGHT = [("Crypto", 0.221, 0.531), ("Stocks, bonds, gold", 0.082, 0.139), ("US index funds", 0.065, 0.108), ("US sectors", 0.029, 0.087)]


# From the trial of 22 December 2026 (branch claude/skaith-trial-9cae94, trials/results), without AI. Growth and falls are those of
# the average space alive each day. TRIAL is c_app.json, PICKS is d_random.json and d_no_checks.json, PASSED is b_reading.json.
TRIAL = {"app": (0.0362, -0.156), "hold": (0.1031, -0.552)}
PICKS = [("Skaith", 0.0378, "4 of 30", "g"), ("Random picks", 0.0444, "4 of 30", "s"), ("Checks switched off", 0.0460, "7 of 30", "s"), ("Just holding", 0.1099, "", "w")]
# studies/idle_money, step five: 19 spaces, two years each, prices up to 2018. "no2008" leaves that year out.
# studies/final_test: growth a year and worst fall, 2019 to 2026. The rule as the app runs it, then SPY.
FINAL = {"grew": (0.055, 0.161), "fell": (0.337, 0.337)}
CURRENT = {"grew": (0.106, 0.031, 0.086), "no2008": (0.102, 0.130), "fell": (0.18, 0.09, 0.55)}
# Next year of ideas asked for with names and dates hidden: e_judged.json (beat holding) and e_why.json (share of money invested).
WRITERS = [("The app, without AI", 279, 0.072, 0.475), ("ChatGPT, cheaper model", 136, 0.184, 0.789), ("ChatGPT, stronger model", 124, 0.129, 0.646)]
# c_ai.json: five one-year spaces, each with a twin without AI.
AI_YEARS = [("Run by ChatGPT", 0.0118, "g"), ("Without AI", 0.0257, "s"), ("Just holding", 0.1108, "w")]
PASSED = [("Made money", 0.693, 0.682), ("Beat just holding", 0.200, 0.218)]


def pct(v, d=0):
    return f"{v * 100:.{d}f}%".replace("-", "\u2212")


def figure(title, body, note="", key="", cls=""):
    key = f'<p class="key">{key}</p>' if key else ""
    note = f'<p class="note">{note}</p>' if note else ""
    return f'<figure class="chart {cls}"><figcaption><h3>{title}</h3>{key}</figcaption>{body}{note}</figure>'


def svg(height, body, label):
    return f'<svg width="100%" height="{height}" role="img" aria-label="{label}">{body}</svg>'


def dot(cls):
    return f'<i class="k {cls}"></i>'


def funnel():
    n = len(IDEAS)
    steps = [("Ideas tested", n), ("Given a full check", sum(i["state"] > 0 for i in IDEAS)), ("Passed", sum(i["state"] >= 2 for i in IDEAS)), ("Got money", sum(i["state"] == 3 for i in IDEAS))]
    rows = "".join(
        f'<text class="t" x="0" y="{k * 58 + 16}">{name}</text><text class="v" x="100%" y="{k * 58 + 16}" text-anchor="end">{v}</text>'
        f'<rect class="track" x="0" y="{k * 58 + 26}" width="100%" height="12" rx="4"/><rect class="{"g" if k == 3 else "w"}" x="0" y="{k * 58 + 26}" width="{max(v / n * 100, 0.8):.2f}%" height="12" rx="4"/>'
        for k, (name, v) in enumerate(steps)
    )
    return figure("From 118 strategies to two", svg(220, rows, ", ".join(f"{a}: {b}" for a, b in steps)))


def checks_passed(limit=None):
    rows, label = "", []
    ids = list(CHECKS)
    if limit:
        ids = limit
    for k, c in enumerate(ids):
        ran = [r["checks"][c][0] for r in REPORTS if c in r["checks"]]
        good = sum(ran)
        label.append(f"{CHECKS[c][0]}: {good} of {len(ran)}")
        y = k * 46
        rows += f'<text class="t" x="0" y="{y + 15}">{CHECKS[c][0]}</text><text class="v" x="100%" y="{y + 15}" text-anchor="end">{good} of {len(ran)}</text>'
        for i in range(len(ran)):
            rows += f'<rect class="{"w" if i < good else "a"}" x="{i * 100 / 11:.2f}%" y="{y + 24}" width="8.5%" height="8" rx="3"/>'
    return figure("Which checks the eleven passed", svg(len(ids) * 46, rows, ". ".join(label)), "One block for each strategy that took the check." + ("" if limit else " The last one only applies when many were compared at once."), f"<span>{dot('w')}Passed</span> <span>{dot('a')}Failed</span>")


def bars(rows, top, y=0):
    """Rows of (name, shown value, size, class), one bar each on a shared scale."""
    return "".join(
        f'<text class="t" x="0" y="{y + k * 58 + 16}">{name}</text><text class="v" x="100%" y="{y + k * 58 + 16}" text-anchor="end">{shown}</text>'
        f'<rect class="track" x="0" y="{y + k * 58 + 26}" width="100%" height="12" rx="4"/><rect class="{cls}" x="0" y="{y + k * 58 + 26}" width="{size / top * 100:.2f}%" height="12" rx="4"/>'
        for k, (name, shown, size, cls) in enumerate(rows)
    )


def final():
    names = (("Rule for unused money", "g"), ("Just holding", "w"))
    part = ""
    for title, key, top, d in (("Growth a year", "grew", 0.2, 1), ("Worst fall", "fell", 0.6, 0)):
        rows = [(n, pct(v, d), v, c) for (n, c), v in zip(names, FINAL[key], strict=True)]
        part += f"<div><h4>{title}</h4>{svg(100, bars(rows, top), title + ': ' + ', '.join(f'{r[0]} {r[1]}' for r in rows))}</div>"
    return figure("Final test, January 2019 to December 2026", part, "The rule on its own, as the app runs it, against holding SPY with dividends. Run once. Simulated: nobody earned this.")


def current():
    names = (("Current version", "g"), ("First version", "s"), ("Just holding", "w"))
    part = ""
    for title, key, who, top, d in (("Growth a year", "grew", names, 0.14, 1), ("The same without 2008", "no2008", (names[0], names[2]), 0.14, 1), ("Worst fall, all spaces averaged", "fell", names, 0.6, 0)):
        rows = [(n, pct(v, d), v, c) for (n, c), v in zip(who, CURRENT[key], strict=True)]
        part += f"<div><h4>{title}</h4>{svg(len(rows) * 58 - 16, bars(rows, top), title + ': ' + ', '.join(f'{r[0]} {r[1]}' for r in rows))}</div>"
    return figure("19 spaces without AI, prices up to 2018", part, "Two years each, against holding SPY with dividends. These are not the same dates as the 60 spaces of the first trial, so the first version&rsquo;s figure differs. Simulated: nobody earned this.")


def trial():
    a, b = TRIAL["app"], TRIAL["hold"]
    grew = svg(100, bars([("Skaith", pct(a[0], 1), a[0], "g"), ("Just holding", pct(b[0], 1), b[0], "w")], 0.12), f"Growth a year: Skaith {pct(a[0], 1)}, just holding {pct(b[0], 1)}")
    fell = svg(100, bars([("Skaith", pct(a[1]), -a[1], "g"), ("Just holding", pct(b[1]), -b[1], "w")], 0.6), f"Worst fall: Skaith {pct(a[1])}, just holding {pct(b[1])}")
    return figure("The first version: 60 spaces without AI", f"<div><h4>Growth a year</h4>{grew}</div><div><h4>Worst fall on the way</h4>{fell}</div>", "The average of all 60 spaces, against holding SPY with dividends. The worst single space fell 20%. The smaller fall is mostly because about 78% of the money typically sat in cash. Simulated: nobody earned this.")


def picks():
    rows = [(n, pct(g, 1), g, c) for n, g, _, c in PICKS]
    return figure("Choosing and checking added nothing we could measure", svg(222, bars(rows, 0.12), ". ".join(f"{r[0]}: {r[1]}" for r in rows)), f"Growth a year for the same 30 start dates, up to two years each. {PICKS[0][2]} Skaith runs beat holding, {PICKS[1][2]} random ones and {PICKS[2][2]} with checks off. Simulated: nobody earned this.")


def ai_years():
    rows = [(name, pct(v, 1), v, cls) for name, v, cls in AI_YEARS]
    return figure("Average growth over five separate years", svg(174, bars(rows, 0.12), ". ".join(f"{r[0]} {r[1]}" for r in rows)), "Years starting November 2006, March 2012, July 2017, October 2022 and December 2025, on past prices.")


def passed():
    rows, label = "", []
    for k, (name, yes, no) in enumerate(PASSED):
        y = k * 92
        label.append(f"{name}: passed {pct(yes)}, failed {pct(no)}")
        rows += f'<text class="t" x="0" y="{y + 16}">{name}</text>'
        for j, (v, cls) in enumerate(((yes, "g"), (no, "s"))):
            rows += f'<rect class="{cls}" x="0" y="{y + 28 + j * 20}" width="{v * 88:.1f}%" height="12" rx="4"/><text class="s" x="{v * 88 + 1.5:.1f}%" y="{y + 39 + j * 20}">{pct(v)}</text>'
    return figure("What happened in the year after the checks", svg(168, rows, ". ".join(label)), "300 strategies that passed and 1,603 that failed, judged at the end of each year from 2005 and followed for a full year. Share of each group, on past prices.", f"<span>{dot('g')}Passed the checks</span> <span>{dot('s')}Failed them</span>")


def writers():
    rows, label = "", []
    for k, (name, n, beat, held) in enumerate(WRITERS):
        y = k * 92
        label.append(f"{name}, {n} ideas: {pct(beat)} beat just holding, {pct(held)} of the money invested")
        rows += f'<text class="t" x="0" y="{y + 16}">{name}</text><text class="v" x="100%" y="{y + 16}" text-anchor="end">{n} ideas</text>'
        for j, (v, cls) in enumerate(((beat, "g"), (held, "s"))):
            rows += f'<rect class="{cls}" x="0" y="{y + 28 + j * 20}" width="{v * 88:.1f}%" height="12" rx="4"/><text class="s" x="{v * 88 + 1.5:.1f}%" y="{y + 39 + j * 20}">{pct(v)}</text>'
    return figure("Who wrote the better ideas?", svg(260, rows, ". ".join(label)), "Ideas asked for at the end of 2012, 2016, 2019 and 2022 and followed for the next year, on past prices.", f"<span>{dot('g')}Share that beat just holding</span> <span>{dot('s')}Average share of money invested</span>")


def hindsight():
    top, rows = 0.6, ""
    for k, (name, picked, held) in enumerate(HINDSIGHT):
        y = k * 62
        a, b = picked / top * 100, held / top * 100
        rows += f'<text class="t" x="0" y="{y + 16}">{name}</text>'
        rows += f'<line class="track" x1="0" x2="100%" y1="{y + 38}" y2="{y + 38}"/><line class="join" x1="{a:.1f}%" x2="{b:.1f}%" y1="{y + 38}" y2="{y + 38}"/>'
        rows += f'<circle class="g" cx="{a:.1f}%" cy="{y + 38}" r="6"/><circle class="w" cx="{b:.1f}%" cy="{y + 38}" r="6"/>'
        rows += f'<text class="v" x="100%" y="{y + 16}" text-anchor="end">{pct(picked, 1)} against {pct(held, 1)}</text>'
    label = ". ".join(f"{n}: picking {pct(p, 1)}, holding {pct(h, 1)}" for n, p, h in HINDSIGHT)
    return figure("Choosing winners did worse than holding", svg(250, rows, label), "Growth a year on past prices, from 0 to 60%. A winner was chosen every quarter using only what was known then. Simulated: nobody earned this.", f"<span>{dot('g')}Picking a winner each quarter</span> <span>{dot('w')}Just holding the market</span>")


def authors():
    lo, hi = -0.9, 2.1
    x = lambda v: (v - lo) / (hi - lo) * 100  # noqa: E731
    rows, label = "", []
    for k, (name, kind, cls) in enumerate((("Written by AI", 2, "g"), ("Published", 1, "w"), ("Random", 0, "s"))):
        vals = sorted(i["sharpe"] for i in IDEAS if i["kind"] == kind)
        m, y = median(vals), k * 84
        label.append(f"{name}: {len(vals)} strategies, middle {m:.2f}")
        rows += f'<text class="t" x="0" y="{y + 16}">{name}, {len(vals)}</text><text class="v" x="100%" y="{y + 16}" text-anchor="end">middle {m:.2f}</text>'
        rows += f'<line class="track" x1="0" x2="100%" y1="{y + 48}" y2="{y + 48}"/>'
        rows += "".join(f'<circle class="{cls} thin" cx="{x(v):.1f}%" cy="{y + 48 + ((i * 7) % 5 - 2) * 4.5:.1f}" r="4"/>' for i, v in enumerate(vals))
        rows += f'<line class="mid" x1="{x(m):.1f}%" x2="{x(m):.1f}%" y1="{y + 30}" y2="{y + 66}"/>'
    rows += "".join(f'<text class="s" x="{x(v):.1f}%" y="268" text-anchor="middle">{str(v).replace("-", chr(8722))}</text>' for v in (0, 1, 2) if x(v) < 97)
    return figure("AI, published and random strategies", svg(276, rows, ". ".join(label)), "Each dot is one strategy. Further right is more return for the risk (Sharpe ratio). The tall line is the middle one.")


def fan():
    def one(key, name):
        f = ODDS[key]["fan"]
        lo, hi = 0.4, 2.1
        y = lambda v: 100 - (v - lo) / (hi - lo) * 100  # noqa: E731
        x = lambda i: i / 12 * 100  # noqa: E731
        band = lambda a, b: " ".join(f"{x(i):.1f},{y(r[b]):.2f}" for i, r in enumerate(f)) + " " + " ".join(f"{x(i):.1f},{y(r[a]):.2f}" for i, r in reversed(list(enumerate(f))))  # noqa: E731
        line = " ".join(f"{x(i):.1f},{y(r[2]):.2f}" for i, r in enumerate(f))
        inner = f'<polygon class="band1" points="{band(0, 4)}"/><polygon class="band2" points="{band(1, 3)}"/><line class="start" x1="0" x2="100" y1="{y(1):.2f}" y2="{y(1):.2f}"/><polyline class="line" points="{line}"/>'
        end = "".join(f'<text class="s" x="100%" y="{y(f[12][k]):.1f}%" dy="4" text-anchor="end">{round(f[12][k] * 100)}</text>' for k in (0, 2, 4))
        label = f"{name}: after a year 100 becomes {round(f[12][0] * 100)} in a bad year, {round(f[12][2] * 100)} in a middle one, {round(f[12][4] * 100)} in a good one"
        body = f'<svg width="100%" height="230" role="img" aria-label="{label}"><svg x="0" y="0" width="90%" height="100%" viewBox="0 0 100 100" preserveAspectRatio="none">{inner}</svg>{end}</svg>'
        return f'<div><h4>{name}</h4>{body}<p class="ends"><span>Today</span><span>One year</span></p></div>'

    return figure("The same money, two styles", f'<div class="pair">{one("balanced", "Balanced")}{one("bold", "Bold")}</div>', "Every 100 you start with, across 4,000 simulated years. The dark band holds 9 years in 10, the lighter one the middle half, the solid line is the middle year. The dashed line is the 100 you started with. Half of the past gain is taken off. Not a forecast.")


def styles():
    rows = ""
    for k, (name, vol, fall, day) in enumerate((("Careful", "10% a year", 15, 5), ("Balanced", "20% a year", 25, 8), ("Bold", "no target", 40, 15))):
        y = k * 88
        rows += f'<text class="t" x="0" y="{y + 16}">{name}</text><text class="v" x="100%" y="{y + 16}" text-anchor="end">aims for swings of {vol}</text>' if vol != "no target" else f'<text class="t" x="0" y="{y + 16}">{name}</text><text class="v" x="100%" y="{y + 16}" text-anchor="end">no swing target</text>'
        for j, (v, cls) in enumerate(((fall, "w"), (day, "s"))):
            rows += f'<rect class="{cls}" x="0" y="{y + 28 + j * 18}" width="{v * 2}%" height="10" rx="4"/><text class="s" x="{v * 2 + 1.5}%" y="{y + 37 + j * 18}">{v}%</text>'
    return figure("How much each style may lose before a strategy is sold", svg(250, rows, "Careful: 15% from the top or 5% in a day. Balanced: 25% or 8%. Bold: 40% or 15%"), "", f"<span>{dot('w')}From its highest point</span> <span>{dot('s')}In one day</span>")


def sealed():
    body = '<rect class="w" x="0" y="0" width="79.6%" height="44" rx="6"/><rect class="g" x="80.4%" y="0" width="19.6%" height="44" rx="6"/><text class="s" x="0" y="66">1993</text><text class="s" x="100%" y="66" text-anchor="end">Sealed, to today</text>'
    return figure("Four fifths open, one fifth sealed", svg(74, body, "The oldest 80% of history is open, the newest 20% is sealed"))


# Small drawings for the four questions. They show an idea, not data, and say so to screen readers.
def sketch(kind):
    pts = lambda f: " ".join(f"{i * 4},{f(i):.1f}" for i in range(51))  # noqa: E731
    import math

    wob = lambda i, k=1.0: math.sin(i * 0.9) * 5 * k + math.sin(i * 0.37 + 1) * 8 * k  # noqa: E731
    art = {
        "rule": f'<polyline class="line g" points="{pts(lambda i: 78 - i * 0.9 + wob(i, 0.9))}"/><polyline class="line s" points="{pts(lambda i: 74 - i * 0.62)}"/>',
        "enough": "".join(f'<circle class="{"w" if i % 9 else "g"}" cx="{8 + (i % 20) * 9.7:.1f}" cy="{22 + (i // 20) * 14}" r="2.4"/>' for i in range(120)),
        "better": f'<polyline class="line s" points="{pts(lambda i: 95 - i * 0.9 + wob(i, 0.8))}"/><polyline class="line g" points="{pts(lambda i: 95 - i * 1.5 + wob(i, 0.5))}"/>',
        "luck": "".join(f'<rect class="{"g" if i == 21 else "s"}" x="{i * 8.2 + 2:.1f}" y="{105 - 88 * math.exp(-(((i - 10) / 5) ** 2)) - 3:.1f}" width="6" height="{88 * math.exp(-(((i - 10) / 5) ** 2)) + 3:.1f}" rx="2"/>' for i in range(24)),
        "life": f'<polyline class="line g" points="{pts(lambda i: 90 - i * 1.4 + wob(i, 0.5))}"/>' + "".join(f'<polyline class="line s" points="{pts(lambda i, d=d: 90 - i * (1.4 - d * 0.28) + wob(i + d, 0.6))}"/>' for d in (1, 2, 3)),
    }[kind]
    return f'<svg class="sketch" viewBox="0 0 200 110" aria-hidden="true">{art}</svg>'


TOKENS = {
    "FUNNEL": funnel, "CHECKS": checks_passed, "HINDSIGHT": hindsight, "TRIAL": trial, "FINAL": final, "CURRENT": current, "PICKS": picks, "PASSED": passed, "WRITERS": writers, "AI_YEARS": ai_years, "AUTHORS": authors, "FAN": fan, "STYLES": styles, "SEALED": sealed,
    **{f"SKETCH_{k.upper()}": (lambda k=k: sketch(k)) for k in ("rule", "enough", "better", "luck", "life")},
    "CHECKS_SHORT": lambda: checks_passed(["costs", "alpha", "timing", "validation", "dsr", "drawdown"]),
}
