"""M4-11 dynamic probability (src/predict/dynamic.py). Offline: synthetic claims, mentions and quarters; no GCS, no gitignored input."""
import json

import numpy as np
import pandas as pd
import pytest

from src.predict import dynamic

T = pd.Timestamp
A, B, C = "0000000001", "0000000002", "0000000003"


def claims():
    """Claim 0: company A, FY2019 level revenue, issued 2019-02-01. Claim 1: company A, Q3 2019 growth, issued 2019-08-01."""
    return pd.DataFrame({
        "proposition_id": ["c0", "c1"], "cik": [A, A], "target_label": ["FY2019", "FY2019Q3"], "quantity": ["level", "yoy_pct"],
        "op": ["between", ">="], "guided_low": [100.0, 5.0], "guided_high": [110.0, 5.0], "tolerance": [0.0, 0.0],
        "side": ["ge", "ge"], "midpoint": [105.0, 5.0], "t0_date": [T("2019-02-01"), T("2019-08-01")],
        "resolved_at": [T("2020-02-20"), T("2019-11-05")], "target_is_fy": [True, False], "fulfilled": [1, 0], "year": [2019, 2019],
        "doc_type": ["8-K", "8-K"], "conditionality": ["none", "none"], "label_run_id": ["fx", "fx"]})


def mentions():
    rows = [  # (pid, cik, label, quantity, op, lo, hi, t0)
        ("c0", A, "FY2019", "level", "between", 100.0, 110.0, "2019-02-01"),     # the claim itself
        ("m1", A, "FY2019", "level", "between", 100.0, 110.0, "2019-05-02"),     # reaffirmation
        ("m2", A, "FY2019", "level", "between", 104.0, 112.0, "2019-08-01"),     # update (raised)
        ("m3", A, "FY2019", "level", "between", 101.0, 103.0, "2019-07-01"),     # an update accepted before m2
        ("g1", A, "FY2019", "level", "between", 9.0, 9.5, "2019-06-01"),         # another metric: never linked
    ]
    df = pd.DataFrame(rows, columns=["proposition_id", "cik", "target_label", "quantity", "op", "guided_low", "guided_high", "t0_date"])
    df["t0_date"] = pd.to_datetime(df.t0_date)
    df["metric_family"] = ["revenue", "revenue", "revenue", "revenue", "gross_margin"]
    return df


def fin():
    """Company A quarters of FY2018-FY2019 and company B / C quarters of 2019 (calendar fiscal years), first reported 35 days after
    each quarter end."""
    rows = []
    for cik, base in ((A, 100.0), (B, 50.0), (C, 80.0)):
        for fy in (2018, 2019):
            for fq in (1, 2, 3, 4):
                end = T(year=fy, month=3 * fq, day=1) + pd.offsets.MonthEnd(0)
                rows.append({"cik": cik, "period_type": "Q", "period_status": "ok", "revenue_concept_suspect": False,
                             "fiscal_year": fy, "fiscal_quarter": fq, "period_end": end, "known_date_revenue": end + pd.Timedelta(days=35),
                             "revenue_first_reported": base * (1.1 if fy == 2019 else 1.0) / 4, "revenue_first_accn": f"{cik}-{fy}-{fq}"})
    return pd.DataFrame(rows)


def setup():
    X = claims()
    dim = pd.DataFrame({"cik": [A, B, C], "fye_month": [12, 12, 12], "sic2": ["73", "73", "28"]})
    filings = pd.DataFrame({"cik": [A, A], "source_type": ["8-K-2.02", "8-K-2.02"], "fiscal_year": [2019, 2019],
                            "fiscal_quarter": [4, 3], "period_basis": ["ok", "ok"], "t0_date": [T("2020-02-03"), T("2019-10-24")]})
    cal = dynamic.calendar(X, dim, dynamic.release_dates(filings))
    return X, cal, dynamic.quarters(fin()), dict(zip(dim.cik, dim.sic2))


def test_target_period_uses_the_fiscal_year_end_month():
    assert dynamic.target_period("FY2019", 12)[2:] == (T("2019-01-01"), T("2019-12-31"))
    fy, fq, start, end = dynamic.target_period("FY2019Q2", 9)        # fiscal year ending in September: Q2 is January to March
    assert (fy, fq, start, end) == (2019, 2, T("2019-01-01"), T("2019-03-31"))
    assert np.isnan(dynamic.target_period("FY2019", None)[0]) and np.isnan(dynamic.target_period("H1 2019", 12)[0])


def test_release_is_the_earnings_8k_after_the_period_and_before_the_xbrl_report():
    X, cal, _, _ = setup()
    assert cal.loc[0, ["release", "release_basis"]].tolist() == [T("2020-02-03"), "release"]
    assert cal.loc[1, ["release", "release_basis"]].tolist() == [T("2019-10-24"), "release"]
    X.loc[1, "resolved_at"] = T("2019-10-20")                      # an 8-K after the XBRL report is not the release
    cal2 = dynamic.calendar(X, pd.DataFrame({"cik": [A], "fye_month": [12]}), {(A, 2019, 3): T("2019-10-24")})
    assert cal2.loc[1, ["release", "release_basis"]].tolist() == [T("2019-10-20"), "xbrl"]


