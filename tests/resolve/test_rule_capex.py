"""Capex rule (ADR-0045, M4-14.2 and M4-14.5; rule `resolve_v5`). Offline: tiny inline fin_periods fixtures with ADR-0044's capex columns (built on
test_rule's helpers), and the repository sample with synthetic capex columns for `resolve_all` and the label-store build."""
import copy
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.process import capex as pcapex  # noqa: E402
from src.process import xbrl  # noqa: E402
from src.resolve import check as checkmod  # noqa: E402
from src.resolve import label_store as ls  # noqa: E402
from src.resolve import rule, rule_capex, rule_gm  # noqa: E402
from src.resolve import run as runmod  # noqa: E402
from tests.resolve import test_label_store_v5 as t5  # noqa: E402
from tests.resolve.test_rule import CIK, FYE, period  # noqa: E402

D = dt.date
PPE, PA = pcapex.CAPEX_CONCEPTS[0], pcapex.CAPEX_CONCEPTS[1]


def cx(row, capex=None, filed=None, *, concept=PPE, suspect=False, reason=None, yoy=None, kyoy=None, source="reported"):
    """ADR-0044's capex columns on a test_rule period row: a resolved value (capex given) or an unresolvable reason."""
    ok = capex is not None
    row.update(capex_first_reported=float(capex) if ok else np.nan, capex_concept=concept if ok else None,
               capex_first_accn=f"capex-{row['fiscal_year']}-{row['period_type']}{row['fiscal_quarter']}" if ok else None,
               capex_first_filed_date=filed if ok else None, capex_source=source if ok else None, capex_concept_suspect=suspect,
               capex_status="resolved" if ok else "unresolvable", capex_reason=None if ok else reason,
               known_date_capex=filed if ok else None, capex_yoy=np.nan if yoy is None else yoy, known_date_capex_yoy=kyoy)
    return row


def fin_fixture() -> pd.DataFrame:
    rows = [
        cx(period("FY", 2020, 4, D(2020, 1, 1), D(2020, 12, 31), 1000, D(2021, 2, 10)), 100, D(2021, 2, 10)),
        cx(period("FY", 2021, 4, D(2021, 1, 1), D(2021, 12, 31), 1100, D(2022, 2, 10)), 120, D(2022, 2, 10), yoy=0.20,
           kyoy=D(2022, 2, 10)),
        cx(period("Q", 2021, 1, D(2021, 1, 1), D(2021, 3, 31), 240, D(2021, 4, 28)), reason="no_capex_concept"),
        cx(period("Q", 2021, 2, D(2021, 4, 1), D(2021, 6, 30), 250, D(2021, 7, 28)), 30, D(2021, 7, 28), source="ytd_difference"),
        cx(period("Q", 2021, 3, D(2021, 7, 1), D(2021, 9, 30), 275, D(2021, 10, 27)), reason="negative_derived_quarter"),
        cx(period("Q", 2021, 4, D(2021, 10, 1), D(2021, 12, 31), 300, D(2022, 2, 10), derived=True), 40, D(2022, 2, 10),
           source="ytd_difference"),                                                       # Q4 = FY - 9M
        cx(period("FY", 2022, 4, D(2022, 1, 1), D(2022, 12, 31), 1200, D(2023, 2, 10)), 150, D(2023, 2, 10), suspect=True),
        cx(period("Q", 2022, 2, D(2022, 4, 1), D(2022, 6, 30), 290, D(2022, 7, 27), suspect=True), 35, D(2022, 7, 27)),  # revenue D7
        cx(period("Q", 2022, 3, D(2022, 7, 1), D(2022, 9, 30), 300, D(2022, 9, 20)), 38, D(2022, 9, 20)),  # filed before period end
        cx(period("Q", 2022, 4, D(2022, 10, 1), D(2022, 12, 31), 320, D(2023, 3, 1), derived=True), 45, D(2023, 2, 10),
           source="ytd_difference"),                                                       # revenue first filed after capex
        cx(period("FY", 2023, 4, D(2023, 1, 1), D(2023, 12, 31), 1300, D(2024, 2, 9)), 130, D(2024, 2, 9)),   # prior year suspect
        cx(period("FY", 2024, 4, D(2024, 1, 1), D(2024, 12, 31), 1400, D(2025, 2, 7)), 140, D(2025, 2, 7), concept=PA),  # new concept
    ]
    fin = pd.DataFrame(rows)
    return fin.drop(columns=[c for c in xbrl.FUTURE_COLS if c in fin.columns])


