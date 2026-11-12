"""Gross-margin rule (resolver v1, plan task M3-01.4, ADR-0033): one gross-margin proposition + first-reported gross margin / gross
profit from `processed/fin_periods` -> a verdict. Pure functions; `run.resolve_all(..., rule_version="resolve_v1")` calls it.

Same structure as rule v0 (`rule.py`, ADR-0012): scope, target period, realized quantity on first-reported values read point in
time through `xbrl.as_of`, signs, predicate. What differs:
  scope        family `gross_margin`, basis `GAAP` or `unclear` (ADR-0029 b), tier 3, no extractor `unscorable_reason`; a sentence
               that names a segment, division, or a product / services / hardware / software margin is `segment_metric`
  quantities   (level, pct) gm_level_pct = gross_margin x 100        (yoy, bps) gm_yoy_bps = gm_yoy_delta x 10,000
               (qoq|sequential, bps, quarters) gm_qoq_bps            (level, usd) gp_level_usd = gp_first_reported
               (yoy, pct) on a gross-profit sentence: gp_yoy_pct = (gross profit / prior-year gross profit - 1) x 100
               anything else: unit_not_supported_v1
  tolerance    `=` only: 0.5 point on margin levels, 50 bps on margin changes, 1 % on gross-profit dollars, 0.5 point on its growth
  no outcome   gm_status `unresolvable` -> gm_unresolvable (the row keeps `gm_reason`); a suspect revenue (the denominator) ->
               revenue_concept_suspect; otherwise rule v0's reasons
Output: rule v0's columns (`target_revenue` / `base_revenue` stay null) plus `target_value`, `base_value` and `gm_reason`.
"""
from __future__ import annotations

import datetime as dt
import math
import re

import pandas as pd

from . import rule
from .rule import Target, base_of, label_of, parse_label, predicate, prior_year

RULE_VERSION = "resolve_v1"
FAMILY = "gross_margin"
SEGMENT_RX = re.compile(r"\bsegments?\b|\bdivisions?\b|\b(?:product|products|services?|hardware|software)\s+gross\s+(?:margin|profit)",
                        re.I)
GROSS_PROFIT_RX = re.compile(r"gross\s+profit", re.I)
MARGIN_RX = re.compile(r"margin", re.I)
LEVELS = ("gm_level_pct", "gp_level_usd")
REASONS = ("segment_metric", "unit_not_supported_v1", "gm_unresolvable")
EXTRA_COLUMNS = ("target_value", "base_value", "gm_reason")
KNOWN = {"gm_level_pct": "known_date_gm", "gp_level_usd": "known_date_gm", "gm_yoy_bps": "known_date_gm_yoy",
         "gm_qoq_bps": "known_date_gm_qoq"}


def scope_reason(rec: dict) -> str | None:
    if not rec.get("is_forward_looking"):
        return "not_forward_looking"
    if (rec.get("metric") or {}).get("family") != FAMILY:
        return "out_of_scope_metric"
    if rec["metric"].get("basis") == "non_GAAP":
        return "non_gaap_basis"
    if rec["metric"].get("basis") not in ("GAAP", "unclear"):
        return "basis_unclear"
    if rec.get("resolvability_tier") != 3:
        return "tier_below_3"
    if rec.get("unscorable_reason") is not None:
        return "unscorable_by_extractor"
    if SEGMENT_RX.search(rec.get("raw_span") or ""):
        return "segment_metric"
    return None


def quantity_reason(rec: dict, target: Target) -> tuple[str | None, str | None]:
    ctype = (rec.get("comparison") or {}).get("type")
    mag = rec.get("magnitude") or {}
    unit = mag.get("unit")
    if ctype not in ("level", "yoy", "qoq", "sequential"):
        return None, "comparison_not_supported_v0"
    if ctype in ("qoq", "sequential") and target.period_type != "Q":
        return None, "comparison_not_supported_v0"
    need = ("low", "high") if mag.get("op") == "between" else ("value",)
    if mag.get("op") is None or mag.get("source") == "none" or any(mag.get(k) is None for k in need):
        return None, "no_magnitude"
    span = rec.get("raw_span") or ""
    if (ctype, unit) == ("level", "pct"):
        q = "gm_level_pct"
    elif (ctype, unit) == ("yoy", "bps"):
        q = "gm_yoy_bps"
    elif ctype in ("qoq", "sequential") and unit == "bps":
        q = "gm_qoq_bps"
    elif (ctype, unit) == ("level", "usd"):
        q = "gp_level_usd"
    elif (ctype, unit) == ("yoy", "pct") and GROSS_PROFIT_RX.search(span) and not MARGIN_RX.search(span):
        q = "gp_yoy_pct"
    else:
        return None, "unit_not_supported_v1"
    base = (rec.get("comparison") or {}).get("base_period")
    if ctype == "yoy" and base is not None and base != label_of(prior_year(target)):
        return None, "base_period_not_prior_year"
    return q, None


