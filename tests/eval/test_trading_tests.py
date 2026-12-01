"""M4-04.5, M4-04.6: Test 1 and Test 2 of the trading test (`src/eval/trading_tests.py`) on synthetic prices and factors. Offline: no
bucket, no licensed file. Known answers: a planted abnormal return, slope and alpha are recovered, and the clustered and Newey-West
standard errors equal a second computation written out with loops."""
import datetime as dt
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.eval import sessions
from src.eval import trading_events as te
from src.eval import trading_tests as tt
from src.eval.heldout import sha256
from src.predict import features

T = pd.Timestamp
CAL = sessions.Sessions()
DAYS = CAL.between("2021-01-04", "2025-12-31")
A, B, C, D = "0000000001", "0000000002", "0000000003", "0000000004"
PERMNO = {A: "10001", B: "10002", C: "10003", D: "10004"}
FACTORS = ["mktrf", "smb", "hml", "mktrf5", "smb5", "hml5", "rmw", "cma", "mom"]


def factors(seed: int = 0) -> pd.DataFrame:
    F = pd.DataFrame(np.random.default_rng(seed).normal(0, 0.01, (len(DAYS), len(FACTORS))), index=DAYS, columns=FACTORS)
    F["rf"], F["rf5"] = 0.0001, 0.0001
    return F


def series(first="2021-01-04", last="2025-12-31", value=0.001, delisting=False) -> tuple[pd.Series, set]:
    days = CAL.between(first, last)
    return pd.Series(value, index=days, dtype=float), ({days[-1]} if delisting else set())


def event(cid, cik, day0, *, t0="2023-01-10", p=0.9, pf=np.nan, split="development", family="revenue", status="ok", t1="covered",
          t2="covered", quantity="level", lo=100.0, hi=110.0, prices=None) -> dict:
    d0, entry = T(day0), CAL.after(T(t0) + pd.Timedelta(hours=17))
    est_first, est_last = CAL.shift(d0, te.EST_FIRST), CAL.shift(d0, te.EST_LAST)
    s = (prices or {}).get(cik, {}).get(PERMNO[cik])
    n_est = 0 if s is None else int(((s[0].index >= est_first) & (s[0].index <= est_last)).sum())
    return {"claim_id": cid, "split": split, "family": family, "cik": cik, "quantity": quantity, "guided_low": lo, "guided_high": hi,
            "t0_date": T(t0), "t0_at": T(t0) + pd.Timedelta(hours=17), "entry_day": entry, "day0": d0, "day1": CAL.shift(d0, 1),
            "day2": CAL.shift(d0, 2), "est_first": est_first, "est_last": est_last, "hold_sessions": CAL.position(CAL.shift(d0, 2)) -
            CAL.position(entry), "p": p, "p_families": pf, "status": status, "permno": PERMNO[cik], "t1_cov": t1 if status == "ok" else None,
            "n_est": n_est, "t1_model": "ff3", "t2_cov": t2 if status == "ok" else None}


LINKS = pd.DataFrame({"cik10": list(PERMNO), "permno": list(PERMNO.values()), "start": T("1990-01-01"), "end": pd.NaT})


# ---- Test 1: abnormal returns ---------------------------------------------------------------------------------------------------------
def test_car_recovers_a_planted_abnormal_return():
    """Returns that follow the three-factor model exactly, plus 1% on each day of the window: the CAR is 3%."""
    F = factors()
    r = F.rf + 0.0002 + 1.1 * F.mktrf + 0.4 * F.smb - 0.3 * F.hml
    d0 = T("2023-06-01")
    r[CAL.between(d0, CAL.shift(d0, 2))] += 0.01
    got = tt.car(r, d0, CAL.shift(d0, 2), CAL.shift(d0, -250), CAL.shift(d0, -30), F, CAL, "ff3")
    assert got == (pytest.approx(0.03, abs=1e-12), "ff3", 221)
    win = CAL.between(d0, CAL.shift(d0, 2))
    market = tt.car(r, d0, CAL.shift(d0, 2), CAL.shift(d0, -250), CAL.shift(d0, -30), F, CAL, "market_adjusted")
    assert market[:2] == (pytest.approx(float((r[win] - F.mktrf[win] - F.rf[win]).sum()), abs=1e-15), "market_adjusted")


def test_the_factor_model_keeps_its_intercept():
    """A company that earned 0.1% a day above the factors in the beta window is expected to go on: its window return is no surprise."""
    F = factors()
    r = F.rf + 0.001 + F.mktrf
    d0 = T("2023-06-01")
    assert tt.car(r, d0, CAL.shift(d0, 2), CAL.shift(d0, -250), CAL.shift(d0, -30), F, CAL, "ff3")[0] == pytest.approx(0.0, abs=1e-12)
    assert tt.car(r, d0, CAL.shift(d0, 2), CAL.shift(d0, -250), CAL.shift(d0, -30), F, CAL, "market_adjusted")[0] == pytest.approx(0.003)


def test_fewer_than_120_returns_in_the_beta_window_is_market_adjusted():
    F = factors()
    d0 = T("2023-06-01")
    r = (F.rf + F.mktrf)[CAL.shift(d0, -100):]                       # listed 100 sessions before day 0: 71 returns in [-250, -30]
    r[d0] += 0.02
    assert tt.car(r, d0, CAL.shift(d0, 2), CAL.shift(d0, -250), CAL.shift(d0, -30), F, CAL, "ff3") == (pytest.approx(0.02), "market_adjusted", 71)


@pytest.mark.parametrize("hole", ["return", "factor", "beta_factor"])
def test_car_stops_on_a_missing_day(hole):
    F = factors()
    r, d0 = F.rf + F.mktrf, T("2023-06-01")
    if hole == "return":
        r = r.drop(CAL.shift(d0, 1))
    elif hole == "factor":
        F.loc[CAL.shift(d0, 1), "smb"] = np.nan
    else:
        F.loc[CAL.shift(d0, -100), "hml"] = np.nan
    with pytest.raises(tt.Stop, match="window|beta window"):
        tt.car(r, d0, CAL.shift(d0, 2), CAL.shift(d0, -250), CAL.shift(d0, -30), F, CAL, "ff3")


def test_abnormal_returns_are_one_per_covered_claim_and_agree_with_the_table():
    F = factors()
    prices = {A: {PERMNO[A]: series()}, B: {PERMNO[B]: series()}}
    ev = pd.DataFrame([event("a1", A, "2023-06-01", prices=prices), event("a2", A, "2023-06-01", prices=prices),
                       event("b1", B, "2023-07-03", prices=prices, t1="no_permno"), event("b2", B, "2023-07-05", status="no_resolving_release")])
    ar = tt.abnormal_returns(ev, prices, F, CAL, "ff3")
    assert list(ar.index) == [0, 1] and ar.car[0] == ar.car[1] and set(ar.car_model) == {"ff3"}      # two claims, one event
    bad = ev.assign(n_est=200)
    with pytest.raises(tt.Stop, match="the event table has 200"):
        tt.abnormal_returns(bad, prices, F, CAL, "ff3")
    with pytest.raises(tt.Stop, match="no price rows"):
        tt.abnormal_returns(ev, {}, F, CAL, "ff3")


