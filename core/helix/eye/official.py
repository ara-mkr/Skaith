"""Courts, drug trials, contracts and job openings, from interfaces meant for programs."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

from helix.eye.reach import get, read_rows
from helix.eye.sources import Found, Row, Source, clean, read_feed

_COMPANY = re.compile(
    r"\b(Inc|Incorporated|Corp|Corporation|Co|Company|LLC|L\.?L\.?C|Ltd|Limited|LP|L\.P|PLC|N\.V|"
    r"S\.A|AG|GmbH|Holdings?|Technologies|Pharma\w*|Stockholders?|Litigation)\b",
    re.I,
)


_HEADING = re.compile(
    r"^(Case: .*?Filed: \S+|NOTE: This \w+ is nonprecedential\.|"
    r"United States Court of Appeals for the Federal Circuit|"
    r"(?:IN THE )?COURT OF CHANCERY OF THE STATE OF DELAWARE|[_\s]+)\s*",
    re.I,
)


def _without_heading(text: str) -> str:
    """The first page of a decision starts with the name of the court, which is known."""
    while m := _HEADING.match(text):
        text = text[m.end() :]
    return text


def read_court(court: str, *, everything: bool = False) -> Callable[[bytes], Found]:
    """Decisions between companies. Most others are about benefits and personal claims."""

    def read(body: bytes) -> Found:
        return [
            (
                f"{court}: {clean(row[0], 180)}",
                _without_heading(clean(row[1], 900)),
                row[2],
                row[3] if len(row) == 4 else None,
            )
            for row in read_feed(body)
            if everything or _COMPANY.search(row[0])
        ]

    return read


def read_trials(body: bytes) -> Found:
    """Drug trials of companies that were stopped early or have just published results."""
    out: list[Row] = []
    for study in json.loads(body)["studies"]:
        s = study["protocolSection"]
        status = s["statusModule"]
        who = s["sponsorCollaboratorsModule"]["leadSponsor"]["name"]
        number = s["identificationModule"]["nctId"]
        phase = "/".join(
            p.removeprefix("PHASE") for p in s.get("designModule", {}).get("phases", [])
        )
        stopped = {
            "TERMINATED": "stopped early",
            "WITHDRAWN": "called off before it began",
            "SUSPENDED": "paused",
        }.get(status["overallStatus"])
        # A trial that ended early also posts results, and that it ended is the news.
        what = stopped or "has posted results"
        title = f"{who}: phase {phase} trial {what}: {s['identificationModule']['briefTitle']}"
        why = f"Reason given: {status['whyStopped']}" if status.get("whyStopped") else ""
        out.append((title, why, f"https://clinicaltrials.gov/study/{number}"))
    return out


_AWARDS = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
SMALLEST_AWARD = 25_000_000


def read_awards(body: bytes) -> Found:
    return [
        (
            f"{r['Recipient Name']} won a US government contract, "
            f"${float(r['Award Amount']) / 1e6:,.0f} million from the {r['Awarding Agency']}",
            r.get("Description") or "",
            f"https://www.usaspending.gov/award/{r['generated_internal_id']}",
        )
        for r in json.loads(body)["results"]
        if r.get("Recipient Name") and r.get("Award Amount")
    ]


def awards(today: date) -> bytes:
    """The newest large contracts. The Pentagon's appear here 90 days late, by its own rule."""
    return get(
        _AWARDS,
        body={
            "filters": {
                "award_type_codes": ["A", "B", "C", "D"],
                "award_amounts": [{"lower_bound": SMALLEST_AWARD}],
                "time_period": [
                    {
                        "start_date": (today - timedelta(days=21)).isoformat(),
                        "end_date": today.isoformat(),
                        "date_type": "new_awards_only",
                    }
                ],
            },
            "fields": ["Recipient Name", "Award Amount", "Description", "Awarding Agency",
                       "Base Obligation Date", "generated_internal_id"],
            "sort": "Base Obligation Date",
            "order": "desc",
            "limit": 60,
            "page": 1,
        },
    )  # fmt: skip


