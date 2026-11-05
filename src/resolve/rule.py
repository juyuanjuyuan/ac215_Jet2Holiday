"""Resolution rule v0 (M2-06.1, ADR-0012): one schema-v0 revenue proposition + first-reported XBRL revenue -> a verdict.

Pure functions; `run.py` does the I/O. The rule in short (the full text is in `src/resolve/README.md`):

1. Scope. Only `metric.family == revenue`, `basis == GAAP`, `resolvability_tier == 3`, `unscorable_reason is None`,
   `is_forward_looking` records are scored. Every other record gets `indeterminate` with the reason it was not scored.
2. Target period. `target_period.label` (`FY2021`, `FY2021Q3`) is looked up in `fin_periods` by fiscal labels
   (`fiscal_year`, `fiscal_quarter`, `period_type`), so Q4 is the derived FY - 9M YTD row. Half years are not mapped in v0.
3. Realized quantity, all on first-reported values:
   level + usd -> revenue of the target period; yoy + pct -> `revenue_yoy` x 100; qoq / sequential + pct (quarters) ->
   `revenue_qoq` x 100; yoy + usd -> revenue minus the prior year's revenue.
4. Point in time. `resolved_at` is the date the realized quantity first became public (its `known_date_*`). The row is
   re-read through `src.process.xbrl.as_of(fin, cik, resolved_at)`, which can only return numbers public on that date and
   never returns `*_latest` / `restated_flag`. The claim must be made before the outcome: the target period ends after
   `t0_date`, and `resolved_at > t0_date`.
5. Predicate on signed bounds (a stated decline becomes a negative growth rate): `between` -> fulfilled iff realized >= low;
   `=` -> realized >= value - tolerance (1 % of the amount for dollars, 0.5 point for growth rates); `>=` -> realized >= value;
   `<=` -> realized <= value. `within_range` / `above_high` are diagnostics.
6. `withdrawn` is not detected in v0: no row gets it, and `withdrawal_checked` is False on every row.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from dataclasses import dataclass

import pandas as pd

from src.process import fiscal, xbrl

RULE_VERSION = "resolve_v0"
EPS = 1e-9  # comparisons of a computed growth rate with a stated one: absorb float noise only (5.000000000000004 vs 5)
POINT_TOL_REL = 0.01  # point guidance in dollars ("approximately $5.6 billion"): met within 1 % below the stated amount
POINT_TOL_PCT = 0.5   # point guidance as a growth rate ("about 8.5%"): met within 0.5 percentage point below

VERDICTS = ("fulfilled", "not_fulfilled", "withdrawn", "indeterminate")
# reasons for `indeterminate`, in the order they are checked
REASONS = (
    "not_forward_looking", "out_of_scope_metric", "non_gaap_basis", "basis_unclear", "tier_below_3", "unscorable_by_extractor",
    "no_target_period", "half_year_not_mapped_v0", "comparison_not_supported_v0", "unit_not_supported_v0", "no_magnitude",
    "base_period_not_prior_year", "company_unknown", "company_stopped_reporting", "not_yet_reported", "fact_missing", "target_period_ambiguous",
    "revenue_concept_suspect", "target_period_ended_before_t0", "base_fact_missing", "outcome_known_at_t0",
)
LABEL = re.compile(r"^FY(\d{4})(?:(Q)([1-4])|(H)([12]))?$")


@dataclass(frozen=True)
class Target:
    fiscal_year: int
    period_type: str            # "FY" or "Q" (half years are rejected before this is built)
    fiscal_quarter: int | None  # 1-4 for "Q", None for "FY"


def parse_label(label: str | None) -> tuple[str, Target | None]:
    """('ok', Target) | ('no_target_period', None) | ('half_year_not_mapped_v0', None)."""
    m = LABEL.match(label or "")
    if not m:
        return "no_target_period", None
    if m.group(4):
        return "half_year_not_mapped_v0", None
    if m.group(2):
        return "ok", Target(int(m.group(1)), "Q", int(m.group(3)))
    return "ok", Target(int(m.group(1)), "FY", None)


def label_of(t: Target) -> str:
    return f"FY{t.fiscal_year}" + (f"Q{t.fiscal_quarter}" if t.period_type == "Q" else "")


def prior_year(t: Target) -> Target:
    return Target(t.fiscal_year - 1, t.period_type, t.fiscal_quarter)


def base_of(t: Target, quantity: str) -> Target:
    """The comparison period: the same period a year earlier, or the preceding quarter (Q1 -> Q4 of the year before)."""
    if quantity == "qoq_pct":
        return Target(t.fiscal_year, "Q", t.fiscal_quarter - 1) if t.fiscal_quarter > 1 else Target(t.fiscal_year - 1, "Q", 4)
    return prior_year(t)


def expected_period_end(t: Target, fye_m: int) -> dt.date:
    """Nominal month end of a fiscal period (52/53-week filers end a few days off it); used only to tell
    'not reported yet' from 'missing'."""
    y, m = fiscal.add_months(t.fiscal_year, fye_m, -3 * (4 - (t.fiscal_quarter or 4)))
    return fiscal.month_end(y, m)


def scope_reason(rec: dict) -> str | None:
    """Why a record is not scored by v0, or None if it is in scope."""
    if not rec.get("is_forward_looking"):
        return "not_forward_looking"
    if (rec.get("metric") or {}).get("family") != "revenue":
        return "out_of_scope_metric"
    basis = rec["metric"].get("basis")
    if basis == "non_GAAP":
        return "non_gaap_basis"
    if basis != "GAAP":
        return "basis_unclear"
    if rec.get("resolvability_tier") != 3:
        return "tier_below_3"
    if rec.get("unscorable_reason") is not None:
        return "unscorable_by_extractor"
    return None


QUANTITY = {  # (comparison.type, magnitude.unit) -> realized quantity
    ("level", "usd"): "level",
    ("yoy", "pct"): "yoy_pct",
    ("yoy", "usd"): "yoy_usd",
    ("qoq", "pct"): "qoq_pct",
    ("sequential", "pct"): "qoq_pct",
}


def quantity_reason(rec: dict, target: Target) -> tuple[str | None, str | None]:
    """(quantity, None) or (None, reason)."""
    ctype = (rec.get("comparison") or {}).get("type")
    mag = rec.get("magnitude") or {}
    if ctype not in ("level", "yoy", "qoq", "sequential"):
        return None, "comparison_not_supported_v0"
    if ctype in ("qoq", "sequential") and target.period_type != "Q":
        return None, "comparison_not_supported_v0"
    need = ("low", "high") if mag.get("op") == "between" else ("value",)
    if mag.get("op") is None or mag.get("source") == "none" or any(mag.get(k) is None for k in need):
        return None, "no_magnitude"
    q = QUANTITY.get((ctype, mag.get("unit")))
    if q is None:
        return None, "unit_not_supported_v0"
    base = (rec.get("comparison") or {}).get("base_period")
    if q.startswith("yoy") and base is not None and base != label_of(prior_year(target)):
        return None, "base_period_not_prior_year"
    return q, None


def signed_bounds(rec: dict, quantity: str) -> tuple[str, float | None, float | None]:
    """(op, low, high) of the guidance on the scale of the realized quantity.

    Growth claims (`*_pct`, `yoy_usd`) written as positive numbers with direction `decrease` ("down 2% to 3%") are negated:
    the bounds become -3 .. -2 and `>=` / `<=` swap. Levels and already negative numbers are taken as written.
    Percent stays in percent (5% -> 5), matching the realized growth x 100."""
    mag = rec["magnitude"]
    op, v, lo, hi = mag["op"], mag.get("value"), mag.get("low"), mag.get("high")
    if op == "between":
        lo, hi = (min(lo, hi), max(lo, hi))
    flip = quantity != "level" and rec.get("direction") == "decrease" and all(x is None or x >= 0 for x in (v, lo, hi))
    if flip:
        if op == "between":
            lo, hi = -hi, -lo
        else:
            v = -v
            op = {">=": "<=", "<=": ">="}.get(op, op)
    if op == "between":
        return op, float(lo), float(hi)
    return op, float(v), float(v)


def point_tolerance(op: str, quantity: str, value: float) -> float:
    """Rounding allowance of a point claim (`=`); 0 for ranges and one-sided claims."""
    if op != "=":
        return 0.0
    return POINT_TOL_PCT if quantity.endswith("_pct") else POINT_TOL_REL * abs(value)


def predicate(op: str, low: float, high: float, realized: float, tol: float = 0.0) -> dict:
    """Verdict and diagnostics for realized vs the signed guidance (`low == high == value` for single-number ops).
    `tol` widens a point claim to value +- tol."""
    low, high = low - tol, high + tol
    if op == "between" or op == "=":
        ok = realized >= low - EPS
    elif op == ">=":
        ok = realized >= low - EPS
    elif op == "<=":
        ok = realized <= high + EPS
    else:
        raise ValueError(f"unknown op {op!r}")
    return {
        "verdict": "fulfilled" if ok else "not_fulfilled",
        "within_range": bool(low - EPS <= realized <= high + EPS),
        "above_high": bool(realized > high + EPS),
    }


def _rows(fin: pd.DataFrame, cik: str, t: Target) -> pd.DataFrame:
    g = fin[(fin.cik == cik) & (fin.period_type == t.period_type) & (fin.fiscal_year == t.fiscal_year)]
    if t.period_type == "Q":
        g = g[g.fiscal_quarter == t.fiscal_quarter]
    return g


def _known(fin_row: pd.Series, quantity: str) -> dt.date | None:
    col = {"level": "known_date_revenue", "yoy_pct": "known_date_yoy", "yoy_usd": "known_date_yoy", "qoq_pct": "known_date_qoq"}[quantity]
    d = fin_row[col]
    return None if d is None or pd.isna(d) else d


def _pit_row(fin: pd.DataFrame, cik: str, row: pd.Series, at: dt.date) -> pd.Series | None:
    """The same period read through xbrl.as_of on `at`: only numbers public on that date."""
    g = xbrl.as_of(fin, cik, at, period_types=(row.period_type,))
    g = g[(g.period_start == row.period_start) & (g.period_end == row.period_end)]
    return g.iloc[0] if len(g) == 1 else None


def resolve_one(rec: dict, fin: pd.DataFrame, fye_month: dict[str, int], last_known: dict[str, dt.date],
                stopped: frozenset[str] = frozenset()) -> dict:
    """Resolve one record. `fin` is fin_periods without the *_latest columns; `fye_month`, `last_known` (latest
    revenue_first_filed_date per CIK, the data cutoff of the processed run) and `stopped` (CIKs that stopped SEC
    reporting, e.g. after an acquisition) are per-CIK lookups."""
    src = rec.get("source") or {}
    t0 = dt.date.fromisoformat(src["t0_date"])
    mag = rec.get("magnitude") or {}
    out = {
        "proposition_id": rec["proposition_id"], "cik": rec["cik"], "accession": src.get("accession"), "doc_type": src.get("doc_type"),
        "t0_date": t0, "target_label": (rec.get("target_period") or {}).get("label"),
        "comparison_type": (rec.get("comparison") or {}).get("type"), "unit": mag.get("unit"), "op": mag.get("op"),
        "magnitude_source": mag.get("source"), "conditionality": rec.get("conditionality"),
        "verdict": "indeterminate", "reason": None, "quantity": None, "guided_low": None, "guided_high": None,
        "tolerance": None, "realized": None, "target_revenue": None, "base_revenue": None, "within_range": None, "above_high": None,
        "period_type": None, "period_start": None, "period_end": None, "derived": None,
        "fact_accession": None, "base_fact_accession": None, "resolved_at": None, "withdrawal_checked": False,
    }

    def stop(reason: str) -> dict:
        out["reason"] = reason
        return out

    if (r := scope_reason(rec)) is not None:
        return stop(r)
    status, target = parse_label(out["target_label"])
    if target is None:
        return stop(status)
    quantity, r = quantity_reason(rec, target)
    if quantity is None:
        return stop(r)
    op, lo, hi = signed_bounds(rec, quantity)
    out.update(quantity=quantity, guided_low=lo, guided_high=hi)
    cik = rec["cik"]
    if cik not in fye_month:
        return stop("company_unknown")

    rows = _rows(fin, cik, target)
    if rows.empty:
        after_data = cik not in last_known or expected_period_end(target, fye_month[cik]) > last_known[cik]
        if after_data and cik in stopped:
            return stop("company_stopped_reporting")  # acquired / went private: the outcome will never be filed
        return stop("not_yet_reported" if after_data else "fact_missing")
    if len(rows) > 1 or (rows.period_status != "ok").any():
        return stop("target_period_ambiguous")
    row = rows.iloc[0]
    out.update(period_type=row.period_type, period_start=row.period_start, period_end=row.period_end, derived=bool(row.derived))
    if bool(row.revenue_concept_suspect):
        return stop("revenue_concept_suspect")  # D7: the literal revenue rule picked a partial concept; never returned by as_of
    if row.period_end <= t0:
        return stop("target_period_ended_before_t0")

    at = _known(row, quantity)
    if at is None:
        return stop("base_fact_missing")  # yoy / qoq not computable: the comparison period is missing or ambiguous
    if at <= t0:
        return stop("outcome_known_at_t0")
    pit = _pit_row(fin, cik, row, at)
    assert pit is not None, f"{rec['proposition_id']}: as_of({at}) lost the target row"

    target_rev = float(pit.revenue_first_reported)
    if quantity == "level":
        realized = target_rev
    else:
        base_rows = _rows(fin, cik, base_of(target, quantity))
        base_rows = base_rows[base_rows.period_status == "ok"]  # a known yoy / qoq date means process found exactly this row
        if bool(base_rows.iloc[0].revenue_concept_suspect):
            return stop("revenue_concept_suspect")  # the comparison period's revenue is suspect too; as_of never returns it
        base = _pit_row(fin, cik, base_rows.iloc[0], at)
        assert base is not None, f"{rec['proposition_id']}: as_of({at}) lost the base row"
        out.update(base_revenue=float(base.revenue_first_reported), base_fact_accession=base.revenue_first_accn)
        if quantity == "yoy_usd":
            realized = target_rev - out["base_revenue"]
        else:  # the stored rate, the same number process computed from the two first-reported values
            realized = float(pit.revenue_yoy if quantity == "yoy_pct" else pit.revenue_qoq) * 100
    assert not math.isnan(realized), f"{rec['proposition_id']}: realized is NaN at {at}"

    out.update(realized=realized, target_revenue=target_rev, fact_accession=pit.revenue_first_accn, resolved_at=at)
    tol = point_tolerance(op, quantity, lo)
    out.update(tolerance=tol, **predicate(op, lo, hi, realized, tol))
    return out