LAST_KNOWN = {CIK: D(2025, 2, 7)}


def rec(label="FY2021", ctype="level", unit="usd", op="between", value=None, low=None, high=None, *, direction="none",
        t0="2021-02-15", basis="GAAP", tier=3, unscorable=None, base=None, fls=True, family="capex",
        span="We expect capital expenditures of $110 to $130 million"):
    return {
        "proposition_id": "c1#1", "cik": CIK, "is_forward_looking": fls, "raw_span": span,
        "source": {"doc_type": "8-K", "accession": "a-1", "sent_id": "c1", "t0_date": t0},
        "metric": {"family": family, "concept": None, "basis": basis}, "direction": direction,
        "target_period": {"label": label, "kind": "explicit", "quarters_ahead": None},
        "comparison": {"type": ctype, "base_period": base},
        "magnitude": {"op": op, "value": value, "low": low, "high": high, "unit": unit, "source": "stated"},
        "conditionality": "unconditional", "resolvability_tier": tier, "unscorable_reason": unscorable,
    }


def resolve(r, fin=None, fye=FYE):
    return rule_capex.resolve_capex(r, fin_fixture() if fin is None else fin, fye, LAST_KNOWN)


# ------------------------------------------------------------------------------------------- predicate (two-sided, per op)

def test_level_range_met_missed_and_its_diagnostics():
    out = resolve(rec(low=110, high=130))
    assert (out["quantity"], out["verdict"], out["realized"], out["reason"]) == ("capex_level_usd", "fulfilled", 120, None)
    assert out["resolved_at"] == D(2022, 2, 10) and out["target_value"] == 120 and out["fact_accession"] == "capex-2021-FY4"
    assert (out["within_range"], out["above_high"], out["period_type"], out["derived"]) == (True, False, "FY", False)
    assert out["target_revenue"] is None and out["base_revenue"] is None and out["gm_reason"] is None
    assert resolve(rec(low=121, high=130))["verdict"] == "not_fulfilled"
    over = resolve(rec(low=100, high=110))                       # spent above the range: missed (two-sided), shown by above_high
    assert (over["verdict"], over["within_range"], over["above_high"]) == ("not_fulfilled", False, True)


@pytest.mark.parametrize("op,value,low,high,verdict", [
    ("between", None, 120, 140, "fulfilled"),          # realized equal to the low end counts as met
    ("between", None, 120.01, 140, "not_fulfilled"),
    ("between", None, 100, 120, "fulfilled"),          # equal to the high end counts as met
    ("between", None, 100, 119.99, "not_fulfilled"),   # above the range misses
    ("=", 126.3, None, None, "fulfilled"),             # point: met within 5 % below (126.3 x 0.95 = 119.985)
    ("=", 126.4, None, None, "not_fulfilled"),         # 126.4 x 0.95 = 120.08
    ("=", 114.3, None, None, "fulfilled"),             # and within 5 % above (114.3 x 1.05 = 120.015)
    ("=", 114.2, None, None, "not_fulfilled"),         # 114.2 x 1.05 = 119.91
    (">=", 120, None, None, "fulfilled"),
    (">=", 120.01, None, None, "not_fulfilled"),
    ("<=", 120, None, None, "fulfilled"),              # a cap: met at or below it
    ("<=", 119.99, None, None, "not_fulfilled"),
])
def test_level_predicate_per_op_and_boundary(op, value, low, high, verdict):
    out = resolve(rec(op=op, value=value, low=low, high=high))
    assert out["verdict"] == verdict
    assert out["tolerance"] == (pytest.approx(0.05 * value) if op == "=" else 0.0)


# ------------------------------------------------------------------------------------------- signs