# ---- Test 1: the regression -----------------------------------------------------------------------------------------------------------
def _by_loops(y, X, g):
    """The clustered sandwich written out cluster by cluster."""
    n, k = X.shape
    inv = np.linalg.inv(X.T @ X)
    beta = inv @ X.T @ y
    u = y - X @ beta
    meat = np.zeros((k, k))
    for c in sorted(set(g)):
        s = sum(X[i] * u[i] for i in range(n) if g[i] == c)
        meat += np.outer(s, s)
    G = len(set(g))
    return beta, np.sqrt(np.diag(G / (G - 1) * (n - 1) / (n - k) * inv @ meat @ inv))


def test_clustered_errors_equal_a_second_computation():
    rng = np.random.default_rng(1)
    X = np.column_stack([np.ones(60), rng.normal(size=(60, 2))])
    g = np.repeat(np.arange(12), 5).tolist()
    y = X @ [0.5, 2.0, -1.0] + rng.normal(size=60) + np.repeat(rng.normal(size=12), 5)
    beta, se, G = tt.ols_cluster(y, X, g)
    b2, se2 = _by_loops(y, X, g)
    assert G == 12 and np.allclose(beta, b2) and np.allclose(se, se2)
    # one claim per company: the clustered error is the heteroskedasticity-robust one with the factor N/(N-K)
    beta, se, G = tt.ols_cluster(y, X, list(range(60)))
    inv, u = np.linalg.inv(X.T @ X), y - X @ beta
    assert np.allclose(se, np.sqrt(np.diag(60 / 57 * inv @ (X.T * u**2) @ X @ inv)))
    exact = tt.ols_cluster(X @ [1.0, 2.0, 3.0], X, g)
    assert np.allclose(exact[0], [1, 2, 3]) and np.allclose(exact[1], 0, atol=1e-10)


def test_a_missing_control_is_zero_with_an_indicator():
    d = pd.DataFrame({"p": [0.1, 0.5, 0.9, 0.3, 0.7, 0.2, 0.6, 0.8], "size": [1.0, np.nan, 3.0, 2.0, 5.0, 1.5, np.nan, 4.0], "flat": 7.0,
                      "gone": np.nan, "full": [1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0]})
    X, cols, dropped = tt.design(d, "p", ["size", "flat", "gone", "full"])
    assert cols == ["const", "p", "size", "size_missing", "full"] and dropped == ["flat", "gone"]
    assert X[:, 2].tolist() == [1.0, 0.0, 3.0, 2.0, 5.0, 1.5, 0.0, 4.0] and X[:, 3].tolist() == [0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0]
    assert X[:, 0].tolist() == [1.0] * 8 and X[:, 1].tolist() == d.p.tolist()
    # a control that repeats another adds nothing: left out and named, like one that does not vary
    assert tt.design(d.assign(twin=d["full"] * 2 + 1), "p", ["full", "twin"])[1:] == (["const", "p", "full"], ["twin"])
    with pytest.raises(tt.Stop, match="has no probability"):
        tt.design(d.assign(p=[0.1, np.nan, 0.9, 0.3, 0.7, 0.2, 0.6, 0.8]), "p", ["full"])
    with pytest.raises(tt.Stop, match="does not vary"):
        tt.design(d.assign(p=0.5), "p", ["full"])


def _claims(n_companies=40, per=6, slope=0.05, seed=2) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    n = n_companies * per
    d = pd.DataFrame({"cik": np.repeat([f"{i:010d}" for i in range(n_companies)], per), "day0": T("2023-06-01"), "p": rng.uniform(0.2, 0.95, n),
                      "size": rng.normal(20, 2, n), "car_model": "ff3"})
    d["car"] = 0.01 + slope * d.p + 0.002 * (d["size"] - 20) + rng.normal(0, 0.01, n)
    return d


def test_test1_recovers_a_planted_slope():
    d = _claims()
    r = tt.test1(d, "p", ["size"])
    lo, hi = r["b"]["ci95"]
    assert lo < 0.05 < hi and abs(r["b"]["coef"] - 0.05) < 0.01 and r["b"]["t"] > 5
    assert (r["claims"], r["events"], r["companies"], r["degrees_of_freedom"]) == (240, 40, 40, 39)
    assert set(r["coefficients"]) == {"const", "p", "size"} and r["car_model"] == {"ff3": 240} and r["controls_left_out"] == []
    assert r["b"] == r["coefficients"]["p"] and 0 < r["r2"] < 1
    # the interval is Student's t with G-1 degrees of freedom around the coefficient
    assert hi - r["b"]["coef"] == pytest.approx(2.0226909 * r["b"]["se"], rel=1e-6)


def test_test1_says_when_it_cannot_run():
    d = _claims(n_companies=2)
    assert "not_run" in tt.test1(d, "p", ["size"]) and "b" not in tt.test1(d, "p", ["size"])
    assert "not_run" in tt.test1(_claims().assign(p=0.5), "p", ["size"])


# ---- Test 2: positions ----------------------------------------------------------------------------------------------------------------
BP = {"low": 0.4, "high": 0.8, "n": 9}


def test_legs_are_the_terciles_of_the_development_breakpoints():
    leg = tt.leg_of(pd.Series([0.81, 0.8, 0.41, 0.4, 0.1]), BP)
    assert leg.tolist() == ["long", None, None, "short", "short"]


def test_legs_inside_each_family_use_that_familys_breakpoints():
    d = pd.DataFrame({"family": ["a", "a", "b", "b", "b"], "p": [0.9, 0.3, 0.35, 0.1, 0.2]}, index=[7, 3, 9, 1, 5])
    by_family = {"a": {"low": 0.4, "high": 0.8}, "b": {"low": 0.15, "high": 0.3}}
    assert tt.legs(d, "p", by_family).tolist() == ["long", "short", "long", "short", None]          # V6b: 0.35 is high for family b
    assert tt.legs(d, "p", {"low": 0.4, "high": 0.8}).tolist() == ["long", "short", "short", "short", "short"]


