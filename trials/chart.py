"""The report's one picture: what $1 became in the average AI space, in SPY and in T-bills."""

from __future__ import annotations

import math

import numpy as np

from trials.analyse import average_space, bills, calendar, daily
from trials.c_replay import load
from trials.d_settings import arm
from trials.log import ROOT

W, H, LEFT, RIGHT, TOP, BOTTOM = 920, 480, 56, 178, 84, 44
INK, SOFT, GRID = "#191919", "#666666", "#e6e6e6"


def main() -> None:
    runs = [r for p in arm("app", 60) if (r := load(p))]
    assert len(runs) == 60
    days, r = average_space(runs)
    lines = [
        ("Holding US stocks", "#f47230", np.nan_to_num(daily("SPY")[days])),
        ("Skaith, average space", "#257de0", r),
        ("T-bills", "#00b894", bills()[days]),
    ]
    dates = [calendar()[d] for d in days]
    top = math.log(16)
    x = lambda i: LEFT + (W - LEFT - RIGHT) * i / (len(days) - 1)
    low = math.log(0.5)
    y = lambda v: H - BOTTOM - (H - TOP - BOTTOM) * (math.log(v) - low) / (top - low)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif" role="img" '
        'aria-label="Growth of one dollar, 2004 to 2026">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        f'<text x="{LEFT}" y="32" font-size="18" font-weight="600" fill="{INK}">'
        "What $1 became, January 2004 to December 2026</text>",
        f'<text x="{LEFT}" y="54" font-size="13" fill="{SOFT}">Replays on past prices, simulated '
        "money, after costs. Each step up the side doubles the money.</text>",
    ]
    for v in (0.5, 1, 2, 4, 8, 16):
        out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{y(v):.1f}" y2="{y(v):.1f}" '
                   f'stroke="{GRID}" stroke-width="1"/>')  # fmt: skip
        out.append(f'<text x="{LEFT - 8}" y="{y(v) + 4:.1f}" font-size="12" text-anchor="end" '
                   f'fill="{SOFT}">${v:g}</text>')  # fmt: skip
    for year in range(2004, 2027, 4):
        i = next(k for k, d in enumerate(dates) if d >= f"{year}-01-01")
        out.append(f'<text x="{x(i):.1f}" y="{H - 18}" font-size="12" fill="{SOFT}">{year}</text>')
    for name, colour, gain in lines:
        worth = np.cumprod(1 + gain)
        step = [*range(0, len(worth), 8), len(worth) - 1]
        path = "M" + "L".join(f"{x(i):.1f},{y(worth[i]):.1f}" for i in step)
        out.append(f'<path d="{path}" fill="none" stroke="{colour}" stroke-width="2" '
                   'stroke-linejoin="round"/>')  # fmt: skip
        end = y(worth[-1])
        out.append(f'<circle cx="{x(len(worth) - 1):.1f}" cy="{end:.1f}" r="4" fill="{colour}"/>')
        out.append(f'<text x="{W - RIGHT + 12}" y="{end - 2:.1f}" font-size="13" font-weight="600" '
                   f'fill="{INK}">${worth[-1]:.2f}</text><text x="{W - RIGHT + 12}" '
                   f'y="{end + 14:.1f}" font-size="12" fill="{SOFT}">{name}</text>')  # fmt: skip
        print(name, round(float(worth[-1]), 2))
    out.append("</svg>")
    (ROOT.parent / "docs/images/trial-growth.svg").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