def test_snapshots_run_from_t0_to_the_day_before_the_release_with_the_evaluation_points():
    d = dynamic.snapshot_dates(T("2019-08-01"), T("2019-10-24"))
    taus = [t for t, _ in d]
    assert taus[0] == T("2019-08-01") and max(taus) < T("2019-10-24")
    assert {k for _, k in d} >= {1, 7, 14, 30, 60} and 90 not in {k for _, k in d}     # 90 days before is before t0
    assert dynamic.snapshot_dates(T("2019-10-24"), T("2019-10-24")) == []
    assert dynamic.live_dates(T("2026-10-01"), T("2026-10-20")) == [T("2026-10-01"), T("2026-10-08"), T("2026-10-15"), T("2026-10-20")]
    assert dynamic.live_dates(T("2026-10-21"), T("2026-10-20")) == []


def test_a_later_mention_counts_from_its_acceptance_date_and_other_metrics_never_link():
    X, cal, _, _ = setup()
    S = pd.DataFrame({"i": [0, 0, 0, 0, 0], "tau": [T("2019-05-01"), T("2019-05-02"), T("2019-06-30"), T("2019-07-01"), T("2019-08-01")]})
    G = dynamic.guide_block(S, X, dynamic.mention_table(mentions()))
    assert G[["g_n_reaffirm", "g_n_update"]].values.tolist() == [[0, 0], [1, 0], [1, 0], [1, 1], [1, 2]]
    assert (G.g_known.dropna() <= S.tau[G.g_known.notna()]).all()
    # latest midpoint relative to the threshold 100: m2's midpoint 108 -> +8 %; lowest midpoint 102 (m3) -> +2 %
    assert G.g_latest_mid_rel.iloc[-1] == pytest.approx(8.0) and G.g_min_mid_rel.iloc[-1] == pytest.approx(2.0)
    assert G.g_last_change.iloc[-1] == 1.0 and G.g_last_change.iloc[3] == -1.0


def test_own_progress_sees_a_quarter_only_once_its_xbrl_report_is_public():
    X, cal, Q, _ = setup()
    q1_known = T("2019-03-31") + pd.Timedelta(days=35)
    S = pd.DataFrame({"i": [0, 0], "tau": [q1_known - pd.Timedelta(days=1), q1_known]})
    O = dynamic.own_block(S, X, cal, Q)
    assert O.o_nq_reported.tolist() == [0, 1]
    assert O.o_ytd_yoy.iloc[1] == pytest.approx(10.0)              # 2019 revenue is 10 % above 2018 in every quarter
    assert (O.o_known <= S.tau).all()


def test_peers_are_other_companies_known_by_tau_and_full_year_targets_get_none():
    X, cal, Q, sic2 = setup()
    q3_known = T("2019-09-30") + pd.Timedelta(days=35)
    S = pd.DataFrame({"i": [1, 1, 0], "tau": [q3_known - pd.Timedelta(days=1), q3_known, q3_known]})
    P = dynamic.peer_block(S, X, cal, Q, sic2)
    assert P.pq_n_mkt.iloc[0] == 0 and P.pq_n_mkt.iloc[1] == 2 and P.pq_n_s2.iloc[1] == 1     # B shares SIC 73 with A, C does not
    assert P.iloc[2][dynamic.PEER].isna().all()


def test_the_point_in_time_check_stops_a_feature_dated_after_its_snapshot():
    D = pd.DataFrame({"tau": [T("2019-05-01")], "g_known": [T("2019-05-02")], "o_known": [pd.NaT], "pq_known": [pd.NaT]})
    with pytest.raises(AssertionError, match="g_known"):
        dynamic.check_point_in_time(D)
    dynamic.check_point_in_time(D.assign(g_known=T("2019-05-01")))


def test_build_keeps_every_development_snapshot_before_its_release_and_outcome():
    X, cal, Q, sic2 = setup()
    D = dynamic.build(X, mentions(), cal, Q, sic2, dynamic.FY_NUMS)
    assert len(D) and (D.tau < D.i.map(cal.release)).all() and (D.tau < D.resolved_at).all()
    assert set(D.point.dropna()) <= set(dynamic.POINTS) and (D[D.is_t0].groupby("i").size() == 1).all()
    assert (D.days_since_t0 >= 0).all()


def test_weights_give_each_claim_one_in_total():
    d = pd.DataFrame({"i": [0, 0, 0, 1]})
    w = dynamic.weights(d)
    assert pd.Series(w).groupby(d.i).sum().tolist() == pytest.approx([1.0, 1.0])