def test_a_claim_is_held_from_the_session_after_entry_to_day_2():
    prices = {A: {PERMNO[A]: series()}, B: {PERMNO[B]: series(last="2023-05-15", delisting=True)},
              C: {PERMNO[C]: series(last="2023-01-10")}, D: {PERMNO[D]: (series()[0].drop(T("2023-03-01")), set())}}
    rows = [event("long", A, "2023-06-01", p=0.9), event("short", A, "2023-06-01", p=0.2), event("middle", A, "2023-06-01", p=0.6),
            event("no_event", A, "2023-06-01", p=0.9, status="no_resolving_release"),
            event("no_permno", A, "2023-06-01", p=0.9, t2="no_permno"),
            event("delisted", B, "2023-06-01", p=0.9, t2=tt.DELISTED), event("gone", C, "2023-06-01", p=0.2, t2=tt.DELISTED),
            event("gap", D, "2023-06-01", p=0.2, t2=tt.DELISTED)]
    prices[D][PERMNO[D]] = (prices[D][PERMNO[D]][0][:T("2023-05-15")], set())          # ends inside the period, with a hole before
    pos, counts = tt.positions(pd.DataFrame(rows), "p", BP, prices, LINKS, CAL)
    pos = pos.set_index("claim_id")
    assert list(pos.index) == ["long", "short", "delisted"]
    entry = T("2023-01-11")                                                              # t0 is 17:00 on 2023-01-10
    assert (pos.entry_day == entry).all() and (pos["first"] == T("2023-01-12")).all() and (pos["first"] > pos.entry_day).all()
    assert pos["last"].tolist() == [T("2023-06-05"), T("2023-06-05"), T("2023-05-15")] and pos.delisted.tolist() == [False, False, True]
    assert counts == {"claims": 8, "no_event": 1, "middle_tercile": 1, "held": {"long": 2, "short": 1}, "delisted_in_holding_period": 1,
                      "delisted_without_delisting_return": 0,
                      "not_held": {"missing_return_in_window": 1, "no_permno": 1, "series_ends_before_holding_period": 1}}
    unflagged = {**prices, B: {PERMNO[B]: series(last="2023-05-15")}}
    assert tt.positions(pd.DataFrame(rows), "p", BP, unflagged, LINKS, CAL)[1]["delisted_without_delisting_return"] == 1


# ---- Test 2: the portfolio ------------------------------------------------------------------------------------------------------------
def _pos(cid, cik, leg, entry, last) -> dict:
    return {"claim_id": cid, "cik": cik, "permno": PERMNO[cik], "leg": leg, "entry_day": T(entry), "first": CAL.shift(entry, 1),
            "last": T(last), "delisted": False}


def test_portfolio_returns_and_turnover_by_hand():
    """Five sessions from 2023-03-06. Long: A from the 7th to the 9th, B from the 8th to the 10th. Short: C on the 7th and 8th."""
    prices = {A: {PERMNO[A]: series(value=0.010)}, B: {PERMNO[B]: series(value=0.030)}, C: {PERMNO[C]: series(value=-0.020)}}
    pos = pd.DataFrame([_pos("a", A, "long", "2023-03-06", "2023-03-09"), _pos("b", B, "long", "2023-03-07", "2023-03-10"),
                        _pos("c", C, "short", "2023-03-06", "2023-03-08")])
    d = tt.portfolio(pos, prices, factors(), CAL)
    assert list(d.index) == list(CAL.between("2023-03-06", "2023-03-10"))
    assert d.n_long.tolist() == [0, 1, 2, 2, 1] and d.n_short.tolist() == [0, 1, 1, 0, 0]
    assert np.allclose(d.long, [0.0001, 0.010, 0.020, 0.020, 0.030])                    # the empty leg earns the risk-free rate
    assert np.allclose(d.short, [0.0001, -0.020, -0.020, 0.0001, 0.0001])
    assert np.allclose(d.to_long, [1.0, 1.0, 0.0, 1.0, 1.0])                            # buy A; halve A and buy B; -; sell A, double B; sell B
    assert np.allclose(d.to_short, [1.0, 0.0, 1.0, 0.0, 0.0])
    s = tt.portfolio_summary(pos, d, CAL)
    assert (s["days"], s["days_both_legs"], s["days_long_only"], s["days_short_only"], s["days_no_position"]) == (5, 2, 2, 0, 1)
    assert s["mean_holding_sessions"] == pytest.approx(8 / 3) and s["companies"] == {"long": 2, "short": 1}
    with pytest.raises(tt.Stop, match="no return"):
        tt.portfolio(pos, {**prices, A: {PERMNO[A]: (series()[0].drop(T("2023-03-08")), set())}}, factors(), CAL)
    F = factors()
    F.loc[T("2023-03-08"), "rf"] = np.nan
    with pytest.raises(tt.Stop, match="risk-free"):
        tt.portfolio(pos, prices, F, CAL)


def _nw_by_loops(y, X, lags):
    n, k = X.shape
    inv = np.linalg.inv(X.T @ X)
    beta = inv @ X.T @ y
    u = y - X @ beta
    meat = np.zeros((k, k))
    for t in range(n):
        for s in range(n):
            if abs(t - s) <= lags:
                meat += (1 - abs(t - s) / (lags + 1)) * u[t] * u[s] * np.outer(X[t], X[s])
    return beta, np.sqrt(np.diag(inv @ meat @ inv))


def test_newey_west_errors_equal_a_second_computation():
    rng = np.random.default_rng(3)
    X = np.column_stack([np.ones(80), rng.normal(size=(80, 2))])
    e = rng.normal(size=80)
    y = X @ [0.1, 1.0, -0.5] + e + 0.6 * np.roll(e, 1)
    beta, se = tt.newey_west(y, X, 5)
    b2, se2 = _nw_by_loops(y, X, 5)
    assert np.allclose(beta, b2) and np.allclose(se, se2)
    inv, u = np.linalg.inv(X.T @ X), y - X @ beta
    assert np.allclose(tt.newey_west(y, X, 0)[1], np.sqrt(np.diag(inv @ (X.T * u**2) @ X @ inv)))     # no lag: White's errors


def _daily(n=400, alpha=0.001, seed=4) -> tuple[pd.DataFrame, pd.DataFrame]:
    F = factors(seed)
    days = DAYS[:n]
    d = pd.DataFrame({"long": alpha + F.rf[days] + 0.5 * F.mktrf[days] + 0.2 * F.mom[days], "short": F.rf[days], "to_long": 0.05, "to_short": 0.03,
                      "n_long": 3, "n_short": 2}, index=days)
    return d, F


def test_test2_recovers_a_planted_alpha_and_charges_costs_on_turnover():
    d, F = _daily()
    gross = tt.test2(d, F, 0.0, "ff3_mom")
    assert gross["alpha_daily"]["coef"] == pytest.approx(0.001, abs=1e-12) and gross["loadings"]["mktrf"]["coef"] == pytest.approx(0.5)
    assert gross["loadings"]["mom"]["coef"] == pytest.approx(0.2) and gross["alpha_annual"]["coef"] == pytest.approx(0.252)
    assert gross["factors"] == ["mktrf", "smb", "hml", "mom"] and gross["days"] == 400
    net = tt.test2(d, F, 10.0, "ff3_mom")
    assert net["alpha_daily"]["coef"] == pytest.approx(0.001 - 0.001 * 0.08, abs=1e-12)       # 10 bps on a daily turnover of 0.05 + 0.03
    assert net["mean_daily"] == pytest.approx(gross["mean_daily"] - 0.00008) and net["cost_bps_per_side"] == 10.0
    five = tt.test2(d, F, 0.0, "ff5_mom")
    assert five["factors"] == ["mktrf5", "smb5", "hml5", "rmw", "cma", "mom"] and "alpha_daily" in five