def test_cash_flow_sign_is_read_as_an_amount_spent():
    rng = resolve(rec(low=-130, high=-110, span="Purchases of property and equipment | (110) | (130)"))
    assert (rng["guided_low"], rng["guided_high"], rng["verdict"]) == (110, 130, "fulfilled")
    pt = resolve(rec(op="=", value=-126.4, span="Capital expenditures | (126.4)"))
    assert (pt["guided_low"], pt["guided_high"], pt["verdict"]) == (126.4, 126.4, "not_fulfilled")


@pytest.mark.parametrize("kw,reason", [
    (dict(op=">=", value=-100), "capex_sign_ambiguous"),          # "at least" or "at most" $100: unclear once the sign is flipped
    (dict(op="<=", value=-100), "capex_sign_ambiguous"),
    (dict(low=-10, high=20), "capex_sign_ambiguous"),             # a range across zero
    (dict(op="=", value=0), "capex_zero_amount"),                 # capex is never negative: realized >= 0 cannot fail
    (dict(low=0, high=50), "capex_zero_amount"),
    (dict(low=-50, high=0), "capex_zero_amount"),
])
def test_signs_the_rule_does_not_read(kw, reason):
    out = resolve(rec(**{"low": None, "high": None, **kw}))
    assert (out["verdict"], out["reason"], out["quantity"]) == ("indeterminate", reason, None)


def test_a_cap_of_zero_is_scored():
    assert resolve(rec(op="<=", value=0))["verdict"] == "not_fulfilled"


# ------------------------------------------------------------------------------------------- growth and capex intensity

def test_yoy_growth_and_a_stated_decrease_is_negated():
    out = resolve(rec(ctype="yoy", unit="pct", low=15, high=25, span="capital expenditures up 15% to 25%"))
    assert (out["quantity"], out["verdict"], out["resolved_at"]) == ("capex_yoy_pct", "fulfilled", D(2022, 2, 10))
    assert out["realized"] == pytest.approx(20) and out["base_value"] == 100 and out["base_fact_accession"] == "capex-2020-FY4"
    down = resolve(rec(ctype="yoy", unit="pct", low=10, high=20, direction="decrease", span="capex down 10% to 20%"))
    assert (down["guided_low"], down["guided_high"], down["verdict"]) == (-20, -10, "not_fulfilled")   # capex rose 20 %: missed
    cut = resolve(rec(ctype="yoy", unit="pct", op=">=", value=25, direction="decrease", span="capex to decline at least 25%"))
    assert (cut["op"], cut["guided_high"], cut["verdict"]) == (">=", -25, "not_fulfilled")      # applied as realized <= -25
    pt = resolve(rec(ctype="yoy", unit="pct", op="=", value=20.5, span="capex up about 20.5%"))
    assert (pt["tolerance"], pt["verdict"]) == (0.5, "fulfilled")
    assert resolve(rec(ctype="yoy", unit="pct", op="=", value=19.4, span="capex up about 19.4%"))["verdict"] == "not_fulfilled"


def test_capex_to_revenue_pct():
    out = resolve(rec(unit="pct", op="=", value=11, span="capital spending of approximately 11% of sales"))
    assert (out["quantity"], out["verdict"], out["tolerance"]) == ("capex_to_revenue_pct", "fulfilled", 0.5)
    assert out["realized"] == pytest.approx(120 / 1100 * 100) and out["target_revenue"] == 1100
    assert out["base_fact_accession"] == "accn-2021-FY4" and out["target_value"] == 120
    assert resolve(rec(unit="pct", op="=", value=11.5, span="capex of about 11.5% of revenue"))["verdict"] == "not_fulfilled"
    assert resolve(rec(unit="pct", op="=", value=10.3, span="capex of about 10.3% of revenue"))["verdict"] == "not_fulfilled"
    assert resolve(rec(unit="pct", op="=", value=11, span="capex of about 11%"))["reason"] == "capex_unit_not_supported"


# ------------------------------------------------------------------------------------------- periods and point in time

def test_quarters_reported_ytd_difference_and_derived_q4():
    q2 = resolve(rec(label="FY2021Q2", low=25, high=35, t0="2021-04-30"))
    assert (q2["verdict"], q2["realized"], q2["period_type"]) == ("fulfilled", 30, "Q")
    q4 = resolve(rec(label="FY2021Q4", op="=", value=40, t0="2021-10-30"))
    assert (q4["verdict"], q4["realized"], q4["derived"], q4["resolved_at"]) == ("fulfilled", 40, True, D(2022, 2, 10))


