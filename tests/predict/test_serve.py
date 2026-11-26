"""serve.py (M4-11.5): expected release, serving point and the live table. Offline, synthetic rows only."""
import json

import numpy as np
import pandas as pd

from src.predict import serve

DIM = pd.DataFrame({"cik": ["A", "B"], "fye_month": [12, 12]})


def ts(s):
    return pd.Timestamp(s)


def test_release_history_lags_and_order():
    rel = {("A", 2025, 1): ts("2025-04-30"), ("A", 2025, 4): ts("2026-02-10"), ("B", 2025, 2): ts("2025-08-05"),
           ("A", 2025, 2): ts("2025-06-15"),        # before its period end (2025-06-30): not a release of that period
           ("Z", 2025, 1): ts("2025-05-01")}        # no fiscal year end: left out
    h = serve.release_history(rel, DIM)
    assert list(zip(h.cik, h.fq)) == [("A", 1), ("B", 2), ("A", 4)]          # sorted by release
    assert h.period_end.tolist() == [ts("2025-03-31"), ts("2025-06-30"), ts("2025-12-31")]
    assert h.lag.tolist() == [30.0, 36.0, 41.0]


def test_company_median_of_last_four_before_the_snapshot_then_pooled():
    rows = [("A", 2024, q, ts(e), ts(r)) for q, e, r in [(1, "2024-03-31", "2024-04-20"), (2, "2024-06-30", "2024-07-20"),
                                                         (3, "2024-09-30", "2024-10-30"), (4, "2024-12-31", "2025-02-14")]]
    rows += [("A", 2025, 1, ts("2025-03-31"), ts("2025-05-10")), ("B", 2025, 1, ts("2025-03-31"), ts("2025-04-15"))]
    h = pd.DataFrame(rows, columns=["cik", "fy", "fq", "period_end", "release"]).sort_values("release").reset_index(drop=True)
    h["lag"] = (h.release - h.period_end).dt.days.astype(float)
    r = serve.Releases(h)
    # A's quarters before 2025-05-10 (that day's release is not yet public): lags 20, 20, 30, 45 -> median 25
    assert r.lag("A", False, ts("2025-05-10")) == 25.0
    # the day after: the last four are 20, 30, 45, 40 -> 35
    assert r.lag("A", False, ts("2025-05-11")) == 35.0
    # full year: only fourth-quarter releases (A 2024 Q4, lag 45)
    assert r.lag("A", True, ts("2025-06-01")) == 45.0
    # B has no full-year release yet: the pooled median over every company's fourth quarters public by then (45)
    assert r.lag("B", True, ts("2025-06-01")) == 45.0
    # nothing public yet
    assert np.isnan(r.lag("A", False, ts("2024-01-01")))


def test_serving_point_rule_r2():
    assert serve.serving_point(True, float("nan")) == "t0"
    assert [serve.serving_point(False, d) for d in (200, 90, 89, 30, 29, 7, 0, -5)] == ["90", "90", "30", "30", "7", "7", "7", "7"]
    assert serve.serving_point(False, float("nan")) is None


def test_serve_points_from_the_period_end_and_the_lag():
    h = pd.DataFrame({"cik": ["A"], "fy": [2024], "fq": [4], "period_end": [ts("2024-12-31")], "release": [ts("2025-02-09")]})
    h["lag"] = 40.0
    D = pd.DataFrame({"i": [0, 0, 0], "cik": ["A"] * 3, "target_is_fy": [True] * 3, "is_t0": [True, False, False],
                      "tau": [ts("2025-03-01"), ts("2025-10-01"), ts("2026-01-20")]})
    cal = pd.DataFrame({"period_end": [ts("2025-12-31")]}, index=[0])
    out = serve.serve_points(D, cal, serve.Releases(h))
    assert out.expected_release.tolist() == [ts("2026-02-09")] * 3
    assert out.days_to_expected_release.tolist() == [345.0, 131.0, 20.0]
    assert out.point.tolist() == ["t0", "90", "7"]


def test_table_latest_previous_history_and_not_available():
    X = pd.DataFrame({"proposition_id": ["p0", "p1"], "cik": ["A", "A"], "target_is_fy": [True, False], "label_run_id": ["L", "L"],
                      "t0_date": [ts("2026-01-05"), ts("2026-02-01")], "target_label": ["FY2026", "Q1 FY2026"],
                      "quantity": ["level", "level"], "op": ["between", "between"], "guided_low": [1.0, 1.0],
                      "guided_high": [2.0, 2.0]}, index=[0, 1])
    D = pd.DataFrame({"i": [0, 0, 1], "tau": [ts("2026-01-05"), ts("2026-01-12"), ts("2026-02-01")], "point": ["t0", "90", None],
                      "p": [0.8, 0.7, np.nan], "expected_release": [ts("2027-02-09")] * 3})
    M = pd.DataFrame(columns=["proposition_id", "cik", "target_label", "quantity", "op", "guided_low", "guided_high", "mid", "known"])
    Q = pd.DataFrame({"cik": ["A"], "known": [ts("2026-01-10")], "accession": ["acc1"]})
    L = serve.table(D, X, M, Q, "B2p", "m4-11-b2p:bundle", released=pd.Series([pd.NaT, pd.NaT], index=[0, 1]))
    a, b = L.set_index("first_issue_id").loc["p0"], L.set_index("first_issue_id").loc["p1"]
    assert a.status == "available" and a.p_fulfilled == 0.7 and a.horizon == "90" and a.as_of == "2026-01-12"
    assert a.previous_p_fulfilled == 0.8 and a.previous_horizon == "t0" and a.expected_release == "2027-02-09"
    assert json.loads(a.changes) == [{"date": "2026-01-10", "kind": "quarter_reported", "source_id": "acc1"}]
    assert [h["horizon"] for h in json.loads(a.history)] == ["t0", "90"]
    assert b.status == "not_available" and a.kind == "full_year" and b.kind == "single_quarter"