def test_test2_reports_the_mean_when_it_cannot_estimate_alpha():
    d, F = _daily(n=20)
    r = tt.test2(d, F, 0.0, "ff3_mom")
    assert "not_run" in r and "alpha_daily" not in r and r["days"] == 20 and r["mean_daily"] is not None
    d, F = _daily()
    assert "not_run" in tt.test2(d, F.assign(smb=0.001), 0.0, "ff3_mom")                 # a factor that does not vary
    F.loc[d.index[5], "mom"] = np.nan
    assert "not_run" in tt.test2(d, F, 0.0, "ff3_mom")


# ---- controls -------------------------------------------------------------------------------------------------------------------------
def _fin(rows) -> pd.DataFrame:
    return pd.DataFrame([{"cik": c, "period_type": "Q", "period_status": "ok", "revenue_concept_suspect": False,
                          "period_end": dt.date.fromisoformat(end), "known_date_revenue": dt.date.fromisoformat(known),
                          "revenue_first_reported": rev} for c, end, known, rev in rows])


FIN = _fin([(A, "2022-09-30", "2022-11-01", 100.0), (A, "2022-12-31", "2023-02-01", 200.0), (A, "2023-03-31", "2023-05-01", 400.0)])
HISTORY = pd.DataFrame({"cik": [A, A, A, B], "resolved_at": pd.to_datetime(["2022-06-01", "2023-01-05", "2024-03-01", "2022-01-01"]),
                        "target": [2.0, 4.0, 100.0, -3.0], "fulfilled": [1, 1, 0, 0]})


def test_controls_use_only_what_was_public_at_t0():
    rows = pd.DataFrame([event("a", A, "2023-06-01", t0="2023-01-10"), event("b", A, "2023-09-01", t0="2023-02-01"),
                         event("g", A, "2023-09-01", t0="2023-02-02", quantity="yoy_pct", lo=5.0, hi=8.0),
                         event("h", A, "2025-06-02", t0="2025-02-03", split="heldout"), event("c", C, "2023-06-01")])
    z = tt.controls(rows, FIN, HISTORY)
    assert z.is_growth.tolist() == [0, 0, 1, 0, 0]
    assert np.allclose(z.range_width, [100 * 10 / 105, 100 * 10 / 105, 3.0, 100 * 10 / 105, 100 * 10 / 105])
    # the revenue known on 2023-02-01 is the quarter filed that day; the day before, the earlier quarter; a company without XBRL: missing
    assert np.allclose(z.log_revenue_q[:4], np.log([100.0, 200.0, 200.0, 400.0])) and np.isnan(z.log_revenue_q[4])
    # the track record: the company's claims resolved strictly before t0 (2.0; then 2.0 and 4.0); none: missing
    assert np.allclose(z.track_mean_surprise[:3], [3.0, 3.0, 3.0]) and np.isnan(z.track_mean_surprise[4])
    assert tt.controls(rows.iloc[:1].assign(t0_date=T("2023-01-05")), FIN, HISTORY).track_mean_surprise[0] == 2.0     # not the claim resolved that day
    assert "track_mean_surprise" not in tt.controls(rows, FIN, None)


def test_the_width_is_the_frozen_candidates_feature():
    rows = pd.DataFrame([event("a", A, "2023-06-01"), event("g", A, "2023-09-01", quantity="yoy_pct", lo=5.0, hi=8.0)])
    c = rows.assign(midpoint=(rows.guided_low + rows.guided_high) / 2, op_effective="between", doc_type="8-K", target_label="FY2023")
    want = features.claim(c, pd.DataFrame({"cik": [A], "fye_month": [12]})).range_width
    assert np.allclose(tt.controls(rows, FIN, None).range_width, want)


def test_a_heldout_track_record_cannot_hold_a_heldout_outcome():
    late = pd.concat([HISTORY, pd.DataFrame({"cik": [A], "resolved_at": [T("2025-01-15")], "target": [1.0], "fulfilled": [1]})])
    with pytest.raises(AssertionError, match="2025-01-01"):
        tt.controls(pd.DataFrame([event("h", A, "2025-06-02", t0="2025-02-03", split="heldout")]), FIN, late)


