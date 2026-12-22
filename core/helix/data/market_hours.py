"""When the US stock market opens and closes, for display.

The desk itself trusts each quote's own timestamp. Nothing here decides whether an order trades.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from helix.data.history import MARKET_CLOSE, MARKET_OPEN, NEW_YORK

EARLY_CLOSE = time(13, 0)
_THURSDAY, _SATURDAY, _SUNDAY = 3, 5, 6


def _easter(year: int) -> date:
    """Gregorian Easter Sunday (the anonymous algorithm)."""
    a, (b, c) = year % 19, divmod(year, 100)
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    m = (32 + 2 * e + 2 * i - h - k) % 7
    n = (a + 11 * h + 22 * m) // 451
    month, day = divmod(h + m - 7 * n + 114, 31)
    return date(year, month, day + 1)


def _nth(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def _observed(day: date) -> date:
    """A holiday at the weekend is kept on the nearest weekday."""
    shift = {_SATURDAY: -1, _SUNDAY: 1}.get(day.weekday(), 0)
    return day + timedelta(days=shift)


def holidays(year: int) -> set[date]:
    """Full-day closures the New York Stock Exchange plans for."""
    new_year = date(year, 1, 1)
    last_of_may = _nth(year, 6, 0, 1) - timedelta(days=7)
    days = {
        _nth(year, 1, 0, 3),  # Martin Luther King Jr. Day
        _nth(year, 2, 0, 3),  # Washington's Birthday
        _easter(year) - timedelta(days=2),  # Good Friday
        last_of_may,  # Memorial Day
        _observed(date(year, 6, 19)),  # Juneteenth
        _observed(date(year, 7, 4)),  # Independence Day
        _nth(year, 9, 0, 1),  # Labor Day
        _nth(year, 11, _THURSDAY, 4),  # Thanksgiving
        _observed(date(year, 12, 25)),  # Christmas
    }
    # The one exception to moving a holiday: a Saturday New Year's Day is not made up on the Friday.
    if new_year.weekday() != _SATURDAY:
        days.add(_observed(new_year))
    return days


def hours(day: date) -> tuple[datetime, datetime] | None:
    """Opening and closing time on `day`, or None when the market stays shut."""
    if day.weekday() >= _SATURDAY or day in holidays(day.year):
        return None
    short_days = {
        date(day.year, 7, 3),
        _nth(day.year, 11, _THURSDAY, 4) + timedelta(days=1),
        date(day.year, 12, 24),
    }
    close = EARLY_CLOSE if day in short_days else MARKET_CLOSE
    return (
        datetime.combine(day, MARKET_OPEN, NEW_YORK),
        datetime.combine(day, close, NEW_YORK),
    )


def us_session(now: datetime) -> tuple[bool, datetime]:
    """Whether the regular session is open at `now`, and when that next changes."""
    day = now.astimezone(NEW_YORK).date()
    while True:
        if today := hours(day):
            opens, closes = today
            if now < opens:
                return False, opens
            if now < closes:
                return True, closes
        day += timedelta(days=1)
