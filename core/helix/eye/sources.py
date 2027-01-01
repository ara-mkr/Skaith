"""Where the watcher looks. Only feeds and interfaces their owners publish for others to read.

Papers behind a paywall are read as the headlines they give away. Adding a source is one line.
"""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel

MAX_BYTES = 3_000_000
_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


class Item(BaseModel):
    """One headline, and when it was first seen here. That moment is all a call may be based on."""

    id: str
    source: str
    title: str
    summary: str = ""
    url: str = ""
    seen_at: datetime


Found = list[tuple[str, str, str]]  # title, summary, address


def clean(text: str, limit: int) -> str:
    plain = _SPACE.sub(" ", _TAG.sub(" ", html.unescape(text or ""))).strip()
    return plain if len(plain) <= limit else plain[: limit - 1].rstrip() + "…"


def read_feed(body: bytes) -> Found:
    """RSS and Atom. A feed that declares entities is refused, since they can be made to explode."""
    if b"<!ENTITY" in body or b"<!DOCTYPE" in body[:2000]:
        raise ValueError("The feed has a document type, which is not read")
    root = ET.fromstring(body)  # noqa: S314
    out: Found = []
    for node in root.iter():
        if node.tag.rpartition("}")[2] not in {"item", "entry"}:
            continue
        got = {"title": "", "summary": "", "link": ""}
        for child in node:
            name = child.tag.rpartition("}")[2]
            if name == "title":
                got["title"] = child.text or ""
            elif name in {"description", "summary"} and not got["summary"]:
                got["summary"] = child.text or ""
            elif name == "link" and not got["link"]:
                got["link"] = child.get("href") or child.text or ""
        out.append((got["title"], got["summary"], got["link"].strip()))
    return out


def read_hacker_news(body: bytes) -> Found:
    return [
        (h.get("title") or "", f"{h.get('points') or 0} points", h.get("url") or "")
        for h in json.loads(body)["hits"]
    ]


def read_github(body: bytes) -> Found:
    return [
        (f"New project: {r['full_name']}", r.get("description") or "", r["html_url"])
        for r in json.loads(body)["items"]
    ]


def read_federal_register(body: bytes) -> Found:
    return [
        (r["title"], r.get("abstract") or "", r.get("html_url") or "")
        for r in json.loads(body)["results"]
    ]


def read_polymarket(body: bytes) -> Found:
    out: Found = []
    for m in json.loads(body):
        odds = json.loads(m.get("outcomePrices") or "[]")
        names = json.loads(m.get("outcomes") or "[]")
        said = ", ".join(f"{n} {float(p):.0%}" for n, p in zip(names, odds, strict=False))
        out.append((f"Betting odds: {m['question']}", said, f"https://polymarket.com/{m['slug']}"))
    return out


def read_apps(body: bytes) -> Found:
    rows = json.loads(body)["feed"]["results"]
    return [
        (f"Number {i} free iPhone app: {r['name']}", r.get("artistName") or "", r.get("url") or "")
        for i, r in enumerate(rows, 1)
    ]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    group: str
    url: str
    read: Callable[[bytes], Found] = read_feed
    minutes: int = 15


_DOW = "https://feeds.content.dowjones.io/public/rss/"
_NYT = "https://rss.nytimes.com/services/xml/rss/nyt/"
SOURCES: tuple[Source, ...] = (
    Source("wsj_markets", "Wall Street Journal, markets", "News", _DOW + "RSSMarketsMain"),
    Source("wsj_tech", "Wall Street Journal, technology", "News", _DOW + "RSSWSJD"),
    Source("marketwatch", "MarketWatch", "News", _DOW + "mw_topstories"),
    Source("nyt_business", "New York Times, business", "News", _NYT + "Business.xml"),
    Source("nyt_tech", "New York Times, technology", "News", _NYT + "Technology.xml"),
    Source("bloomberg", "Bloomberg, markets", "News", "https://feeds.bloomberg.com/markets/news.rss"),
    Source(
        "bloomberg_tech", "Bloomberg, technology", "News",
        "https://feeds.bloomberg.com/technology/news.rss",
    ),
    Source("ft", "Financial Times", "News", "https://www.ft.com/rss/home"),
    Source("cnbc", "CNBC", "News", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    Source(
        "prnewswire", "PR Newswire, company releases", "Companies",
        "https://www.prnewswire.com/rss/news-releases-list.rss",
    ),
    Source(
        "fed", "Federal Reserve", "Government",
        "https://www.federalreserve.gov/feeds/press_all.xml", minutes=30,
    ),
    Source(
        "fda", "FDA, drugs and devices", "Government",
        "https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/press-releases/rss.xml",
        minutes=30,
    ),
    Source(
        "sec_press", "SEC, announcements", "Government",
        "https://www.sec.gov/news/pressreleases.rss", minutes=60,
    ),
    Source(
        "federal_register", "New US rules", "Government",
        "https://www.federalregister.gov/api/v1/documents.json?per_page=40&order=newest",
        read_federal_register, 120,
    ),
    Source("yc", "Y Combinator", "Startups", "https://www.ycombinator.com/blog/rss", minutes=120),
    Source("techcrunch", "TechCrunch", "Startups", "https://techcrunch.com/feed/"),
    Source(
        "techcrunch_venture", "TechCrunch, funding", "Startups",
        "https://techcrunch.com/category/venture/feed/", minutes=30,
    ),
    Source(
        "product_hunt", "Product Hunt", "Startups",
        "https://www.producthunt.com/feed", minutes=60,
    ),
    Source(
        "hacker_news", "Hacker News, front page", "Startups",
        "https://hn.algolia.com/api/v1/search?tags=front_page", read_hacker_news, 30,
    ),
    Source(
        "show_hn", "Hacker News, things people built", "Startups",
        "https://hn.algolia.com/api/v1/search_by_date?tags=show_hn&numericFilters=points%3E20",
        read_hacker_news, 60,
    ),
    Source(
        "github", "New popular code", "Startups",
        "https://api.github.com/search/repositories?q=created:%3E{week_ago}&sort=stars&per_page=20",
        read_github, 360,
    ),
    Source(
        "young_science", "Science fairs and young inventors", "Science",
        "https://www.societyforscience.org/feed/", minutes=360,
    ),
    Source("mit", "MIT research", "Science", "https://news.mit.edu/rss/feed", minutes=120),
    Source(
        "apps", "Top iPhone apps", "Trends",
        "https://rss.marketingtools.apple.com/api/v2/us/apps/top-free/25/apps.json", read_apps, 360,
    ),
    Source(
        "odds", "Betting odds on events", "Trends",
        "https://gamma-api.polymarket.com/markets"
        "?limit=25&closed=false&order=volume24hr&ascending=false",
        read_polymarket, 60,
    ),
)  # fmt: skip