# ---- one split ------------------------------------------------------------------------------------------------------------------------
def _table(seed=5) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Twelve companies with a claim every quarter of 2023 and 2024 (development) and of 2025 (held-out): a price series per
    company that follows the factors, and a probability per claim."""
    rng = np.random.default_rng(seed)
    F = factors(seed)
    ciks = [f"{i:010d}" for i in range(1, 13)]
    PERMNO.update({c: str(20000 + i) for i, c in enumerate(ciks)})
    prices = {c: {PERMNO[c]: (F.rf + rng.normal(1, 0.2) * F.mktrf + pd.Series(rng.normal(0, 0.01, len(DAYS)), index=DAYS), set())} for c in ciks}
    rows = []
    for c in ciks:
        for q, (t0, d0) in enumerate([("2023-01-10", "2023-04-20"), ("2023-04-21", "2023-07-20"), ("2023-07-21", "2023-10-19"),
                                      ("2023-10-20", "2024-01-25"), ("2024-01-26", "2024-04-18"), ("2024-04-19", "2024-07-18"),
                                      ("2025-01-24", "2025-04-17"), ("2025-04-18", "2025-07-17")]):
            late = t0 >= "2025"
            rows.append(event(f"r{c[-2:]}{q}", c, d0, t0=t0, p=float(rng.uniform(0.3, 0.95)), pf=np.nan if late else float(rng.uniform(0.3, 0.95)),
                              split="heldout" if late else "development", prices=prices,
                              quantity="yoy_pct" if q % 3 == 0 else "level", lo=5.0 if q % 3 == 0 else 100.0, hi=8.0 if q % 3 == 0 else 104.0 + q))
            if not late:
                rows.append(event(f"k{c[-2:]}{q}", c, d0, t0=t0, p=np.nan, pf=float(rng.uniform(0.1, 0.6)), family="capex",
                                  quantity="capex_level_usd", prices=prices))
    return pd.DataFrame(rows), prices, F


FIN_ALL = _fin([(f"{i:010d}", "2022-09-30", "2022-11-01", 1000.0 * i) for i in range(1, 12)])      # the twelfth company has no XBRL
HIST_ALL = pd.DataFrame({"cik": [f"{i:010d}" for i in range(1, 11)], "resolved_at": T("2022-12-01"), "target": np.arange(10.0), "fulfilled": 1})
LINKS_ALL = pd.DataFrame({"cik10": [f"{i:010d}" for i in range(1, 13)], "permno": [str(20000 + i) for i in range(12)], "start": T("1990-01-01"),
                          "end": pd.NaT})


def test_a_development_run_reports_the_registered_rows_and_each_family():
    ev, prices, F = _table()
    res, local = tt.run(ev, "development", FIN_ALL, HIST_ALL, {"low": 0.5, "high": 0.75, "n": 72}, prices, F, LINKS_ALL, CAL)
    assert res["split"] == "development" and res["evidence"] is False
    reg = res["registered"]
    assert reg["probability"] == "p" and reg["controls"] == tt.REGISTERED_CONTROLS and reg["counts"]["claims"] == 72
    assert set(reg["test1"]) == {"V1", "V2"} and reg["test1"]["V1"]["claims"] == 72 and reg["test1"]["V1"]["companies"] == 12
    assert reg["test1"]["V1"]["car_model"] == {"ff3": 72} and reg["test1"]["V2"]["car_model"] == {"market_adjusted": 72}
    assert {"log_revenue_q_missing", "track_mean_surprise_missing", "is_growth", "range_width"} <= set(reg["test1"]["V1"]["coefficients"])
    t2 = reg["test2"]
    assert set(t2) == {"positions", "portfolio", "V1", "V3", "V4"} and set(t2["V1"]) == {"gross", "net_10bps"} and set(t2["V3"]) == {"net_25bps"}
    assert t2["positions"]["held"]["long"] + t2["positions"]["held"]["short"] + t2["positions"]["middle_tercile"] == 72
    assert t2["V1"]["net_10bps"]["mean_daily"] < t2["V1"]["gross"]["mean_daily"] and t2["V3"]["net_25bps"]["mean_daily"] < t2["V1"]["net_10bps"]["mean_daily"]
    assert t2["V4"]["gross"]["factors"] == tt.FACTOR_SETS["ff5_mom"] and t2["V4"]["gross"]["mean_daily"] == t2["V1"]["gross"]["mean_daily"]
    # V5: each family on its own, on p_families, with its own development terciles and the one control
    assert list(res["families"]) == ["revenue", "capex"]
    cap = res["families"]["capex"]
    dev = ev[(ev.split == "development") & (ev.family == "capex")]
    assert cap["probability"] == "p_families" and cap["controls"] == ["log_revenue_q"] and cap["counts"]["claims"] == 72
    assert cap["tercile_breakpoints"] == {k: te.breakpoints(dev.p_families)[k] for k in ("low", "high", "n")}
    assert set(cap["test1"]) == {"V1"} and set(cap["test2"]) == {"positions", "portfolio", "V1"}
    assert set(cap["test1"]["V1"]["coefficients"]) == {"const", "p", "log_revenue_q", "log_revenue_q_missing"}
    # the local frames hold the per-claim and daily returns; the results do not
    assert {"car_registered", "daily_registered", "car_capex", "daily_revenue"} <= set(local) and "car_V1" in local["car_registered"]
    assert "car" not in json.dumps(res).replace("car_mean", "").replace("car_sd", "").replace("car_model", "")


def test_v6_puts_the_families_in_one_test_with_one_sort_and_within_family():
    ev, prices, F = _table()
    res, local = tt.run(ev, "development", FIN_ALL, HIST_ALL, {"low": 0.5, "high": 0.75, "n": 72}, prices, F, LINKS_ALL, CAL)
    assert list(res["pooled"]) == ["one_sort", "within_family"]
    one, within, fams = res["pooled"]["one_sort"], res["pooled"]["within_family"], res["families"]
    dev = ev[(ev.split == "development") & ev.p_families.notna()]
    held = lambda x: x["test2"]["positions"]["held"]   # noqa: E731
    # V6a: every claim with p_families, V5's control, one pair of breakpoints from all the development probabilities together
    assert one["families"] == ["revenue", "capex"] and one["probability"] == "p_families" and one["controls"] == ["log_revenue_q"]
    assert one["counts"]["claims"] == 144 and one["tercile_breakpoints"] == {k: te.breakpoints(dev.p_families)[k] for k in ("low", "high", "n")}
    assert one["test1"]["V1"]["claims"] == 144 and one["test1"]["V1"]["events"] == 72 and one["test1"]["V1"]["companies"] == 12
    assert held(one)["long"] + held(one)["short"] + one["test2"]["positions"]["middle_tercile"] == 144
    assert set(one["test1"]) == {"V1"} and set(one["test2"]) == {"positions", "portfolio", "V1"}
    # V6b: an indicator per family after the first in Test 1; each claim sorted by its own family's breakpoints in Test 2
    assert within["controls"] == ["log_revenue_q", "family_capex"] and "family_capex" in within["test1"]["V1"]["coefficients"]
    assert within["tercile_breakpoints"] == {f: fams[f]["tercile_breakpoints"] for f in ("revenue", "capex")}
    for leg in tt.LEGS:
        assert held(within)[leg] == held(fams["revenue"])[leg] + held(fams["capex"])[leg]
    mean = lambda x: x["test2"]["V1"]["gross"]["mean_daily"]   # noqa: E731
    assert mean(one) != mean(within)             # the legs hold other claims: capex probabilities are lower, so the one sort shorts more of them
    # the slope of V6b is the slope inside the families: the same number from the regression on family-demeaned columns
    d = local["car_pooled_within_family"]
    miss = d.log_revenue_q.isna()
    cols = pd.DataFrame({"p": d.p_families, "size": d.log_revenue_q.fillna(0.0), "missing": miss.astype(float), "y": d.car_V1})
    cols = cols - cols.groupby(d.family).transform("mean")
    b = np.linalg.lstsq(cols[["p", "size", "missing"]].to_numpy(), cols.y.to_numpy(), rcond=None)[0][0]
    assert within["test1"]["V1"]["b"]["coef"] == pytest.approx(b, rel=1e-6)
    assert one["test1"]["V1"]["b"]["coef"] != pytest.approx(b, rel=1e-6)
    # V5 is unchanged by V6: a family's block is what the family gives on its own
    g = ev[(ev.split == "development") & (ev.family == "capex")]
    alone = tt.run_rows(g, "p_families", tt.FAMILY_CONTROLS, tt.controls(g, FIN_ALL, None), te.breakpoints(g.p_families), prices, F,
                        LINKS_ALL, CAL, every_variant=False)[0]
    assert alone == fams["capex"]
    assert {"car_pooled_one_sort", "daily_pooled_one_sort", "daily_pooled_within_family"} <= set(local)


def test_one_family_alone_is_not_pooled():
    ev, prices, F = _table()
    res, _ = tt.run(ev[ev.family == "revenue"], "development", FIN_ALL, HIST_ALL, {"low": 0.5, "high": 0.75, "n": 72}, prices, F, LINKS_ALL, CAL)
    assert list(res["families"]) == ["revenue"] and res["pooled"] == {}


def test_a_heldout_run_uses_only_claims_issued_from_2025_and_development_breakpoints():
    ev, prices, F = _table()
    bp = {"low": 0.5, "high": 0.75, "n": 72}
    res, local = tt.run(ev, "heldout", FIN_ALL, HIST_ALL, bp, prices, F, LINKS_ALL, CAL)
    assert res["evidence"] is True and res["registered"]["counts"]["claims"] == 24 and res["families"] == {} and res["pooled"] == {}
    assert res["registered"]["tercile_breakpoints"] == bp                                  # not the terciles of the held-out p
    assert set(local["car_registered"].split) == {"heldout"} and local["daily_registered"].index.min() >= T("2025-01-01")
    moved = ev.assign(t0_date=ev.t0_date.where(ev.claim_id != "r017", T("2024-12-30")))    # a held-out row issued before 2025
    with pytest.raises(tt.Stop, match="wrong side of 2025-01-01"):
        tt.run(moved, "heldout", FIN_ALL, HIST_ALL, bp, prices, F, LINKS_ALL, CAL)
    with pytest.raises(tt.Stop, match="wrong side"):
        tt.rows_of(ev.assign(split="development"), "development")
    with pytest.raises(tt.Stop, match="unknown split"):
        tt.rows_of(ev, "live")


def test_families_only_runs_v5_and_v6_alone_and_equals_the_full_run():
    """M4-04.9 (c): V5 and V6 without the registered rows, with the same numbers as in a full run."""
    ev, prices, F = _table()
    bp = {"low": 0.5, "high": 0.75, "n": 72}
    full, local_full = tt.run(ev, "development", FIN_ALL, HIST_ALL, bp, prices, F, LINKS_ALL, CAL)
    alone, local = tt.run(ev, "development", FIN_ALL, HIST_ALL, bp, prices, F, LINKS_ALL, CAL, families_only=True)
    assert "registered" not in alone and alone["families_only"] is True and full["families_only"] is False
    assert alone["families"] == full["families"] and alone["pooled"] == full["pooled"] and list(alone["pooled"]) == ["one_sort", "within_family"]
    assert set(local) == set(local_full) - {"car_registered", "daily_registered"}
    for name, frame in local.items():
        pd.testing.assert_frame_equal(frame, local_full[name])


def _heldout_families(ev: pd.DataFrame) -> pd.DataFrame:
    """The table with held-out rows of two families, as the bundle's held-out claims give them: `p_families` on every held-out row."""
    late = ev.split == "heldout"
    rng = np.random.default_rng(7)
    out = ev.assign(p_families=ev.p_families.where(~late, rng.uniform(0.05, 0.95, len(ev))))
    capex = late & (ev.claim_id.str[-1] == "7")
    return out.assign(family=out.family.where(~capex, "capex"), p=out.p.where(~capex))


