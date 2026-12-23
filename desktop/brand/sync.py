"""Copy the brand SVGs into the app: `python3 desktop/brand/sync.py` after changing one.

To redraw the app icons too: `uv run --no-project --with pillow desktop/brand/sync.py --png`.
"""

import re
import subprocess
import sys
from pathlib import Path

BRAND = Path(__file__).resolve().parent
WEB = BRAND.parents[1] / "web"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def parts(name: str) -> tuple[str, str]:
    svg = (BRAND / name).read_text(encoding="utf-8")
    return re.search(r'viewBox="([^"]+)"', svg)[1], re.search(r"<svg[^>]*>(.*)</svg>", svg, re.S)[1]


def component(name: str, source: str, *, label: bool) -> str:
    box, inner = parts(source)
    told = 'role="img" aria-label={APP_NAME}' if label else "aria-hidden"
    head = 'export const APP_NAME = "Skaith";\n\n' if label else ""
    return (
        f"{head}/** From desktop/brand/{source}. Change that file and run desktop/brand/sync.py. */\n"
        f"export function {name}({{ className }}: {{ className?: string }}) {{\n"
        f'  return <svg viewBox="{box}" {told} className={{className}} dangerouslySetInnerHTML={{{{ __html: ART }}}} />;\n'
        f"}}\n\nconst ART =\n  '{inner.strip()}';\n"
    )


(WEB / "components/Wordmark.tsx").write_text(component("Wordmark", "wordmark-dark.svg", label=True))
(WEB / "components/BrandMark.tsx").write_text(component("BrandMark", "mark-dark.svg", label=False))
(WEB / "public/icon.svg").write_text((BRAND / "favicon.svg").read_text())

# macOS icons keep a margin around the tile, so the favicon is drawn at 824 of 1024 pixels.
_, art = parts("favicon.svg")
# At this size the mark needs more green around it than it does in a browser tab.
FILLS, AIRY = "translate(5 5) scale(.9)", "translate(12 12) scale(.76)"
if FILLS not in art:
    raise SystemExit("favicon.svg changed: update FILLS so the app icon keeps its margin")
art = art.replace(FILLS, AIRY)
(BRAND / "app-icon.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">'
    f'<g transform="translate(100 100) scale(8.24)">{art}</g></svg>\n'
)
if "--png" in sys.argv:
    from PIL import Image

    subprocess.run(
        [CHROME, "--headless=new", "--disable-gpu", "--default-background-color=00000000",
         "--window-size=1024,1024", f"--screenshot={BRAND / 'app-icon.png'}",
         (BRAND / "app-icon.svg").as_uri()],
        check=True, capture_output=True, timeout=90,
    )
    # Windows icons fill their square, so theirs is the same tile without the margin.
    sizes = [(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    tile = Image.open(BRAND / "app-icon.png").crop((100, 100, 924, 924))
    tile.save(BRAND / "app-icon.ico", sizes=sizes, bitmap_format="bmp")
