"""New filings at the SEC, from the feeds it publishes for programs.

The SEC asks every program for a contact address. Without one nothing is asked.
"""

from __future__ import annotations

import html
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import httpx

from helix.eye.reach import get, read_rows
from helix.eye.sources import Found, Row, Source, clean, when

_FEED = (
    "https://www.sec.gov/cgi-bin/browse-edgar"
    "?action=getcurrent&company=&dateb=&start={start}&count=100&output=atom&owner={owner}&type={form}"
)
_TICKERS = "https://www.sec.gov/files/company_tickers.json"
_ATOM = "{http://www.w3.org/2005/Atom}"
_TITLE = re.compile(r"^(.+?) - (.+) \((\d{10})\) \(([^()]+)\)$")
_ITEM = re.compile(r"Item (\d\.\d\d): ([^<]+)")
_EMPTY_ITEMS = {"7.01", "8.01", "9.01"}  # say that there is news, and not what it is
_FUND = re.compile(r"\b(ETFs?|Trust|Funds?)\b", re.I)
_PAUSE = 0.15  # seconds between requests; the SEC allows ten a second
_TICKER_AGE = 86_400.0
SMALLEST_PURCHASE = 50_000
PAGES = 3  # of 100 entries, looked through for insiders; about 140 filings after a night off
_IPO = {
    "S-1": "{who} filed to sell shares to the public (S-1)",
    "F-1": "{who}, a foreign company, filed to sell shares to the public (F-1)",
    "424B4": "{who} set the final terms of a share sale (424B4)",
    "8-A12B": "{who} registered securities to list on an exchange (8-A12B)",
}


@dataclass(frozen=True)
class Filing:
    form: str
    name: str
    cik: int
    role: str
    number: str
    link: str
    filed: str  # the date and time the SEC took it in
    items: dict[str, str] = field(default_factory=dict)


def read_current(body: bytes) -> list[Filing]:
    """The SEC's feed of the newest filings."""
    if b"<!ENTITY" in body or b"<!DOCTYPE" in body[:2000]:
        raise ValueError("The feed has a document type, which is not read")
    out = []
    for entry in ET.fromstring(body).iter(f"{_ATOM}entry"):  # noqa: S314
        m = _TITLE.match((entry.findtext(f"{_ATOM}title") or "").strip())
        link = entry.find(f"{_ATOM}link")
        if m is None or link is None:
            continue
        said = entry.findtext(f"{_ATOM}summary") or ""
        out.append(
            Filing(
                form=m[1],
                name=html.unescape(m[2]),
                cik=int(m[3]),
                role=m[4],
                number=(entry.findtext(f"{_ATOM}id") or "").rpartition("=")[2],
                link=link.get("href") or "",
                filed=entry.findtext(f"{_ATOM}updated") or "",
                items={k: v.strip() for k, v in _ITEM.findall(said)},
            )
        )
    return out


def read_purchases(body: bytes) -> tuple[str, str, str, float] | None:
    """Who bought, as what, which ticker and for how much. None unless it is a real purchase.

    Most of these filings are grants and planned sales. Money an insider spent in the open market
    is the part that says something.
    """
    m = re.search(rb"<ownershipDocument>.*?</ownershipDocument>", body, re.S)
    if m is None or b"<!ENTITY" in body:
        return None
    doc = ET.fromstring(m[0])  # noqa: S314

    def number(node: ET.Element, path: str) -> float:
        try:
            return float(node.findtext(f"{path}/value") or 0)
        except ValueError:
            return 0.0

    spent = sum(
        number(t, "transactionAmounts/transactionShares")
        * number(t, "transactionAmounts/transactionPricePerShare")
        for t in doc.iterfind("nonDerivativeTable/nonDerivativeTransaction")
        if t.findtext("transactionCoding/transactionCode") == "P"
    )
    owner = doc.find("reportingOwner")
    if owner is None or not SMALLEST_PURCHASE <= spent < 1e11:
        return None
    what = "reportingOwnerRelationship"
    role = (owner.findtext(f"{what}/officerTitle") or "").strip()
    if not role and (owner.findtext(f"{what}/isDirector") or "").strip() in {"1", "true"}:
        role = "a director"
    return (
        (owner.findtext("reportingOwnerId/rptOwnerName") or "").strip(),
        role or "a large holder",
        (doc.findtext("issuer/issuerTradingSymbol") or "").strip().upper(),
        spent,
    )


def _day(iso: str) -> str:
    try:
        return f"{date.fromisoformat(iso[:10]):%d %b}".lstrip("0")
    except ValueError:
        return iso