def test_a_heldout_families_run_uses_the_bundles_rows_and_development_terciles():
    ev, prices, F = _table()
    held = _heldout_families(ev)
    bp = {"low": 0.5, "high": 0.75, "n": 72}
    res, local = tt.run(held, "heldout", FIN_ALL, HIST_ALL, bp, prices, F, LINKS_ALL, CAL, families_only=True)
    assert res["evidence"] is True and "registered" not in res and list(res["families"]) == ["revenue", "capex"]
    assert res["families"]["revenue"]["counts"]["claims"] == 12 and res["families"]["capex"]["counts"]["claims"] == 12
    dev = held[held.split == "development"]
    for f in ("revenue", "capex"):                                                 # each family's development terciles, not held-out p
        want = te.breakpoints(dev.p_families[dev.family == f])
        assert res["families"][f]["tercile_breakpoints"] == {k: want[k] for k in ("low", "high", "n")}
    one = res["pooled"]["one_sort"]
    assert one["counts"]["claims"] == 24 and one["tercile_breakpoints"] == {k: te.breakpoints(dev.p_families)[k] for k in ("low", "high", "n")}
    assert res["pooled"]["within_family"]["controls"] == ["log_revenue_q", "family_capex"]
    assert all(set(frame.split) == {"heldout"} for name, frame in local.items() if name.startswith("car_"))
    with pytest.raises(tt.Stop, match="no heldout row has a family probability"):
        tt.run(ev, "heldout", FIN_ALL, HIST_ALL, bp, prices, F, LINKS_ALL, CAL, families_only=True)


def test_registered_rows_are_revenue_level_or_growth_claims():
    ev, prices, F = _table()
    bad = ev.assign(quantity=ev.quantity.where(ev.claim_id != "r010", "qoq_pct"))
    with pytest.raises(tt.Stop, match="not a revenue level or growth claim"):
        tt.run(bad, "development", FIN_ALL, HIST_ALL, {"low": 0.5, "high": 0.75, "n": 72}, prices, F, LINKS_ALL, CAL)


def test_rows_without_a_position_say_so():
    ev, prices, F = _table()
    d = ev[(ev.split == "development") & ev.p.notna()].assign(p=0.6)
    r, _, daily = tt.run_rows(d, "p", [], pd.DataFrame(index=d.index), {"low": 0.5, "high": 0.75, "n": 72}, prices, F, LINKS_ALL, CAL, every_variant=False)
    assert r["test2"]["not_run"] == "no claim is held in a leg" and daily is None and "not_run" in r["test1"]["V1"]


# ---- files and the command ------------------------------------------------------------------------------------------------------------
def _zip(path: Path, header: str, days, width: int) -> None:
    """A Ken French file: the first factor is 0.10 on the first day; every factor varies from day to day."""
    v = np.random.default_rng(width).normal(0, 1, (len(days), width)).round(2)
    v[0, 0] = 0.10
    text = "A test file\n\n" + header + "\n" + "".join(f"{d:%Y%m%d}," + ",".join(f"{x:8.2f}" for x in r) + "\n" for d, r in zip(days, v)) + "\nCopyright\n"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(path.stem + ".csv", text)


def _factor_folder(root: Path, name="2026-11-24") -> None:
    (root / name).mkdir(parents=True)
    for key, header in (("ff3", ",Mkt-RF,SMB,HML,RF"), ("ff5", ",Mkt-RF,SMB,HML,RMW,CMA,RF"), ("mom", ",Mom")):
        _zip(root / name / te.FACTOR_FILES[key], header, DAYS, header.count(","))


