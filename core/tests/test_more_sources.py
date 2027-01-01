"""The extra sources: what is read from real answers, size caps, and what happens when one fails."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from helix.api.main import create_app
from helix.config import Settings
from helix.eye import official, reach
from helix.eye.filings import FILINGS, Edgar, read_current, read_purchases
from helix.eye.more import LOCAL, MORE_SOURCES, More
from helix.eye.podcasts import (
    MOST_DAY,
    SHOWS,
    Podcasts,
    Show,
    decoded,
    read_cues,
    read_episodes,
)
from helix.eye.sources import SOURCES
from helix.eye.spoken import Spoken, best, pieces_of_sound, weight

NOW = datetime(2027, 1, 4, 15, 0, tzinfo=UTC)
CONTACT = "Skaith somebody@example.com"


def entry(title: str, number: str, form: str, more: str = "") -> str:
    """As the SEC's feed looked on 31 December 2026."""
    cik = title.rpartition("(00")[2][:8].lstrip("0")
    return (
        f"<entry><title>{title}</title>"
        f'<link rel="alternate" type="text/html" href="https://www.sec.gov/Archives/edgar/data/'
        f'{cik}/{number.replace("-", "")}/{number}-index.htm"/>'
        f'<summary type="html"> &lt;b&gt;Filed:&lt;/b&gt; 2026-12-31 &lt;b&gt;AccNo:&lt;/b&gt; '
        f"{number} &lt;b&gt;Size:&lt;/b&gt; 5 MB {more}</summary>"
        f"<updated>2026-12-31T17:28:55-05:00</updated>"
        f'<category scheme="https://www.sec.gov/" label="form type" term="{form}"/>'
        f"<id>urn:tag:sec.gov,2008:accession-number={number}</id></entry>"
    )


def feed(*entries: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="ISO-8859-1" ?><feed xmlns="http://www.w3.org/2005/Atom">'
        f"<title>Latest Filings</title>{''.join(entries)}</feed>"
    ).encode("latin-1")


def item(number: str, words: str) -> str:
    return f"&lt;br&gt;Item {number}: {words} "


TICKERS = b"""{"0":{"cik_str":1098146,"ticker":"PNBK","title":"PATRIOT NATIONAL BANCORP INC"},
"1":{"cik_str":1680378,"ticker":"SNES","title":"SenesTech, Inc."},
"2":{"cik_str":1680378,"ticker":"SNESW","title":"SenesTech, Inc."}}"""
PURCHASE = b"""<SEC-DOCUMENT>x<XML>
<?xml version="1.0"?>
<ownershipDocument><issuer><issuerCik>0001680378</issuerCik>
<issuerTradingSymbol>SNES</issuerTradingSymbol></issuer>
<reportingOwner><reportingOwnerId><rptOwnerName>Doe Jane</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><isDirector>1</isDirector>
<officerTitle>Chief Executive Officer</officerTitle>
</reportingOwnerRelationship></reportingOwner><nonDerivativeTable>
<nonDerivativeTransaction><transactionCoding><transactionCode>P</transactionCode>
</transactionCoding><transactionAmounts><transactionShares><value>40000</value></transactionShares>
<transactionPricePerShare><value>2.5</value></transactionPricePerShare></transactionAmounts>
</nonDerivativeTransaction>
<nonDerivativeTransaction><transactionCoding><transactionCode>S</transactionCode>
</transactionCoding><transactionAmounts><transactionShares><value>900000</value></transactionShares>
<transactionPricePerShare><value>9</value></transactionPricePerShare></transactionAmounts>
</nonDerivativeTransaction></nonDerivativeTable></ownershipDocument></XML>"""


class Sec:
    """Answers like the SEC and remembers who asked."""

    def __init__(self, **feeds: bytes) -> None:
        self.feeds, self.asked, self.agents = feeds, list[str](), set[str]()
        self.edgar = Edgar(lambda: CONTACT, fetch=self.fetch, clock=lambda: 1.0, sleep=self.wait)
        self.waited = 0.0

    def wait(self, seconds: float) -> None:
        self.waited += seconds

    def fetch(self, url: str, agent: str) -> bytes:
        self.asked.append(url)
        self.agents.add(agent)
        if url.endswith("company_tickers.json"):
            return TICKERS
        if url.endswith(".txt"):
            return PURCHASE
        return self.feeds.get(url.rpartition("type=")[2], feed())


