"""ADR-0041 analyst benchmark (src/predict/consensus.py). Offline: synthetic I/B/E/S-shaped frames; no licensed file is read."""
import numpy as np
import pandas as pd
import pytest

from src.predict import consensus, dynamic

T = pd.Timestamp
A = "0000000001"


def claims():
    """Claim 0: FY2019 level revenue, threshold $100m. Claim 1: Q3 2019 growth, threshold 5 %."""
    return pd.DataFrame({"proposition_id": ["c0", "c1"], "cik": [A, A], "quantity": ["level", "yoy_pct"], "guided_low": [100e6, 5.0],
                         "guided_high": [110e6, 5.0], "tolerance": [0.0, 0.0], "side": ["ge", "ge"], "target_is_fy": [True, False]})


def cal():
    return pd.DataFrame({"period_end": [T("2019-12-31"), T("2019-09-30")]}, index=[0, 1])


def summ():
    rows = [  # ticker, statpers, fiscalp, fpedats, medest ($m), stdev, numest, numup, numdown, actual, anndats_act
        ("AAA", "2019-03-14", "ANN", "2019-12-31", 104.0, 2.0, 10, 1, 0, None, None),
        ("AAA", "2019-04-18", "ANN", "2019-12-31", 106.0, 2.0, 10, 3, 1, None, None),
        ("AAA", "2019-05-16", "ANN", "2019-12-31", 99.0, 4.0, 11, 0, 5, None, None),
        ("AAA", "2018-10-18", "QTR", "2018-09-30", 20.0, 1.0, 8, 0, 0, 21.0, "2018-10-25"),   # prior-year Q3, actual 21
        ("AAA", "2019-07-18", "QTR", "2019-09-30", 22.68, 1.0, 8, 0, 0, None, None),
    ]
    df = pd.DataFrame(rows, columns=["ticker", "statpers", "fiscalp", "fpedats", "medest", "stdev", "numest", "numup", "numdown",
                                     "actual", "anndats_act"])
    for c in ("statpers", "fpedats", "anndats_act"):
        df[c] = pd.to_datetime(df[c])
    return df


def links(start="2010-01-01", end="2030-12-31"):
    return pd.DataFrame({"ticker": ["AAA"], "cik10": [A], "score": [1.0], "sdate": [T(start)], "edate": [T(end)]})


def snaps(i, taus, g_mid=0.0):
    return pd.DataFrame({"i": [i] * len(taus), "tau": [T(t) for t in taus], "g_latest_mid_rel": [g_mid] * len(taus)})


def test_a_snapshot_uses_the_latest_consensus_dated_on_or_before_it():
    S = snaps(0, ["2019-03-13", "2019-04-17", "2019-04-18", "2019-06-01"], g_mid=5.0)
    C = consensus.consensus_block(S, claims(), cal(), summ(), links())
    assert np.isnan(C.c_rel.iloc[0])                                    # before the first statistics date
    assert C.c_rel.iloc[1:].round(6).tolist() == [4.0, 6.0, -1.0]       # 104, 106, 99 against the $100m threshold
    assert C.c_vs_guide.iloc[2] == pytest.approx(1.0)                   # 6 % against a latest guidance midpoint at +5 %
    assert C.c_net_rev.iloc[2] == pytest.approx(0.2) and C.c_chg_1m.iloc[2] == pytest.approx(100 * (106 / 104 - 1))
    assert (C.c_known.dropna() <= S.tau[C.c_known.notna()]).all()


def test_a_lag_uses_the_consensus_as_it_stood_that_many_days_before():
    """M4-11.6 staleness test: with lag_days=30 a snapshot on 2019-06-01 sees only statistics dated by 2019-05-02 (106, not 99)."""
    S = snaps(0, ["2019-06-01", "2019-04-10"])
    C = consensus.consensus_block(S, claims(), cal(), summ(), links(), lag_days=30)
    assert C.c_rel.iloc[0] == pytest.approx(6.0) and C.c_age_days.iloc[0] == (T("2019-06-01") - T("2019-04-18")).days
    assert np.isnan(C.c_rel.iloc[1])                                    # nothing dated by 2019-03-11
    assert (C.c_known.dropna() <= S.tau[C.c_known.notna()] - pd.Timedelta(days=30)).all()


def test_a_growth_claim_needs_the_prior_actual_announced_by_the_snapshot():
    S = snaps(1, ["2018-10-24", "2019-07-18"])
    C = consensus.consensus_block(S, claims(), cal(), summ(), links())
    assert np.isnan(C.c_rel.iloc[0])                                    # no consensus for the target quarter yet
    assert C.c_rel.iloc[1] == pytest.approx(100 * (22.68 / 21 - 1) - 5.0)


def test_no_valid_link_means_no_consensus():
    S = snaps(0, ["2019-06-01"])
    C = consensus.consensus_block(S, claims(), cal(), summ(), links(end="2019-01-01"))
    assert C[consensus.CONS].isna().all(axis=None)


def test_the_development_pull_must_end_before_the_held_out_period(tmp_path):
    s = summ()
    s.to_parquet(tmp_path / consensus.DEV_FILE)
    links().to_parquet(tmp_path / consensus.LINKS_FILE)
    assert len(consensus.load_ibes(str(tmp_path))[0]) == len(s)
    s.loc[0, "statpers"] = T("2025-01-16")
    s.to_parquet(tmp_path / consensus.DEV_FILE)
    with pytest.raises(AssertionError, match="held-out"):
        consensus.load_ibes(str(tmp_path))


def test_the_three_models_use_the_declared_features():
    qn = dynamic.q_nums()
    assert consensus.model_features("consensus", qn) == (dynamic.TIME + consensus.CONS,) * 2
    assert consensus.model_features("dynamic", qn) == (dynamic.FY_NUMS, qn)
    assert consensus.model_features("both", qn) == (dynamic.FY_NUMS + consensus.CONS, qn + consensus.CONS)
    assert not set(consensus.CONS) & set(dynamic.FY_NUMS + qn)        # the dynamic model has no consensus input
    with pytest.raises(ValueError):
        consensus.model_features("analyst", qn)


def test_the_headline_says_beat_only_when_the_interval_is_below_zero():
    rng = np.random.default_rng(0)
    n = 400
    y = (rng.uniform(size=n) < 0.8).astype(int)
    T_ = pd.DataFrame({"i": np.arange(n), "cik": [f"c{k % 40}" for k in range(n)], "point": "30", "target_is_fy": True, "g_n_update": 0,
                       "fulfilled": y, "c_rel": 1.0, "p_base": 0.8, "p_consensus": np.where(y == 1, 0.7, 0.4)})
    T_["p_dynamic"] = np.where(y == 1, 0.95, 0.05)                    # much sharper than the consensus model
    T_["p_both"] = T_.p_dynamic
    M = consensus.metrics(T_, n_boot=200)
    h = M["headline_adr_0041"]
    assert h["beats_consensus"] == {"dynamic - consensus": True, "both - consensus": True} and h["n_claims"] == n
    T_["p_dynamic"] = T_.p_consensus                                  # identical: no beat
    assert consensus.metrics(T_, n_boot=200)["headline_adr_0041"]["beats_consensus"]["dynamic - consensus"] is False