def test_a_revenue_filed_after_the_capex_moves_resolved_at():
    out = resolve(rec(label="FY2022Q4", low=40, high=50, t0="2022-11-15"))
    assert (out["verdict"], out["realized"], out["resolved_at"]) == ("fulfilled", 45, D(2023, 3, 1))


def test_resolved_at_is_the_latest_known_date_the_verdict_uses():
    fin = fin_fixture()
    fin.loc[(fin.period_type == "FY") & (fin.fiscal_year == 2021), "known_date_capex_yoy"] = D(2022, 5, 1)  # a base public later
    out = resolve(rec(ctype="yoy", unit="pct", low=15, high=25, span="capex up 15% to 25%"), fin)
    assert out["resolved_at"] == D(2022, 5, 1) and out["verdict"] == "fulfilled" and out["realized"] == pytest.approx(20)


# ------------------------------------------------------------------------------------------- reasons

@pytest.mark.parametrize("kw,reason", [
    (dict(fls=False), "not_forward_looking"),
    (dict(family="revenue"), "out_of_scope_metric"),
    (dict(basis="non_GAAP"), "non_gaap_basis"),
    (dict(basis=None), "basis_unclear"),
    (dict(tier=2), "tier_below_3"),
    (dict(tier=0), "tier_below_3"),
    (dict(unscorable="no_comparison_base"), "unscorable_by_extractor"),
    (dict(span="Capital expenditures in our Cable segment of $110 to $130 million"), "segment_metric"),
    (dict(span="Net capital expenditures | $110 | $130"), "capex_definition_not_supported"),
    (dict(span="Projected capital expenditures, net | $120"), "capex_definition_not_supported"),
    (dict(span="capital expenditures, net of proceeds from asset sales, of $110 to $130 million"), "capex_definition_not_supported"),
    (dict(span="capital expenditures, including those financed under capital leases, of $110 to $130 million"),
     "capex_definition_not_supported"),
    (dict(span="capital expenditures, including principal payments on finance leases, of $110-130 million"),
     "capex_definition_not_supported"),
    (dict(span="capital expenditures (including capitalized software) of $110 to $130 million"), "capex_definition_not_supported"),
    (dict(span="Capital expenditures, including acquisitions, of approximately $110 to $130 million"),
     "capex_definition_not_supported"),
    (dict(label=None), "no_target_period"),
    (dict(label="FY2021H2"), "half_year_not_mapped_v0"),
    (dict(ctype="qoq"), "comparison_not_supported_v0"),
    (dict(ctype="unspecified"), "comparison_not_supported_v0"),
    (dict(low=None, high=None), "no_magnitude"),
    (dict(ctype="yoy", unit="usd", op="=", value=20, span="capex to increase by $20 million"), "capex_unit_not_supported"),
    (dict(unit="bps"), "capex_unit_not_supported"),
    (dict(ctype="yoy", unit="pct", base="FY2019", span="capex up 15-25% from 2019"), "base_period_not_prior_year"),
    (dict(label="FY2019"), "fact_missing"),
    (dict(label="FY2027"), "not_yet_reported"),
    (dict(label="FY2022"), "capex_concept_suspect"),
    (dict(label="FY2022Q2", t0="2022-04-30"), "revenue_concept_suspect"),
    (dict(label="FY2021Q1", t0="2021-01-20"), "capex_no_concept"),
    (dict(label="FY2021Q3", t0="2021-07-20"), "capex_negative_derived_quarter"),
    (dict(label="FY2021", t0="2022-03-01"), "target_period_ended_before_t0"),
    (dict(label="FY2022Q3", t0="2022-09-25"), "outcome_known_at_t0"),
    (dict(label="FY2020", ctype="yoy", unit="pct", t0="2020-02-15", span="capex up 15-25%"), "base_fact_missing"),
    (dict(label="FY2023", ctype="yoy", unit="pct", t0="2023-02-15", span="capex up 15-25%"), "capex_concept_suspect"),
    (dict(label="FY2024", ctype="yoy", unit="pct", t0="2024-02-15", span="capex up 15-25%"), "capex_concept_changed"),
])
def test_reasons(kw, reason):
    args = dict(low=110, high=130)
    args.update(kw)
    out = resolve(rec(**args))
    assert (out["verdict"], out["reason"]) == ("indeterminate", reason)
    assert reason in rule_capex.REASONS or reason in rule.REASONS


