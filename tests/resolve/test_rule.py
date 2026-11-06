"""Resolver v0 rule (M2-06.3): predicate table, period mapping, point in time. Offline, tiny inline fin_periods fixtures."""
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.process import xbrl  # noqa: E402
from src.resolve import rule  # noqa: E402

D = dt.date
CIK = "0000000001"
FYE = {CIK: 12}


def period(ptype, fy, fq, start, end, rev, filed, *, derived=False, status="ok", suspect=False, yoy=None, kyoy=None, qoq=None, kqoq=None, accn=None):
    return {
        "cik": CIK, "period_start": start, "period_end": end, "period_type": ptype, "days": (end - start).days + 1,
        "fiscal_year": fy, "fiscal_quarter": fq, "derived": derived, "period_status": status, "period_note": None,
        "revenue_concept": "Revenues", "revenue_first_reported": float(rev), "revenue_first_filed_date": filed,
        "revenue_first_accn": accn or f"accn-{fy}-{ptype}{fq}",
        "revenue_latest": float(rev) * 7, "revenue_latest_filed_date": D(2030, 1, 1), "revenue_n_reports": 3, "restated_flag": True,
        "revenue_yoy": np.nan if yoy is None else yoy, "revenue_qoq": np.nan if qoq is None else qoq,
        "prior_year_value_in_same_filing": np.nan, "revenue_yoy_as_presented": np.nan, "revenue_alt_ratio": 1.0, "revenue_concept_suspect": suspect,
        "known_date_revenue": filed, "known_date_yoy": kyoy, "known_date_qoq": kqoq,
        "gp_first_reported": np.nan, "gross_margin": np.nan, "gm_source": None, "gm_concept": None, "gm_first_accn": None, "gm_first_filed_date": None,
        "gm_yoy_delta": np.nan, "gm_qoq_delta": np.nan, "known_date_gm": None, "known_date_gm_yoy": None, "known_date_gm_qoq": None,
    }


def fin_fixture() -> pd.DataFrame:
    rows = [
        period("FY", 2020, 4, D(2020, 1, 1), D(2020, 12, 31), 1000, D(2021, 2, 10)),
        period("FY", 2021, 4, D(2021, 1, 1), D(2021, 12, 31), 1100, D(2022, 2, 10), yoy=0.10, kyoy=D(2022, 2, 10)),
        period("Q", 2021, 2, D(2021, 4, 1), D(2021, 6, 30), 250, D(2021, 7, 28)),
        period("Q", 2021, 3, D(2021, 7, 1), D(2021, 9, 30), 275, D(2021, 10, 27), qoq=0.10, kqoq=D(2021, 10, 27)),
        period("M9_YTD", 2021, 3, D(2021, 1, 1), D(2021, 9, 30), 800, D(2021, 10, 27)),
        # Q4 = FY - 9M YTD, known when the 10-K is filed
        period("Q", 2021, 4, D(2021, 10, 1), D(2021, 12, 31), 300, D(2022, 2, 10), derived=True),
        period("FY", 2022, 4, D(2022, 1, 1), D(2022, 12, 31), 1200, D(2023, 2, 10), suspect=True),
    ]
    return pd.DataFrame(rows)


def fin_clean() -> pd.DataFrame:
    fin = fin_fixture()
    return fin.drop(columns=[c for c in xbrl.FUTURE_COLS if c in fin.columns])


LAST_KNOWN = {CIK: D(2023, 2, 10)}


def rec(label="FY2021", ctype="level", unit="usd", op="between", value=None, low=None, high=None, *, direction="none",
        t0="2021-02-15", family="revenue", basis="GAAP", tier=3, unscorable=None, base=None, source="stated", fls=True):
    return {
        "proposition_id": "s1#1", "cik": CIK, "is_forward_looking": fls,
        "source": {"doc_type": "8-K", "accession": "a-1", "sent_id": "s1", "t0_date": t0},
        "metric": {"family": family, "concept": None, "basis": basis}, "direction": direction,
        "target_period": {"label": label, "kind": "explicit", "quarters_ahead": None},
        "comparison": {"type": ctype, "base_period": base},
        "magnitude": {"op": op, "value": value, "low": low, "high": high, "unit": unit, "source": source},
        "conditionality": "unconditional", "resolvability_tier": tier, "unscorable_reason": unscorable,
    }