def test_company_news_needs_a_ticker_and_something_said() -> None:
    sec = Sec(
        **{
            "8-K": feed(
                entry("8-K - PATRIOT NATIONAL BANCORP INC (0001098146) (Filer)", "1-26-1", "8-K",
                      item("1.03", "Bankruptcy or Receivership") + item("9.01", "Exhibits")),
                entry("8-K - PATRIOT NATIONAL BANCORP INC (0001098146) (Filer)", "1-26-2", "8-K",
                      item("7.01", "Regulation FD Disclosure")),
                entry("8-K - Car Loan Trust (0001999999) (Filer)", "1-26-3", "8-K",
                      item("1.01", "Entry into a Material Definitive Agreement")),
                entry("8-K/A - PATRIOT NATIONAL BANCORP INC (0001098146) (Filer)", "1-26-4",
                      "8-K/A", item("1.01", "Entry")),
            )
        }
    )  # fmt: skip
    [(title, _, url, filed)] = sec.edgar.news()
    assert title == (
        "PATRIOT NATIONAL BANCORP INC (PNBK), 8-K of 31 Dec: Bankruptcy or Receivership"
    )
    assert url.startswith("https://www.sec.gov/Archives/edgar/data/1098146/")
    assert filed == datetime(2026, 12, 31, 22, 28, 55, tzinfo=UTC)
    assert sec.agents == {CONTACT} and sec.waited > 0  # slowly, and under the person's address
    sec.edgar.news()
    assert sum(u.endswith("tickers.json") for u in sec.asked) == 1


def test_companies_going_public_and_no_new_funds() -> None:
    sec = Sec(
        **{
            "S-1": feed(
                entry("S-1 - Elroy Air, Inc. (0002088805) (Filer)", "2-26-1", "S-1"),
                entry("S-1/A - Old News Inc (0002088806) (Filer)", "2-26-2", "S-1/A"),
            ),
            "424B4": feed(entry("424B4 - CITYLIFE Ltd (0002057930) (Filer)", "2-26-3", "424B4")),
            "8-A12B": feed(
                entry("8-A12B - TenGrove ETF Trust (0002153850) (Filer)", "2-26-4", "8-A12B"),
                entry("8-A12B - AT&amp;T Parts (0002153851) (Filer)", "2-26-5", "8-A12B"),
            ),
        }
    )
    assert [t for t, *_ in sec.edgar.ipos()] == [
        "Elroy Air, Inc. filed to sell shares to the public (S-1)",
        "CITYLIFE Ltd set the final terms of a share sale (424B4)",
        "AT&T Parts registered securities to list on an exchange (8-A12B)",
    ]


def test_stakes_join_both_sides_and_insiders_count_only_purchases() -> None:
    form = "SCHEDULE 13D"
    sec = Sec(
        **{
            "SCHEDULE+13D": feed(
                entry(f"{form} - SenesTech, Inc. (0001680378) (Subject)", "3-26-1", form),
                entry(f"{form} - GLENBROOK CAPITAL (0001273782) (Filed by)", "3-26-1", form),
            ),
            "4": feed(
                entry("4 - Doe Jane (0002106656) (Reporting)", "4-26-1", "4"),
                entry("4 - SenesTech, Inc. (0001680378) (Issuer)", "4-26-1", "4"),
                entry("424B4 - SenesTech, Inc. (0001680378) (Filer)", "4-26-2", "424B4"),
            ),
        }
    )
    [(stake, *_)] = sec.edgar.stakes()
    assert stake == "GLENBROOK CAPITAL reported a stake above 5% in SenesTech, Inc. (SNES)"
    [(bought, *_)] = sec.edgar.insiders()
    assert bought == (
        "Doe Jane (Chief Executive Officer) bought $100,000 of SenesTech, Inc. (SNES) shares"
    )
    assert sec.edgar.insiders() == []  # each filing is opened once
    assert sum(u.endswith(".txt") for u in sec.asked) == 1