def test_factors_are_read_as_decimals_from_the_newest_snapshot(tmp_path):
    _factor_folder(tmp_path, "2026-10-09")
    _factor_folder(tmp_path)
    path = tmp_path / "2026-11-24" / te.FACTOR_FILES["mom"]
    _zip(path, ",Mom", DAYS[:-1], 1)
    with zipfile.ZipFile(path, "a") as z:
        z.writestr("ignored.csv", "x")
    F, folder = tt.read_factors(tmp_path)
    assert folder == "2026-11-24" and list(F.columns) == ["mktrf", "smb", "hml", "rf", "mktrf5", "smb5", "hml5", "rmw", "cma", "rf5", "mom"]
    assert F.index.equals(DAYS) and F.mktrf.iloc[0] == pytest.approx(0.001) and np.isnan(F.mom.iloc[-1])
    text = "\n,Mom\n20230103,  -99.99\n20230104,   0.50\n"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("m.csv", text)
    F, _ = tt.read_factors(tmp_path)
    assert np.isnan(F.mom[T("2023-01-03")]) and F.mom[T("2023-01-04")] == pytest.approx(0.005)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("m.csv", "\n,Momentum\n20230103,0.1\n")
    with pytest.raises(tt.Stop, match="no header row"):
        tt.read_factors(tmp_path)
    with pytest.raises(tt.Stop, match="no factor snapshot"):
        tt.read_factors(tmp_path / "2026-11-24")


def _crsp(root: Path, prices: dict) -> None:
    for cik, by in prices.items():
        for permno, (s, flagged) in by.items():
            x = pd.DataFrame({"permno": permno, "dlycaldt": s.index.strftime("%Y-%m-%d"), "dlyret": s.to_numpy(),
                              "dlydelflg": ["Y" if d in flagged else "N" for d in s.index]})
            (root / cik / "2026-10-30").mkdir(parents=True)
            x.assign(dlyret=9.0).iloc[:-5].to_csv(root / cik / "2026-10-30" / "daily.csv", index=False)      # an older snapshot: replaced
            (root / cik / "2026-11-18").mkdir()
            pd.concat([x, x.iloc[:1].assign(dlycaldt="2020-12-31", dlyret=np.nan)]).to_csv(root / cik / "2026-11-18" / "daily.csv", index=False)


def test_returns_are_the_newest_row_of_each_day(tmp_path):
    want = {A: {PERMNO[A]: series(last="2023-05-15", delisting=True)}}
    _crsp(tmp_path, want)
    got, folders = tt.read_returns(tmp_path, [A, int(B)])
    s, flagged = got[A][PERMNO[A]]
    assert folders == {"2026-10-30": 1, "2026-11-18": 1}
    assert list(got) == [A] and s.equals(want[A][PERMNO[A]][0].rename("ret").rename_axis("day")) and flagged == {T("2023-05-15")}


