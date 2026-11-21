"""Capex rule (plan tasks M4-14.2 and M4-14.5, ADR-0045; resolver rule `resolve_v5`): one capex proposition + first-reported capex
from `processed/fin_periods` (ADR-0044) -> a verdict. Pure functions; `run.resolve_all(..., rule_version="resolve_v5")` calls it.

Same structure as rule v0 (`rule.py`, ADR-0012) and the gross-margin rule (`rule_gm.py`, ADR-0033): scope, target period, realized
quantity on first-reported values read point in time through `xbrl.as_of`, signs, predicate. What differs:
  scope        family `capex`, basis `GAAP` or `unclear`, tier 3, no extractor `unscorable_reason`; a sentence that names a segment or
               division is `segment_metric`; one that names another definition than the cash-flow purchases of PP&E (net capex, net of
               proceeds or allowances, capital or finance leases, software, acquisitions included) is `capex_definition_not_supported`
  quantities   (level, usd) capex_level_usd = capex_first_reported          (yoy, pct) capex_yoy_pct = capex_yoy x 100
               (level, pct), the sentence names revenue or sales: capex_to_revenue_pct = capex / revenue of the period x 100
               comparisons other than level and yoy: comparison_not_supported_v0; other units (yoy + usd too): capex_unit_not_supported
  signs        capex is a positive payment (ADR-0044 item 5). A level written with the cash-flow sign (every number <= 0, one < 0) is
               negated; a one-sided bound or a range across zero written so is capex_sign_ambiguous; a level whose low end is zero
               (`=`, `between`, `>=`) is capex_zero_amount. Growth: rule v0's signs
  predicate    two-sided (ADR-0045 item 6), not rule v0's: a range, or a point widened by its tolerance, is met when realized lies
               inside it; above it is missed as below it is (`above_high` tells the side); `>=` and `<=` stay one-sided. Tolerance,
               `=` only: 5 % of the amount on either side (capex_level_usd), 0.5 point (capex_yoy_pct, capex_to_revenue_pct)
  no outcome   no capex columns in the run: capex_not_in_processed_run; a suspect capex concept: capex_concept_suspect; capex_status
               `unresolvable`: UNRESOLVABLE[capex_reason]; no capex_yoy: base_fact_missing, capex_concept_suspect (prior year) or
               capex_concept_changed; otherwise rule v0's reasons
  point in time resolved_at = the capex value's known date (the later of capex and revenue for capex_to_revenue_pct); a later revenue
               known date of the row moves it, since `as_of` returns a row only once its revenue is public (rows are keyed by revenue)
Output: rule v0's columns plus `target_value` (the period's capex) and `base_value` (the prior year's capex, capex_yoy_pct);
`target_revenue` holds the denominator of capex_to_revenue_pct; `gm_reason` and `base_revenue` stay null.
"""
from __future__ import annotations

import datetime as dt
import math
import re

import pandas as pd

from . import rule
from .rule import EPS, Target, label_of, parse_label, prior_year

RULE_VERSION = "resolve_v5"                   # resolve_v4 (labels_20261120_r6 only): rule v0's one-sided predicate, at b8cd485
POINT_TOL_REL = 0.05                          # ADR-0045 item 6: a point amount is met within 5 % on either side
POINT_TOL_PCT = 0.5                           # a point percentage (growth, capex to revenue): within 0.5 point on either side
FAMILY = "capex"
BASES = ("GAAP", "unclear")                   # as gross margin (ADR-0029 b); `non_GAAP` -> non_gaap_basis
SEGMENT_RX = re.compile(r"\bsegments?\b|\bdivisions?\b", re.I)
DEFINITION_RX = re.compile(                    # ADR-0045 item 1; crude on purpose and visible, as rule_gm's segment hint
    r"\bnet\s+(?:capital|capex|cash\s+capital)"                         # net capital expenditures / spending / budget, net capex
    r"|(?:expenditures?|capex|spending)\s*,?\s+net\b"                   # capital expenditures, net
    r"|\bnet\s+of\b"                                                    # net of proceeds, reimbursements, allowances
    r"|\b(?:capital|finance|financing)\s+leases?\b"                     # financed under capital leases, finance-lease principal
    r"|\bsoftware\b"                                                    # capitalized software: its own cash-flow line at many filers
    r"|\b(?:includ\w*|inclusive\s+of)\s+(?:\w+\s+){0,3}acquisitions?\b",  # capital expenditures, including acquisitions
    re.I)
REVENUE_RX = re.compile(r"\b(?:revenues?|sales)\b", re.I)
LEVELS = ("capex_level_usd", "capex_to_revenue_pct")
QUANTITIES = ("capex_level_usd", "capex_yoy_pct", "capex_to_revenue_pct")
CAPEX_COLUMNS = ("capex_first_reported", "capex_concept", "capex_first_accn", "capex_concept_suspect", "capex_status", "capex_reason",
                 "known_date_capex", "capex_yoy", "known_date_capex_yoy")   # ADR-0044 item 5, as the rule reads them
