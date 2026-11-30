"""NYSE trading sessions by rule, for the trading test (M4-04.4; protocol section 10: "the first trading session (NYSE calendar,
US/Eastern) that opens after the acceptance time").

No dependency and no data file: weekends, the exchange's holiday rules and its one-off closures. Valid from 2013-01-01 (after the
two-day closure of October 2012) to `LAST`. `trading_events.py` checks the rule against the dates of the price and factor files on
every run, so a closure this file does not know stops the run instead of shifting an event by a day.

Timestamps are naive US/Eastern, as `acceptance_et` in the processed `filings` table. A session opens at 09:30; an early close
(the day after Thanksgiving, Christmas Eve) is still a session.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

OPEN = dt.time(9, 30)
FIRST, LAST = dt.date(2013, 1, 1), dt.date(2029, 12, 31)
JUNETEENTH_FROM = 2022
# Closures that follow no rule: national days of mourning for George H. W. Bush and for Jimmy Carter.
SPECIAL_CLOSURES = (dt.date(2018, 12, 5), dt.date(2025, 1, 9))


def easter(year: int) -> dt.date:
    """Gregorian Easter Sunday (the anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    j, k = c // 4, c % 4
    m = (a + 11 * h) // 319
    r = (2 * e + 2 * j - k - h + m + 32) % 7
    month = (h - m + r + 90) // 25
    day = (h - m + r + month + 19) % 32
    return dt.date(year, month, day)


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> dt.date:
    """The n-th `weekday` (Monday 0) of a month; n = -1 is the last one."""
    if n > 0:
        first = dt.date(year, month, 1)
        return first + dt.timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    last = dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)
    return last - dt.timedelta(days=(last.weekday() - weekday) % 7)


def _observed(day: dt.date, saturday_to_friday: bool = True) -> dt.date | None:
    """A fixed-date holiday as the exchange observes it: Sunday moves to Monday, Saturday to Friday. New Year's Day on a Saturday is
    not observed at all (`saturday_to_friday=False`): the Friday is the last session of the year."""
    if day.weekday() == 6:
        return day + dt.timedelta(days=1)
    if day.weekday() == 5:
        return day - dt.timedelta(days=1) if saturday_to_friday else None
    return day


def holidays(year: int) -> set[dt.date]:
    """Full-day closures of one calendar year (weekends not included)."""
    days = {
        _observed(dt.date(year, 1, 1), saturday_to_friday=False),      # New Year's Day
        _nth_weekday(year, 1, 0, 3),                                   # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),                                   # Washington's Birthday
        easter(year) - dt.timedelta(days=2),                           # Good Friday
        _nth_weekday(year, 5, 0, -1),                                  # Memorial Day
        _observed(dt.date(year, 7, 4)),                                # Independence Day
        _nth_weekday(year, 9, 0, 1),                                   # Labor Day
        _nth_weekday(year, 11, 3, 4),                                  # Thanksgiving
        _observed(dt.date(year, 12, 25)),                              # Christmas
    }
    if year >= JUNETEENTH_FROM:
        days.add(_observed(dt.date(year, 6, 19)))
    days |= {d for d in SPECIAL_CLOSURES if d.year == year}
    return {d for d in days if d is not None}


def session_days(start: dt.date = FIRST, end: dt.date = LAST) -> pd.DatetimeIndex:
    """Every session from `start` to `end`, both included."""
    if start < FIRST or end > LAST:
        raise ValueError(f"the session rules cover {FIRST} to {LAST}, not {start} to {end}")
    closed = set().union(*(holidays(y) for y in range(start.year, end.year + 1)))
    days = pd.bdate_range(start, end)
    return days[~days.isin([pd.Timestamp(d) for d in closed])]


class Sessions:
    """The session calendar with the two lookups the event table needs."""

    def __init__(self, days: pd.DatetimeIndex | None = None):
        self.days = session_days() if days is None else pd.DatetimeIndex(days).sort_values()
        self._ns = self.days.to_numpy(dtype="datetime64[ns]")        # one unit for every lookup, whatever the index's own unit

    @staticmethod
    def _key(day: pd.Timestamp) -> np.datetime64:
        return np.datetime64(day.value, "ns")

    def position(self, day) -> int:
        """Index of a session day; stops when `day` is not a session."""
        ts = pd.Timestamp(day).normalize()
        i = int(np.searchsorted(self._ns, self._key(ts)))
        if i >= len(self.days) or self.days[i] != ts:
            raise ValueError(f"{ts.date()} is not a session")
        return i

    def after(self, when) -> pd.Timestamp:
        """The first session that opens after the timestamp `when` (naive US/Eastern): the same day when it is a session and `when`
        is before 09:30, else the next session. A timestamp at exactly 09:30:00 gets the next session."""
        ts = pd.Timestamp(when)
        if pd.isna(ts):
            return pd.NaT
        day = ts.normalize()
        side = "left" if ts.time() < OPEN else "right"
        i = int(np.searchsorted(self._ns, self._key(day), side=side))
        if i >= len(self.days) or day < self.days[0]:
            raise ValueError(f"{ts} is outside the session rules ({FIRST} to {LAST})")
        return self.days[i]

    def shift(self, day, k: int) -> pd.Timestamp:
        """The session `k` sessions after (`k` < 0: before) the session `day`."""
        if pd.isna(day):
            return pd.NaT
        i = self.position(day) + k
        if not 0 <= i < len(self.days):
            raise ValueError(f"{k} sessions from {pd.Timestamp(day).date()} is outside the session rules")
        return self.days[i]

    def between(self, first, last) -> pd.DatetimeIndex:
        """Sessions from `first` to `last`, both included."""
        return self.days[(self.days >= pd.Timestamp(first)) & (self.days <= pd.Timestamp(last))]