def test_company_unknown():
    assert resolve(rec(low=110, high=130), fye={})["reason"] == "company_unknown"


def test_company_stopped_reporting():
    out = rule_capex.resolve_capex(rec(label="FY2027", low=110, high=130), fin_fixture(), FYE, LAST_KNOWN, stopped=frozenset({CIK}))
    assert out["reason"] == "company_stopped_reporting"


FY = lambda fin, y: (fin.period_type == "FY") & (fin.fiscal_year == y)


def _ambiguous(fin):
    fin.loc[FY(fin, 2021), "period_status"] = "ambiguous"


def _base_unresolvable(fin):
    fin.loc[FY(fin, 2020), ["capex_first_reported", "capex_status", "capex_reason"]] = [np.nan, "unresolvable", "no_capex_concept"]
    fin.loc[FY(fin, 2021), ["capex_yoy", "known_date_capex_yoy"]] = [np.nan, None]


def _no_revenue(fin):
    fin.loc[FY(fin, 2021), "revenue_first_reported"] = 0.0


@pytest.mark.parametrize("edit,kw,reason", [
    (_ambiguous, dict(low=110, high=130), "target_period_ambiguous"),
    (_base_unresolvable, dict(ctype="yoy", unit="pct", low=15, high=25, span="capex up 15% to 25%"), "base_fact_missing"),
    (_no_revenue, dict(unit="pct", op="=", value=11, span="capex of about 11% of sales"), "base_fact_missing"),
])
def test_reasons_on_edited_facts(edit, kw, reason):
    fin = fin_fixture()
    edit(fin)
    assert resolve(rec(**{"low": None, "high": None, **kw}), fin)["reason"] == reason


def test_a_processed_run_without_capex_columns():
    fin = fin_fixture().drop(columns=list(pcapex.CAPEX_COLS))
    assert not rule_capex.has_capex_columns(fin) and rule_capex.has_capex_columns(fin_fixture())
    assert resolve(rec(low=110, high=130), fin)["reason"] == "capex_not_in_processed_run"
    assert resolve(rec(low=110, high=130, basis="non_GAAP"), fin)["reason"] == "non_gaap_basis"      # scope comes first


def test_every_unresolvable_reason_of_adr_0044_is_mapped_and_an_unknown_one_stops():
    assert set(rule_capex.UNRESOLVABLE) == {pcapex.NO_CONCEPT, pcapex.NEGATIVE, pcapex.NEGATIVE_DERIVED, pcapex.CONCEPT_CHANGED,
                                            pcapex.PART_MISSING}
    fin = fin_fixture()
    fin.loc[(fin.period_type == "Q") & (fin.fiscal_year == 2021) & (fin.fiscal_quarter == 1), "capex_reason"] = "something_new"
    with pytest.raises(ValueError, match="not one of ADR-0044's"):
        resolve(rec(label="FY2021Q1", low=1, high=2, t0="2021-01-20"), fin)


def test_basis_unclear_is_scored():
    assert resolve(rec(low=110, high=130, basis="unclear"))["verdict"] == "fulfilled"


@pytest.mark.parametrize("basis,tier", [("non_GAAP", 3), ("non_GAAP", 2), ("GAAP", 0), ("unclear", 0), ("GAAP", 1), ("GAAP", 2),
                                        ("non_GAAP", 0)])
@pytest.mark.parametrize("kw", [dict(low=110, high=130), dict(op="=", value=120), dict(op="<=", value=200),
                                dict(ctype="yoy", unit="pct", low=15, high=25, span="capex up 15% to 25%")])
def test_non_gaap_and_tier_0_to_2_are_never_decided(basis, tier, kw):
    """The rows M4-12 (non-GAAP, company_release) and M4-13 (tier 0, sec_filing_text / web) may set keep an XBRL indeterminate, so
    the label builder's STOP on replacing a decided XBRL verdict cannot fire on them."""
    assert resolve(rec(**{"low": None, "high": None, **kw}))["verdict"] == "fulfilled"     # the same claim, in scope
    out = resolve(rec(basis=basis, tier=tier, **{"low": None, "high": None, **kw}))
    assert out["verdict"] == "indeterminate" and out["reason"] in ("non_gaap_basis", "tier_below_3")


