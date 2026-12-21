"""SEC EDGAR filings adapter respecting SEC User-Agent and rate-limit rules."""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime

import httpx

from helix.config import Settings
from helix.data.sources import DataSourceConfigError
from helix.domain.types import FilingRecord, ensure_utc

_DEFAULT_FORMS = ("10-K", "10-Q", "8-K")


class SecEdgarSource:
    """Fetch filing metadata (10-K, 10-Q, 8-K) stamped with acceptance known_time."""

    def __init__(
        self,
        user_agent: str,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 0.12,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if not user_agent.strip():
            raise DataSourceConfigError(
                'SEC EDGAR requires SEC_EDGAR_USER_AGENT ("AppName contact@example.com").'
            )
        self._user_agent = user_agent.strip()
        self._client = client
        self._min_interval = min_interval_seconds
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._last_request_ts = 0.0
        self._ticker_map: dict[str, str] | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> SecEdgarSource:
        if not settings.sec_edgar_enabled:
            raise DataSourceConfigError(
                'SEC EDGAR requires SEC_EDGAR_USER_AGENT ("AppName contact@example.com").'
            )
        return cls(user_agent=settings.sec_edgar_user_agent)

    def _throttle(self) -> None:
        if self._last_request_ts > 0.0:
            elapsed = self._clock() - self._last_request_ts
            wait = self._min_interval - elapsed
            if wait > 0.0:
                self._sleep(wait)
        self._last_request_ts = self._clock()

    def _get_json(self, client: httpx.Client, url: str) -> dict[str, object]:
        self._throttle()
        resp = client.get(url, headers={"User-Agent": self._user_agent})
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            raise ValueError(f"Unexpected JSON payload from {url}")
        return data

    def _load_ticker_map(self, client: httpx.Client) -> dict[str, str]:
        if self._ticker_map is not None:
            return self._ticker_map
        payload = self._get_json(client, "https://www.sec.gov/files/company_tickers.json")
        mapping: dict[str, str] = {}
        for entry in payload.values():
            if not isinstance(entry, dict):
                continue
            ticker = str(entry.get("ticker", "")).strip().upper()
            cik_raw = entry.get("cik_str")
            if ticker and cik_raw is not None:
                mapping[ticker] = str(cik_raw).zfill(10)
        self._ticker_map = mapping
        return mapping

    def fetch_filings(
        self,
        symbols: Sequence[str],
        *,
        form_types: Sequence[str] = _DEFAULT_FORMS,
        start_date: date | None = None,
    ) -> list[FilingRecord]:
        """Fetch SEC filings for the requested ticker symbols."""
        owns_client = self._client is None
        client = self._client or httpx.Client(timeout=30.0)
        allowed = {f.upper() for f in form_types}
        records: list[FilingRecord] = []

        try:
            ticker_map = self._load_ticker_map(client)
            for symbol in symbols:
                sym = symbol.upper()
                cik = ticker_map.get(sym)
                if not cik:
                    continue
                submissions = self._get_json(
                    client,
                    f"https://data.sec.gov/submissions/CIK{cik}.json",
                )
                filings = submissions.get("filings")
                if not isinstance(filings, dict):
                    continue
                recent = filings.get("recent")
                if not isinstance(recent, dict):
                    continue

                forms = recent.get("form") or []
                acc_nums = recent.get("accessionNumber") or []
                filing_dates = recent.get("filingDate") or []
                report_dates = recent.get("reportDate") or []
                accept_dts = recent.get("acceptanceDateTime") or []
                primary_docs = recent.get("primaryDocument") or []

                count = min(len(forms), len(acc_nums), len(filing_dates))
                for i in range(count):
                    form_type = str(forms[i]).upper()
                    if form_type not in allowed:
                        continue
                    fdate = date.fromisoformat(str(filing_dates[i]))
                    if start_date is not None and fdate < start_date:
                        continue
                    raw_report = report_dates[i] if i < len(report_dates) else ""
                    rdate = date.fromisoformat(str(raw_report)) if raw_report else None
                    raw_accept = accept_dts[i] if i < len(accept_dts) else ""
                    if raw_accept:
                        dt = datetime.fromisoformat(str(raw_accept).replace("Z", "+00:00"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=UTC)
                        known_time = ensure_utc(dt)
                    else:
                        # Conservative end-of-day UTC when exact acceptance time is absent.
                        known_time = datetime(
                            fdate.year, fdate.month, fdate.day, 23, 59, 59, tzinfo=UTC
                        )
                    event_time = min(
                        datetime(fdate.year, fdate.month, fdate.day, tzinfo=UTC),
                        known_time,
                    )
                    acc_num = str(acc_nums[i])
                    acc_nodash = acc_num.replace("-", "")
                    cik_num = str(int(cik))
                    doc = str(primary_docs[i]) if i < len(primary_docs) else ""
                    url = (
                        f"https://www.sec.gov/Archives/edgar/data/{cik_num}/{acc_nodash}/{doc}"
                        if doc
                        else ""
                    )
                    records.append(
                        FilingRecord(
                            source="sec_edgar",
                            symbol=sym,
                            cik=cik,
                            accession_number=acc_num,
                            form_type=form_type,
                            event_time=event_time,
                            known_time=known_time,
                            filing_date=fdate,
                            report_date=rdate,
                            primary_document=doc,
                            url=url,
                        )
                    )
        finally:
            if owns_client:
                client.close()

        return records