def test_insiders_go_back_to_the_last_known_filing_and_survive_a_break() -> None:
    def issuer(number: str) -> str:
        return entry("4 - SenesTech, Inc. (0001680378) (Issuer)", number, "4")

    pages = {0: feed(issuer("5-26-1")), 100: feed(issuer("5-26-2")), 200: feed(issuer("5-26-3"))}
    opened: list[str] = []
    broken = {"5-26-2"}

    def fetch(url: str, agent: str) -> bytes:
        if url.endswith("tickers.json"):
            return TICKERS
        if "start=" in url:
            opened.append("page")
            return pages[int(url.partition("start=")[2].partition("&")[0])]
        number = url.rpartition("/")[2].removesuffix(".txt")
        if number in broken:
            raise httpx.ConnectError("gone")
        opened.append(number)
        return PURCHASE

    edgar = Edgar(lambda: CONTACT, fetch=fetch, sleep=lambda s: None)
    assert len(edgar.insiders()) == 1 and opened == ["page"] * 3 + ["5-26-1"]
    broken.clear()
    opened.clear()
    pages[0] = feed(issuer("5-26-4"))
    assert len(edgar.insiders()) == 3  # the new one and the two that were not reached
    opened.clear()
    assert edgar.insiders() == [] and opened == ["page"]


def test_small_sold_and_broken_insider_filings_say_nothing() -> None:
    assert read_purchases(PURCHASE.replace(b"40000", b"400")) is None
    assert read_purchases(PURCHASE.replace(b">P<", b">A<")) is None
    assert read_purchases(PURCHASE.replace(b"40000", b"lots")) is None
    assert read_purchases(b"<html>not a filing</html>") is None
    with pytest.raises(ValueError, match="document type"):
        read_current(b'<!DOCTYPE x [<!ENTITY a "b">]><feed/>')


def test_the_sec_is_not_asked_without_an_address() -> None:
    asked: list[str] = []
    edgar = Edgar(lambda: "", fetch=lambda url, agent: asked.append(url) or b"")  # type: ignore[func-returns-value]
    assert not edgar.ready
    with pytest.raises(ValueError, match="contact address"):
        edgar.news()
    assert asked == []


# Official data ---------------------------------------------------------------------------------