def resolve(r, fin=None):
    return rule.resolve_one(r, fin_clean() if fin is None else fin, FYE, LAST_KNOWN)


# ------------------------------------------------------------------------------------------- predicate

@pytest.mark.parametrize("op,low,high,realized,verdict,within,above", [
    ("between", 10, 12, 9.99, "not_fulfilled", False, False),
    ("between", 10, 12, 10, "fulfilled", True, False),  # boundary equality counts as met
    ("between", 10, 12, 11, "fulfilled", True, False),
    ("between", 10, 12, 12, "fulfilled", True, False),
    ("between", 10, 12, 12.5, "fulfilled", False, True),
    ("=", 5, 5, 5.000000000000004, "fulfilled", True, False),  # float noise of a computed growth rate
    ("=", 5, 5, 4.999999999999996, "fulfilled", True, False),
    ("=", 5, 5, 4.9, "not_fulfilled", False, False),  # no tolerance passed: the bare predicate
    (">=", 10, 10, 10, "fulfilled", True, False),
    (">=", 10, 10, 9, "not_fulfilled", False, False),
    ("<=", 3, 3, 3, "fulfilled", True, False),
    ("<=", 3, 3, 3.1, "not_fulfilled", False, True),
])
def test_predicate_table(op, low, high, realized, verdict, within, above):
    p = rule.predicate(op, low, high, realized)
    assert (p["verdict"], p["within_range"], p["above_high"]) == (verdict, within, above)


@pytest.mark.parametrize("quantity,value,realized,verdict", [
    ("level", 5_600, 5_545, "fulfilled"),      # 1 % below "approximately $5,600" is met
    ("level", 5_600, 5_543, "not_fulfilled"),  # just more than 1 % below
    ("yoy_pct", 8.5, 8.0, "fulfilled"),        # 0.5 point below "about 8.5%"
    ("yoy_pct", 8.5, 7.99, "not_fulfilled"),
    ("yoy_pct", -5.0, -5.5, "fulfilled"),      # "down about 5%": the allowance is in the same direction
])
def test_point_guidance_tolerance(quantity, value, realized, verdict):
    tol = rule.point_tolerance("=", quantity, value)
    p = rule.predicate("=", value, value, realized, tol)
    assert p["verdict"] == verdict and p["within_range"] == (verdict == "fulfilled")


def test_no_tolerance_for_ranges_and_one_sided_claims():
    assert rule.point_tolerance("between", "level", 100) == rule.point_tolerance(">=", "yoy_pct", 5) == 0.0


def test_signed_bounds_negates_declines_written_as_positive_numbers():
    r = rec(ctype="yoy", unit="pct", op="between", low=2, high=3, direction="decrease")
    assert rule.signed_bounds(r, "yoy_pct") == ("between", -3.0, -2.0)
    r = rec(ctype="yoy", unit="pct", op=">=", value=5, direction="decrease")  # "decline at least 5%"
    assert rule.signed_bounds(r, "yoy_pct") == ("<=", -5.0, -5.0)
    r = rec(ctype="yoy", unit="pct", op="between", low=-28, high=-24, direction="decrease")  # already negative: as written
    assert rule.signed_bounds(r, "yoy_pct") == ("between", -28.0, -24.0)
    r = rec(op="between", low=95, high=90, direction="decrease")  # a level is never negated; bounds are ordered
    assert rule.signed_bounds(r, "level") == ("between", 90.0, 95.0)


