"""Data quality checks for OHLCV bar datasets."""

from __future__ import annotations

import math
from collections import Counter
from datetime import datetime, timedelta
from enum import StrEnum

import polars as pl
from pydantic import BaseModel

from helix.domain.types import AssetClass, Timeframe, ensure_utc


class IssueKind(StrEnum):
    """Categories of OHLCV data quality issues."""

    MISSING_COLUMN = "missing_column"
    NULL_VALUE = "null_value"
    DUPLICATE_BAR = "duplicate_bar"
    BAD_PRICE = "bad_price"
    BAD_VOLUME = "bad_volume"
    TIMESTAMP_ORDER = "timestamp_order"
    GAP = "gap"
    OUTLIER_JUMP = "outlier_jump"
    STALE_FEED = "stale_feed"
    FLATLINE = "flatline"


class IssueSeverity(StrEnum):
    """Severity determines whether an issue counts as unhandled."""

    ERROR = "error"
    WARNING = "warning"


class QualityIssue(BaseModel):
    """Single detected quality issue."""

    kind: IssueKind
    severity: IssueSeverity
    symbol: str
    message: str
    timestamp: datetime | None = None
    handled: bool = False


class QualityReport(BaseModel):
    """Aggregated quality check report for a bars dataset."""

    rows_checked: int
    symbols_checked: int
    issues: list[QualityIssue]

    @property
    def unhandled_count(self) -> int:
        return sum(1 for issue in self.issues if not issue.handled)

    @property
    def summary_by_kind(self) -> dict[str, int]:
        return dict(Counter(issue.kind.value for issue in self.issues))

    @property
    def passed(self) -> bool:
        return self.unhandled_count == 0


_REQUIRED_COLUMNS = (
    "symbol",
    "timeframe",
    "event_time",
    "known_time",
    "open",
    "high",
    "low",
    "close",
    "volume",
)


def _expected_max_gap(timeframe: Timeframe, asset_class: AssetClass) -> timedelta:
    base = timeframe.duration
    if asset_class is AssetClass.CRYPTO:
        return base * 1.5
    # US equities/ETFs pause overnight and across 3-day holiday weekends.
    if timeframe is Timeframe.D1:
        return timedelta(days=5)
    return timedelta(days=4)