def test_a_stale_latest_consensus_makes_the_claim_not_available():
    """M4-11.6 freshness gate: the latest scored snapshot's consensus is too old, so the claim is not available with the gate's
    reason, even though an earlier snapshot had a fresh consensus and a probability."""
    X = pd.DataFrame({"proposition_id": ["c1"], "cik": ["0000000001"], "target_is_fy": [False], "label_run_id": ["labels_x"],
                      "t0_date": [pd.Timestamp("2026-06-01")]}, index=[0])
    D = pd.DataFrame({"i": [0, 0], "tau": pd.to_datetime(["2026-08-01", "2026-11-20"]), "point": ["90", "30"],
                      "p": [0.7, np.nan], "expected_release": pd.to_datetime(["2026-12-15", "2026-12-15"]),
                      "gate": [None, "analyst consensus older than 45 days (latest I/B/E/S statistics 2026-08-20)"]})
    T = serve.table(D, X, None, None, "consensus", "m4-11-consensus:x")
    assert T.status.tolist() == ["not_available"] and T.reason.iloc[0].startswith("analyst consensus older than 45 days")
    # every column even when no claim is available (test run 9: the combined table had only the base columns, and the API bundle
    # builder refused it)
    assert T.columns.tolist() == serve.TABLE_COLUMNS and T.p_fulfilled.dtype == float and T.p_fulfilled.isna().all()


def test_serving_loader_joins_pulls_and_opens_the_table_end(tmp_path):
    from src.predict import consensus
    base = {"fiscalp": "QTR", "fpedats": "2026-09-30", "medest": 10.0, "stdev": 1.0, "numest": 5, "numup": 0, "numdown": 0,
            "actual": None, "anndats_act": None}
    pd.DataFrame([{"ticker": "AAA", "statpers": "2024-12-19", **base}]).to_parquet(tmp_path / consensus.DEV_FILE)
    pd.DataFrame([{"ticker": "AAA", "statpers": "2026-08-20", **base}, {"ticker": "AAA", "statpers": "2024-12-19", **base}]
                 ).to_parquet(tmp_path / "ibes_sal_summary_live.parquet")
    pd.DataFrame({"ticker": ["AAA", "BBB"], "cik10": ["1", "2"], "score": [1, 1], "sdate": ["2010-01-01", "2010-01-01"],
                  "edate": ["2025-12-31", "2020-06-30"]}).to_parquet(tmp_path / consensus.LINKS_FILE)
    summ, links = consensus.load_ibes_serving(str(tmp_path))
    assert sorted(summ.statpers.dt.date.astype(str)) == ["2024-12-19", "2026-08-20"]            # one row per statistics date
    assert links.set_index("ticker").edate.dt.year.to_dict() == {"AAA": 2099, "BBB": 2020}       # only the table-end link is opened


def test_horizon_gate_hides_t0_and_far_snapshots():
    D = pd.DataFrame({"point": ["t0", "90", "90", "30", "7"], "days_to_expected_release": [200.0, 120.0, 90.0, 40.0, 5.0],
                      "gate": [None, None, None, "analyst consensus older than 120 days", None]})
    g = serve.horizon_gate(D, 90).gate
    assert g.iloc[0].startswith("shown only within 90 days") and g.iloc[1].startswith("shown only within 90 days")
    assert pd.isna(g.iloc[2]) and pd.isna(g.iloc[4])                     # 90 days out and nearer: shown
    assert g.iloc[3] == "analyst consensus older than 120 days"          # the freshness reason is kept


def test_development_differences_allow_only_tiny_value_gaps():
    from src.predict import predictor
    f = pd.DataFrame({c: ["x"] * 3 for c in predictor.PRED_COLUMNS})
    for c in serve.VALUE_COLS + ("p_fulfilled",):
        f[c] = [1.0, 2.0, np.nan]
    a = f.copy()
    a["value_q50"] = [1.0 + 4e-13, 2.0, np.nan]                     # last digits, as between macOS and Linux
    differ, gaps = serve.development_differences(a, f)
    assert differ == [] and 0 < gaps["value_q50"] < 1e-12
    a["value_q90"] = [1.0, 2.0 * (1 + 1e-6), np.nan]               # a real change in a value quantile
    a["p_fulfilled"] = [1.0 + 4e-13, 2.0, np.nan]                  # p must stay exactly equal
    a["cik"] = ["x", "y", "x"]
    assert serve.development_differences(a, f)[0] == ["cik", "value_q90", "p_fulfilled"]
