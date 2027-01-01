"""Insider purchases from the SEC's data sets, and the prices of those companies. Rules in README.md.

  python -m studies.insiders.collect events HOME   HOME is where the SEC's contact address is saved
  python -m studies.insiders.collect prices
"""

from __future__ import annotations

import csv
import io
import json
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np

from helix.eye.reach import get

DATA = Path(__file__).resolve().parents[2] / "trials" / "data" / "insiders"  # not in git
BASE = "https://www.sec.gov/files/{}/data/insider-transactions-data-sets/{}q{}_form345.zip"
FUND = re.compile(r"\b(fund|funds|trust|etf|municipal|income|acquisition corp\w*)\b", re.I)
CHIEF = re.compile(r"\bCEO\b|\bCFO\b|chief exec|chief fin|principal (exec|fin)", re.I)


def number(text: str) -> float:
    try:
        return float(text)
    except ValueError:
        return 0.0


def day(text: str) -> str:
    return datetime.strptime(text.strip().title(), "%d-%b-%Y").date().isoformat()


def table(z: zipfile.ZipFile, name: str) -> csv.DictReader:
    return csv.DictReader(
        io.TextIOWrapper(z.open(name), "utf-8", errors="replace"), delimiter="\t", quoting=csv.QUOTE_NONE
    )


def quarter(year: int, q: int, agent: str) -> list[dict]:
    """One row for each filing with open-market purchases by an officer or director."""
    kept = DATA / f"{year}q{q}.json"
    if kept.exists():
        return json.loads(kept.read_text())
    folder = "datastandardsinnovation" if (year, q) in {(2026, 2), (2026, 3)} else "structureddata"
    for wait in (5, 20, 60):
        try:
            raw = get(BASE.format(folder, year, q), agent=agent, limit=60_000_000)
            break
        except httpx.HTTPError:
            time.sleep(wait)
    else:
        raise RuntimeError(f"No answer for {year} Q{q}")
    z = zipfile.ZipFile(io.BytesIO(raw))
    bought: dict[str, dict] = {}
    for r in table(z, "NONDERIV_TRANS.tsv"):
        if r["TRANS_CODE"] != "P" or r["TRANS_ACQUIRED_DISP_CD"] != "A":
            continue
        shares, price = number(r["TRANS_SHARES"]), number(r["TRANS_PRICEPERSHARE"])
        if shares <= 0 or price <= 0:
            continue
        b = bought.setdefault(r["ACCESSION_NUMBER"], {"value": 0.0, "price": price, "traded": r["TRANS_DATE"]})
        b["value"] += shares * price
    for r in table(z, "REPORTINGOWNER.tsv"):
        if b := bought.get(r["ACCESSION_NUMBER"]):
            role = r["RPTOWNER_RELATIONSHIP"] or ""
            b.setdefault("who", []).append(r["RPTOWNERCIK"])
            b["inside"] = b.get("inside", False) or "Officer" in role or "Director" in role
            b["chief"] = b.get("chief", False) or bool(CHIEF.search(r["RPTOWNER_TITLE"] or ""))
    out = []
    for r in table(z, "SUBMISSION.tsv"):
        b = bought.get(r["ACCESSION_NUMBER"])
        if not b or r["DOCUMENT_TYPE"] != "4" or not b.get("inside") or FUND.search(r["ISSUERNAME"] or ""):
            continue
        ticker = (r["ISSUERTRADINGSYMBOL"] or "").strip().upper()
        try:
            filed, traded = day(r["FILING_DATE"]), day(b["traded"])
        except ValueError:
            continue
        out.append({"filed": filed, "traded": traded, "cik": r["ISSUERCIK"], "ticker": ticker,
                    "value": b["value"], "price": b["price"], "who": b["who"], "chief": b["chief"]})  # fmt: skip
    kept.write_text(json.dumps(out))
    print(year, q, len(out), flush=True)
    return out


def events(home: Path) -> None:
    from trials.watch_race import saved_settings

    agent = saved_settings(home).sec_edgar_user_agent
    DATA.mkdir(parents=True, exist_ok=True)
    quarters = [(y, q) for y in range(2006, 2027) for q in (1, 2, 3, 4) if (y, q) <= (2026, 3)]
    with ThreadPoolExecutor(3) as pool:
        rows = [r for part in pool.map(lambda yq: quarter(*yq, agent), quarters) for r in part]
    (DATA / "events.json").write_text(json.dumps(rows))
    print(len(rows), "filings,", len({r["ticker"] for r in rows}), "tickers")


def history(ticker: str) -> str:
    """Daily open, close, close with dividends, and volume since 2005, and the splits."""
    path = DATA / "prices" / f"{ticker}.npz"
    gone = DATA / "prices" / f"{ticker}.none"
    if path.exists() or gone.exists():
        return "kept"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker.replace('.', '-')}"
    params = {"period1": 1104537600, "period2": 4102444800, "interval": "1d", "events": "split"}
    for wait in (2, 15, 60, 120):
        try:
            r = httpx.get(url, params=params, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        except httpx.HTTPError:
            time.sleep(wait)
            continue
        if r.status_code in {404, 400, 422}:
            gone.touch()
            return "gone"
        if r.status_code != 200:
            time.sleep(wait)
            continue
        res = (r.json()["chart"]["result"] or [None])[0]
        if not res or not res.get("timestamp"):
            gone.touch()
            return "gone"
        q = res["indicators"]["quote"][0]
        adj = (res["indicators"].get("adjclose") or [{}])[0].get("adjclose") or q["close"]
        cols = [np.array([np.nan if v is None else v for v in c], dtype=np.float32)
                for c in (q["open"], q["close"], adj, q["volume"])]  # fmt: skip
        days = (np.array(res["timestamp"]) // 86400).astype(np.int32)
        splits = [(s["date"] // 86400, s["numerator"] / s["denominator"])
                  for s in (res.get("events", {}).get("splits") or {}).values() if s["denominator"]]  # fmt: skip
        np.savez_compressed(path, days=days, table=np.stack(cols), splits=np.array(splits).reshape(-1, 2))
        return "new"
    return "failed"


def prices() -> None:
    (DATA / "prices").mkdir(exist_ok=True)
    rows = json.loads((DATA / "events.json").read_text())
    worth: dict[tuple[str, str], float] = {}
    for r in rows:
        worth[r["cik"], r["filed"]] = worth.get((r["cik"], r["filed"]), 0) + r["value"]
    wanted = {r["ticker"] for r in rows if worth[r["cik"], r["filed"]] >= 50_000}
    good = sorted(t for t in wanted if re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,6}", t) and t not in {"NONE", "NA"})
    print(len(wanted), "tickers wanted,", len(good), "written like one", flush=True)
    counts: dict[str, int] = {}
    with ThreadPoolExecutor(4) as pool:
        for i, got in enumerate(pool.map(history, ["IWM", "SPY", *good])):
            counts[got] = counts.get(got, 0) + 1
            if i % 250 == 0:
                print(i, counts, flush=True)
    print("done", counts)


if __name__ == "__main__":
    {"events": lambda: events(Path(sys.argv[2]).expanduser()), "prices": prices}[sys.argv[1]]()
