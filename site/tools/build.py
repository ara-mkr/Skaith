"""Put every page together: site/tools/pages/*.html plus one shared header and footer become site/*.html.

Usage: python3 site/tools/build.py     (then commit the result; the host needs no build step)

A page starts with "key: value" lines, then a blank line, then its content. {{NAME}} is replaced by a chart from charts.py.
"""

import re
from pathlib import Path

from charts import TOKENS

SITE = Path(__file__).resolve().parent.parent
REPO = "https://github.com/ara-mkr/Skaith"
GET = f"{REPO}/releases/latest"
CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'"
NAV = [("product", "Product"), ("how-it-works", "How it works"), ("checks", "Checks"), ("results", "Results"), ("pricing", "Pricing")]
FOOT = [
    ("Explore", [(f"{p}.html", n) for p, n in NAV] + [("questions.html", "Questions")]),
    ("Project", [(REPO, "GitHub"), (GET, "Download"), (f"{REPO}/blob/main/CONTRIBUTING.md", "Contribute"), (f"{REPO}/blob/main/docs/SECURITY.md", "Security"), (f"{REPO}/blob/main/LICENSE", "MIT license")]),
    ("Legal", [("terms.html", "Terms"), ("privacy.html", "Privacy"), ("risk.html", "Risk notice"), ("accessibility.html", "Accessibility"), ("credits.html", "Credits"), ("privacy.html#contact", "Contact")]),
]


def links(items, here, base):
    return "".join(f'<a href="{u if u.startswith("http") else base + u}"{" aria-current=page" if u == here + ".html" else ""}>{n}</a>' for u, n in items)


def build(path):
    head, body = path.read_text().split("\n\n", 1)
    meta = dict(line.split(": ", 1) for line in head.splitlines())
    name, base = path.stem, meta.get("base", "")
    title = meta["title"] if name == "index" else f"{meta['title']} · Skaith"
    body = re.sub(r"\{\{(\w+)\}\}", lambda m: TOKENS[m[1]](), body).replace("{GET}", GET).replace("{REPO}", REPO)
    nav = [(f"{p}.html", n) for p, n in NAV]
    scripts = "".join(f'<script src="{base}{s}"></script>\n' if s == "data.js" else f'<script type="module" src="{base}{s}"></script>\n' for s in meta.get("scripts", "").split())
    preload = f'<link rel="preload" href="days.bin.gz" as="fetch" crossorigin>\n' if name == "index" else ""
    columns = "".join(f'<nav aria-label="{t}"><h2>{t}</h2>{links(items, name, base)}</nav>' for t, items in FOOT)
    (SITE / f"{name}.html").write_text(f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<meta name="referrer" content="no-referrer">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{title}</title>
<meta name="description" content="{meta["about"]}">
<meta name="theme-color" content="#040706">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{meta["about"]}">
<meta property="og:type" content="website">
<link rel="icon" href="{base}favicon.svg" type="image/svg+xml">
<link rel="preload" href="{base}fonts/archivo.woff2" as="font" type="font/woff2" crossorigin>
{preload}<link rel="stylesheet" href="{base}style.css">
<script src="{base}boot.js"></script>
</head>
<body class="{meta.get("class", "deep")}">
<a class="sr" href="#main">Skip to content</a>
<header class="nav" id="nav">
  <div class="pill">
    <a class="logo" href="{base}index.html" aria-label="Skaith, front page"><img class="eye" src="{base}mark.svg" width="100" height="100" alt=""><img src="{base}wordmark.svg" width="2824" height="1086" alt=""></a>
    <nav class="links" aria-label="Main"><span class="glide" aria-hidden="true"></span>{links(nav, name, base)}</nav>
  </div>
  <div class="pill side">
    <a class="enter" href="{base}sign-in.html"{" aria-current=page" if name == "sign-in" else ""}>Sign in</a>
    <a class="btn fill small get" href="{GET}">Download</a>
    <button type="button" class="burger" aria-expanded="false" aria-controls="sheet" aria-label="Menu"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 8.5h16"/><path d="M4 15.5h16"/></svg></button>
  </div>
  <nav class="sheet" id="sheet" aria-label="Menu">{links(nav + [("questions.html", "Questions"), ("sign-in.html", "Sign in"), (REPO, "GitHub")], name, base)}</nav>
</header>
<main id="main">
{body.strip()}
</main>
<footer>
  <canvas aria-hidden="true"></canvas>
  <div class="wrap">
    <div class="columns">{columns}</div>
    <a class="sign" href="{base}index.html" aria-label="Skaith, front page"><img src="{base}mark.svg" width="100" height="100" loading="lazy" alt=""><img src="{base}wordmark.svg" width="2824" height="1086" loading="lazy" alt=""></a>
    <p class="legal">Research software, not financial advice, and its authors are not investment advisers. Figures come from tests on past prices. Nobody earned them. Not affiliated with the brokers, data sources or AI companies it connects to. This site sets no cookies and runs no trackers.</p>
  </div>
</footer>
<script type="module" src="{base}site.js"></script>
{scripts}</body>
</html>
''')
    return name


if __name__ == "__main__":
    print("Built", ", ".join(build(p) for p in sorted((SITE / "tools/pages").glob("*.html"))))
