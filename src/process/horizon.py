"""B3 horizon: heuristic baseline for "when" a forward-looking statement is about. NOT ground truth.

horizon_kind
  explicit  a dated period: "third quarter of fiscal 2018", "Q3'18", "second half of 2019", "full year 2018",
            "by December 31, 2019"
  relative  anchored to the filing: "next quarter", "remainder of the year", "over the next twelve months"
  vague     "going forward", "long-term", "in the future"
  none      nothing found (or only a period that has already ended)
horizon_quarters_heuristic = whole fiscal quarters from the END of the reference period to the END of the
horizon; null when it cannot be computed. The reference period is the filing's own period for a 10-K/10-Q
(report_date) and the quarter being reported for an 8-K. Fiscal years are the company's (EDGAR fiscalYearEnd,
`fye_m`); "calendar" in the text switches to December. Retrospective mentions are not filtered out here; they
only matter for sentences that already carry a forward-looking cue.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from . import lex
from .fiscal import add_months, month_end

_QW = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4}
_MON = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
_MONRX = "(?:" + "|".join(_MON) + ")"

_YR = r"(20\d\d)"
_Q_WORD = re.compile(rf"\b(?:the\s+)?(first|second|third|fourth|1st|2nd|3rd|4th)[- ]quarter(?:\s+of)?(?:\s+(fiscal|calendar))?(?:\s+year)?(?:\s*,?\s*{_YR})?")
_Q_CODE = re.compile(r"\b([1-4])q\s?'?(20\d\d|\d\d)\b|\bq([1-4])(?:\s*(?:of\s+)?(?:(?:fy|fiscal|cy)\s?'?(20\d\d|\d\d)|'(\d\d)|(20\d\d)))?\b")
_HALF_WORD = re.compile(rf"\b(?:the\s+)?(first|second)\s+half(?:\s+of)?(?:\s+(fiscal|calendar))?(?:\s+year)?(?:\s*,?\s*{_YR})?")
_HALF_CODE = re.compile(r"\bh([12])(?:\s*(?:fy|fiscal)?\s*'?(20\d\d|\d\d))?\b")
_FULL_YEAR = re.compile(
    rf"\b(?:full[- ]year|fiscal(?:\s+year)?|calendar(?:\s+year)?|for\s+the\s+(?:fiscal\s+)?year(?:\s+ending)?|year\s+ending)\s*(?:ending\s+)?"
    rf"(?:{_MONRX}\s+\d{{1,2}},?\s+)?{_YR}\b"
)
_IN_YEAR = re.compile(rf"\b(?:in|during|for|by|through|throughout)\s+(?:the\s+end\s+of\s+)?(fiscal\s+|calendar\s+)?{_YR}\b")
_DATE = re.compile(rf"\b(?:by|before|until|through|in|during)\s+(?:the\s+end\s+of\s+)?({_MONRX})(?:\s+\d{{1,2}})?,?\s+{_YR}\b")


@dataclass
class Horizon:
    kind: str = "none"  # explicit | relative | vague | none
    cue: tuple[int, int] | None = None  # span in the matched string
    quarters: int | None = None


def _fy_end(label: int, fye_m: int, start_year: bool) -> dt.date:
    return month_end(label + 1 if start_year else label, fye_m)


def _quarters(ref_end: dt.date | None, end: dt.date) -> int | None:
    if ref_end is None:
        return None
    return round((end - ref_end).days / 91.3125)


def _months_between(a: dt.date, b: dt.date) -> int:
    return (b.year * 12 + b.month) - (a.year * 12 + a.month)


def _next_fy_end(ref_end: dt.date, fye_m: int) -> dt.date:
    """First fiscal year end strictly after the reference period end."""
    y = ref_end.year
    for yy in (y, y + 1, y + 2):
        d = month_end(yy, fye_m)
        if d > ref_end + dt.timedelta(days=10):
            return d
    raise AssertionError


def _yy(v: str | None) -> int | None:
    if not v:
        return None
    n = int(v)
    return 2000 + n if n < 100 else n


def _explicit(s: str, ref_end, fye_m, start_year) -> Horizon | None:
    """First (leftmost) dated horizon that ends after the reference period."""
    fm = fye_m or 12
    cands: list[tuple[int, int, dt.date | None]] = []  # (start, end, horizon end date or None if year missing)

    def _year_missing_quarter(q: int, calendar: bool) -> dt.date | None:
        """Next occurrence of fiscal quarter q after ref_end."""
        if ref_end is None:
            return None
        for add in range(0, 8):
            ay, am = add_months(ref_end.year, ref_end.month, 3 * add)
            e = month_end(ay, am)
            qq = (((am - (12 if calendar else fm)) % 12) // 3) or 4
            if e > ref_end + dt.timedelta(days=10) and qq == q and (am - (12 if calendar else fm)) % 3 == 0:
                return e
        return None

    for m in _Q_WORD.finditer(s):
        q, cal, yr = _QW[m.group(1)], m.group(2) == "calendar", m.group(3)
        if yr:
            if cal or fm == 12:
                end = month_end(int(yr), 3 * q)
            else:
                fe = _fy_end(int(yr), fm, start_year)
                ay, am = add_months(fe.year, fe.month, -3 * (4 - q))
                end = month_end(ay, am)
        else:
            end = _year_missing_quarter(q, cal)
        cands.append((m.start(), m.end(), end))
    for m in _Q_CODE.finditer(s):
        q = int(m.group(1) or m.group(3))
        yr = _yy(m.group(2) or m.group(4) or m.group(5) or m.group(6))
        if yr:
            if fm == 12:
                end = month_end(yr, 3 * q)
            else:
                fe = _fy_end(yr, fm, start_year)
                ay, am = add_months(fe.year, fe.month, -3 * (4 - q))
                end = month_end(ay, am)
        else:
            end = _year_missing_quarter(q, False)
        cands.append((m.start(), m.end(), end))
    for m in _HALF_WORD.finditer(s):
        h, cal, yr = 1 if m.group(1) == "first" else 2, m.group(2) == "calendar", m.group(3)
        if yr:
            fe = month_end(int(yr), 12) if cal else _fy_end(int(yr), fm, start_year)
            end = fe if h == 2 else month_end(*add_months(fe.year, fe.month, -6))
        else:
            end = None
            if ref_end is not None:
                fe = _next_fy_end(ref_end, 12 if cal else fm)
                end = fe if h == 2 else month_end(*add_months(fe.year, fe.month, -6))
                if end <= ref_end + dt.timedelta(days=10):
                    end = month_end(*add_months(end.year, end.month, 12))
        cands.append((m.start(), m.end(), end))
    for m in _HALF_CODE.finditer(s):
        h, yr = int(m.group(1)), _yy(m.group(2))
        if yr:
            fe = _fy_end(yr, fm, start_year)
            end = fe if h == 2 else month_end(*add_months(fe.year, fe.month, -6))
            cands.append((m.start(), m.end(), end))
    for m in _FULL_YEAR.finditer(s):
        cands.append((m.start(), m.end(), _fy_end(int(m.group(1)), fm, start_year)))
    for m in _IN_YEAR.finditer(s):
        cal = (m.group(1) or "").strip() == "calendar"
        yr = int(m.group(2))
        cands.append((m.start(), m.end(), month_end(yr, 12) if cal else _fy_end(yr, fm, start_year)))
    for m in _DATE.finditer(s):
        cands.append((m.start(), m.end(), month_end(int(m.group(2)), _MON[m.group(1)])))
    # drop anchors nested inside a longer one: "fiscal 2023" inside "the third quarter of fiscal 2023"
    kept: list[tuple[int, int, dt.date | None]] = []
    for c in sorted(cands, key=lambda c: (-(c[1] - c[0]), c[0])):
        if not any(k[0] <= c[0] and c[1] <= k[1] for k in kept):
            kept.append(c)
    for st, en, end in sorted(kept, key=lambda c: (c[0], c[1])):
        if end is None:  # quarter/half without a computable end: still an explicit named period
            if ref_end is None:
                return Horizon("explicit", (st, en), None)
            continue
        q = _quarters(ref_end, end)
        if q is None:
            return Horizon("explicit", (st, en), None)
        if q >= 1:
            return Horizon("explicit", (st, en), q)
    return None


def parse_horizon(s: str, ref_end: dt.date | None, fye_m: int | None, start_year: bool = False) -> Horizon:
    """`s` is lex.match_text(sentence)."""
    h = _explicit(s, ref_end, fye_m, start_year)
    if h:
        return h
    cfg = lex.horizon_cfg()
    fm = fye_m or 12
    best: tuple[int, int, int | None] | None = None
    for _name, (rx, fixed) in cfg["relative"].items():
        m = rx.search(s)
        if not m:
            continue
        q: int | None = fixed
        if fixed is None and ref_end is not None and _name != "current_quarter":
            fe = _next_fy_end(ref_end, fm)
            q = _months_between(ref_end, fe) // 3
            if _name == "next_year":
                q += 4
        if best is None or m.start() < best[0]:
            best = (m.start(), m.end(), q)
    if best:
        return Horizon("relative", (best[0], best[1]), best[2])
    m = cfg["vague"].search(s)
    if m:
        return Horizon("vague", (m.start(), m.end()), None)
    return Horizon("none", None, None)