def test_courts_trials_contracts_and_jobs() -> None:
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom">
    <entry><title>Arbutus Biopharma Corporation v. Moderna, Inc.</title>
    <link href="https://www.courtlistener.com/opinion/1/a/"/>
    <published>2026-12-29T00:00:00+00:00</published>
    <summary type="html">&lt;p&gt;Case: 26-1581 Document: 93 Page: 1 Filed: 12/29/2026
    NOTE: This order is nonprecedential. United States Court of Appeals for the Federal Circuit
    ______ ARBUTUS BIOPHARMA&lt;/p&gt;</summary></entry>
    <entry><title>Allison v. Collins</title><link href="https://x.example"/></entry></feed>"""
    assert official.read_court("Patent court")(atom) == [
        (
            "Patent court: Arbutus Biopharma Corporation v. Moderna, Inc.",
            "ARBUTUS BIOPHARMA",
            "https://www.courtlistener.com/opinion/1/a/",
            datetime(2026, 12, 29, tzinfo=UTC),
        )
    ]
    assert len(official.read_court("Supreme Court", everything=True)(atom)) == 2

    def study(status: str, **more: str) -> dict[str, Any]:
        return {
            "protocolSection": {
                "identificationModule": {"nctId": "NCT05629208", "briefTitle": "GS-5718 in lupus"},
                "statusModule": {"overallStatus": status, **more},
                "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Gilead Sciences"}},
                "designModule": {"phases": ["PHASE2", "PHASE3"]},
            }
        }

    trials = {"studies": [study("TERMINATED", whyStopped="Did not work"), study("COMPLETED")]}
    stopped, posted = official.read_trials(json.dumps(trials).encode())
    assert stopped[0] == "Gilead Sciences: phase 2/3 trial stopped early: GS-5718 in lupus"
    assert stopped[1] == "Reason given: Did not work" and "has posted results" in posted[0]

    award = {
        "Recipient Name": "STONEX FINANCIAL LTD",
        "Award Amount": 28689207.62,
        "Description": "SILVER BULLION",
        "Awarding Agency": "Department of the Treasury",
        "generated_internal_id": "CONT_1",
    }
    nobody = award | {"Recipient Name": None}
    [(won, what, url)] = official.read_awards(json.dumps({"results": [award, nobody]}).encode())
    assert won.startswith("STONEX FINANCIAL LTD won") and "$29 million" in won
    assert what == "SILVER BULLION" and url.endswith("/award/CONT_1")

    jobs = {
        "jobs": [
            {"title": "Head of Satellites", "first_published": "2027-01-03T11:14:49-05:00"},
            {"title": "Accountant", "first_published": "2026-11-03T11:14:49-05:00"},
            {"title": "No date"},
        ]
    }

    def boards(url: str) -> bytes:
        if "cloudflare" in url:
            return json.dumps(jobs).encode()
        raise httpx.ConnectError("gone")

    [(title, said, _)] = official.openings(NOW, boards)
    assert title == "Cloudflare (NET) job openings, week of 4 January 2027"
    assert said == "3 open, 1 of them posted in the last 7 days. Head of Satellites"

    def nobody_home(url: str) -> bytes:
        raise httpx.ConnectError("gone")

    with pytest.raises(ValueError, match="No job board"):
        official.openings(NOW, nobody_home)


# Fetching --------------------------------------------------------------------------------------


def serve(monkeypatch: pytest.MonkeyPatch, answer: httpx.Response) -> list[httpx.Request]:
    seen: list[httpx.Request] = []
    real = httpx.Client

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer

    def client(**kw: Any) -> httpx.Client:
        return real(transport=httpx.MockTransport(handler), **kw)

    monkeypatch.setattr(reach.httpx, "Client", client)
    return seen


def test_answers_have_a_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = serve(monkeypatch, httpx.Response(200, content=b"x" * 5000))
    with pytest.raises(ValueError, match="too long"):
        reach.get("https://big.example", limit=1000)
    assert reach.get("https://big.example", limit=1000, cut=True) == b"x" * 1000
    assert reach.get("https://big.example", body={"a": 1}) == b"x" * 5000
    assert [r.method for r in seen] == ["GET", "GET", "POST"]
    assert seen[0].headers["user-agent"] == reach.AGENT and "@" not in reach.AGENT


@pytest.mark.parametrize("where", ["127.0.0.1", "192.168.1.1", "169.254.169.254", "::1"])
def test_an_address_from_a_feed_cannot_reach_this_network(
    monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    seen = serve(monkeypatch, httpx.Response(200, content=b"secret"))
    monkeypatch.setattr(reach.socket, "getaddrinfo", lambda *a, **k: [(0, 0, 0, "", (where, 443))])
    with pytest.raises(ValueError, match="public internet"):
        reach.get("https://innocent.example/a.mp3", stranger=True)
    assert seen == []


def test_rows_survive_the_trip() -> None:
    rows = [("a", "b", "https://c.example", NOW), ("d", "", "", None)]
    assert reach.read_rows(reach.pack([rows[0], ("d", "", "")])) == rows


# Spoken words ----------------------------------------------------------------------------------


def test_sound_is_cut_where_it_is_quiet_and_none_is_lost() -> None:
    rate = 16_000
    talk = np.full(rate * 70, 0.5, dtype=np.float32)
    talk[rate * 22 : rate * 22 + 3200] = 0.0  # a breath after 22 seconds
    parts = list(pieces_of_sound(talk[i : i + rate] for i in range(0, len(talk), rate)))
    assert sum(len(p) for _, p in parts) == len(talk)
    assert all(len(p) <= 28 * rate for _, p in parts)
    assert [at for at, _ in parts][:2] == [0, 22]
    assert list(pieces_of_sound([talk[: rate * 3]])) == []  # a scrap would be made into words


def test_only_talk_about_markets_is_passed_on(tmp_path: Path) -> None:
    now = [NOW]
    spoken = Spoken(tmp_path, clock=lambda: now[0])
    good = "Copper demand is up 12% and miners' earnings will follow. " * 6
    said = [
        spoken.piece("podcast", "Show", "1:00", good, "https://e.example"),
        spoken.piece("podcast", "Show", "2:00", "Lovely weather on the lake this weekend"),
        spoken.piece("podcast", "Show", "3:00", "Use promo code STOCKS for 20% off, subscribe"),
    ]
    assert weight(said[1].text) == 0 and weight(said[2].text) < 2
    assert best(said, 12) == [said[0]] and best(said, 0) == []
    spoken.add(said)
    [(title, rest, url)] = spoken.rows("podcast")
    assert title.startswith("Show, 1:00: Copper demand") and len(title) <= 240
    assert title.removeprefix("Show, 1:00: ") + " " + rest == said[0].text
    assert url == "https://e.example" and spoken.rows("tab") == []
    assert len(Spoken(tmp_path, clock=lambda: now[0]).heard("podcast")) == 3
    now[0] += timedelta(days=3)
    assert spoken.rows("podcast") == []  # old talk is no news
    now[0] += timedelta(days=20)
    spoken.add([])
    assert spoken.heard("podcast") == []


def rss(*items: tuple[str, datetime], transcript: str = "") -> bytes:
    rows = "".join(
        f"<item><guid>{name}</guid><title>{name}</title><link>https://s.example/{name}</link>"
        f"<pubDate>{at:%a, %d %b %Y %H:%M:%S} +0000</pubDate>{transcript}"
        f'<enclosure url="https://s.example/{name}.mp3" type="audio/mpeg" length="0"/></item>'
        for name, at in items
    )
    space = 'xmlns:podcast="https://podcastindex.org/namespace/1.0"'
    return f"<rss {space}><channel><title>S</title>{rows}</channel></rss>".encode()


def test_a_feed_cut_off_in_the_middle_is_read() -> None:
    whole = rss(("one", NOW), ("two", NOW))
    got = read_episodes(whole[: whole.index(b"<title>two") + 12])
    assert [(e.id, e.sound, e.published) for e in got] == [
        ("one", "https://s.example/one.mp3", NOW)
    ]
    assert read_episodes(rss(("x", NOW)).replace(b"https://s.example/x.mp3", b"file:///etc")) == []
    assert read_episodes(rss(("x", NOW)).replace(b"<pubDate>", b"<pubDate>never ")) == []
    with pytest.raises(ValueError, match="document type"):
        read_episodes(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>')


class Studio:
    """Podcasts with made-up sound: every second of it is heard as talk about rates."""

    def __init__(self, tmp_path: Path, shows: int = 1, **kw: Any) -> None:
        self.now = NOW
        self.feeds: dict[str, bytes | Exception] = {"f0": rss(("new", NOW), ("old", NOW))}
        self.length = 60
        self.played: list[str] = []
        self.ready = True
        self.spoken = Spoken(tmp_path, clock=lambda: self.now)
        self.pods = Podcasts(
            tmp_path,
            self.spoken,
            hear=kw.pop("hear", lambda s: "The Fed cut rates by 25 basis points"),
            can_hear=lambda: self.ready,
            feed=self.feed,
            page=kw.pop("page", lambda url: b""),
            sound=self.sound,
            shows=tuple(Show(f"s{i}", f"Show {i}", f"f{i}") for i in range(shows)),
            clock=lambda: self.now,
        )

    def feed(self, url: str) -> bytes:
        got = self.feeds[url]
        if isinstance(got, Exception):
            raise got
        return got

    @contextmanager
    def sound(self, url: str) -> Iterator[Iterator[Any]]:
        self.played.append(url)
        yield (np.full(16_000, 0.1, dtype=np.float32) for _ in range(self.length))


@pytest.fixture(autouse=True)
def _reads_mp3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Podcasts, "possible", property(lambda self: True))


def test_podcasts_are_off_until_switched_on_and_each_is_heard_once(tmp_path: Path) -> None:
    s = Studio(tmp_path)
    assert s.pods.tick() is False and s.played == []
    s.pods.switch(True)
    s.ready = False
    assert s.pods.tick() is False  # the speech files are not there
    s.ready = True
    s.feeds["f0"] = rss(
        ("Encore: an old talk", NOW), ("new", NOW), ("ancient", NOW - timedelta(days=5))
    )
    assert s.pods.tick() is True and s.pods.tick() is False
    assert s.played == ["https://s.example/new.mp3"]
    [first, *_] = s.spoken.rows("podcast")
    assert first == (
        "Show 0, 0:00: The Fed cut rates by 25 basis points",
        "",
        "https://s.example/new",
    )
    seen = s.pods.view()["shows"][0]
    assert seen["title"] == "new" and seen["problem"] == "" and s.pods.view()["minutes_today"] == 1
    again = Studio(tmp_path)
    again.feeds["f0"] = rss(("new", NOW))
    assert again.pods.state.on and again.pods.tick() is False and again.played == []
    again.feeds["f0"] = rss(("newer", NOW))
    later = Studio(tmp_path)
    later.feeds = again.feeds
    assert later.pods.tick() is True  # a restart does not wait for the next half hour


def test_a_broken_show_does_not_stop_the_others_and_is_not_tried_forever(tmp_path: Path) -> None:
    def deaf(sound: Any) -> str:
        raise ValueError("cannot be decoded")

    s = Studio(tmp_path, shows=2, hear=deaf)
    request = httpx.Request("GET", "https://x.example")
    s.feeds["f0"] = httpx.HTTPStatusError("", request=request, response=httpx.Response(404))
    s.feeds["f1"] = rss(("bad", NOW))
    s.pods.switch(True)
    for _ in range(6):
        s.pods.tick()
        s.now += timedelta(hours=1)
    problems = [x["problem"] for x in s.pods.view()["shows"]]
    assert problems[0] == "Answered with 404" and len(s.played) == 3
    s.feeds["f1"] = httpx.ConnectError("secret detail")
    s.now += timedelta(hours=1)
    s.pods.tick()
    assert s.pods.view()["shows"][1]["problem"] == "Could not be reached"


def test_a_long_day_ends(tmp_path: Path) -> None:
    s = Studio(tmp_path)
    s.length = 100_000
    s.pods.switch(True)
    s.pods.tick()
    assert s.pods.state.seconds < 3700  # one episode is an hour at most
    s.pods.state.seconds = MOST_DAY
    assert s.pods.tick() is False and len(s.played) == 1
    s.now += timedelta(days=1)
    s.pods.tick()
    assert len(s.played) == 2
    assert len(s.spoken.heard("podcast")) == 24  # twelve pieces from each and no more


def test_switching_off_stops_in_the_middle(tmp_path: Path) -> None:
    heard = threading.Event()
    s = Studio(tmp_path)

    def hear(sound: Any) -> str:
        heard.set()
        s.pods.switch(False)
        return "The Fed cut rates by 25 basis points"

    s.pods._hear = hear
    s.length = 1000
    s.pods.switch(True)
    s.pods.tick()
    assert heard.is_set() and s.spoken.heard("podcast") == [] and s.pods.state.done == {}


SRT = b"""1
00:00:01,000 --> 00:00:04,000
Oil rose 4% <i>overnight</i>

