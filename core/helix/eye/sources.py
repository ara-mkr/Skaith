"""Where the watcher looks. Only feeds and interfaces their owners publish for others to read.

Papers behind a paywall are read as the headlines they give away. Adding a source is one line.
"""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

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


# Title, summary, address and, where the source says so, when it was published.
Row = tuple[str, str, str] | tuple[str, str, str, datetime | None]
Found = Sequence[Row]


def when(text: str) -> datetime | None:
    """A feed's date in either of the two usual spellings."""
    try:
        at = parsedate_to_datetime(text) if "," in text else datetime.fromisoformat(text.strip())
    except (ValueError, TypeError):
        return None
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def clean(text: str, limit: int) -> str:
    plain = _SPACE.sub(" ", _TAG.sub(" ", html.unescape(text or ""))).strip()
    return plain if len(plain) <= limit else plain[: limit - 1].rstrip() + "…"


def read_feed(body: bytes) -> Found:
    """RSS and Atom. A feed that declares entities is refused, since they can be made to explode."""
    if b"<!ENTITY" in body or b"<!DOCTYPE" in body[:2000]:
        raise ValueError("The feed has a document type, which is not read")
    root = ET.fromstring(body)  # noqa: S314
    out: list[Row] = []
    for node in root.iter():
        if node.tag.rpartition("}")[2] not in {"item", "entry"}:
            continue
        got = {"title": "", "summary": "", "link": "", "date": ""}
        for child in node:
            name = child.tag.rpartition("}")[2]
            if name == "title":
                got["title"] = "".join(child.itertext())
            elif name in {"description", "summary"} and not got["summary"]:
                got["summary"] = child.text or ""
            elif name in {"pubDate", "published", "updated", "date"} and not got["date"]:
                got["date"] = child.text or ""
            elif name == "link" and not got["link"]:
                got["link"] = child.get("href") or child.text or ""
        out.append((got["title"], got["summary"], got["link"].strip(), when(got["date"])))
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
    out: list[Row] = []
    for m in json.loads(body):
        odds = json.loads(m.get("outcomePrices") or "[]")
        names = json.loads(m.get("outcomes") or "[]")
        said = ", ".join(f"{n} {float(p):.0%}" for n, p in zip(names, odds, strict=False))
        out.append((f"Betting odds: {m['question']}", said, f"https://polymarket.com/{m['slug']}"))
    return out


def read_apps(body: bytes) -> Found:
    rows = json.loads(body)["feed"]["results"]
    return [
        (f"Number {i} iPhone app: {r['name']}", r.get("artistName") or "", r.get("url") or "")
        for i, r in enumerate(rows, 1)
    ]


def read_recalls(body: bytes) -> Found:
    return [
        (f"Product recall: {r['Title']}", r.get("Description") or "", r.get("URL") or "")
        for r in json.loads(body)
    ]


def read_wikipedia(body: bytes) -> Found:
    """What people suddenly look up. The pages that are always there are left out."""
    always = ("Main_Page", "Special:", "Wikipedia:", "Portal:", "File:")
    rows = json.loads(body)["items"][0]["articles"]
    return [
        (
            f"Many people read about: {r['article'].replace('_', ' ')}",
            f"{r['views']:,} views in a day",
            f"https://en.wikipedia.org/wiki/{r['article']}",
        )
        for r in rows[:60]
        if not r["article"].startswith(always)
    ]


def read_hugging_face(body: bytes) -> Found:
    return [
        (
            f"Trending AI model: {m['id']}",
            m.get("pipeline_tag") or "",
            f"https://huggingface.co/{m['id']}",
        )
        for m in json.loads(body)
    ]


def read_manifold(body: bytes) -> Found:
    return [
        (f"Forecast: {m['question']}", f"{m['probability']:.0%} likely", m.get("url") or "")
        for m in json.loads(body)
        if m.get("probability") is not None
    ]


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    group: str
    url: str
    read: Callable[[bytes], Found] = read_feed
    minutes: int = 15


