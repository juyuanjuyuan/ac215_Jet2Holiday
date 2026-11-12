"""Gross-margin rule (ADR-0033, M3-01.4). Offline, tiny inline fin_periods fixtures (built on test_rule's helpers)."""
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
from src.resolve import rule_gm  # noqa: E402
from src.resolve import run as runmod  # noqa: E402
from tests.resolve.test_rule import CIK, FYE, period  # noqa: E402

D = dt.date


def gm(row, gp, filed, *, yoy=None, kyoy=None, qoq=None, kqoq=None, status="resolved", reason=None):
    rev = row["revenue_first_reported"]
    row.update(gp_first_reported=float(gp), gross_margin=gp / rev, gm_source="GrossProfit", gm_concept="GrossProfit",
               gm_first_accn=row["revenue_first_accn"], gm_first_filed_date=filed, known_date_gm=filed,
               gm_yoy_delta=np.nan if yoy is None else yoy, known_date_gm_yoy=kyoy,
               gm_qoq_delta=np.nan if qoq is None else qoq, known_date_gm_qoq=kqoq, gm_status=status, gm_reason=reason)
    return row


def fin_fixture() -> pd.DataFrame:
    rows = [
        gm(period("FY", 2020, 4, D(2020, 1, 1), D(2020, 12, 31), 1000, D(2021, 2, 10)), 400, D(2021, 2, 10)),        # 40.0 %
        gm(period("FY", 2021, 4, D(2021, 1, 1), D(2021, 12, 31), 1100, D(2022, 2, 10)), 462, D(2022, 2, 10),          # 42.0 %
           yoy=0.02, kyoy=D(2022, 2, 10)),
        gm(period("Q", 2021, 2, D(2021, 4, 1), D(2021, 6, 30), 250, D(2021, 7, 28)), 95, D(2021, 7, 28)),             # 38.0 %
        gm(period("Q", 2021, 3, D(2021, 7, 1), D(2021, 9, 30), 275, D(2021, 10, 27)), 110, D(2021, 10, 27),           # 40.0 %
           qoq=0.02, kqoq=D(2021, 10, 27)),
        period("FY", 2022, 4, D(2022, 1, 1), D(2022, 12, 31), 1200, D(2023, 2, 10)),                                  # no cost concept
    ]
    rows[-1].update(gm_status="unresolvable", gm_reason="no_cost_concept")
    for r in rows:
        r.setdefault("gm_status", "resolved")
        r.setdefault("gm_reason", None)
    fin = pd.DataFrame(rows)
    return fin.drop(columns=[c for c in xbrl.FUTURE_COLS if c in fin.columns])


LAST_KNOWN = {CIK: D(2023, 2, 10)}


def rec(label="FY2021", ctype="level", unit="pct", op="between", value=None, low=None, high=None, *, direction="none",
        t0="2021-02-15", basis="GAAP", tier=3, span="Gross margin between 41% and 43%", base=None):
    return {
        "proposition_id": "g1#1", "cik": CIK, "is_forward_looking": True, "raw_span": span,
        "source": {"doc_type": "8-K", "accession": "a-1", "sent_id": "g1", "t0_date": t0},
        "metric": {"family": "gross_margin", "concept": None, "basis": basis}, "direction": direction,
        "target_period": {"label": label, "kind": "explicit", "quarters_ahead": None},
        "comparison": {"type": ctype, "base_period": base},
        "magnitude": {"op": op, "value": value, "low": low, "high": high, "unit": unit, "source": "stated"},
        "conditionality": "unconditional", "resolvability_tier": tier, "unscorable_reason": None,
    }


def resolve(r):
    return rule_gm.resolve_gm(r, fin_fixture(), FYE, LAST_KNOWN)


def test_margin_level_range_met_and_missed():
    out = resolve(rec(low=41, high=43))
    assert (out["quantity"], out["verdict"]) == ("gm_level_pct", "fulfilled") and out["realized"] == pytest.approx(42.0)
    assert out["resolved_at"] == D(2022, 2, 10) and out["target_value"] == pytest.approx(0.42) and out["target_revenue"] is None
    assert resolve(rec(low=42.5, high=44))["verdict"] == "not_fulfilled"


def test_point_level_tolerance_half_a_point():
    assert resolve(rec(op="=", value=42.4))["verdict"] == "fulfilled"
    assert resolve(rec(op="=", value=42.6))["verdict"] == "not_fulfilled"