@pytest.mark.parametrize("label,status,target", [
    ("FY2021", "ok", rule.Target(2021, "FY", None)),
    ("FY2021Q3", "ok", rule.Target(2021, "Q", 3)),
    ("FY2021H2", "half_year_not_mapped_v0", None),
    (None, "no_target_period", None),
    ("2021", "no_target_period", None),
])
def test_parse_label(label, status, target):
    assert rule.parse_label(label) == (status, target)


@pytest.mark.parametrize("kw,reason", [
    ({"fls": False}, "not_forward_looking"),
    ({"family": "other"}, "out_of_scope_metric"),
    ({"basis": "non_GAAP"}, "non_gaap_basis"),
    ({"basis": "unclear"}, "basis_unclear"),
    ({"tier": 2}, "tier_below_3"),
    ({"unscorable": "no_comparison_base"}, "unscorable_by_extractor"),
    ({"label": "FY2021H2"}, "half_year_not_mapped_v0"),
    ({"ctype": "unspecified"}, "comparison_not_supported_v0"),
    ({"ctype": "qoq", "unit": "pct"}, "comparison_not_supported_v0"),  # qoq of a full year
    ({"unit": "bps"}, "unit_not_supported_v0"),
    ({"op": None, "source": "none"}, "no_magnitude"),
    ({"ctype": "yoy", "unit": "pct", "base": "FY2019"}, "base_period_not_prior_year"),
])
def test_not_scored_reasons(kw, reason):
    base = dict(low=1000, high=1100)
    out = resolve(rec(**{**base, **kw}))
    assert (out["verdict"], out["reason"]) == ("indeterminate", reason)


# ------------------------------------------------------------------------------------------- resolution

def test_level_fulfilled_and_point_in_time():
    out = resolve(rec(low=1050, high=1150))
    assert out["verdict"] == "fulfilled" and out["reason"] is None
    assert out["realized"] == 1100.0 and out["within_range"] and out["fact_accession"] == "accn-2021-FY4"
    assert out["resolved_at"] == D(2022, 2, 10) > out["t0_date"] and out["period_end"] > out["t0_date"]


def test_level_not_fulfilled_below_low_end():
    out = resolve(rec(low=1150, high=1250))
    assert out["verdict"] == "not_fulfilled" and not out["within_range"]


def test_yoy_growth_uses_first_reported_values():
    out = resolve(rec(ctype="yoy", unit="pct", op="between", low=9, high=11, direction="increase", base="FY2020"))
    assert out["verdict"] == "fulfilled" and out["realized"] == pytest.approx(10.0)
    assert out["base_revenue"] == 1000.0 and out["base_fact_accession"] == "accn-2020-FY4"


def test_decline_guidance_is_compared_as_negative_growth():
    out = resolve(rec(ctype="yoy", unit="pct", op="=", value=5, direction="decrease"))  # "down about 5%"; realized +10%
    assert (out["guided_low"], out["verdict"]) == (-5.0, "fulfilled")


def test_qoq_and_yoy_usd():
    out = resolve(rec(label="FY2021Q3", ctype="sequential", unit="pct", op=">=", value=12, t0="2021-08-01"))
    assert out["quantity"] == "qoq_pct" and out["realized"] == pytest.approx(10.0) and out["verdict"] == "not_fulfilled"
    out = resolve(rec(ctype="yoy", unit="usd", op=">=", value=100, direction="increase"))
    assert out["quantity"] == "yoy_usd" and out["realized"] == 100.0 and out["verdict"] == "fulfilled"


def test_derived_q4_is_the_target_of_a_fourth_quarter_claim():
    out = resolve(rec(label="FY2021Q4", op="between", low=290, high=310, t0="2021-10-28"))
    assert out["derived"] is True and out["realized"] == 300.0 and out["verdict"] == "fulfilled"
    assert out["resolved_at"] == D(2022, 2, 10)  # the 10-K date, not the 9M filing date