def signed_bounds(rec: dict, quantity: str):
    """Rule v0's signs: levels as written; changes and growth stated with direction `decrease` are negated."""
    return rule.signed_bounds(rec, "level" if quantity in LEVELS else quantity)


def point_tolerance(op: str, quantity: str, value: float) -> float:
    if op != "=":
        return 0.0
    if quantity == "gp_level_usd":
        return rule.POINT_TOL_REL * abs(value)
    if quantity in ("gm_yoy_bps", "gm_qoq_bps"):
        return rule.POINT_TOL_PCT * 100
    return rule.POINT_TOL_PCT


def _known(row: pd.Series, col: str) -> dt.date | None:
    d = row[col]
    return None if d is None or pd.isna(d) else d


def _base(fin: pd.DataFrame, cik: str, target: Target, quantity: str) -> pd.Series | None:
    rows = rule._rows(fin, cik, base_of(target, "qoq_pct" if quantity == "gm_qoq_bps" else "yoy_pct"))
    rows = rows[rows.period_status == "ok"]
    return rows.iloc[0] if len(rows) == 1 else None


def resolve_gm(rec: dict, fin: pd.DataFrame, fye_month: dict[str, int], last_known: dict[str, dt.date],
               stopped: frozenset[str] = frozenset()) -> dict:
    """Resolve one gross-margin record (ADR-0033). Arguments as `rule.resolve_one`."""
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
    op, lo, hi = signed_bounds(rec, quantity)
    out.update(quantity=quantity, guided_low=lo, guided_high=hi)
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
        return stop("revenue_concept_suspect")      # the margin's denominator is a partial revenue concept
    if row.period_end <= t0:
        return stop("target_period_ended_before_t0")
    if row.get("gm_status") == "unresolvable" or pd.isna(row.gross_margin):
        out["gm_reason"] = row.get("gm_reason")
        return stop("gm_unresolvable")

    base = None
    if quantity == "gp_yoy_pct":
        base = _base(fin, cik, target, quantity)
        if base is None or pd.isna(base.gross_margin) or pd.isna(base.gp_first_reported) or base.gp_first_reported <= 0:
            return stop("base_fact_missing")            # no prior-year gross profit, or one a growth rate cannot use
        if bool(base.revenue_concept_suspect):
            return stop("revenue_concept_suspect")
        a, b = _known(row, "known_date_gm"), _known(base, "known_date_gm")
        at = None if a is None or b is None else max(a, b)
    else:
        at = _known(row, KNOWN[quantity])
    if at is None:
        return stop("base_fact_missing")            # the change is not computable: the comparison period is missing
    if at <= t0:
        return stop("outcome_known_at_t0")
    pit = rule._pit_row(fin, cik, row, at)
    assert pit is not None, f"{rec['proposition_id']}: as_of({at}) lost the target row"

    if quantity == "gm_level_pct":
        realized, target_value = float(pit.gross_margin) * 100, float(pit.gross_margin)
    elif quantity == "gp_level_usd":
        realized = target_value = float(pit.gp_first_reported)
    elif quantity in ("gm_yoy_bps", "gm_qoq_bps"):
        delta = pit.gm_yoy_delta if quantity == "gm_yoy_bps" else pit.gm_qoq_delta
        realized, target_value = float(delta) * 10_000, float(pit.gross_margin)
        b = _base(fin, cik, target, quantity)
        if b is not None:
            bp = rule._pit_row(fin, cik, b, at)
            if bp is not None and not pd.isna(bp.gross_margin):
                out.update(base_value=float(bp.gross_margin), base_fact_accession=bp.gm_first_accn)
    else:  # gp_yoy_pct
        bp = rule._pit_row(fin, cik, base, at)
        assert bp is not None, f"{rec['proposition_id']}: as_of({at}) lost the base row"
        target_value = float(pit.gp_first_reported)
        out.update(base_value=float(bp.gp_first_reported), base_fact_accession=bp.gm_first_accn)
        realized = (target_value / out["base_value"] - 1) * 100
    assert not math.isnan(realized), f"{rec['proposition_id']}: realized is NaN at {at}"

    out.update(realized=realized, target_value=target_value, fact_accession=pit.gm_first_accn, resolved_at=at)
    tol = point_tolerance(op, quantity, lo)
    out.update(tolerance=tol, **predicate(op, lo, hi, realized, tol))
    return out