def test_margin_change_in_bps_and_a_stated_decrease_is_negated():
    out = resolve(rec(ctype="yoy", unit="bps", low=100, high=300, span="gross margin up 100 to 300 basis points"))
    assert (out["quantity"], out["verdict"]) == ("gm_yoy_bps", "fulfilled") and out["realized"] == pytest.approx(200)
    assert out["base_value"] == pytest.approx(0.40)
    down = resolve(rec(ctype="yoy", unit="bps", low=50, high=100, direction="decrease", span="gross margin down 50 to 100 bps"))
    assert (down["guided_low"], down["guided_high"]) == (-100, -50) and down["verdict"] == "fulfilled"


def test_quarter_on_quarter_bps():
    out = resolve(rec(label="FY2021Q3", ctype="qoq", unit="bps", op=">=", value=150, t0="2021-07-30",
                      span="sequential gross margin improvement of at least 150 bps"))
    assert (out["quantity"], out["verdict"], out["realized"]) == ("gm_qoq_bps", "fulfilled", pytest.approx(200))


def test_gross_profit_dollars_and_growth():
    out = resolve(rec(unit="usd", op="=", value=465, span="gross profit of approximately $465"))
    assert (out["quantity"], out["verdict"]) == ("gp_level_usd", "fulfilled")              # 462 >= 465 - 1 %
    g = resolve(rec(ctype="yoy", unit="pct", low=10, high=20, span="gross profit growth of 10% to 20%"))
    assert (g["quantity"], g["verdict"]) == ("gp_yoy_pct", "fulfilled") and g["realized"] == pytest.approx(15.5)
    assert g["base_value"] == pytest.approx(400)


@pytest.mark.parametrize("kw,reason", [
    (dict(basis="non_GAAP"), "non_gaap_basis"),
    (dict(tier=2), "tier_below_3"),
    (dict(span="Product gross margin between 41% and 43%"), "segment_metric"),
    (dict(span="our Chicken segment's gross margin of 9-11%"), "segment_metric"),
    (dict(ctype="yoy", unit="pct", low=1, high=2, span="gross margin up 1% to 2%"), "unit_not_supported_v1"),
    (dict(label="FY2022"), "gm_unresolvable"),
    (dict(label="FY2023"), "not_yet_reported"),
    (dict(label="FY2021", t0="2022-03-01"), "target_period_ended_before_t0"),
])
def test_reasons(kw, reason):
    args = dict(low=41, high=43)
    args.update(kw)
    assert resolve(rec(**args))["reason"] == reason


def test_unresolvable_keeps_gm_reason():
    out = resolve(rec(label="FY2022", low=41, high=43))
    assert out["gm_reason"] == "no_cost_concept" and out["verdict"] == "indeterminate"


def test_basis_unclear_is_scored():
    assert resolve(rec(low=41, high=43, basis="unclear"))["verdict"] == "fulfilled"


def test_v1_keeps_revenue_rows_identical_to_v0_on_the_sample():
    proc = REPO / "data/sample/processed"
    fin = runmod.load_fin(proc)
    dim = pd.read_parquet(proc / "dim_company.parquet")
    recs = runmod.load_records([REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"])
    v0 = runmod.resolve_all(recs, fin, dim)
    v1 = runmod.resolve_all(recs, fin, dim, rule_version="resolve_v1")
    assert list(v1.columns) == list(v0.columns) + list(rule_gm.EXTRA_COLUMNS)
    fam = {r["proposition_id"]: (r.get("metric") or {}).get("family") for r in recs}
    keep = v0["proposition_id"].map(fam) != "gross_margin"
    pd.testing.assert_frame_equal(v0[keep].reset_index(drop=True), v1.loc[keep, list(v0.columns)].reset_index(drop=True))
    g = v1[~keep]
    from src.resolve import rule
    assert len(g) and set(g["reason"].dropna()) <= set(rule_gm.REASONS) | set(rule.REASONS)
    assert (g.loc[g.verdict.isin(["fulfilled", "not_fulfilled"]), "resolved_at"]
            > g.loc[g.verdict.isin(["fulfilled", "not_fulfilled"]), "t0_date"]).all()


def test_unknown_rule_version():
    with pytest.raises(ValueError):
        runmod.resolve_all([], pd.DataFrame({"cik": [], "revenue_first_filed_date": []}), pd.DataFrame({"cik": [], "fye_month": []}),
                           rule_version="resolve_v9")