def test_missing_fact_vs_not_yet_reported():
    assert resolve(rec(label="FY2019", low=1, high=2))["reason"] == "fact_missing"  # before the data cutoff, not in fin_periods
    assert resolve(rec(label="FY2024", t0="2023-01-05", low=1, high=2))["reason"] == "not_yet_reported"
    assert resolve(rec(label="FY2021Q1", low=1, high=2))["reason"] == "fact_missing"
    out = rule.resolve_one(rec(label="FY2024", t0="2023-01-05", low=1, high=2), fin_clean(), FYE, LAST_KNOWN, frozenset({CIK}))
    assert out["reason"] == "company_stopped_reporting"  # acquired: never "open"
    assert resolve(rec(low=None, high=None))["reason"] == "no_magnitude"  # a range without its numbers


def test_missing_base_is_indeterminate():
    out = resolve(rec(label="FY2021Q2", ctype="yoy", unit="pct", op="=", value=5, t0="2021-05-01"))
    assert (out["verdict"], out["reason"]) == ("indeterminate", "base_fact_missing")


def test_suspect_revenue_concept_is_indeterminate():  # D7: kept literal, never scored
    out = resolve(rec(label="FY2022", t0="2022-02-15", low=1, high=2))
    assert (out["verdict"], out["reason"]) == ("indeterminate", "revenue_concept_suspect")


def test_growth_claim_whose_base_period_has_a_suspect_revenue_concept_is_indeterminate():
    """D25 record 0169f4dc0470cfe2bae4#2 (2026-11-04): the FY base row was suspect, as_of dropped it, and the run stopped on an assert."""
    fin = fin_clean()
    fin.loc[(fin.period_type == "FY") & (fin.fiscal_year == 2020), "revenue_concept_suspect"] = True
    out = resolve(rec(label="FY2021", ctype="yoy", unit="pct", op="between", low=8, high=12, t0="2021-03-01"), fin)
    assert (out["verdict"], out["reason"]) == ("indeterminate", "revenue_concept_suspect")


def test_target_that_ended_before_t0_is_not_a_forecast():
    out = resolve(rec(label="FY2021Q2", t0="2021-07-15", low=200, high=260))  # a preliminary result for a closed quarter
    assert (out["verdict"], out["reason"]) == ("indeterminate", "target_period_ended_before_t0")


def test_outcome_public_before_t0_is_not_scored():
    fin = fin_clean()
    i = fin.index[(fin.period_type == "FY") & (fin.fiscal_year == 2021)][0]
    fin.loc[i, ["revenue_first_filed_date", "known_date_revenue"]] = [D(2021, 6, 1), D(2021, 6, 1)]  # artificial
    out = resolve(rec(t0="2021-07-01", low=1000, high=1200), fin)
    assert (out["verdict"], out["reason"]) == ("indeterminate", "outcome_known_at_t0")


def test_latest_and_restated_columns_are_never_read():
    """The same records resolve identically whether *_latest / restated_flag hold absurd values or are absent."""
    raw = fin_fixture()  # revenue_latest = 7 x first reported, restated_flag True everywhere
    cases = [rec(low=1050, high=1150), rec(ctype="yoy", unit="pct", op="between", low=9, high=11, direction="increase"),
             rec(label="FY2021Q4", low=290, high=310, t0="2021-10-28")]
    for r in cases:
        assert rule.resolve_one(r, raw, FYE, LAST_KNOWN) == resolve(r)
    garbage = raw.assign(revenue_latest=-1.0, restated_flag=False, revenue_n_reports=99)
    for r in cases:
        assert rule.resolve_one(r, garbage, FYE, LAST_KNOWN) == resolve(r)


def test_no_fact_used_was_first_filed_after_resolved_at():
    fin = fin_clean()
    for r in [rec(low=1050, high=1150), rec(ctype="yoy", unit="pct", op="between", low=9, high=11, direction="increase")]:
        out = resolve(r)
        used = fin[fin.revenue_first_accn.isin([out["fact_accession"], out["base_fact_accession"]])]
        assert (used.revenue_first_filed_date <= out["resolved_at"]).all()
