"""When companies reported their results, and their prices. Rules in README.md.

python -m studies.earnings.collect HOME   HOME is where the SEC's contact address is saved
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from studies.insiders.collect import DATA as SHARED
from studies.insiders.collect import FUND, history

from helix.eye.reach import get

DATA = SHARED.parent / "earnings"
_lock = threading.Lock()
_last = [0.0]


def ask(url: str, agent: str) -> dict:
    """At most seven requests a second; the SEC allows ten."""
    for wait in (3, 15, 60):
        with _lock:
            time.sleep(max(0.0, _last[0] + 0.15 - time.monotonic()))
            _last[0] = time.monotonic()
        try:
            return json.loads(get(url, agent=agent, limit=30_000_000))
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return {}
            time.sleep(wait)
        except httpx.HTTPError:
            time.sleep(wait)
    raise RuntimeError("The SEC did not answer")


def reports(cik: int, agent: str) -> list[str]:
    """The minutes at which this company's results were accepted."""
    kept = DATA / "reports" / f"{cik}.json"
    if kept.exists():
        return json.loads(kept.read_text())
    top = ask(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", agent)
    filings = top.get("filings", {})
    parts = [filings.get("recent", {})]
    for f in filings.get("files", []):
        if f["filingTo"] >= "2005":
            parts.append(ask(f"https://data.sec.gov/submissions/{f['name']}", agent))
    out = sorted(
        {
            at
            for p in parts
            for form, items, at in zip(p.get("form", []), p.get("items", []), p.get("acceptanceDateTime", []), strict=False)
            if form == "8-K" and "2.02" in items and at >= "2005"
        }
    )
    kept.write_text(json.dumps(out))
    return out


def main(home: Path) -> None:
    from trials.watch_race import saved_settings

    agent = saved_settings(home).sec_edgar_user_agent
    (DATA / "reports").mkdir(parents=True, exist_ok=True)
    listed = ask("https://www.sec.gov/files/company_tickers_exchange.json", agent)
    place = {name: k for k, name in enumerate(listed["fields"])}
    companies: dict[int, str] = {}
    for row in listed["data"]:
        if row[place["exchange"]] in {"NYSE", "Nasdaq"} and not FUND.search(row[place["name"]]):
            companies.setdefault(int(row[place["cik"]]), row[place["ticker"]])
    for r in json.loads((SHARED / "events.json").read_text()):
        if (SHARED / "prices" / f"{r['ticker']}.npz").exists():
            companies.setdefault(int(r["cik"]), r["ticker"])
    companies = {c: t for c, t in companies.items() if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,6}", t)}
    print(len(companies), "companies", flush=True)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(history, companies.values()))
        print("prices done", flush=True)
        found = {}
        for i, (cik, dates) in enumerate(zip(companies, pool.map(lambda c: reports(c, agent), companies), strict=True)):
            found[cik] = {"ticker": companies[cik], "at": dates}
            if i % 500 == 0:
                print(i, flush=True)
    (DATA / "reports.json").write_text(json.dumps(found))
    print("done", sum(len(f["at"]) for f in found.values()), "reports")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