UNRESOLVABLE = {                               # ADR-0044 item 6 (capex_reason) -> reason
    "no_capex_concept": "capex_no_concept", "negative_value": "capex_negative_value",
    "negative_derived_quarter": "capex_negative_derived_quarter", "concept_changed_within_year": "capex_concept_changed_within_year",
    "ytd_part_missing": "capex_ytd_part_missing",
}
REASONS = ("segment_metric", "capex_definition_not_supported", "capex_unit_not_supported", "capex_sign_ambiguous", "capex_zero_amount",
           "capex_not_in_processed_run", "capex_concept_suspect", *UNRESOLVABLE.values(), "capex_concept_changed")


def has_capex_columns(fin: pd.DataFrame) -> bool:
    """True when `fin` (fin_periods) carries ADR-0044's capex columns (processed runs from proc_20261120_r1 on)."""
    return all(c in fin.columns for c in CAPEX_COLUMNS)


def scope_reason(rec: dict) -> str | None:
    if not rec.get("is_forward_looking"):
        return "not_forward_looking"
    if (rec.get("metric") or {}).get("family") != FAMILY:
        return "out_of_scope_metric"
    if rec["metric"].get("basis") == "non_GAAP":
        return "non_gaap_basis"
    if rec["metric"].get("basis") not in BASES:
        return "basis_unclear"
    if rec.get("resolvability_tier") != 3:
        return "tier_below_3"
    if rec.get("unscorable_reason") is not None:
        return "unscorable_by_extractor"
    span = rec.get("raw_span") or ""
    if SEGMENT_RX.search(span):
        return "segment_metric"
    if DEFINITION_RX.search(span):
        return "capex_definition_not_supported"
    return None


def quantity_reason(rec: dict, target: Target) -> tuple[str | None, str | None]:
    """(quantity, None) or (None, reason)."""
    ctype = (rec.get("comparison") or {}).get("type")
    mag = rec.get("magnitude") or {}
    if ctype not in ("level", "yoy"):              # no first-reported quarter-over-quarter capex in processed/ (ADR-0044)
        return None, "comparison_not_supported_v0"
    need = ("low", "high") if mag.get("op") == "between" else ("value",)
    if mag.get("op") is None or mag.get("source") == "none" or any(mag.get(k) is None for k in need):
        return None, "no_magnitude"
    unit = mag.get("unit")
    if (ctype, unit) == ("level", "usd"):
        q = "capex_level_usd"
    elif (ctype, unit) == ("yoy", "pct"):
        q = "capex_yoy_pct"
    elif (ctype, unit) == ("level", "pct") and REVENUE_RX.search(rec.get("raw_span") or ""):
        q = "capex_to_revenue_pct"
    else:
        return None, "capex_unit_not_supported"
    base = (rec.get("comparison") or {}).get("base_period")
    if ctype == "yoy" and base is not None and base != label_of(prior_year(target)):
        return None, "base_period_not_prior_year"
    return q, None


def signed_bounds(rec: dict, quantity: str) -> tuple[str | None, float | None, float | None, str | None]:
    """(op, low, high, None) on the scale of the realized quantity, or (None, None, None, reason). Growth: rule v0's signs (a decrease
    written as positive numbers is negated, `>=` / `<=` swap). Levels: capex is spent, so a level written with the cash-flow sign (every
    number <= 0, one of them < 0) is negated; with `>=` / `<=` or across zero the intended side is unclear."""
    if quantity not in LEVELS:
        return (*rule.signed_bounds(rec, quantity), None)
    op, lo, hi = rule.signed_bounds(rec, "level")
    if lo < 0 or hi < 0:
        if hi > 0 or op in (">=", "<="):
            return None, None, None, "capex_sign_ambiguous"
        lo, hi = -hi, -lo
    if op in ("=", "between", ">=") and lo <= 0:
        return None, None, None, "capex_zero_amount"    # capex is never negative: realized >= 0 cannot fail
    return op, lo, hi, None


def point_tolerance(op: str, quantity: str, value: float) -> float:
    """Allowance of a point claim (`=`) on either side; 0 for ranges and one-sided claims (ADR-0045 item 6)."""
    if op != "=":
        return 0.0
    return POINT_TOL_PCT if quantity.endswith("_pct") else POINT_TOL_REL * abs(value)


def predicate(op: str, low: float, high: float, realized: float, tol: float = 0.0) -> dict:
    """ADR-0045 item 6: a range (`between`) or a point (`=`, `low == high`, widened by `tol`) is met when realized lies inside it, so a
    capex above the plan misses like one below it; `>=` and `<=` are one-sided. `within_range` and `above_high` as in rule v0."""
    low, high = low - tol, high + tol
    within = low - EPS <= realized <= high + EPS
    if op in ("between", "="):
        ok = within
    elif op == ">=":
        ok = realized >= low - EPS
    elif op == "<=":
        ok = realized <= high + EPS
    else:
        raise ValueError(f"unknown op {op!r}")
    return {"verdict": "fulfilled" if ok else "not_fulfilled", "within_range": bool(within), "above_high": bool(realized > high + EPS)}