def test_quantities_are_new_values_the_revenue_predictor_does_not_model():
    """ADR-0028: the predictor models `quantity` level and yoy_pct (src/predict/data.py NUMERIC_QUANTITIES); capex must not reuse them."""
    assert all(q.startswith("capex_") for q in rule_capex.QUANTITIES)
    assert not set(rule_capex.QUANTITIES) & (set(rule.QUANTITY.values()) | {"gm_level_pct", "gm_yoy_bps", "gm_qoq_bps", "gp_level_usd",
                                                                             "gp_yoy_pct"})


# ------------------------------------------------------------------------------------------- resolve_all and the label store

def sample_with_capex() -> pd.DataFrame:
    """The sample's fin_periods with synthetic ADR-0044 columns: capex = 10 % of revenue, filed with it; `capex.finalize` per company
    sets capex_status, the known dates and capex_yoy."""
    fin = pd.read_parquet(t5.PROC / "fin_periods.parquet")
    fin = fin.assign(capex_first_reported=(fin.revenue_first_reported * 0.1).round(0), capex_concept=PPE,
                     capex_first_accn=fin.revenue_first_accn, capex_first_filed_date=fin.revenue_first_filed_date, capex_source="reported",
                     capex_concept_suspect=False, capex_reason=None)
    return pd.concat([pcapex.finalize(g) for _, g in fin.groupby("cik", sort=False)]).sort_index()


def test_resolve_all_v5_changes_only_capex_rows():
    recs = runmod.load_records([t5.SAMPLE])
    dim = pd.read_parquet(t5.PROC / "dim_company.parquet")
    plain = runmod.load_fin(t5.PROC)
    aug = sample_with_capex().drop(columns=xbrl.FUTURE_COLS)
    v1 = runmod.resolve_all(recs, plain, dim, rule_version="resolve_v1")
    pd.testing.assert_frame_equal(v1, runmod.resolve_all(recs, aug, dim, rule_version="resolve_v1"))   # the columns alone change nothing
    v5 = runmod.resolve_all(recs, aug, dim, rule_version="resolve_v5")
    assert list(v5.columns) == list(v1.columns)
    fam = v1["proposition_id"].map({r["proposition_id"]: (r.get("metric") or {}).get("family") for r in recs})
    keep = fam != "capex"
    pd.testing.assert_frame_equal(v1[keep].reset_index(drop=True), v5[keep].reset_index(drop=True))
    c = v5[~keep]
    scored = c[c.verdict.isin(["fulfilled", "not_fulfilled"])]
    assert len(c) == 180 and len(scored) > 0 and set(scored["quantity"]) <= set(rule_capex.QUANTITIES)
    assert set(c["reason"].dropna()) <= set(rule_capex.REASONS) | set(rule.REASONS)
    assert (scored["resolved_at"] > scored["t0_date"]).all() and (scored["period_end"] > scored["t0_date"]).all()
    assert v1.loc[~keep, "reason"].isin(["out_of_scope_metric", "not_forward_looking"]).all()
    with pytest.raises(ValueError):
        runmod.resolve_all(recs, aug, dim, rule_version="resolve_v3")      # a label-store rule, not a resolver rule


S9 = "We expect to spend more on new fulfillment capacity in 2018."
CAPEX_MAG = {**t5.MAG, "proposition_id": "cx_rel#1", "measure": "free_cash_flow", "quantity": "level", "low": "1000000000.0",
             "high": "1200000000.0", "realized": "1100000000.0", "quote": "free cash flow of $1.1 billion"}


