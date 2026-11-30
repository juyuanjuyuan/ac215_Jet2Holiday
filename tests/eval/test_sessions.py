"""NYSE sessions by rule (src/eval/sessions.py, M4-04.4): the closures, and the session that opens after a timestamp."""
import datetime as dt

import pandas as pd
import pytest

from src.eval import sessions

D = dt.date


def test_sessions_per_year_match_the_exchange_calendar():
    days = sessions.session_days(D(2015, 1, 1), D(2027, 12, 31))
    per_year = days.to_series().groupby(days.year).size().to_dict()
    assert per_year == {2015: 252, 2016: 252, 2017: 251, 2018: 251, 2019: 252, 2020: 253, 2021: 252, 2022: 251, 2023: 250,
                        2024: 252, 2025: 250, 2026: 251, 2027: 251}
    assert (days.weekday < 5).all()


@pytest.mark.parametrize("day", [
    D(2018, 12, 5), D(2025, 1, 9),                    # days of mourning: no rule gives them
    D(2021, 4, 2), D(2024, 3, 29), D(2026, 4, 3),     # Good Friday
    D(2022, 6, 20), D(2023, 6, 19), D(2026, 6, 19),   # Juneteenth, a holiday from 2022 (2022: Sunday, observed Monday)
    D(2020, 7, 3), D(2021, 7, 5), D(2026, 7, 3),      # Independence Day on a Saturday and on a Sunday
    D(2021, 12, 24), D(2022, 12, 26),                 # Christmas on a Saturday and on a Sunday
    D(2023, 1, 2),                                    # New Year's Day on a Sunday
    D(2025, 1, 20), D(2025, 2, 17), D(2025, 5, 26), D(2025, 9, 1), D(2025, 11, 27), D(2025, 12, 25),
])
def test_closed_days(day):
    assert day in sessions.holidays(day.year)
    assert pd.Timestamp(day) not in sessions.session_days(D(day.year, 1, 1), D(day.year, 12, 31))


@pytest.mark.parametrize("day", [
    D(2021, 12, 31),                # New Year's Day 2022 fell on a Saturday: the Friday is a session
    D(2021, 6, 18),                 # Juneteenth was not an exchange holiday before 2022
    D(2025, 11, 28), D(2025, 12, 24),   # early closes are sessions
    D(2018, 12, 4), D(2018, 12, 6),
])
def test_open_days(day):
    assert pd.Timestamp(day) in sessions.session_days(D(day.year, 1, 1), D(day.year, 12, 31))


def test_easter():
    assert [sessions.easter(y) for y in (2019, 2024, 2025, 2026)] == [D(2019, 4, 21), D(2024, 3, 31), D(2025, 4, 20), D(2026, 4, 5)]


@pytest.mark.parametrize("when,expected", [
    ("2024-02-01 07:00:00", "2024-02-01"),       # before the open: the same session
    ("2024-02-01 09:29:59", "2024-02-01"),
    ("2024-02-01 09:30:00", "2024-02-02"),       # the session has opened: the next one
    ("2024-02-01 16:05:00", "2024-02-02"),       # after the close
    ("2024-02-02 16:05:00", "2024-02-05"),       # Friday evening: Monday
    ("2024-02-03 08:00:00", "2024-02-05"),       # Saturday morning
    ("2025-01-08 17:00:00", "2025-01-10"),       # the day of mourning of 2025-01-09 is skipped
    ("2024-03-28 18:00:00", "2024-04-01"),       # Good Friday and the weekend
    ("2025-07-04 08:00:00", "2025-07-07"),       # a holiday morning is not a session
])
def test_first_session_opening_after_a_timestamp(when, expected):
    assert sessions.Sessions().after(when) == pd.Timestamp(expected)


def test_a_session_never_opens_at_or_before_the_timestamp():
    cal = sessions.Sessions()
    for when in pd.date_range("2024-12-20 00:00", "2025-01-12 23:00", freq="97min"):
        opened = cal.after(when) + pd.Timedelta(hours=9, minutes=30)
        assert opened > when
        earlier = cal.days[cal.days < cal.after(when)]
        assert earlier[-1] + pd.Timedelta(hours=9, minutes=30) <= when     # and no earlier session opens after it


def test_shift_position_and_between():
    cal = sessions.Sessions()
    assert cal.shift("2024-02-01", 2) == pd.Timestamp("2024-02-05")
    assert cal.shift("2024-02-01", 0) == pd.Timestamp("2024-02-01")
    assert cal.shift("2024-02-05", -2) == pd.Timestamp("2024-02-01")
    assert cal.position("2024-02-05") - cal.position("2024-02-01") == 2
    assert list(cal.between("2025-01-08", "2025-01-10")) == [pd.Timestamp("2025-01-08"), pd.Timestamp("2025-01-10")]
    assert pd.isna(cal.after(pd.NaT)) and pd.isna(cal.shift(pd.NaT, 1))
    with pytest.raises(ValueError, match="not a session"):
        cal.position("2024-02-03")
    with pytest.raises(ValueError, match="not a session"):
        cal.shift("2025-01-09", 1)


def test_outside_the_rules_stops():
    with pytest.raises(ValueError, match="cover"):
        sessions.session_days(D(2012, 10, 1), D(2013, 1, 31))
    with pytest.raises(ValueError, match="cover"):
        sessions.session_days(D(2029, 1, 1), D(2030, 1, 31))
    cal = sessions.Sessions()
    with pytest.raises(ValueError, match="outside"):
        cal.after("2012-12-31 10:00:00")
    with pytest.raises(ValueError, match="outside"):
        cal.after("2029-12-31 16:00:00")
    with pytest.raises(ValueError, match="outside"):
        cal.shift(cal.days[0], -1)


def test_a_calendar_with_another_time_unit_gives_the_same_days():
    """The index's own unit must not matter (the processed tables use microseconds)."""
    days = sessions.session_days(D(2024, 1, 1), D(2024, 12, 31))
    for unit in ("s", "us", "ns"):
        cal = sessions.Sessions(days.as_unit(unit))
        assert cal.after(pd.Timestamp("2024-02-02 16:05:00").as_unit("us")) == pd.Timestamp("2024-02-05")
        assert cal.position("2024-02-05") == 23