def _known(row: pd.Series, col: str) -> dt.date | None:
    d = row.get(col)
    return None if d is None or pd.isna(d) else d


def _prior(fin: pd.DataFrame, cik: str, target: Target) -> pd.Series | None:
    rows = rule._rows(fin, cik, prior_year(target))
    rows = rows[rows.period_status == "ok"]
    return rows.iloc[0] if len(rows) == 1 else None


def _no_yoy_reason(fin: pd.DataFrame, cik: str, target: Target, row: pd.Series) -> str:
    """Why `capex_yoy` is null on a resolved target row (ADR-0044 item 5: no prior-year value, a suspect year, another concept)."""
    b = _prior(fin, cik, target)
    if b is None:
        return "base_fact_missing"
    if bool(b.capex_concept_suspect):
        return "capex_concept_suspect"
    if b.capex_status != "resolved" or pd.isna(b.capex_first_reported) or not b.capex_first_reported:
        return "base_fact_missing"
    if b.capex_concept != row.capex_concept:
        return "capex_concept_changed"
    return "base_fact_missing"


def resolve_capex(rec: dict, fin: pd.DataFrame, fye_month: dict[str, int], last_known: dict[str, dt.date],
                  stopped: frozenset[str] = frozenset()) -> dict:
    """Resolve one capex record (ADR-0045). Arguments as `rule.resolve_one`."""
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
        "target_value": None, "base_value": None, "gm_reason": None,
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
    op, lo, hi, r = signed_bounds(rec, quantity)
    if r is not None:
        return stop(r)
    out.update(quantity=quantity, guided_low=lo, guided_high=hi)
    if not has_capex_columns(fin):
        return stop("capex_not_in_processed_run")        # a processed run built before ADR-0044
    cik = rec["cik"]
    if cik not in fye_month:
        return stop("company_unknown")

    rows = rule._rows(fin, cik, target)
    if rows.empty:
        after_data = cik not in last_known or rule.expected_period_end(target, fye_month[cik]) > last_known[cik]
        if after_data and cik in stopped:
            return stop("company_stopped_reporting")
        return stop("not_yet_reported" if after_data else "fact_missing")
    if len(rows) > 1 or (rows.period_status != "ok").any():
        return stop("target_period_ambiguous")
    row = rows.iloc[0]
    out.update(period_type=row.period_type, period_start=row.period_start, period_end=row.period_end, derived=bool(row.derived))
    if bool(row.revenue_concept_suspect):
        return stop("revenue_concept_suspect")       # as_of never returns the period (D7), so its capex cannot be read either
    if row.period_end <= t0:
        return stop("target_period_ended_before_t0")
    if bool(row.capex_concept_suspect):
        return stop("capex_concept_suspect")         # ADR-0044 item 2; as_of blanks its capex fields
    if row.capex_status != "resolved" or pd.isna(row.capex_first_reported):
        if row.capex_reason not in UNRESOLVABLE:
            raise ValueError(f"{rec['proposition_id']}: capex_reason {row.capex_reason!r} is not one of ADR-0044's")
        return stop(UNRESOLVABLE[row.capex_reason])

    if quantity == "capex_yoy_pct":
        own = _known(row, "known_date_capex_yoy")
        if own is None:
            return stop(_no_yoy_reason(fin, cik, target, row))
    elif quantity == "capex_to_revenue_pct":
        if not row.revenue_first_reported > 0:
            return stop("base_fact_missing")         # no positive revenue to divide by
        own = max(_known(row, "known_date_capex"), _known(row, "known_date_revenue"))
    else:
        own = _known(row, "known_date_capex")
    if own <= t0:
        return stop("outcome_known_at_t0")
    at = max(own, _known(row, "known_date_revenue"))   # as_of returns a row once its revenue is public
    pit = rule._pit_row(fin, cik, row, at)
    assert pit is not None, f"{rec['proposition_id']}: as_of({at}) lost the target row"

    capex = float(pit.capex_first_reported)
    if quantity == "capex_level_usd":
        realized = capex
    elif quantity == "capex_yoy_pct":
        realized = float(pit.capex_yoy) * 100
        b = _prior(fin, cik, target)
        bp = None if b is None else rule._pit_row(fin, cik, b, at)
        if bp is not None and not pd.isna(bp.capex_first_reported):
            out.update(base_value=float(bp.capex_first_reported), base_fact_accession=bp.capex_first_accn)
    else:
        rev = float(pit.revenue_first_reported)
        realized = capex / rev * 100
        out.update(target_revenue=rev, base_fact_accession=pit.revenue_first_accn)
    assert not math.isnan(realized), f"{rec['proposition_id']}: realized is NaN at {at}"

    out.update(realized=realized, target_value=capex, fact_accession=pit.capex_first_accn, resolved_at=at)
    tol = point_tolerance(op, quantity, lo)
    out.update(tolerance=tol, **predicate(op, lo, hi, realized, tol))
    return out