def capex_records() -> list[dict]:
    """A non-GAAP capex claim the release run scores (as M4-12's capex rows) and a tier-0 capex statement M4-13 decides."""
    recs = [json.loads(line) for line in t5.SAMPLE.read_text().splitlines()]
    rel = copy.deepcopy(next(r for r in recs if r["proposition_id"] == "df256bf8a0b13a3595cc#2"))
    src = next(r["source"] for r in recs if r["source"]["accession"] == t5.FILINGS["2018-02-01"])
    rel.update(proposition_id="cx_rel#1", cik=t5.CIK, raw_span="free cash flow of $1.0 billion to $1.2 billion after capital expenditures",
               source={**rel["source"], "accession": src["accession"], "t0_date": "2018-02-01", "sent_id": src["sent_id"],
                       "doc_type": src["doc_type"]})
    rel["metric"] = {"family": "capex", "concept": None, "basis": "non_GAAP"}
    rel["target_period"] = {"label": "FY2018Q2", "kind": "explicit", "quarters_ahead": None}
    rel["comparison"] = {"type": "level", "base_period": None}
    rel["magnitude"] = {"op": "between", "value": None, "low": 1e9, "high": 1.2e9, "unit": "usd", "source": "stated"}
    tmpl = next(r for r in recs if r["proposition_id"] == t5.NN_TMPL)
    nn = copy.deepcopy(tmpl)
    nn.update(proposition_id="cx_nn#1", raw_span=S9, source={**tmpl["source"], "accession": t5.NN_ACC["2018-02-01"], "t0_date": "2018-02-01",
                                                                "sent_id": "syn_cx_nn", "char_start": 99000, "char_end": 99060})
    nn["metric"] = {**tmpl["metric"], "family": "capex", "basis": "GAAP"}
    return [rel, nn]


@pytest.fixture(scope="module")
def capex_builds(tmp_path_factory):
    """v5 builds on a processed folder with the sample's tables and synthetic capex columns, with the M4-12 and M4-13 inputs touching
    capex rows: without `--capex-rule` (rule resolve_v3) and with it (resolve_v5, through the CLI). One label run id."""
    root = tmp_path_factory.mktemp("capex")
    proc = root / "processed"
    proc.mkdir()
    for f in ("dim_company.parquet", "filings.parquet"):
        shutil.copy(t5.PROC / f, proc / f)
    sample_with_capex().to_parquet(proc / "fin_periods.parquet", index=False)
    ext = root / "records.jsonl"
    ext.write_text("".join(json.dumps(r) + "\n" for r in t5.records() + t5.nn_records() + capex_records()))
    empty = root / "empty.jsonl"
    empty.write_text("")
    runs = [t5.verdict_dir(root, "magnitude", [t5.MAG, CAPEX_MAG]), t5.verdict_dir(root, "direction", [t5.DIRN])]
    nn = t5.nn_dir(root, t5.NN_ROWS + [t5.nn_row("cx_nn#1", "2018-02-01", S9, "fulfilled", evidence_accession=t5.FILINGS["2018-07-26"],
                                                  resolved_at="2018-07-26")])
    ls.build(proc, {"ext_doc_v1": [ext]}, "labels_20261120_r1", root / "a", processed_run="sample-5co-r2", schema="label_store_v5",
             withdrawals=empty, company_release=runs, non_numeric=nn)
    assert ls.main(["build", "--label-run-id", "labels_20261120_r1", "--processed-dir", str(proc), "--extraction", f"ext_doc_v1={ext}",
                    "--processed-run", "sample-5co-r2", "--out-dir", str(root / "b"), "--schema", "label_store_v5", "--withdrawals",
                    str(empty), "--company-release", str(runs[0]), "--company-release", str(runs[1]), "--non-numeric", str(nn),
                    "--capex-rule"]) == 0
    out = {k: root / k / "labels_20261120_r1" for k in "ab"}
    read = lambda k: pd.read_parquet(out[k] / "labels.parquet").set_index("proposition_id", drop=False)
    return {"a": read("a"), "b": read("b"), "dirs": out, "proc": proc, "ext": ext, "root": root, "runs": runs,
            "manifest": {k: json.loads((out[k] / "manifest.json").read_text()) for k in "ab"}, "counts": (out["b"] / "counts.md").read_text()}


