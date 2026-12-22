"""Draw the wordmark."""

import math
import sys
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

font = instantiateVariableFont(TTFont(sys.argv[1]), {"wght": 520, "wdth": 106})
glyphs, chars, widths = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
CAP, X_HEIGHT = font["OS/2"].sCapHeight, font["OS/2"].sxHeight
BASE = CAP + 140


def bounds(ch):
    pen = BoundsPen(glyphs)
    glyphs[chars[ord(ch)]].draw(pen)
    return pen.bounds


STEM = bounds("I")[2] - bounds("I")[0]
DOT = (bounds("i")[2] - bounds("i")[0]) * 0.61


def letter(ch, x):
    pen = SVGPathPen(glyphs, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
    glyphs[chars[ord(ch)]].draw(TransformPen(pen, (1, 0, 0, -1, x, BASE)))
    return pen.getCommands()


def dot(cx, cy, r):
    return f"M{cx - r:.1f} {cy:.1f}a{r:.1f} {r:.1f} 0 1 0 {2 * r:.1f} 0a{r:.1f} {r:.1f} 0 1 0 {-2 * r:.1f} 0Z"


def dotted_a(x, w):
    top, cx, flat = BASE - CAP, x + w / 2, STEM * 0.56
    slope = (w / 2 - flat) / CAP
    leg = STEM * 1.06 / math.cos(math.atan(slope))
    crotch = top + (leg - flat) / slope
    legs = (
        f"M{cx - flat:.1f} {top:.1f}H{cx + flat:.1f}L{x + w:.1f} {BASE:.1f}H{x + w - leg:.1f}"
        f"L{cx:.1f} {crotch:.1f}L{x + leg:.1f} {BASE:.1f}H{x:.1f}Z"
    )
    return legs + dot(cx, BASE - CAP * 0.155, DOT * 1.12)


def write(name, box, *paths):
    body = "".join(f'<path fill="{c}" d="{d}"/>' for c, d in paths)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" role="img" aria-label="quAIntitative">{body}</svg>'
    (Path(__file__).parent / name).write_text(svg + "\n")


left, _, right, _ = bounds("A")
ink, ai, x = [], [], 0
for ch in "quAIntitative":
    if ch == "A":
        ai.append(dotted_a(x + left, right - left))
    elif ch == "i":
        a, _, b, _ = bounds("ı")
        ink += [letter("ı", x), dot(x + (a + b) / 2, BASE - X_HEIGHT - DOT * 1.96, DOT)]
    else:
        (ai if ch == "I" else ink).append(letter(ch, x))
    x += widths[chars[ord(ch)]][0] - 4

q = bounds("q")[0]
box = f"{q:.0f} 0 {x + 4 - 1.6 * q:.0f} {CAP + 400}"
side = CAP * 1.35
square = f"{(right - left - side) / 2:.0f} {BASE - CAP - (side - CAP) / 2:.0f} {side:.0f} {side:.0f}"
for tone, letters, accent in (("light", "#0f181d", "#1c62ad"), ("dark", "#f3f7f8", "#6cb0f7")):
    write(f"wordmark-{tone}.svg", box, (letters, "".join(ink)), (accent, "".join(ai)))
    write(f"mark-{tone}.svg", square, (accent, dotted_a(0, right - left)))