# Listed companies whose job board is on Greenhouse, which gives every board a public address.
BOARDS: dict[str, tuple[str, str]] = {
    "affirm": ("Affirm", "AFRM"), "airbnb": ("Airbnb", "ABNB"), "asana": ("Asana", "ASAN"),
    "block": ("Block", "XYZ"), "carvana": ("Carvana", "CVNA"),
    "cloudflare": ("Cloudflare", "NET"), "coinbase": ("Coinbase", "COIN"),
    "datadog": ("Datadog", "DDOG"), "doordashusa": ("DoorDash", "DASH"),
    "dropbox": ("Dropbox", "DBX"), "duolingo": ("Duolingo", "DUOL"),
    "elastic": ("Elastic", "ESTC"), "figma": ("Figma", "FIG"), "gitlab": ("GitLab", "GTLB"),
    "hubspotjobs": ("HubSpot", "HUBS"), "instacart": ("Instacart", "CART"),
    "klaviyo": ("Klaviyo", "KVYO"), "lyft": ("Lyft", "LYFT"), "mongodb": ("MongoDB", "MDB"),
    "okta": ("Okta", "OKTA"), "pinterest": ("Pinterest", "PINS"), "reddit": ("Reddit", "RDDT"),
    "robinhood": ("Robinhood", "HOOD"), "roblox": ("Roblox", "RBLX"),
    "rocketlab": ("Rocket Lab", "RKLB"), "samsara": ("Samsara", "IOT"), "sofi": ("SoFi", "SOFI"),
    "toast": ("Toast", "TOST"), "tripadvisor": ("Tripadvisor", "TRIP"),
    "twilio": ("Twilio", "TWLO"), "upstart": ("Upstart", "UPST"), "zscaler": ("Zscaler", "ZS"),
}  # fmt: skip
_BOARD = "https://boards-api.greenhouse.io/v1/boards/{}/jobs"


def read_board(body: bytes, board: str, now: datetime) -> tuple[str, str, str]:
    """One line a week for each company: how many jobs are open and which ones are new."""
    name, ticker = BOARDS[board]
    jobs = json.loads(body)["jobs"]
    new = []
    for j in jobs:
        try:
            posted = datetime.fromisoformat(j.get("first_published") or "")
        except ValueError:
            continue
        if posted.tzinfo and now - posted <= timedelta(days=7):
            new.append((posted, clean(j["title"], 60)))
    monday = now.date() - timedelta(days=now.weekday())
    newest = "; ".join(title for _, title in sorted(new, reverse=True)[:6])
    return (
        f"{name} ({ticker}) job openings, week of {monday.day} {monday:%B %Y}",
        f"{len(jobs)} open, {len(new)} of them posted in the last 7 days. {newest}".strip(),
        f"https://boards.greenhouse.io/{board}",
    )


def openings(
    now: datetime, fetch: Callable[[str], bytes] = lambda url: get(url, limit=6_000_000)
) -> Found:
    def one(board: str) -> tuple[str, str, str] | None:
        try:
            return read_board(fetch(_BOARD.format(board)), board, now)
        except Exception:  # a company that moved its board must not stop the others
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = [r for r in pool.map(one, BOARDS) if r]
    if not rows:
        raise ValueError("No job board answered")
    return rows


def today() -> datetime:
    return datetime.now(tz=UTC)


_COURT = "https://www.courtlistener.com/feed/court/"
_TRIALS = (
    "https://clinicaltrials.gov/api/v2/studies?pageSize=100"
    "&fields=NCTId,BriefTitle,LeadSponsorName,Phase,OverallStatus,WhyStopped"
    "&query.term=AREA[LeadSponsorClass]INDUSTRY+AND+AREA[Phase](PHASE2+OR+PHASE3)+AND+"
    "(AREA[ResultsFirstPostDate]RANGE[{week_ago},MAX]+OR+"
    "(AREA[OverallStatus](TERMINATED+OR+SUSPENDED+OR+WITHDRAWN)+AND+"
    "AREA[LastUpdatePostDate]RANGE[{week_ago},MAX]+AND+NOT+AREA[HasResults]true))"
)
OFFICIAL: tuple[Source, ...] = (
    Source(
        "court_patents", "US patent appeals court", "Courts", _COURT + "cafc/",
        read_court("US patent appeals court decision"), 180,
    ),
    Source(
        "court_delaware", "Delaware company court", "Courts", _COURT + "delch/",
        read_court("Delaware company court decision"), 180,
    ),
    Source(
        "court_supreme", "US Supreme Court", "Courts", _COURT + "scotus/",
        read_court("US Supreme Court decision", everything=True), 180,
    ),
    Source("trials", "Drug trials", "Science", _TRIALS, read_trials, 240),
    Source("contracts", "Government contracts", "Government", "skaith:contracts", read_awards, 240),
    Source("jobs", "Job openings", "Companies", "skaith:jobs", read_rows, 1440),
    Source(
        "a16z", "Andreessen Horowitz, newsletter", "Startups",
        "https://www.a16z.news/feed", minutes=120,
    ),
)  # fmt: skip