def test_build_with_the_capex_rule_changes_only_capex_rows(capex_builds):
    a, b = capex_builds["a"], capex_builds["b"]
    assert list(a.columns) == list(b.columns) and list(a.index) == list(b.index)
    assert a["rule_version"].eq("resolve_v3").all() and b["rule_version"].eq("resolve_v5").all()
    assert (a["schema_version"].eq("label_store_v5") & b["schema_version"].eq("label_store_v5")).all()
    other = b["metric_family"] != "capex"
    cols = [c for c in a.columns if c != "rule_version"]
    pd.testing.assert_frame_equal(t5._values(a.loc[other, cols]), t5._values(b.loc[other, cols]))
    c = b[~other & b["verdict_source"].eq("xbrl")]
    scored = c[c["verdict"].isin(["fulfilled", "not_fulfilled"])]
    assert len(scored) and set(scored["quantity"]) <= set(rule_capex.QUANTITIES) and scored["claim_key"].notna().all()
    assert a.loc[~other & a["verdict_source"].eq("xbrl"), "reason"].isin(["out_of_scope_metric", "not_forward_looking"]).all()
    assert c["dir_reason"].isin(["out_of_scope_metric", "not_forward_looking"]).all()      # no directional capex rule (ADR-0045)


def test_m4_12_and_m4_13_capex_rows_keep_their_verdicts(capex_builds):
    a, b = capex_builds["a"], capex_builds["b"]
    for pid, src, xreason in (("cx_rel#1", "company_release", "non_gaap_basis"), ("cx_nn#1", "sec_filing_text", "tier_below_3")):
        ra, rb = a.loc[pid], b.loc[pid]
        assert (rb["verdict"], rb["verdict_source"], rb["verdict_xbrl"], rb["reason_xbrl"]) == ("fulfilled", src, "indeterminate", xreason)
        assert (ra["verdict"], ra["verdict_source"], ra["reason_xbrl"]) == ("fulfilled", src, "out_of_scope_metric")


def test_manifest_counts_and_checks_of_the_capex_build(capex_builds):
    ma, mb = capex_builds["manifest"]["a"], capex_builds["manifest"]["b"]
    assert (ma["rule_version"], mb["rule_version"], mb["schema_version"]) == ("resolve_v3", "resolve_v5", "label_store_v5")
    assert "capex" not in ma
    cx_ = mb["capex"]
    b = capex_builds["b"]
    assert cx_["rows"] == int((b["metric_family"] == "capex").sum()) and cx_["rule_version"] == "resolve_v5"
    assert sum(cx_["rows_by_split"].values()) == cx_["rows"]
    assert cx_["development_by_source_and_verdict"]["company_release|fulfilled"] == 1
    assert cx_["development_xbrl_scored_by_quantity_and_verdict"]
    assert all(k.split("|")[0] in rule_capex.QUANTITIES for k in cx_["development_xbrl_scored_by_quantity_and_verdict"])
    assert set(cx_["development_xbrl_indeterminate_by_reason"]) <= set(rule_capex.REASONS) | set(rule.REASONS)
    assert "## Capex (rule `resolve_v5`, ADR-0045)" in capex_builds["counts"]
    assert checkmod.check(capex_builds["dirs"]["b"] / "labels.parquet")["errors"] == 0


def test_capex_rule_stops(capex_builds, tmp_path):
    ext, runs, root = capex_builds["ext"], capex_builds["runs"], capex_builds["root"]
    kw = dict(processed_run="sample-5co-r2", withdrawals=root / "empty.jsonl", capex_rule=True)
    with pytest.raises(SystemExit, match="option of label_store_v5 only"):
        ls.build(capex_builds["proc"], {"ext_doc_v1": [ext]}, "labels_20261120_r9", tmp_path / "a", schema="label_store_v4", **kw)
    with pytest.raises(SystemExit, match="capex columns in fin_periods"):
        ls.build(t5.PROC, {"ext_doc_v1": [ext]}, "labels_20261120_r9", tmp_path / "b", schema="label_store_v5", company_release=runs, **kw)


def test_gross_margin_rows_still_go_to_rule_gm_under_v5():
    fin = fin_fixture()
    r = rec(family="gross_margin", unit="pct", low=1, high=2, span="gross margin of 1% to 2%")
    out = runmod.resolve_all([r], fin, pd.DataFrame({"cik": [CIK], "fye_month": [12]}), rule_version="resolve_v5")
    assert out.loc[0, "reason"] in rule_gm.REASONS + rule.REASONS and out.loc[0, "quantity"] == "gm_level_pct"