# Plain feeds: group, id, name, address. All of them answered on 31 December 2026.
_FEEDS = """\
News|guardian_business|Guardian, business|https://www.theguardian.com/uk/business/rss
News|guardian_tech|Guardian, technology|https://www.theguardian.com/uk/technology/rss
News|bbc_business|BBC, business|https://feeds.bbci.co.uk/news/business/rss.xml
News|bbc_tech|BBC, technology|https://feeds.bbci.co.uk/news/technology/rss.xml
News|npr_business|NPR, business|https://feeds.npr.org/1006/rss.xml
News|seeking_alpha|Seeking Alpha, market news|https://seekingalpha.com/market_currents.xml
News|investing|Investing.com, stocks|https://www.investing.com/rss/news_25.rss
News|economist_finance|Economist, finance|https://www.economist.com/finance-and-economics/rss.xml
News|economist_business|Economist, business|https://www.economist.com/business/rss.xml
News|fortune|Fortune|https://fortune.com/feed/
News|business_insider|Business Insider|https://feeds.businessinsider.com/custom/all
News|axios|Axios|https://api.axios.com/feed/
News|cnbc_earnings|CNBC, earnings|https://www.cnbc.com/id/15839135/device/rss/rss.html
News|cnbc_tech|CNBC, technology|https://www.cnbc.com/id/19854910/device/rss/rss.html
News|nyt_economy|New York Times, economy|https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml
News|nyt_health|New York Times, health|https://rss.nytimes.com/services/xml/rss/nyt/Health.xml
News|nyt_science|New York Times, science|https://rss.nytimes.com/services/xml/rss/nyt/Science.xml
News|nyt_dealbook|New York Times, deals|https://rss.nytimes.com/services/xml/rss/nyt/Dealbook.xml
News|wsj_business|Wall Street Journal, companies|https://feeds.content.dowjones.io/public/rss/WSJcomUSBusiness
News|wsj_world|Wall Street Journal, world|https://feeds.content.dowjones.io/public/rss/RSSWorldNews
News|marketwatch_pulse|MarketWatch, bulletins|https://feeds.content.dowjones.io/public/rss/mw_marketpulse
News|bloomberg_politics|Bloomberg, politics|https://feeds.bloomberg.com/politics/news.rss
Tech|verge|The Verge|https://www.theverge.com/rss/index.xml
Tech|ars|Ars Technica|https://feeds.arstechnica.com/arstechnica/index
Tech|wired|Wired|https://www.wired.com/feed/rss
Tech|engadget|Engadget|https://www.engadget.com/rss.xml
Tech|register|The Register|https://www.theregister.com/headlines.atom
Tech|macrumors|MacRumors|https://feeds.macrumors.com/MacRumors-All
Tech|nine_to_five|9to5Mac|https://9to5mac.com/feed/
Tech|toms|Tom's Hardware|https://www.tomshardware.com/feeds/all
Tech|serve_the_home|ServeTheHome, servers|https://www.servethehome.com/feed/
Tech|semiengineering|Semiconductor Engineering|https://semiengineering.com/feed/
Tech|rest_of_world|Rest of World|https://restofworld.org/feed/latest
Tech|technology_review|MIT Technology Review|https://www.technologyreview.com/feed/
Tech|lobsters|Lobsters, programmers|https://lobste.rs/rss
Industry|electrek|Electrek, electric cars|https://electrek.co/feed/
Industry|insideevs|InsideEVs|https://insideevs.com/rss/articles/all/
Industry|oilprice|OilPrice|https://oilprice.com/rss/main
Industry|utility_dive|Utility Dive, power|https://www.utilitydive.com/feeds/news/
Industry|retail_dive|Retail Dive|https://www.retaildive.com/feeds/news/
Industry|supply_chain_dive|Supply Chain Dive|https://www.supplychaindive.com/feeds/news/
Industry|construction_dive|Construction Dive|https://www.constructiondive.com/feeds/news/
Industry|restaurant_dive|Restaurant Dive|https://www.restaurantdive.com/feeds/news/
Industry|banking_dive|Banking Dive|https://www.bankingdive.com/feeds/news/
Industry|freightwaves|FreightWaves, trucking|https://www.freightwaves.com/feed
Industry|gcaptain|gCaptain, shipping|https://gcaptain.com/feed/
Industry|defense_news|Defense News|https://www.defensenews.com/arc/outboundfeeds/rss/?outputType=xml
Industry|defense_one|Defense One|https://www.defenseone.com/rss/all/
Industry|spacenews|SpaceNews|https://spacenews.com/feed/
Health|stat|STAT, medicine|https://www.statnews.com/feed/
Health|medcity|MedCity News|https://medcitynews.com/feed/
Health|biopharma_dive|BioPharma Dive|https://www.biopharmadive.com/feeds/news/
Health|fda_recalls|FDA, recalls|https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/recalls/rss.xml
Health|fda_safety|FDA, safety alerts|https://www.fda.gov/about-fda/contact-fda/stay-informed/rss-feeds/medwatch/rss.xml
Health|cdc|CDC|https://tools.cdc.gov/api/v2/resources/media/316422.rss
Crypto|coindesk|CoinDesk|https://www.coindesk.com/arc/outboundfeeds/rss/
Crypto|cointelegraph|Cointelegraph|https://cointelegraph.com/rss
Crypto|decrypt|Decrypt|https://decrypt.co/feed
Crypto|the_block|The Block|https://www.theblock.co/rss.xml
Startups|crunchbase|Crunchbase News|https://news.crunchbase.com/feed/
Startups|sifted|Sifted, Europe|https://sifted.eu/feed
Startups|eu_startups|EU-Startups|https://www.eu-startups.com/feed/
Startups|tech_eu|Tech.eu|https://tech.eu/feed/
Startups|geekwire|GeekWire|https://www.geekwire.com/feed/
Startups|kickstarter|Kickstarter, new projects|https://www.kickstarter.com/projects/feed.atom
Startups|hackster|Hackster, homemade hardware|https://www.hackster.io/news.atom
Startups|hackaday|Hackaday, homemade hardware|https://hackaday.com/blog/feed/
Science|ieee|IEEE Spectrum|https://spectrum.ieee.org/feeds/feed.rss
Science|nature|Nature|https://www.nature.com/nature.rss
Science|science|Science|https://www.science.org/rss/news_current.xml
Science|science_daily|ScienceDaily, technology|https://www.sciencedaily.com/rss/top/technology.xml
Science|phys|Phys.org, technology|https://phys.org/rss-feed/technology-news/
Science|quanta|Quanta|https://www.quantamagazine.org/feed/
Science|arxiv_ai|arXiv, AI papers|https://rss.arxiv.org/rss/cs.AI
Science|arxiv_robots|arXiv, robot papers|https://rss.arxiv.org/rss/cs.RO
Science|biorxiv|bioRxiv, bioengineering|https://connect.biorxiv.org/biorxiv_xml.php?subject=bioengineering
Science|berkeley|Berkeley research|https://news.berkeley.edu/feed/
Science|nasa|NASA|https://www.nasa.gov/news-release/feed/
Science|nber|Economics papers, NBER|https://back.nber.org/rss/new.xml
Government|ecb|European Central Bank|https://www.ecb.europa.eu/rss/press.html
Government|boe|Bank of England|https://www.bankofengland.co.uk/rss/news
Government|bea|US growth and trade figures|https://apps.bea.gov/rss/rss.xml
Government|census|US economic indicators|https://www.census.gov/economic-indicators/indicator.xml
Government|doj|Justice Department|https://www.justice.gov/news/rss?type=press_release
Government|white_house|White House|https://www.whitehouse.gov/news/feed/
Government|ustr|US trade office|https://ustr.gov/rss.xml
Government|hurricanes|Hurricane centre|https://www.nhc.noaa.gov/index-at.xml
Trends|google_trends|Google, rising searches|https://trends.google.com/trending/rss?geo=US
"""
_SLOW = {"Science", "Government"}  # a few items a day at most


