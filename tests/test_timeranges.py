from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from vaillant_mcp_server.vaillant.timeranges import resolve_range

BERLIN = ZoneInfo("Europe/Berlin")


def test_today_starts_at_midnight_in_home_tz():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("today", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 9, 0, 0, tzinfo=BERLIN)
    assert end == now


def test_yesterday_is_full_calendar_day():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("yesterday", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 8, 0, 0, tzinfo=BERLIN)
    assert end == datetime(2026, 5, 9, 0, 0, tzinfo=BERLIN)


def test_week_is_iso_week_starting_monday():
    # 2026-05-09 is a Saturday → ISO week starts Mon 2026-05-04
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("week", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 4, 0, 0, tzinfo=BERLIN)
    assert end == now


def test_month_is_calendar_month():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, end = resolve_range("month", now=now, tz=BERLIN)
    assert start == datetime(2026, 5, 1, 0, 0, tzinfo=BERLIN)
    assert end == now


def test_year_is_calendar_year():
    now = datetime(2026, 5, 9, 14, 30, tzinfo=BERLIN)
    start, _end = resolve_range("year", now=now, tz=BERLIN)
    assert start == datetime(2026, 1, 1, 0, 0, tzinfo=BERLIN)


def test_custom_requires_dates():
    now = datetime(2026, 5, 9, tzinfo=BERLIN)
    with pytest.raises(ValueError):
        resolve_range("custom", now=now, tz=BERLIN)
    start, end = resolve_range(
        "custom",
        now=now,
        tz=BERLIN,
        start_date=date(2026, 4, 1),
        end_date=date(2026, 4, 30),
    )
    assert start == datetime(2026, 4, 1, 0, 0, tzinfo=BERLIN)
    assert end == datetime(2026, 5, 1, 0, 0, tzinfo=BERLIN)  # exclusive


def test_dst_spring_forward_does_not_blow_up():
    # CEST switch in 2026: 2026-03-29 02:00 -> 03:00
    now = datetime(2026, 3, 29, 12, 0, tzinfo=BERLIN)
    start, end = resolve_range("today", now=now, tz=BERLIN)
    assert start.utcoffset() is not None
    assert end > start


def test_unknown_range_raises():
    now = datetime(2026, 5, 9, tzinfo=BERLIN)
    with pytest.raises(ValueError):
        resolve_range("decade", now=now, tz=BERLIN)
