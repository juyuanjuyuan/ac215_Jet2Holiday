"""Fiscal calendar helpers: fiscal year / quarter from a period-end date and the company's fiscal year end.

The EDGAR `fiscalYearEnd` is MMDD of the *nominal* year end. 52/53-week filers end on the Saturday nearest
the month end, so a nominal date can sit a few days into the next month (ROST 0201 = Saturday nearest
Jan 31; ILMN 0103 = Sunday nearest Dec 31). `fye_month` therefore maps the nominal date to its nearest
month end. Fiscal year is labelled by the calendar year in which the fiscal year ENDS (one rule for all
companies); `fy_end` is returned alongside so the label is never ambiguous.

Do not use companyfacts `fy`/`fp` for this: they label the filing, not the period (task A4).
"""
from __future__ import annotations

import calendar
import datetime as dt


def month_end(y: int, m: int) -> dt.date:
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def add_months(y: int, m: int, n: int) -> tuple[int, int]:
    t = y * 12 + (m - 1) + n
    return t // 12, t % 12 + 1


def fye_month(fye_mmdd: str) -> int:
    """'0926' -> 9, '0201' -> 1, '0103' -> 12, '1227' -> 12 (nearest month end of the nominal date)."""
    m, d = int(fye_mmdd[:2]), int(fye_mmdd[2:])
    if d <= 7:
        return 12 if m == 1 else m - 1
    return m


def nearest_month_end(d: dt.date) -> tuple[dt.date, int]:
    """Month end closest to `d` and the distance in days."""
    cands = [month_end(d.year, d.month)]
    py, pm = add_months(d.year, d.month, -1)
    cands.append(month_end(py, pm))
    ny, nm = add_months(d.year, d.month, 1)
    cands.append(month_end(ny, nm))
    best = min(cands, key=lambda c: abs((c - d).days))
    return best, abs((best - d).days)


def fiscal_period(period_end: dt.date, fye_m: int, tol: float = 0.3, near_days: int = 10) -> dict | None:
    """Fiscal year / quarter of the period ending on `period_end`, from its distance to the fiscal year end.

    A date within `near_days` of a year-end reference (the month end of `fye_m`) is Q4 of the fiscal year ending
    there. Otherwise the quarter is the number of 91.3-day quarters since the previous year-end reference,
    accepted only if within `tol` quarters of a whole number (13/13/13/13-week years drift by days, COST's
    12/12/12/16-week quarters by about a month). Anything else (FYE change, stub period) -> None = ambiguous.
    """
    refs = sorted(month_end(y, fye_m) for y in range(period_end.year - 1, period_end.year + 2))
    for r in refs:
        if abs((period_end - r).days) <= near_days:
            return {"fiscal_year": r.year, "fiscal_quarter": 4, "fy_end": r}
    prevs = [r for r in refs if r < period_end]
    nexts = [r for r in refs if r > period_end]
    if not prevs or not nexts:
        return None
    qf = (period_end - prevs[-1]).days / 91.3125
    q = round(qf)
    if q not in (1, 2, 3) or abs(qf - q) > tol:
        return None
    return {"fiscal_year": nexts[0].year, "fiscal_quarter": q, "fy_end": nexts[0]}


def last_quarter_end_before(d: dt.date, fye_m: int) -> dt.date:
    """Latest fiscal quarter-end month end strictly before `d` (fallback to date the period an 8-K covers)."""
    y, m = d.year, d.month
    for back in range(0, 15):
        yy, mm = add_months(y, m, -back)
        if (mm - fye_m) % 3 == 0 and month_end(yy, mm) < d:
            return month_end(yy, mm)
    raise AssertionError("unreachable")