@pytest.fixture
def files(tmp_path, monkeypatch):
    """The command's inputs under `tmp_path`, with the development history given directly (`history_of` reads label files)."""
    ev, prices, F = _table()
    proc = tmp_path / "proc_test"
    proc.mkdir()
    FIN_ALL.to_parquet(proc / "fin_periods.parquet", index=False)
    table = te.to_table(ev.assign(guidance_accession="x", **{c: pd.NaT for c in ("period_end",)}))
    import pyarrow.parquet as pq
    pq.write_table(table, tmp_path / "events.parquet")
    LINKS_ALL.assign(primary="true", link_start="1990-01-01", link_end="").drop(columns=["start", "end"]).to_csv(tmp_path / "links.csv", index=False)
    manifest = {"events": {"sha256": sha256(tmp_path / "events.parquet")}, "tercile_breakpoints": te.breakpoints(ev.p[ev.split == "development"]),
                "inputs": {"processed_run": "proc_test", "processed": {"fin_periods.parquet": sha256(proc / "fin_periods.parquet")},
                           "links": [{"path": "links.csv", "sha256": sha256(tmp_path / "links.csv")}]},
                "market_data": {"factor_folder": "2026-11-24", "price_files_by_folder": {"2026-10-30": 12, "2026-11-18": 12}}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    _crsp(tmp_path / "crsp", prices)
    _factor_folder(tmp_path / "factors")
    (tmp_path / "access.jsonl").write_text("{}\n" * 4)
    monkeypatch.setattr(tt, "history_of", lambda run, repo: (HIST_ALL, {"processed_run": "proc_test", "frozen_run": "run"}))
    return tmp_path


def _argv(f: Path, which: str, *extra: str) -> list[str]:
    return ["--split", which, "--events", str(f / "events.parquet"), "--frozen-run", str(f / "run"), "--processed", str(f / "proc_test"),
            "--crsp-dir", str(f / "crsp"), "--factors-dir", str(f / "factors"), "--links", str(f / "links.csv"),
            "--access-log", str(f / "access.jsonl"), "--out", str(f / "out"), "--local-out", str(f / "local"), *extra]


def test_command_writes_statistics_to_out_and_returns_to_local_out(files, capsys):
    assert tt.main(_argv(files, "development")) == 0
    res = json.loads((files / "out" / "results_development.json").read_text())
    assert sorted(p.name for p in (files / "out").iterdir()) == ["results_development.json"]            # nothing licensed in --out
    assert res["split"] == "development" and res["heldout_access_log_lines"] == {"before": 4, "after": 4}
    assert res["inputs"]["factors_folder"] == "2026-11-24" and res["inputs"]["events"]["sha256"] == sha256(files / "events.parquet")
    assert res["inputs"]["price_files_by_folder"] == {"2026-10-30": 12, "2026-11-18": 12}
    assert res["inputs"]["manifest"]["sha256"] == sha256(files / "manifest.json") and res["code"]["commit"]
    assert res["registered"]["test1"]["V1"]["claims"] == 72 and sorted(res["families"]) == ["capex", "revenue"]
    assert {"development_car_registered.parquet", "development_daily_registered.parquet", "development_daily_capex.parquet"} <= {
        p.name for p in (files / "local").iterdir()}
    first = (files / "out" / "results_development.json").read_bytes()
    assert tt.main(_argv(files, "development")) == 0 and (files / "out" / "results_development.json").read_bytes() == first   # a rerun: same bytes


def test_the_heldout_rows_run_once_and_only_on_committed_files(files, capsys, monkeypatch):
    assert tt.main(_argv(files, "heldout")) == 1 and "outside the repository" in capsys.readouterr().err        # the table is not committed
    monkeypatch.setattr(tt, "uncommitted", lambda repo, paths: [" M src/eval/trading_tests.py"] if str(paths[0]).endswith("src") else [])
    assert tt.main(_argv(files, "heldout")) == 1 and "needs committed code" in capsys.readouterr().err
    assert tt.main(_argv(files, "development")) == 0                                                    # development rows: allowed
    assert json.loads((files / "out" / "results_development.json").read_text())["code"]["uncommitted_under_src"] == [" M src/eval/trading_tests.py"]
    monkeypatch.setattr(tt, "uncommitted", lambda repo, paths: [])
    assert tt.main(_argv(files, "heldout")) == 0
    res = json.loads((files / "out" / "results_heldout.json").read_text())
    assert res["evidence"] is True and res["registered"]["counts"]["claims"] == 24 and res["code"]["uncommitted_under_src"] == []
    assert tt.main(_argv(files, "heldout")) == 1 and "run once" in capsys.readouterr().err
    real = te._git
    monkeypatch.setattr(te, "_git", lambda repo, *a: "" if a == ("rev-parse", "HEAD") else real(repo, *a))
    assert tt.main(_argv(files, "development")) == 1 and "has no git commit" in capsys.readouterr().err


def test_families_only_on_heldout_rows_runs_once_and_leaves_v1_to_v4_alone(files, capsys, monkeypatch):
    """M4-04.9 (c): V5 and V6 on held-out rows write their own file, once; the file of V1 to V4 is not touched."""
    ev = pd.read_parquet(files / "events.parquet")
    ev = _heldout_families(ev.assign(t0_date=pd.to_datetime(ev.t0_date)))
    ev["p_families_source"] = ev.p_families_source.where(ev.split == "development", te.HELDOUT_FAMILY_SOURCE)
    import pyarrow.parquet as pq
    pq.write_table(te.to_table(ev), files / "events.parquet")
    m = json.loads((files / "manifest.json").read_text())
    m["events"]["sha256"] = sha256(files / "events.parquet")
    (files / "manifest.json").write_text(json.dumps(m))
    monkeypatch.setattr(tt, "uncommitted", lambda repo, paths: [])
    assert tt.main(_argv(files, "heldout")) == 0                                    # V1 to V4, as on 2026-11-29
    first = (files / "out" / "results_heldout.json").read_bytes()
    assert tt.main(_argv(files, "heldout", "--families-only")) == 0
    res = json.loads((files / "out" / "results_heldout_families.json").read_text())
    assert res["task"] == "M4-04.9 (c): V5 and V6" and res["evidence"] is True and res["families_only"] is True
    assert "registered" not in res and sorted(res["families"]) == ["capex", "revenue"] and sorted(res["pooled"]) == ["one_sort", "within_family"]
    assert res["heldout_access_log_lines"] == {"before": 4, "after": 4} and res["inputs"]["events"]["sha256"] == m["events"]["sha256"]
    assert (files / "out" / "results_heldout.json").read_bytes() == first
    names = {p.name for p in (files / "local").iterdir()}
    assert {"heldout_car_registered.parquet", "heldout_families_car_revenue.parquet", "heldout_families_daily_pooled_one_sort.parquet"} <= names
    assert not any(n.startswith("heldout_families_") and "registered" in n for n in names)
    assert tt.main(_argv(files, "heldout", "--families-only")) == 1 and "run once" in capsys.readouterr().err


def test_uncommitted_lists_changed_untracked_and_outside_paths(tmp_path, monkeypatch):
    repo = Path(tt.__file__).resolve().parents[2]
    seen = []
    monkeypatch.setattr(te, "_git", lambda r, *a: (seen.append(a), " M src/x.py\n?? src/y.py\n")[1])
    assert tt.uncommitted(repo, [repo / "src", tmp_path / "events.parquet"]) == [" M src/x.py", "?? src/y.py", f"outside the repository: {tmp_path / 'events.parquet'}"]
    assert seen == [("status", "--porcelain", "--", str(repo / "src"))]


def test_a_failed_write_of_the_local_frames_leaves_no_results_file(files, monkeypatch):
    """The results file marks a held-out run as done, so it is written last."""
    monkeypatch.setattr(tt, "uncommitted", lambda repo, paths: [])
    monkeypatch.setattr(pd.DataFrame, "to_parquet", lambda self, *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        tt.main(_argv(files, "heldout"))
    assert not (files / "out" / "results_heldout.json").exists()


@pytest.mark.parametrize("change,message", [
    ("events", "is not the table"), ("processed", "is not the processed run"), ("factors", "is not the one the event table was built with"),
    ("local", "not ignored by git"), ("log", "access log grew"), ("links", "link files are not the ones"),
    ("prices", "price folders ['2026-12-05']"), ("breakpoints", "tercile breakpoints"),
])
def test_command_refuses_inputs_that_do_not_belong_together(files, capsys, monkeypatch, change, message):
    argv = _argv(files, "development")
    if change == "events":
        (files / "manifest.json").write_text(json.dumps({"events": {"sha256": "0"}}))
    elif change == "processed":
        FIN_ALL.iloc[:3].to_parquet(files / "proc_test" / "fin_periods.parquet", index=False)
    elif change == "factors":
        _factor_folder(files / "factors", "2026-12-01")
    elif change == "local":
        argv[argv.index("--local-out") + 1] = str(Path(tt.__file__).resolve().parents[2] / "docs" / "evidence" / "ms4" / "trading" / "local")
    elif change == "links":
        (files / "links.csv").write_text((files / "links.csv").read_text() + "0000000099,30000,true,1990-01-01,\n")
    elif change == "prices":
        (files / "crsp" / "0000000001" / "2026-12-05").mkdir()
        (files / "crsp" / "0000000001" / "2026-11-18" / "daily.csv").rename(files / "crsp" / "0000000001" / "2026-12-05" / "daily.csv")
    elif change == "breakpoints":
        m = json.loads((files / "manifest.json").read_text())
        m["tercile_breakpoints"]["high"] = 0.99
        (files / "manifest.json").write_text(json.dumps(m))
    else:
        monkeypatch.setattr(tt, "run", lambda *a, **k: ((files / "access.jsonl").write_text("{}\n" * 5), ({}, {}))[1])
    assert tt.main(argv) == 1 and message in capsys.readouterr().err


def test_history_is_the_frozen_runs_development_claims(tmp_path, monkeypatch):
    (tmp_path / "run").mkdir()
    (tmp_path / "labels.parquet").write_bytes(b"labels")
    (tmp_path / "records.jsonl").write_bytes(b"records")
    run = {"inputs": {"labels": "labels.parquet", "labels_sha256": sha256(tmp_path / "labels.parquet"), "label_run_id": "labels_x",
                      "processed_run": "proc_test", "records_sha256": {"records.jsonl": sha256(tmp_path / "records.jsonl")}},
           "withdrawn": {"handling": "reported_value"}}
    (tmp_path / "run" / "run.json").write_text(json.dumps(run))
    seen = {}
    monkeypatch.setattr(tt.dataset, "development_claims", lambda labels, records, handling: (seen.update(labels=labels, records=records, handling=handling), HISTORY)[1:] + (None,))
    dev, info = tt.history_of(tmp_path / "run", tmp_path)
    assert dev is HISTORY and seen == {"labels": str(tmp_path / "labels.parquet"), "records": [str(tmp_path / "records.jsonl")], "handling": "reported_value"}
    assert info["withdrawn_handling"] == "reported_value" and info["development_claims"] == 4 and info["label_run_id"] == "labels_x"
    (tmp_path / "records.jsonl").write_bytes(b"other")
    with pytest.raises(tt.Stop, match="is not the file the frozen run"):
        tt.history_of(tmp_path / "run", tmp_path)