def test_calibration_maps_are_increasing_and_stay_in_zero_one():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.05, 0.95, 400)
    y = (rng.uniform(size=400) < p).astype(int)
    for how in ("platt", "beta"):
        c = dynamic.fit_calibration(p, y, np.ones(400), how)
        q = dynamic.apply_calibration(np.linspace(0.05, 0.95, 50), c)
        assert (np.diff(q) > 0).all() and ((q > 0) & (q < 1)).all()
        assert json.loads(json.dumps(c)) == c


def _snapshot_frame(n_claims=60, seed=0):
    """Synthetic snapshots: the probability of fulfilment rises with g_latest_mid_rel."""
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_claims):
        fy, x = bool(i % 2), rng.normal()
        for k in range(4):
            rows.append({"i": i, "target_is_fy": fy, "quantity": "level", "op": "between", "doc_type": "8-K", "conditionality": "none",
                         "fulfilled": int(x + rng.normal(scale=0.5) > 0), "g_latest_mid_rel": x, **{c: 0.0 for c in dynamic.q_nums()
                                                                                                  if c != "g_latest_mid_rel"}})
    return pd.DataFrame(rows)


def test_a_saved_kind_model_records_its_boosters_prep_and_calibration(tmp_path):
    D = _snapshot_frame()
    tr, ca = D[D.i < 40], D[D.i >= 40]
    m = dynamic.KindModel("fy", dynamic.FY_NUMS).fit(tr, ca, seeds=(1, 2))
    p = m.predict(ca[ca.target_is_fy])
    assert ((p > 0) & (p < 1)).all() and m.n_train == 20
    spec = m.save(tmp_path)
    assert spec["boosters"] == ["fy_seed1.txt", "fy_seed2.txt"] and all((tmp_path / f).exists() for f in spec["boosters"])
    assert spec["calibration"]["how"] == "beta" and spec["monotone"]
    with pytest.raises(ValueError):
        dynamic.KindModel("half", [])


def test_events_list_what_became_public_in_the_window_newest_first():
    X, _, Q, _ = setup()
    ev = dynamic.events(X, dynamic.mention_table(mentions()), Q, 0, T("2019-04-30"), T("2019-07-01"))
    assert [(e["date"], e["kind"], e["source_id"]) for e in ev] == [
        ("2019-07-01", "guidance_updated", "m3"), ("2019-05-05", "quarter_reported", f"{A}-2019-1"),
        ("2019-05-02", "guidance_reaffirmed", "m1")]


def test_the_live_table_has_the_latest_snapshot_the_previous_one_and_the_history():
    X, _, Q, _ = setup()
    D = pd.DataFrame({"i": [0, 0, 0], "tau": [T("2019-02-01"), T("2019-02-08"), T("2019-05-02")], "target_is_fy": [True] * 3})

    class Const:
        def predict(self, d):
            return np.full(len(d), 0.8)
    L = dynamic.live_table(D, X, dynamic.mention_table(mentions()), Q, {"fy": Const(), "q": Const()}, "m4-11-dynamic:test")
    r = L.iloc[0]
    assert (r.as_of, r.previous_as_of, r.p_fulfilled, r.kind) == ("2019-05-02", "2019-02-08", 0.8, "full_year")
    assert [e["source_id"] for e in json.loads(r.changes)] == ["m1"]
    assert [h["as_of"] for h in json.loads(r.history)] == ["2019-02-01", "2019-02-08", "2019-05-02"]


def test_a_live_claim_whose_release_is_public_stops_the_day_before_it():
    X = claims().assign(resolved_at=pd.NaT)
    dim = pd.DataFrame({"cik": [A], "fye_month": [12]})
    cal = dynamic.calendar(X, dim, {(A, 2019, 3): T("2019-10-24"), (A, 2019, 4): T("2019-12-15")}, live=True)
    assert cal.loc[1, ["release", "release_basis"]].tolist() == [T("2019-10-24"), "release"]
    assert pd.isna(cal.loc[0, "release"])                          # an 8-K dated before the period ends is not its release
    assert dynamic.live_end(T("2019-11-30"), cal.loc[1, "release"]) == T("2019-10-23")
    assert dynamic.live_end(T("2019-11-30"), cal.loc[0, "release"]) == T("2019-11-30")
    S = dynamic.snapshots(X, cal, as_of=T("2019-11-30"))
    assert S[S.i == 1].tau.max() == T("2019-10-23") and S[S.i == 0].tau.max() == T("2019-11-30")


def test_the_live_table_says_when_the_release_is_already_public():
    X = claims()
    D = pd.DataFrame({"i": [0, 1], "tau": [T("2019-05-02"), T("2019-10-23")], "target_is_fy": [True, False]})

    class Const:
        def predict(self, d):
            return np.full(len(d), 0.5)
    L = dynamic.live_table(D, X, dynamic.mention_table(mentions()), dynamic.quarters(fin()), {"fy": Const(), "q": Const()}, "v",
                           released=pd.Series({0: pd.NaT, 1: T("2019-10-24")}))
    r = L.set_index("first_issue_id").released_on
    assert pd.isna(r["c0"]) and r["c1"] == "2019-10-24"           # missing is a null in the table (None or NaN by pandas version)
