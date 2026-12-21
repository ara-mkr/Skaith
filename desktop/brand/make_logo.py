# ruff: noqa: E501 - SVG fragments read better unbroken
"""Generate the quAIntitative logo: a connectome in the shape of a brain, crossed by a rising price path.

The layout is original and deterministic. Run it from `core/` after changing a constant:
    uv run python ../desktop/brand/make_logo.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from scipy.interpolate import splev, splprep
from scipy.spatial import Delaunay

ROOT = Path(__file__).resolve().parents[2]
GROUND, LINK, NODE, PRICE = "#0f181d", "#4a86c4", "#a9d1fb", "#f0c866"

# Brain in profile, facing right, in a 100 x 100 box (y down). Cerebrum, then cerebellum and stem.
CEREBRUM = [
    (6, 47), (6, 35), (13, 23), (25, 14), (40, 9), (56, 9), (71, 14), (83, 23),
    (90, 35), (90, 46), (83, 52), (73, 53), (69, 57), (72, 63), (66, 69), (54, 71),
    (42, 67), (30, 64), (17, 60),
]  # fmt: skip
CEREBELLUM = [(16, 66), (27, 68), (38, 71), (41, 78), (34, 85), (23, 84), (15, 76)]
STEM = [(46, 74), (53, 75), (50, 84), (57, 83), (56, 93)]
STEM_LINKS = [(0, 1), (0, 2), (1, 2), (1, 3), (2, 3), (2, 4), (3, 4)]

# The signal: higher lows and higher highs, entering at the back and breaking out at the front.
PRICE_PATH = [(8, 52), (21, 40), (30, 48), (43, 31), (53, 40), (67, 22), (75, 30), (92, 7)]
PRICE_SMALL = [(8, 54), (32, 32), (48, 45), (92, 7)]


def smooth(points: list[tuple[float, float]], n: int) -> np.ndarray:
    """Closed smooth curve through the points, sampled at equal arc length."""
    ring = np.array([*points, points[0]], dtype=float)
    tck, _ = splprep(ring.T, s=0, per=True)
    dense = np.array(splev(np.linspace(0, 1, 800), tck)).T
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(dense, axis=0).T))])
    at = np.linspace(0, along[-1], n, endpoint=False)
    return np.column_stack([np.interp(at, along, dense[:, k]) for k in (0, 1)])


def inside(poly: np.ndarray, p: np.ndarray) -> bool:
    """Even-odd point-in-polygon test."""
    x, y, hit = p[0], p[1], False
    for (x1, y1), (x2, y2) in zip(poly, np.roll(poly, -1, axis=0), strict=True):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def network(
    outline: list[tuple[float, float]], rim: int, gap: float, avoid: np.ndarray, seed: int
) -> tuple[np.ndarray, list[tuple[int, int]], int]:
    """Rim nodes plus evenly spread inner nodes, wired by a triangulation."""
    edge, fine = smooth(outline, rim), smooth(outline, 200)
    rng, nodes = np.random.default_rng(seed), list(edge)
    for _ in range(6000):
        p = rng.uniform(edge.min(0), edge.max(0))
        near = min(np.hypot(*(np.array(nodes) - p).T))
        clear = min(np.hypot(*(avoid - p).T)) if len(avoid) else 99
        if near > gap and clear > gap * 0.75 and inside(fine, p):
            nodes.append(p)
    pts = np.array([*nodes, *[a for a in avoid if inside(fine, a)]])
    links = {
        tuple(sorted((int(t[i]), int(t[j]))))
        for t in Delaunay(pts).simplices
        for i, j in ((0, 1), (1, 2), (0, 2))
    }
    keep = [
        (a, b)
        for a, b in sorted(links)
        if np.hypot(*(pts[a] - pts[b])) < gap * 2.1
        and inside(fine, (pts[a] + pts[b]) / 2 * 0.995 + pts.mean(0) * 0.005)
    ]
    return pts, keep, rim


def f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


def draw(
    *,
    rim: int,
    gap: float,
    link: float,
    node: float,
    price: float,
    glow: bool,
    seed: int,
    lower: bool,
    route: list[tuple[float, float]],
) -> str:
    """SVG body for one level of detail, in the 100-unit box."""
    path = np.array(route, dtype=float)
    parts = [(CEREBRUM, rim, gap, path[:-1])]
    if lower:
        parts.append((CEREBELLUM, max(6, rim // 3), gap * 0.8, np.empty((0, 2))))
    lines, dots = [], []
    for outline, count, spacing, avoid in parts:
        pts, links, edge = network(outline, count, spacing, avoid, seed)
        on_path = {
            i for i, p in enumerate(pts) if len(avoid) and min(np.hypot(*(avoid - p).T)) < 0.01
        }
        lines += [f"M{f(pts[a][0])} {f(pts[a][1])}L{f(pts[b][0])} {f(pts[b][1])}" for a, b in links]
        dots += [
            (p, node if i < edge else node * 0.82) for i, p in enumerate(pts) if i not in on_path
        ]
    if lower:
        lines += [f"M{STEM[a][0]} {STEM[a][1]}L{STEM[b][0]} {STEM[b][1]}" for a, b in STEM_LINKS]
        dots += [(np.array(p), node * 0.9) for p in STEM]
    signal = "M" + "L".join(f"{f(x)} {f(y)}" for x, y in route)
    blur = ' filter="url(#g)"' if glow else ""
    out = [
        f'<path d="{"".join(lines)}" stroke="{LINK}" stroke-width="{link}" opacity=".62"/>',
        f'<g fill="{NODE}">'
        + "".join(f'<circle cx="{f(p[0])}" cy="{f(p[1])}" r="{f(r)}"/>' for p, r in dots)
        + "</g>",
    ]
    if glow:
        out.insert(
            0,
            f'<path d="{"".join(lines)}" stroke="{LINK}" stroke-width="{link * 3}" opacity=".3"{blur}/>',
        )
        out.append(
            f'<path d="{signal}" stroke="{PRICE}" stroke-width="{price * 1.9}" opacity=".55"{blur}/>'
        )
    out.append(
        f'<path d="{signal}" stroke="{GROUND}" stroke-width="{price * 1.75}" opacity=".85"/>'
    )
    out.append(f'<path d="{signal}" stroke="{PRICE}" stroke-width="{price}"/>')
    out.append(
        f'<g fill="{PRICE}">'
        + "".join(
            f'<circle cx="{x}" cy="{y}" r="{f(price * (1.45 if i == len(route) - 1 else 0.95))}"/>'
            for i, (x, y) in enumerate(route)
        )
        + "</g>"
    )
    return "".join(out)


ICON = dict(
    rim=30,
    gap=7.6,
    link=0.5,
    node=1.12,
    price=1.75,
    glow=True,
    seed=11,
    lower=True,
    route=PRICE_PATH,
)
SMALL = dict(
    rim=12,
    gap=19.0,
    link=1.9,
    node=3.3,
    price=5.0,
    glow=False,
    seed=4,
    lower=False,
    route=PRICE_SMALL,
)
DEFS = '<defs><radialGradient id="b" cx=".5" cy=".38" r=".8"><stop stop-color="#1d3140"/><stop offset="1" stop-color="#0b1216"/></radialGradient><filter id="g" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="2.6"/></filter><clipPath id="t"><rect x="100" y="100" width="824" height="824" rx="186"/></clipPath></defs>'
ATTRS = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'


def main() -> None:
    icon = draw(**ICON)  # type: ignore[arg-type]
    small = draw(**SMALL)  # type: ignore[arg-type]
    # macOS icons sit inside a margin; browsers want the full square.
    app = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">{DEFS}<rect x="100" y="100" width="824" height="824" rx="186" fill="url(#b)"/><g clip-path="url(#t)"><g transform="translate(161 146) scale(7.3)" {ATTRS}>{icon}</g></g></svg>'
    tab = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="{GROUND}"/><g transform="translate(4.5 10) scale(.56)" {ATTRS}>{small}</g></svg>'
    (ROOT / "desktop/brand/app-icon.svg").write_text(app + "\n")
    (ROOT / "web/public/icon.svg").write_text(tab + "\n")
    component = (
        "/**\n * A brain-shaped connectome crossed by a rising price path.\n"
        " * Generated by desktop/brand/make_logo.py; edit that, not this.\n */\n"
        'export function BrandMark({ className = "size-7" }: { className?: string }) {\n  return (\n'
        '    <svg\n      viewBox="0 -4 102 82"\n      className={className}\n      aria-hidden\n      fill="none"\n      strokeLinecap="round"\n      strokeLinejoin="round"\n'
        f"      dangerouslySetInnerHTML={{{{\n        __html:\n          '{small}',\n      }}}}\n    />\n  );\n}}\n"
    )
    (ROOT / "web/components/BrandMark.tsx").write_text(component)


if __name__ == "__main__":
    main()
