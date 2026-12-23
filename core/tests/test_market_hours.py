"""The status bar's market clock follows the exchange's published calendar."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from helix.data.history import NEW_YORK
from helix.data.market_hours import holidays, hours, us_session


def ny(*parts: int) -> datetime:
    return datetime(*parts, tzinfo=NEW_YORK)  # type: ignore[misc,arg-type]


def test_holidays_match_the_published_2026_calendar() -> None:
    assert sorted(holidays(2026)) == [
        date(2026, 1, 1),
        date(2026, 1, 19),
        date(2026, 2, 16),
        date(2026, 4, 3),
        date(2026, 5, 25),
        date(2026, 6, 19),
        date(2026, 7, 3),
        date(2026, 9, 7),
        date(2026, 11, 26),
        date(2026, 12, 25),
    ]


def test_weekend_holidays_move_except_a_saturday_new_year() -> None:
    assert date(2023, 1, 2) in holidays(2023)
    assert date(2021, 12, 31) not in holidays(2021) | holidays(2022)
    assert date(2027, 12, 24) in holidays(2027)


@pytest.mark.parametrize(
    ("day", "hour"),
    [
        (date(2026, 12, 23), 16),
        (date(2026, 12, 24), 13),
        (date(2026, 11, 27), 13),
        (date(2025, 7, 3), 13),
    ],
)
def test_closing_time(day: date, hour: int) -> None:
    session = hours(day)
    assert session is not None
    assert session[1].hour == hour


@pytest.mark.parametrize(
    ("now", "is_open", "changes_at"),
    [
        (ny(2026, 12, 22, 9, 29), False, ny(2026, 12, 22, 9, 30)),
        (ny(2026, 12, 22, 9, 30), True, ny(2026, 12, 22, 16, 0)),
        (ny(2026, 12, 22, 16, 0), False, ny(2026, 12, 23, 9, 30)),
        # Christmas is a Friday, so the next session is on Monday.
        (ny(2026, 12, 24, 13, 0), False, ny(2026, 12, 28, 9, 30)),
        (ny(2026, 12, 31, 18, 0), False, ny(2027, 1, 4, 9, 30)),
    ],
)
def test_session_and_its_next_change(now: datetime, is_open: bool, changes_at: datetime) -> None:
    assert us_session(now) == (is_open, changes_at)
    assert us_session(now.astimezone(UTC)) == (is_open, changes_at)