class Edgar:
    """Asks the SEC slowly and under the name and address the person gave."""

    def __init__(
        self,
        contact: Callable[[], str],
        *,
        fetch: Callable[[str, str], bytes] = lambda url, agent: get(url, agent=agent),
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._contact, self._fetch, self._clock, self._sleep = contact, fetch, clock, sleep
        self._lock = threading.Lock()
        self._last = -1.0
        self._tickers: dict[int, str] = {}
        self._tickers_at = 0.0
        self._opened: dict[str, None] = {}  # insider filings already looked into, oldest first

    @property
    def ready(self) -> bool:
        return "@" in self._contact()

    def _get(self, url: str) -> bytes:
        agent = self._contact().strip()
        if "@" not in agent:
            raise ValueError("The SEC asks for a contact address")
        with self._lock:
            wait = self._last + _PAUSE - self._clock() if self._last >= 0 else 0.0
            if wait > 0:
                self._sleep(wait)
            self._last = self._clock()
        return self._fetch(url, agent)

    def _current(self, form: str, owner: str = "include", start: int = 0) -> list[Filing]:
        url = _FEED.format(owner=owner, form=form.replace(" ", "+"), start=start)
        found = read_current(self._get(url))
        # The SEC matches the beginning: asking for 4 also gives 424B4, and S-1 also S-1/A.
        return [f for f in found if f.form == form]

    def tickers(self) -> dict[int, str]:
        """Tickers by company number, from the SEC's own file. The first one is the main share."""
        if not self._tickers or self._clock() - self._tickers_at > _TICKER_AGE:
            got: dict[int, str] = {}
            for row in json.loads(self._get(_TICKERS)).values():
                got.setdefault(int(row["cik_str"]), str(row["ticker"]).upper())
            self._tickers, self._tickers_at = got, self._clock()
        return self._tickers

    def _who(self, f: Filing) -> str:
        ticker = self.tickers().get(f.cik)
        return f"{f.name} ({ticker})" if ticker else f.name

    def news(self) -> Found:
        """What listed companies had to tell: deals, results, bankruptcies, people leaving."""
        out: list[Row] = []
        for f in self._current("8-K"):
            told = [v for k, v in f.items.items() if k not in _EMPTY_ITEMS]
            if told and f.cik in self.tickers():
                title = f"{self._who(f)}, 8-K of {_day(f.filed)}: {'; '.join(told)}"
                out.append((title, "", f.link, when(f.filed)))
        return out

    def ipos(self) -> Found:
        out: list[Row] = []
        for form, words in _IPO.items():
            for f in self._current(form):
                if not (form == "8-A12B" and _FUND.search(f.name)):  # new funds list every day
                    out.append(
                        (
                            words.format(who=self._who(f)),
                            f"Filed {_day(f.filed)}",
                            f.link,
                            when(f.filed),
                        )
                    )
        return out

    def stakes(self) -> Found:
        """Somebody now holds more than 5% of a company and may want a say in it."""
        sides: dict[str, dict[str, Filing]] = {}
        for f in self._current("SCHEDULE 13D"):
            sides.setdefault(f.number, {}).setdefault(f.role, f)
        out: list[Row] = []
        for both in sides.values():
            company, holder = both.get("Subject"), both.get("Filed by")
            if company:
                who = holder.name if holder else "Somebody"
                out.append(
                    (
                        f"{who} reported a stake above 5% in {self._who(company)}",
                        f"Schedule 13D, filed {_day(company.filed)}",
                        company.link,
                        when(company.filed),
                    )
                )
        return out

    def insiders(self) -> Found:
        """Goes back page by page to the last filing it knows, so that a busy evening is not cut."""
        new: dict[str, Filing] = {}
        for page in range(PAGES):
            there = [f for f in self._current("4", "only", page * 100) if f.role == "Issuer"]
            new |= {f.number: f for f in there if f.number not in self._opened}
            if not there or any(f.number in self._opened for f in there):
                break
        out: list[Row] = []
        for f in new.values():
            if f.cik in self.tickers():
                try:
                    body = self._get(f.link.replace("-index.htm", ".txt"))
                except httpx.HTTPError:
                    if out:  # keep what was found; the rest is still new next time
                        break
                    raise
                if bought := read_purchases(body):
                    who, role, _, spent = bought
                    out.append(
                        (
                            f"{clean(who, 60)} ({clean(role, 60)}) bought ${spent:,.0f} of "
                            f"{self._who(f)} shares",
                            f"Form 4, filed {_day(f.filed)}",
                            f.link,
                            when(f.filed),
                        )
                    )
            self._opened[f.number] = None
        for old in list(self._opened)[:-5000]:
            del self._opened[old]
        return out


FILINGS: tuple[Source, ...] = (
    Source("sec_news", "SEC, company news", "Filings", "skaith:sec_news", read_rows, 10),
    Source("sec_ipo", "SEC, companies going public", "Filings", "skaith:sec_ipo", read_rows, 30),
    Source("sec_stakes", "SEC, new large stakes", "Filings", "skaith:sec_stakes", read_rows, 30),
    Source("sec_insiders", "SEC, insiders buying", "Filings", "skaith:sec_insiders", read_rows, 10),
)
