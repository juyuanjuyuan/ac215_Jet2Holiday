"""Offline tests of the guidance block (src/predict/xguide.py) on one synthetic company: no licensed data, no network."""
import numpy as np
import pandas as pd
import pytest

from src.predict import xguide

CIK = "0000000001"
QUARTERS = [(2019, 1, 100.0, "2019-05-01"), (2019, 2, 110.0, "2019-08-01"), (2019, 3, 120.0, "2019-11-01"),
            (2019, 4, 130.0, "2020-02-14"), (2020, 1, 105.0, "2020-05-01"), (2020, 2, 115.0, "2020-08-01"),
            (2020, 3, 126.0, "2020-11-02")]
MENTIONS = [("FY2020", 480.0, 500.0, "2020-02-15"), ("FY2020", 480.01, 500.0, "2020-03-02"),   # reaffirmation (+0.001%)
            ("FY2020", 500.0, 520.0, "2020-05-01"),                                           # raise
            ("FY2020Q3", 125.0, 129.0, "2020-08-01"), ("FY2020Q4", 135.0, 139.0, "2020-08-01"),
            ("FY2020", 470.0, 490.0, "2020-11-02")]                                           # cut, after the snapshots below


def inputs():
    Q = pd.DataFrame([{"cik": CIK, "fy": y, "fq": q, "rev": v, "known": pd.Timestamp(d)} for y, q, v, d in QUARTERS])
    rows = pd.DataFrame([{"proposition_id": f"m{k}", "cik": CIK, "target_label": lab, "quantity": "level", "op": "between",
                          "guided_low": lo, "guided_high": hi, "t0_date": pd.Timestamp(d), "metric_family": "revenue"}
                         for k, (lab, lo, hi, d) in enumerate(MENTIONS)])
    X = pd.DataFrame([{"proposition_id": "c0", "cik": CIK, "target_label": "FY2020", "quantity": "level", "guided_low": 480.0,
                       "guided_high": 500.0, "tolerance": 0.0, "side": "ge", "t0_date": pd.Timestamp("2020-02-15"),
                       "target_is_fy": True}])
    cal = pd.DataFrame({"fy": [2020], "fq": [4]}, index=pd.Index([0], name="i"))
    dim = pd.DataFrame({"cik": [CIK], "fye_month": [12]})
    D = pd.DataFrame({"i": [0, 0, 0], "tau": pd.to_datetime(["2020-02-15", "2020-04-20", "2020-08-10"])})
    return D, X, cal, rows, Q, dim


def test_revision_classes():
    E = xguide.day_events(xguide.dynamic.mention_table(inputs()[3]))
    fy = E[E.key == "FY2020|level"].sort_values("known")
    assert np.isnan(fy.cls.iloc[0]) and list(fy.cls.iloc[1:]) == [0.0, 1.0, -1.0]   # initiation, reaffirm, raise, cut
    assert E[E.key == "FY2020Q3|level"].cls.isna().all()                           # a first mention is an initiation


def test_implied_full_year_from_actuals_and_quarterly_guidance():
    F = xguide.block(*inputs(), n_verify=3)
    r = F.iloc[2]                                     # 2020-08-10: Q1 and Q2 reported, Q3 and Q4 guided
    assert r.xg_nact == 2 and r.xg_fy_guided_share == 1.0
    assert r.xg_impl_rel == pytest.approx(100 * ((105 + 115 + 127 + 137) / 480 - 1))
    assert r.xg_impl_strict_rel == r.xg_impl_rel
    assert r.xg_co_raise_180 == 1 and r.xg_co_raise_90 == 0 and r.xg_co_reaff_180 == 1
    assert r.xg_own_low_rel == pytest.approx(100 * (500 / 480 - 1)) and r.xg_own_width_chg == 0.0


def test_nothing_after_the_snapshot_is_used():
    D, X, cal, rows, Q, dim = inputs()
    F = xguide.block(D, X, cal, rows, Q, dim)
    assert (F.xguide_known <= D.tau).all()
    r = F.iloc[1]                                     # 2020-04-20: before the raise of 2020-05-01 and the Q1 report
    assert r.xg_co_raise_180 == 0 and r.xg_nact == 0
    assert r.xg_own_low_rel == pytest.approx(100 * (480.01 / 480 - 1))   # the reaffirmation of 2020-03-02, not the later raise
    late = rows.assign(t0_date=rows.t0_date.where(rows.t0_date < pd.Timestamp("2020-04-21"), pd.Timestamp("2021-01-01")))
    G = xguide.block(D, X, cal, late, Q[Q.known < pd.Timestamp("2020-04-21")], dim)    # later data removed: same row
    pd.testing.assert_series_equal(F.iloc[1], G.iloc[1], check_names=False)


def test_guidance_that_is_not_total_revenue_is_ignored():
    D, X, cal, rows, Q, dim = inputs()
    seg = rows.copy()
    seg.loc[seg.target_label == "FY2020Q4", ["guided_low", "guided_high"]] = [5.0, 7.0]     # a segment, not total revenue
    r = xguide.block(D, X, cal, seg, Q, dim).iloc[2]
    assert r.xg_fy_guided_share == 0.5                 # Q4 falls back to the naive estimate
    assert r.xg_impl_strict_rel != r.xg_impl_strict_rel   # NaN: not every remaining quarter is guided