def check_bars_quality(
    bars: pl.DataFrame,
    *,
    timeframe: Timeframe,
    asset_class: AssetClass = AssetClass.EQUITY,
    as_of: datetime | None = None,
    jump_sigma: float = 10.0,
    max_staleness: timedelta | None = None,
    flatline_bars: int = 10,
    expected_gap_override: timedelta | None = None,
    known_corporate_action_dates: dict[str, set[str]] | None = None,
) -> QualityReport:
    """Validate OHLCV bars for integrity, gaps, outliers, staleness, and duplicates."""
    issues: list[QualityIssue] = []

    missing_cols = [col for col in _REQUIRED_COLUMNS if col not in bars.columns]
    if missing_cols:
        for col in missing_cols:
            issues.append(
                QualityIssue(
                    kind=IssueKind.MISSING_COLUMN,
                    severity=IssueSeverity.ERROR,
                    symbol="*",
                    message=f"Required column '{col}' is missing",
                )
            )
        return QualityReport(rows_checked=bars.height, symbols_checked=0, issues=issues)

    if bars.is_empty():
        return QualityReport(rows_checked=0, symbols_checked=0, issues=[])

    symbols = sorted(str(s) for s in bars["symbol"].unique().to_list() if s is not None)
    max_gap = expected_gap_override or _expected_max_gap(timeframe, asset_class)
    as_of_utc = ensure_utc(as_of) if as_of is not None else None
    action_dates = known_corporate_action_dates or {}

    for col in _REQUIRED_COLUMNS:
        null_count = int(bars[col].null_count())
        if null_count > 0:
            issues.append(
                QualityIssue(
                    kind=IssueKind.NULL_VALUE,
                    severity=IssueSeverity.ERROR,
                    symbol="*",
                    message=f"Column '{col}' contains {null_count} null values",
                )
            )

    for symbol in symbols:
        sub = bars.filter(pl.col("symbol") == symbol).sort(["event_time", "known_time"])
        seen_times: set[datetime] = set()
        prev_time: datetime | None = None
        prev_close: float | None = None
        returns: list[tuple[datetime, float]] = []
        flat_run = 0
        prev_ohlc: tuple[float, float, float, float] | None = None
        sym_actions = action_dates.get(symbol, set())

        for row in sub.iter_rows(named=True):
            ev = row["event_time"]
            kn = row["known_time"]
            op, hi, lo, cl, vol = row["open"], row["high"], row["low"], row["close"], row["volume"]
            if None in (ev, kn, op, hi, lo, cl, vol):
                continue

            if ev in seen_times:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.DUPLICATE_BAR,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=ev,
                        message=f"Duplicate bar timestamp {ev.isoformat()}",
                    )
                )
            seen_times.add(ev)

            if kn < ev:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.TIMESTAMP_ORDER,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=ev,
                        message="known_time precedes event_time",
                    )
                )

            f_op, f_hi, f_lo, f_cl, f_vol = float(op), float(hi), float(lo), float(cl), float(vol)
            if not all(math.isfinite(v) for v in (f_op, f_hi, f_lo, f_cl, f_vol)):
                issues.append(
                    QualityIssue(
                        kind=IssueKind.BAD_PRICE,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=ev,
                        message="Non-finite OHLCV value detected",
                    )
                )
                continue

            if f_op <= 0.0 or f_hi <= 0.0 or f_lo <= 0.0 or f_cl <= 0.0:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.BAD_PRICE,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=ev,
                        message="OHLC price must be strictly positive",
                    )
                )
            elif f_hi < max(f_op, f_cl) or f_lo > min(f_op, f_cl) or f_lo > f_hi:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.BAD_PRICE,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=ev,
                        message=f"Invalid OHLC envelope O={f_op} H={f_hi} L={f_lo} C={f_cl}",
                    )
                )

            if f_vol < 0.0:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.BAD_VOLUME,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=ev,
                        message=f"Negative volume {f_vol}",
                    )
                )

            if prev_time is not None and (ev - prev_time) > max_gap:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.GAP,
                        severity=IssueSeverity.WARNING,
                        symbol=symbol,
                        timestamp=ev,
                        message=(
                            f"Gap of {ev - prev_time} between "
                            f"{prev_time.isoformat()} and {ev.isoformat()}"
                        ),
                    )
                )

            if prev_close is not None and prev_close > 0.0 and f_cl > 0.0:
                log_ret = math.log(f_cl / prev_close)
                returns.append((ev, log_ret))

            ohlc = (f_op, f_hi, f_lo, f_cl)
            if prev_ohlc == ohlc:
                flat_run += 1
                if flat_run == flatline_bars:
                    issues.append(
                        QualityIssue(
                            kind=IssueKind.FLATLINE,
                            severity=IssueSeverity.WARNING,
                            symbol=symbol,
                            timestamp=ev,
                            message=f"{flat_run + 1} consecutive identical OHLC bars",
                        )
                    )
            else:
                flat_run = 0
            prev_ohlc = ohlc
            prev_time = ev
            prev_close = f_cl

        # Robust MAD-based jump detection across return series.
        if len(returns) >= 20 and jump_sigma > 0.0:
            values = sorted(abs(r) for _, r in returns)
            median_abs = values[len(values) // 2]
            # Consistent estimator for std dev under normality (1 / 0.67448975).
            robust_sigma = median_abs * 1.4826
            if robust_sigma > 0.0:
                for ev, ret in returns:
                    z = abs(ret) / robust_sigma
                    if z > jump_sigma:
                        ev_date = ev.date().isoformat()
                        handled = ev_date in sym_actions
                        issues.append(
                            QualityIssue(
                                kind=IssueKind.OUTLIER_JUMP,
                                severity=IssueSeverity.WARNING,
                                symbol=symbol,
                                timestamp=ev,
                                handled=handled,
                                message=(
                                    f"Return jump {ret:.4f} ({z:.1f} sigma)"
                                    + (" [explained by corporate action]" if handled else "")
                                ),
                            )
                        )

        if max_staleness is not None and as_of_utc is not None and prev_time is not None:
            age = as_of_utc - prev_time
            if age > max_staleness:
                issues.append(
                    QualityIssue(
                        kind=IssueKind.STALE_FEED,
                        severity=IssueSeverity.ERROR,
                        symbol=symbol,
                        timestamp=prev_time,
                        message=f"Feed stale by {age} (limit {max_staleness})",
                    )
                )

    return QualityReport(
        rows_checked=bars.height,
        symbols_checked=len(symbols),
        issues=issues,
    )