2
01:02:03,500 --> 01:02:06,000
and that is the show
"""


def test_a_shows_own_transcript_is_used_first(tmp_path: Path) -> None:
    assert read_cues(SRT.decode()) == [(1, "Oil rose 4% overnight and that is the show")]
    assert read_cues("nothing here") == []
    stamped = (
        "1\n00:44:00,000 --> 00:45:00,000\n[00:00:05] Oil\n\n2\n00:05:00,000 --> 00:06:00,000\nup"
    )
    assert read_cues(stamped) == [(5, "Oil up")]
    assert read_cues(stamped.replace("[00:00:05] ", "")) == []  # times that run backwards
    long = "\n\n".join(f"{i}\n00:0{i}:00.000 --> 00:0{i}:09.000\n{'word ' * 60}" for i in range(4))
    assert [at for at, _ in read_cues(long)] == [0, 120]
    tag = '<podcast:transcript url="https://t.example/a.srt" type="application/srt"/>'
    s = Studio(tmp_path, page=lambda url: SRT)
    s.feeds["f0"] = rss(("new", NOW), transcript=tag)
    s.pods.switch(True)
    assert s.pods.tick() and s.played == []
    assert "Oil rose 4% overnight" in s.spoken.rows("podcast")[0][0]

    def gone(url: str) -> bytes:
        raise httpx.ConnectError("gone")

    other = Studio(tmp_path / "b", page=gone)
    other.feeds["f0"] = rss(("new", NOW), transcript=tag)
    other.pods.switch(True)
    assert other.pods.tick() and other.played  # then it is listened to


def test_mp3_becomes_16_khz_sound() -> None:
    pytest.importorskip("miniaudio")
    raw = (Path(__file__).parent / "fixtures" / "tone.mp3").read_bytes()
    sound = np.concatenate(list(decoded(raw[i : i + 999] for i in range(0, len(raw), 999))))
    assert sound.dtype == np.float32 and 2.9 < len(sound) / 16_000 < 3.3
    spectrum = np.abs(np.fft.rfft(sound[16_000:32_000]))
    assert int(spectrum.argmax()) == 440


# In the app ------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(Settings(_env_file=None, helix_data_dir=tmp_path))
    return TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1")


def ids(client: TestClient) -> set[str]:
    return {s["id"] for s in client.get("/api/v1/watcher").json()["sources"]}


def test_the_sources_are_in_the_watcher_and_have_names_of_their_own() -> None:
    everything = [s.id for s in (*SOURCES, *MORE_SOURCES)]
    assert len(set(everything)) == len(everything)
    assert all(s.url.startswith(("https://", LOCAL)) for s in MORE_SOURCES)
    assert all(s.feed.startswith("https://") for s in SHOWS)


def test_filings_join_once_the_sec_can_be_given_an_address(
    client: TestClient, tmp_path: Path
) -> None:
    filings = {s.id for s in FILINGS}
    assert not ids(client) & filings and {"jobs", "podcasts", "trials"} <= ids(client)
    for bad in ("nobody", "a@b", "a@b.example\r\nX-Evil: 1", "a b@c.example"):
        assert client.put("/api/v1/sources/sec", json={"email": bad}).status_code == 400
    saved = client.put("/api/v1/sources/sec", json={"email": " me@home.example "})
    assert saved.json()["sec"] is True and filings <= ids(client)
    app: Any = client.app
    assert app.state.services.settings.sec_edgar_user_agent == "Skaith me@home.example"
    settings = client.get("/api/v1/settings").text
    assert "me@home" not in settings + saved.text
    assert '"SEC_EDGAR_USER_AGENT":true' in settings
    assert "me@home" not in (tmp_path / "secrets.enc.json").read_text()
    later = create_app(Settings(_env_file=None, helix_data_dir=tmp_path))
    assert later.state.more.edgar.ready
    client.put("/api/v1/sources/sec", json={"email": ""})
    assert not ids(client) & filings


def test_every_local_source_has_an_answer(tmp_path: Path) -> None:
    more = More(
        tmp_path,
        settings=lambda: Settings(_env_file=None),
        hear_sound=lambda s: "",
        hear_pcm=lambda b: "",
        can_hear=lambda: False,
        plain=lambda url: url.encode(),
    )
    assert {s.url for s in MORE_SOURCES if s.url.startswith(LOCAL)} == {
        LOCAL + name for name in more._local
    }
    assert more.fetch("https://plain.example") == b"https://plain.example"
    assert more.fetch("skaith:tabs") == b"[]"


def test_listening_keeps_text_and_no_sound(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app: Any = client.app
    said = ["Nvidia earnings beat by $2 billion, the stock is up 8%"]
    assert client.post("/api/v1/listen", content=b"\0\0").status_code == 409  # no speech files
    monkeypatch.setattr(app.state.more.tabs, "_hear", lambda pcm: said[0])
    marker = b"\x13\x37" * 16_000
    got = client.post("/api/v1/listen", params={"name": "A trader"}, content=marker).json()["piece"]
    assert got["show"] == "A trader" and got["text"] == said[0]
    assert client.get("/api/v1/listen").json()["pieces"] == [got]
    assert app.state.more.spoken.rows("tab")[0][0].startswith("A trader, ")
    for path in tmp_path.rglob("*"):
        assert path.is_dir() or b"\x13\x37" * 8 not in path.read_bytes()
    said[0] = " ... "
    assert client.post("/api/v1/listen", content=marker).json()["piece"] is None
    assert client.post("/api/v1/listen", content=b"x" * 960_001).status_code == 413
    assert client.delete("/api/v1/listen").json()["pieces"] == []


def test_a_tab_is_heard_only_on_this_computer(tmp_path: Path) -> None:
    app = create_app(Settings(_env_file=None, helix_data_dir=tmp_path))
    far = TestClient(app, client=("192.168.1.9", 50000), base_url="http://127.0.0.1")
    assert far.post("/api/v1/listen", content=b"\0\0").status_code == 403


def test_podcasts_wait_for_the_speech_files(client: TestClient) -> None:
    assert client.put("/api/v1/sources/podcasts", json={"on": True}).status_code == 409
    assert (
        client.put("/api/v1/sources/podcasts", json={"on": False}).json()["podcasts"]["on"] is False
    )
