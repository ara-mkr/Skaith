"""Draw the wordmark, and update the copies in the site and the app. Usage: make_wordmark.py Archivo.ttf"""

import math
import re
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


def rect(x, y, w, h):
    return f"M{x:.1f} {y:.1f}h{w:.1f}v{h:.1f}h{-w:.1f}Z"


def climbing_a(x):
    """One slanted stroke against one upright, with a level bar."""
    top, w, stem = BASE - CAP, CAP * 0.93, STEM
    bar, under = top + CAP * 0.6, top + CAP * 0.6 + STEM * 0.86
    slope = (w - stem * 1.25) / CAP
    leg = STEM * 1.06 / math.cos(math.atan(slope))
    inside = x + w - stem
    peak = BASE - (inside - leg - x) / slope

    def edge(y):
        return x + (BASE - y) * slope

    path = (
        f"M{x:.1f} {BASE:.1f}L{edge(top):.1f} {top:.1f}H{x + w:.1f}V{BASE:.1f}H{inside:.1f}V{under:.1f}"
        f"H{edge(under) + leg:.1f}L{x + leg:.1f} {BASE:.1f}Z"
        f"M{edge(bar) + leg:.1f} {bar:.1f}H{inside:.1f}V{peak:.1f}Z"
    )
    return path, w


def candle(x):
    """A strong up day: 7% wick, 70% body, 23% wick. It reaches past the letters, as candles do."""
    over = CAP * 0.1
    top, tall = BASE - CAP - over, CAP + 2 * over
    w, wick = STEM * 1.42, STEM * 0.27
    line, opened, closed = x + (w - wick) / 2, top + tall * 0.77, top + tall * 0.07
    body = rect(x, closed, w, opened - closed)
    return rect(line, top, wick, closed - top) + body + rect(line, opened, wick, top + tall - opened), w


def write(name, box, *paths):
    body = "".join(f'<path fill="{c}" fill-rule="evenodd" d="{d}"/>' for c, d in paths)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" role="img" aria-label="quAIntitative">{body}</svg>'
    (Path(__file__).parent / name).write_text(svg + "\n")


GAP = 70
ink, ai, x = [], [], 0
for ch in "quAIntitative":
    if ch == "A":
        path, wide = climbing_a(x - 14)
        ai.append(path)
        x += wide - 14 + GAP
    elif ch == "I":
        path, wide = candle(x)
        ai.append(path)
        x += wide + GAP - bounds("n")[0] + 16
    else:
        if ch == "i":
            a, _, b, _ = bounds("ı")
            ink += [letter("ı", x), dot(x + (a + b) / 2, BASE - X_HEIGHT - DOT * 1.96, DOT)]
        else:
            ink.append(letter(ch, x))
        x += widths[chars[ord(ch)]][0] - 4

q = bounds("q")[0]
box = f"{q:.0f} 0 {x + 4 - 1.6 * q:.0f} {CAP + 400}"
a, wide = climbing_a(0)
c, thin = candle(wide + GAP)
side = (wide + GAP + thin) * 1.14
square = f"{(wide + GAP + thin - side) / 2:.0f} {BASE - CAP / 2 - side / 2:.0f} {side:.0f} {side:.0f}"
for tone, letters, accent in (("light", "#0f181d", "#1c62ad"), ("dark", "#f3f7f8", "#6cb0f7")):
    write(f"wordmark-{tone}.svg", box, (letters, "".join(ink)), (accent, "".join(ai)))
    write(f"mark-{tone}.svg", square, (accent, a + c))

# The site and the app use the same outlines.
root = Path(__file__).parents[2]
for name in ("wordmark", "mark"):
    (root / f"site/{name}.svg").write_text((Path(__file__).parent / f"{name}-dark.svg").read_text())
app = root / "web/components/Wordmark.tsx"
code = app.read_text()
code = re.sub(r'(const LETTERS =\s+)"[^"]*"', lambda m: f'{m[1]}"{"".join(ink)}"', code)
code = re.sub(r'(const AI =\s+)"[^"]*"', lambda m: f'{m[1]}"{"".join(ai)}"', code)
app.write_text(re.sub(r'viewBox="[^"]*"', f'viewBox="{box}"', code))