def _plain() -> tuple[Source, ...]:
    rows = [line.split("|") for line in _FEEDS.splitlines()]
    return tuple(
        Source(sid, name, group, url, minutes=60 if group in _SLOW else 20)
        for group, sid, name, url in rows
    )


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
    Source(
        "recalls", "Product recalls", "Government",
        "https://www.saferproducts.gov/RestWebServices/Recall?format=json&RecallDateStart={week_ago}",
        read_recalls, 360,
    ),
    Source(
        "wikipedia", "Most read on Wikipedia", "Trends",
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/en.wikipedia/all-access/{two_days_ago}",
        read_wikipedia, 720,
    ),
    Source(
        "ai_models", "Trending AI models", "Trends",
        "https://huggingface.co/api/models?sort=trendingScore&limit=25", read_hugging_face, 360,
    ),
    Source(
        "forecasts", "Manifold forecasts", "Trends",
        "https://api.manifold.markets/v0/search-markets?sort=24-hour-vol&limit=25",
        read_manifold, 120,
    ),
    Source(
        "paid_apps", "Top paid iPhone apps", "Trends",
        "https://rss.marketingtools.apple.com/api/v2/us/apps/top-paid/25/apps.json", read_apps, 360,
    ),
    *_plain(),
)  # fmt: skip
