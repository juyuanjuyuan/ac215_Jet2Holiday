"""M4-04.10: the lab of the exploration (`src/eval/trading_lab.py`). Offline: synthetic claims, returns and factors.

What these tests hold the lab to: search mode holds nothing after SEARCH_END (claims, outcomes, returns, factors, link ends); the
other modes are closed without the switch and stop before the held-out period; no held-out claim enters; the two measures are
Test 1's and Test 2's estimators and count, in confirmation mode, only what the search could not see; the point-in-time helpers
see strictly earlier rows and never order an outcome by its issue date; the look-ahead check refuses a fit on every row; a
strategy reads data only through the lab and its primary is a lab measure of an abnormal return; a strategy is confirmed once, in
one batch, from a committed list, on the file that was searched, into a ledger that shows no number; the report's reading is right.

After the second review: the look-ahead check also sees a statistic over a calendar block, a frame filtered on an outcome, an exit
day taken from an outcome, a number of measure calls or a primary that depends on the data; an outcome column is used as the lab
gives it and on the day it became public; every statistic a file computes is returned, unchanged, and counted; nothing is
confirmed unless every search run reproduces; the confirmation repeats the look-ahead check inside its own period.
"""
import json
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.eval import sessions
from src.eval import trading_lab as L
from src.eval import trading_tests as tt

CAL = sessions.Sessions()
DAYS = CAL.days[(CAL.days >= "2019-01-02") & (CAL.days <= "2025-06-30")]
CIKS = [f"{i:010d}" for i in range(1, 25)]
FAMS = ["revenue", "nongaap", "non_numeric", "capex"]


def world(seed: int = 0):
    """24 companies with daily returns 2019 to mid-2025 (company 24 ends in mid-2022), factors, links (company 23 changes its
    security in 2023), and four claims a quarter and company issued from 2020-03 to 2024-09. A claim is released 60 sessions
    after its entry day (a capex claim 120) and resolved 30 sessions after that."""
    rng = np.random.default_rng(seed)
    F = pd.DataFrame(rng.normal(0, 0.008, (len(DAYS), 9)), index=DAYS, columns=["mktrf", "smb", "hml", "mktrf5", "smb5", "hml5", "rmw", "cma", "mom"])
    F["rf"], F["rf5"] = 0.0001, 0.0001
    prices = {}
    for i, cik in enumerate(CIKS):
        days = DAYS if i < 23 else DAYS[DAYS <= "2022-06-30"]
        prices[cik] = {f"9{i:04d}": (pd.Series(rng.normal(0.0004, 0.02, len(days)), index=days), set())}
    links = pd.DataFrame({"cik10": CIKS, "permno": [f"9{i:04d}" for i in range(len(CIKS))], "start": pd.Timestamp("2000-01-03"),
                          "end": pd.NaT})
    links.loc[22, "end"] = pd.Timestamp("2023-06-30")
    links = pd.concat([links, pd.DataFrame({"cik10": [CIKS[22]], "permno": ["80000"], "start": [pd.Timestamp("2023-07-03")],
                                            "end": [pd.NaT]})], ignore_index=True)
    after = DAYS[DAYS >= "2023-07-03"]
    prices[CIKS[22]]["80000"] = (pd.Series(rng.normal(0.0004, 0.02, len(after)), index=after), set())
    rows = []
    for q in pd.date_range("2020-03-02", "2024-09-03", freq="QS-MAR"):
        for i, cik in enumerate(CIKS):
            entry = CAL.days[CAL.days.searchsorted(q + pd.Timedelta(days=i % 7))]
            for k, fam in enumerate(FAMS):
                day0 = CAL.shift(entry, 120 if fam == "capex" else 60)
                rows.append({"claim_id": f"{cik}-{entry.date()}-{k}", "family": fam, "cik": cik, "company_group": "original_50",
                             "inclusion_prob": 1.0, "quantity": "level", "target_label": "FY", "guided_low": 1.0, "guided_high": 2.0,
                             "guidance_accession": f"a{len(rows)}", "t0_at": entry - pd.Timedelta(hours=8), "t0_date": entry - pd.Timedelta(days=1),
                             "entry_day": entry, "event_entry_day": entry, "target_fy": 2020, "target_fq": 1, "target_is_fy": True,
                             "period_end": entry, "p": rng.uniform(0.2, 0.95), "p_a": np.nan,
                             **{c: rng.uniform(0.2, 0.9) for c in L.MODEL_COLUMNS.values()}, "log_revenue_q": 20.0 + i / 10,
                             "day0": day0, "day1": CAL.shift(day0, 1), "day2": CAL.shift(day0, 2), "hold_sessions": 62.0,
                             "release_basis": "earnings_8k", "car": rng.normal(0, 0.05), "car_mkt": rng.normal(0, 0.05),
                             "y": float(rng.random() < 0.7), "resolved_at": CAL.shift(day0, 30), "y_known": CAL.shift(day0, 30)})
    return pd.DataFrame(rows), prices, F, links


@pytest.fixture(scope="module")
def data():
    return world()


@pytest.fixture()
def labs(data, monkeypatch):
    monkeypatch.setenv(L.OPEN_ENV, "1")
    return {m: L.Lab(*data, m) for m in L.MODES}


@pytest.fixture()
def local(tmp_path, data, monkeypatch):
    """The two caches on disk, as `build` writes them."""
    monkeypatch.setattr(L, "lab_version", lambda local=None: "test-lab")
    d = tmp_path / "local"
    cut = L.Lab(*data, "search")
    L._write(d / "search", cut._claims, cut._prices, cut._F, cut._links, {"cache": "search"})
    L._write(d / "full", *data, {"cache": "full"})
    monkeypatch.delenv(L.OPEN_ENV, raising=False)
    return d


# ---- modes --------------------------------------------------------------------------------------------------------------------------
def test_search_mode_holds_nothing_after_the_cut(data):
    lab = L.Lab(*data, "search")
    c = lab.claims
    assert lab.end == pd.Timestamp("2022-12-30") and c.t0_date.max() <= L.SEARCH_END
    assert max(s.index.max() for by in lab._prices.values() for s, _ in by.values() if len(s)) <= L.SEARCH_END
    assert lab.F.index.max() <= L.SEARCH_END
    later = c.day2.isna()
    assert later.any() and (c.day2.dropna() <= L.SEARCH_END).all()
    for col in L.OUTCOME_COLUMNS:                              # a claim still open at the cut has no outcome of any kind
        assert c.loc[later, col].isna().all(), col
    known = c.y_known.notna()                                  # the verdict is known only when it was resolved by the cut
    assert (c.y_known.dropna() <= L.SEARCH_END).all() and c.y[~known].isna().all() and c.y[known].notna().all()
    assert (c.day2.notna() & ~known).any()                     # released before the cut, resolved after it: return yes, verdict no
    assert len(c) == int((pd.to_datetime(data[0].t0_date) <= L.SEARCH_END).sum())
    assert np.isnan(lab.car(CIKS[0], "2022-12-28", "2023-01-04"))          # a window that ends after the cut has no return
    assert lab._links.end.isna().all() and (lab._links.start <= L.SEARCH_END).all()    # a later change of security is not known
    assert lab.permno(CIKS[22], "2024-01-02") == "90022" and lab.returns(CIKS[22], "2024-01-02").index.max() <= L.SEARCH_END
    early = L.Lab(*data, "search", cut="2021-06-30")
    assert early.end == pd.Timestamp("2021-06-30") and early.claims.t0_date.max() <= early.end and early.F.index.max() <= early.end
    assert early.claims.day2.max() <= early.end and early.claims.y_known.max() <= early.end


def test_the_other_modes_need_the_switch_and_stop_before_the_heldout_period(data, monkeypatch):
    monkeypatch.delenv(L.OPEN_ENV, raising=False)
    for mode in ("confirm", "all"):
        with pytest.raises(L.Stop, match="opened by"):
            L.Lab(*data, mode)
    with pytest.raises(L.Stop, match="unknown mode"):
        L.Lab(*data, "heldout")
    with pytest.raises(L.Stop, match="earlier cut"):
        L.Lab(*data, "search", cut="2023-06-30")
    monkeypatch.setenv(L.OPEN_ENV, "1")
    lab = L.Lab(*data, "confirm")
    assert lab.end == pd.Timestamp("2024-12-31") and lab.F.index.max() <= L.CONFIRM_END
    assert max(s.index.max() for by in lab._prices.values() for s, _ in by.values() if len(s)) <= L.CONFIRM_END
    assert lab.claims.day2.isna().any() and lab.claims.day2.max() <= L.CONFIRM_END       # a release in 2025 is not held
    assert L.Lab(*data, "all").end == DAYS[-1]
    with pytest.raises(L.Stop, match="earlier cut"):
        L.Lab(*data, "confirm", cut="2021-12-31")


def test_the_lab_refuses_a_heldout_claim(data):
    claims = data[0].copy()
    claims.loc[claims.index[-1], "t0_date"] = pd.Timestamp("2025-01-02")
    with pytest.raises(L.Stop, match="development claims only"):
        L.Lab(claims, *data[1:], "search")


def test_a_strategy_cannot_change_the_labs_frames(labs):
    lab = labs["search"]
    c = lab.claims
    c["p"] = 0.0
    c.drop(c.index[:10], inplace=True)
    f = lab.F
    f["mktrf"] = 9.0
    r = lab.returns(CIKS[0], "2021-01-04")
    r.iloc[:] = 9.0
    assert lab.claims.p.abs().sum() > 0 and len(lab.claims) == len(c) + 10 and lab.F.mktrf.max() < 1
    assert lab.returns(CIKS[0], "2021-01-04").max() < 1


# ---- returns ------------------------------------------------------------------------------------------------------------------------
def test_car_is_test_1s_abnormal_return(labs, data):
    lab, (_, prices, F, _) = labs["all"], data
    cik, day0 = CIKS[3], pd.Timestamp("2021-06-15")
    s = prices[cik]["90003"][0]
    want = tt.car(s, day0, CAL.shift(day0, 2), CAL.shift(day0, -250), CAL.shift(day0, -30), F, CAL, "ff3")[0]
    assert lab.car(cik, day0, CAL.shift(day0, 2)) == pytest.approx(want, abs=1e-15)
    win = CAL.between(day0, CAL.shift(day0, 19))               # a 20-session window, by hand
    f, est = F.reindex(win), s[(s.index >= CAL.shift(day0, -250)) & (s.index <= CAL.shift(day0, -30))]
    fe = F.reindex(est.index)
    coef = np.linalg.lstsq(np.column_stack([np.ones(len(est)), fe[tt.FF3]]), est - fe.rf, rcond=None)[0]
    hand = float(((s.reindex(win) - f.rf) - np.column_stack([np.ones(20), f[tt.FF3]]) @ coef).sum())
    assert lab.car(cik, win[0], win[-1]) == pytest.approx(hand, abs=1e-14)
    assert lab.car(cik, win[0], win[-1], "market") == pytest.approx(float((s.reindex(win) - f.mktrf - f.rf).sum()), abs=1e-15)
    assert lab.car(cik, win[0], win[-1], "raw") == pytest.approx(float((s.reindex(win) - f.rf).sum()), abs=1e-15)
    assert lab.car(cik, win[0] + pd.Timedelta(hours=16.5), win[-1], "raw") == lab.car(cik, win[0], win[-1], "raw")   # no time of day
    assert np.isnan(lab.car(CIKS[23], "2022-06-28", "2022-07-05"))         # the company's returns end inside the window
    assert np.isnan(lab.car("0000009999", win[0], win[-1])) and np.isnan(lab.car(cik, pd.NaT, win[-1]))
    s_lab = labs["search"]                                     # a window to a Saturday after the last session still has its return
    assert s_lab.car(cik, "2022-12-01", "2022-12-31", "raw") == s_lab.car(cik, "2022-12-01", "2022-12-30", "raw")
    assert np.isnan(s_lab.car(cik, "2022-12-01", "2023-01-10", "raw"))
    df = pd.DataFrame({"cik": [cik, cik], "a": [win[0], pd.NaT], "b": [win[-1], win[-1]]})
    assert lab.cars(df, "a", "b", "raw", name="drift").notna().tolist() == [True, False] and "drift" in lab._car_names
    with pytest.raises(L.Stop, match="no column"):
        lab.cars(df, "a", "missing")


def test_shift_counts_sessions(labs):
    lab = labs["all"]
    out = lab.shift(pd.Series([pd.Timestamp("2021-07-03"), pd.Timestamp("2021-07-06 16:30"), pd.NaT]), 1)      # a Saturday before a holiday
    assert out.tolist()[:2] == [pd.Timestamp("2021-07-07"), pd.Timestamp("2021-07-07")] and pd.isna(out[2])
    assert lab.shift(pd.Series(pd.to_datetime(["2021-07-06"])), -1)[0] == pd.Timestamp("2021-07-02")
    assert lab._on_or_before(pd.Series(pd.to_datetime(["2021-07-04", "2021-07-06"]))).tolist() == [pd.Timestamp("2021-07-02"), pd.Timestamp("2021-07-06")]


# ---- point in time ------------------------------------------------------------------------------------------------------------------
def test_pit_helpers_see_strictly_earlier_rows(labs):
    lab = labs["all"]
    c = lab.claims
    z, leg = lab.pit_standardize(c, "p", by="family", min_history=20), lab.pit_legs(c, "p", by="family", min_history=20)
    rank = lab.pit_standardize(c, "p", by="family", kind="rank", min_history=20)
    cut = c.t0_date.sort_values().iloc[len(c) // 2]
    changed = c.copy()
    changed.loc[changed.t0_date >= cut, "p"] = 0.5            # the day itself and everything later: no earlier row may notice
    before = (c.t0_date < cut).to_numpy()
    pd.testing.assert_series_equal(lab.pit_standardize(changed, "p", by="family", min_history=20)[before], z[before])
    pd.testing.assert_series_equal(lab.pit_legs(changed, "p", by="family", min_history=20)[before], leg[before])
    first = c.t0_date == c.t0_date.min()
    assert z[first].isna().all() and leg[first].isna().all()                # no history: no score and no leg
    i = c.index[(c.family == "revenue") & z.notna()][-1]
    hist = c[(c.family == "revenue") & (c.t0_date < c.t0_date[i])].p
    assert z[i] == pytest.approx((c.p[i] - hist.mean()) / hist.std(ddof=1))
    assert rank[i] == pytest.approx((hist <= c.p[i]).mean())
    lo, hi = np.quantile(hist, [1 / 3, 2 / 3])
    assert leg[i] == ("long" if c.p[i] > hi else "short" if c.p[i] <= lo else None)
    short = lab.pit_standardize(c, "p", by="family", min_history=20, lookback_days=200)
    recent = hist[c.t0_date[hist.index] >= c.t0_date[i] - pd.Timedelta(days=200)]
    assert short[i] == pytest.approx((c.p[i] - recent.mean()) / recent.std(ddof=1))
    gap = c.copy()
    gap.loc[i, "p"] = np.nan                                   # a row without a value has no rank, no score and no leg
    for kind in ("z", "rank", "demean"):
        assert np.isnan(lab.pit_standardize(gap, "p", by="family", kind=kind, min_history=20)[i]), kind
    assert lab.pit_legs(gap, "p", by="family", min_history=20)[i] is None
    one = lab.pit_legs(c, "p", by="family", min_history=20, low=None)       # one leg alone
    assert set(one.dropna()) == {"long"} and (one == "long").sum() == (leg == "long").sum()


def test_an_outcome_has_no_history_by_issue_date(labs):
    lab = labs["all"]
    c = lab.claims
    for col in ("y", "car", "hold_sessions"):
        with pytest.raises(L.Stop, match="pit_history"):
            lab.pit_standardize(c, col)
    with pytest.raises(L.Stop, match="pit_history"):
        lab.pit_legs(c, "car")
    rate = lab.pit_history(c, "y", "y_known", by="cik")
    n = lab.pit_history(c, "y", "y_known", by="cik", stat="count")
    i = c.index[(c.cik == CIKS[2])][-1]
    public = c[(c.cik == CIKS[2]) & (c.y_known < c.t0_date[i])]
    by_issue = c[(c.cik == CIKS[2]) & (c.t0_date < c.t0_date[i])]
    assert rate[i] == pytest.approx(public.y.mean()) and n[i] == len(public) < len(by_issue)     # issue order would look ahead
    assert n[c.t0_date == c.t0_date.min()].eq(0).all() and rate[c.t0_date == c.t0_date.min()].isna().all()
    recent = lab.pit_history(c, "car", "day2", by="family", stat="sum", lookback_days=120, min_history=5)
    j = c.index[c.family == "revenue"][-1]
    win = c[(c.family == "revenue") & (c.day2 < c.t0_date[j]) & (c.day2 >= c.t0_date[j] - pd.Timedelta(days=120))]
    assert recent[j] == pytest.approx(win.car.sum())


def test_walk_forward_trains_on_rows_realised_before_the_block_and_hides_the_tests_outcomes(labs):
    lab = labs["all"]
    c = lab.claims
    seen = []

    def fit_predict(train, test):
        assert test[L.OUTCOME_COLUMNS].isna().all().all()      # the rows to score come without their outcomes
        seen.append((train.day2.max(), test.t0_date.min(), test.t0_date.max(), len(train)))
        return np.full(len(test), train.car.mean())

    pred = lab.walk_forward(c, fit_predict, realized="day2", min_train=50)
    assert seen and all(last_train < first_test.to_period("Y").start_time for last_train, first_test, _, _ in seen)
    assert all(a.year == b.year for _, a, b, _ in seen)
    assert pred[c.t0_date.dt.year == 2020].isna().all() and pred[c.t0_date.dt.year == 2022].notna().all()
    assert pred[c.t0_date.dt.year == 2022].iloc[0] == pytest.approx(c[c.day2 < "2022-01-01"].car.mean())
    edge = c.copy()                                            # an outcome realised on the first day of a block is not before it
    k = edge.index[edge.t0_date.dt.year == 2020][0]
    edge.loc[k, ["day2", "car"]] = [pd.Timestamp("2021-04-01"), 99.0]
    q = lab.walk_forward(edge, lambda train, test: np.full(len(test), train.car.max()), realized="day2", freq="Q", min_train=50)
    block = edge.t0_date.dt.to_period("Q")
    assert (q[block == "2021Q2"] < 50).all() and (q[block == "2021Q3"] == 99.0).all()
    series = lab.walk_forward(c, lambda train, test: pd.Series(test.p.to_numpy(), index=test.index).iloc[::-1], realized="day2", min_train=50)
    assert (series.dropna() == c.p[series.notna()]).all()      # a Series is taken by its index, not by position
    with pytest.raises(L.Stop, match="fit_predict returned"):
        lab.walk_forward(c, lambda train, test: np.zeros(1), realized="day2", min_train=50)
    with pytest.raises(L.Stop, match="not on the index"):
        lab.walk_forward(c, lambda train, test: pd.Series(0.0, index=range(len(test))) if test.index[0] else None, realized="day2", min_train=50)
    with pytest.raises(L.Stop, match="unique index"):
        lab.walk_forward(pd.concat([c, c]), fit_predict, realized="day2")
    with pytest.raises(L.Stop, match="no column"):
        lab.walk_forward(c, fit_predict, realized="when")
    with pytest.raises(TypeError):
        lab.walk_forward(c, fit_predict)                       # the realised day has no default: the author names it


# ---- the two measures ---------------------------------------------------------------------------------------------------------------
def test_slope_is_test_1s_estimator_on_the_rows_of_its_mode(labs):
    c = labs["all"].claims
    cases = [("search", (c.t0_date <= L.SEARCH_END) & (c.day2 <= "2022-12-30")), ("confirm", (c.day2 > L.SEARCH_END) & (c.day2 <= L.CONFIRM_END))]
    for mode, rows in cases:
        lab = labs[mode]
        got = lab.slope(lab.claims, "car", "p", realized="day2", controls=["log_revenue_q"], standardize=False)
        d = c[rows]
        want = tt.test1(d.assign(car_model="ff3"), "p", ["log_revenue_q"])
        assert got["n"] == len(d) == want["claims"] and got["clusters"] == d.cik.nunique() and got["dof"] == d.cik.nunique() - 1
        assert got["estimate"] == pytest.approx(want["b"]["coef"]) and got["se"] == pytest.approx(want["b"]["se"])
        assert got["p_value"] == pytest.approx(want["b"]["p_value"]) and got["ci95"] == pytest.approx(want["b"]["ci95"])
        per_sd = lab.slope(lab.claims, "car", "p", realized="day2", controls=["log_revenue_q"])
        assert per_sd["estimate"] == pytest.approx(got["estimate"] * d.p.std(ddof=1)) and per_sd["t"] == pytest.approx(got["t"])
        scaled = lab.claims.assign(size=lambda x: x.log_revenue_q * 1e9)        # the units of a control do not matter
        assert lab.slope(scaled, "car", "p", realized="day2", controls=["size"])["estimate"] == pytest.approx(per_sd["estimate"])
    conf = labs["confirm"]                                     # a claim issued in the search years and released after them counts
    got = conf.slope(conf.claims, "car", "p", realized="day2")
    carried = int(((c.t0_date <= L.SEARCH_END) & (c.day2 > L.SEARCH_END)).sum())
    assert carried > 0 and got["n"] == int(cases[1][1].sum()) and got["rows_outside_the_period"] == int((c.day2 <= L.SEARCH_END).sum())
    s = labs["search"]
    sc = s.claims
    res = s.slope(sc, "car", "p", realized="day2")
    assert res["rows"] == len(sc) and res["rows_without_y"] == int(sc.car.isna().sum()) and res["rows_outside_the_period"] == 0
    few = s.slope(sc.head(20), "car", "p", realized="day2")
    assert "not_run" in few and "estimate" not in few
    own = sc.assign(out=sc.car * 2)                            # an outcome of the file's own: its realised day is checked
    with pytest.raises(L.Stop, match="realised day"):
        s.slope(own.assign(when=pd.NaT), "out", "p", realized="when")
    with pytest.raises(L.Stop, match="realised day"):
        s.slope(own.assign(when=pd.Timestamp("2024-01-02")), "out", "p", realized="when")
    for wrong in ("day0", "y_known", "period_end"):            # an outcome of the lab has one public day
        with pytest.raises(L.Stop, match="became public on 'day2'"):
            s.slope(sc, "car", "p", realized=wrong)
    with pytest.raises(L.Stop, match="became public on 'y_known'"):
        s.slope(sc, "y", "p", realized="day2")
    with pytest.raises(L.Stop, match="no longer holds the lab's values"):       # an outcome is used as the lab gives it
        s.slope(sc.assign(car=sc.car.clip(-0.01, 0.01)), "car", "p", realized="day2")
    with pytest.raises(L.Stop, match="no longer holds the lab's values"):
        s.slope(sc.assign(car=sc.car.where(sc.p > 0.5)), "car", "p", realized="day2")
    with pytest.raises(L.Stop, match="cannot be the signal"):
        s.slope(sc, "car", "hold_sessions", realized="day2")
    assert res["cluster"] == "cik" and res["standardize"] is True and res["realized"] == "day2"
    with pytest.raises(L.Stop, match="repeated"):
        s.slope(pd.concat([sc, sc]), "car", "p", realized="day2")
    with pytest.raises(L.Stop, match="pass id="):
        s.slope(sc.drop(columns="claim_id"), "car", "p", realized="day2")
    gap = sc.copy()
    gap.loc[gap.index[:50], "cik"] = None                      # a row without a cluster is not counted
    assert s.slope(gap, "car", "p", realized="day2")["n"] == res["n"] - int(gap.car[:50].notna().sum())


def test_positions_and_alpha_follow_test_2(labs, data):
    mark = lambda x: pd.Series(np.where(x.p > 0.7, "long", np.where(x.p <= 0.45, "short", None)), index=x.index, dtype=object)   # noqa: E731
    s = labs["search"]
    sc = s.claims
    spos, scounts = s.positions(sc, mark(sc), merge_adjacent=False)
    alive = sc[sc.cik != CIKS[23]]
    assert spos["last"].max() == s.end and scounts["open_at_end"] == int((alive.day2.isna() & mark(alive).isin(L.LEGS)).sum())
    gone = spos[spos.cik == CIKS[23]]                         # its returns end on 2022-06-30: held to that day, then out
    assert gone["last"].max() == pd.Timestamp("2022-06-30") and scounts["ended_with_the_returns"] > 0
    one = spos.iloc[0]
    src = sc.set_index("claim_id").loc[one.claim_id]
    assert one.entry_day == src.entry_day and one["first"] == CAL.shift(src.entry_day, 1) and one["last"] == src.day2
    daily = s.daily(spos)
    assert daily.index[0] == spos.entry_day.min() and daily.index[-1] <= L.SEARCH_END
    day = daily.index[400]                                     # one session by hand: the equal-weighted mean of the open positions
    for leg in L.LEGS:
        open_ = spos[(spos.leg == leg) & (spos["first"] <= day) & (spos["last"] >= day)]
        assert daily.loc[day, f"n_{leg}"] == len(open_)
        assert daily.loc[day, leg] == pytest.approx(np.mean([data[1][r.cik][r.permno][0][day] for r in open_.itertuples()]))
    got, want = s.alpha_of(daily, 10.0, min_positions=0), tt.test2(daily, data[2], 10.0, "ff3_mom")
    assert got["estimate"] == pytest.approx(want["alpha_annual"]["coef"]) and got["t"] == want["alpha_daily"]["t"]
    assert got["se"] == pytest.approx(want["alpha_daily"]["se"] * tt.ANNUAL) and got["p_value"] == want["alpha_daily"]["p_value"]
    assert got["ci95"] == want["alpha_annual"]["ci95"] and got["days"] == len(daily)
    both = s.long_short(sc, mark(sc), merge_adjacent=False, min_positions=0)
    assert both["estimate"] == pytest.approx(s.alpha_of(daily, min_positions=0)["estimate"]) and both["net_10bps"]["estimate"] == pytest.approx(got["estimate"])
    assert both["positions"] == scounts and both["held"] == scounts["held"]
    thick = s.alpha_of(daily)                                  # the first sessions hold fewer than 10 positions a leg
    assert thick["days_dropped_thin"] > 0 and thick["days"] == int(((daily.n_long >= 10) & (daily.n_short >= 10)).sum())
    longs = s.long_short(sc, mark(sc).where(lambda v: v == "long", None))       # one leg alone: the empty leg earns the risk-free rate
    assert longs["legs_in_use"] == ["long"] and longs["held"]["short"] == 0 and "estimate" in longs

    conf = labs["confirm"]                                     # confirmation: every position, the sessions after the search only
    cc = conf.claims
    cpos, ccounts = conf.positions(cc, mark(cc), merge_adjacent=False)
    assert (cpos["last"] > L.SEARCH_END).all() and (cpos.entry_day <= L.SEARCH_END).any() and cpos["last"].max() <= L.CONFIRM_END
    assert ccounts["not_held"]["before_the_period"] == len(spos) - scounts["open_at_end"]       # what the search saw to its end
    cd = conf.daily(cpos)
    assert cd.index[0] == pd.Timestamp("2023-01-03") and cd.index[-1] <= L.CONFIRM_END
    with pytest.raises(L.Stop, match="lab.daily returned"):    # a frame the lab did not build, or one that was changed
        conf.alpha_of(tt.portfolio(cpos, conf._prices, conf._F, conf.cal))
    with pytest.raises(L.Stop, match="lab.daily returned"):
        conf.alpha_of(cd.assign(long=cd.long + 0.001))
    with pytest.raises(L.Stop, match="lab.daily returned"):
        conf.alpha_of(cd.iloc[10:])
    gone_short = cc.assign(leg=np.where(cc.p > 0.7, "long", np.where((cc.p <= 0.45) & (cc.day2 <= L.SEARCH_END), "short", None)))
    one_sided = conf.long_short(gone_short, "leg")              # a short leg with no position in the period: no session counts
    assert one_sided["legs_in_use"] == ["long", "short"] and "not_run" in one_sided and one_sided["days"] == 0
    assert conf.permno(CIKS[22], "2024-01-02") == "80000"       # a change of security is followed once it has happened


def test_positions_refuse_what_would_silently_go_wrong(labs):
    s = labs["search"]
    sc = s.claims
    leg = pd.Series(np.where(sc.p > 0.6, "long", "short"), index=sc.index, dtype=object)
    with pytest.raises(L.Stop, match="found"):
        s.positions(sc, leg.str.title())
    with pytest.raises(L.Stop, match="own index"):
        s.positions(sc.iloc[100:].reset_index(drop=True), leg.iloc[100:])
    with pytest.raises(L.Stop, match="repeated"):
        s.positions(pd.concat([sc, sc]), pd.concat([leg, leg]))
    with pytest.raises(L.Stop, match="entered before"):
        s.positions(sc, leg, t0="day2")
    with pytest.raises(L.Stop, match="no column"):
        s.positions(s.events(), "p_mean")
    assert "not_run" in s.long_short(sc, pd.Series(None, index=sc.index, dtype=object))
    sat = sc.assign(until=sc.entry_day + pd.Timedelta(days=30))                # a last day that is no session: the session before it
    pos, _ = s.positions(sat, leg, last="until", merge_adjacent=False)
    assert pos["last"].isin(CAL.days).all() and (pos["last"] <= pos.entry_day + pd.Timedelta(days=30)).all()
    s.daily(pos)
    ev = s.events()                                            # one row per company-day, rolled from quarter to quarter
    ev["leg"] = np.where(ev.cik < CIKS[12], "long", "short")
    ev["until"] = ev.groupby("cik").entry_day.shift(-1)
    rolled, counts = s.positions(ev, "leg", last="until")
    apart, _ = s.positions(ev, "leg", last="until", merge_adjacent=False)
    assert counts["merged"] == len(apart) - len(rolled) > 0 and rolled.groupby("cik").size().max() == 1
    assert s.daily(rolled).to_long.sum() < s.daily(apart).to_long.sum() / 5    # a rolled position pays no cost at the roll


def test_events_are_one_row_per_company_and_day_of_issue(labs):
    lab = labs["search"]
    c, ev = lab.claims, lab.events()
    assert len(ev) == c.groupby(["cik", "t0_date"]).ngroups and ev.event_id.is_unique
    assert list(ev.columns[-len(L.EVENT_OUTCOME_COLUMNS):]) == L.EVENT_OUTCOME_COLUMNS      # the outcomes come last
    row = ev.iloc[5]
    g = c[(c.cik == row.cik) & (c.t0_date == row.t0_date)]
    assert row.n_claims == len(g) == 4 and row.n_families == 4 and row.p_mean == pytest.approx(g.p.mean())
    assert row.p_revenue == pytest.approx(g.p[g.family == "revenue"].mean()) and row.n_gross_margin == 0 and pd.isna(row.p_gross_margin)
    assert g.day0.nunique() == 2                               # two releases: the capex claim is released later
    early = g.sort_values("day0").iloc[0]
    assert row.first_day0 == early.day0 and row.first_day2 == early.day2 and row.car_first == pytest.approx(early.car)
    assert row.last_day2 == g.day2.max() and row.car_mean == pytest.approx(g.drop_duplicates("day0").car.mean())
    part = ev[(ev.resolved_claims < ev.n_claims) & (ev.resolved_claims > 0)]
    assert len(part) and part.last_day2.isna().all() and part.car_mean.isna().all() and part.car_first.notna().all()


# ---- strategy files -----------------------------------------------------------------------------------------------------------------
GOOD = '''
import numpy as np
NAME = "{name}"
FAMILY = "{family}"
KIND = "slope"
SEEN = "{seen}"
DESCRIPTION = """The claim's probability as a z-score against the earlier claims of its family, against the abnormal return of
its release; with the size control as a secondary. A test strategy."""


def run(lab):
    c = lab.claims
    c["z"] = lab.pit_standardize(c, "p", by="family", min_history=20)
    print("a strategy may print", float(c.car.mean()))
    return {{"primary": lab.slope(c, "car", "z", realized="day2"),
            "secondary": {{"with_size": lab.slope(c, "car", "z", realized="day2", controls=["log_revenue_q"])}}}}
'''
INSAMPLE = GOOD.replace('c["z"] = lab.pit_standardize(c, "p", by="family", min_history=20)',
                        'c["z"] = (c.p - c.p.mean()) / c.p.std() + c.car.fillna(0.0)')


def strategy(folder: Path, name: str, text: str = GOOD, family: str = "test", seen: str = "") -> Path:
    path = folder / "strategies" / f"{name}.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.format(name=name, family=family, seen=seen))
    return path


@pytest.mark.parametrize("line, found", [
    ("import os", "import os"), ("from pathlib import Path", "from pathlib import"), ("x = open('f')", "the name open"),
    ("import pandas as pd\nx = pd.read_parquet('f')", "the attribute .read_parquet"), ("x = lab._prices", "the attribute ._prices"),
    ("x = lab._mode", "the attribute ._mode"), ("x = 'ingest_outputs/x'", "the text 'ingest_outputs'"),
    ("x = getattr(lab, 'claims')", "the name getattr"), ("import numpy as np\nx = np.load('f')", "the attribute .load"),
    ("from pandas import read_parquet as rp", "from pandas import read_parquet"), ("from numpy import load", "from numpy import load"),
    ("x = __builtins__", "the name __builtins__"), ("import pandas as pd\nx = pd.io.common", "the attribute .io"),
    ("import pandas as pd\nx = pd.read_excel('f')", "the attribute .read_excel"), ("import sklearn.datasets", "import sklearn.datasets"),
    ("import numpy as np\nnp.genfromtxt('f')", "the attribute .genfromtxt"), ("x = type(lab)", "the name type")])
def test_guard_refuses_what_is_not_a_strategy(tmp_path, line, found):
    path = tmp_path / "s.py"
    path.write_text(line + "\n")
    assert found in L.guard(path)


def test_guard_accepts_ordinary_code(tmp_path):
    path = tmp_path / "s.py"
    path.write_text("import datetime\nimport re\nimport numpy as np\nimport pandas as pd\nfrom sklearn.linear_model import Ridge\n"
                    "DESCRIPTION = 'nothing here uses the ledger or a heldout row'\nx = pd.Series([1, 1, 2]).mode()\nprint(x)\n")
    assert L.guard(path) == []


def test_run_strategy_checks_the_file_and_its_primary(tmp_path, data):
    lab = lambda: L.Lab(*data, "search")                      # noqa: E731
    rec = L.run_strategy(strategy(tmp_path, "good"), lab())
    assert rec["name"] == "good" and rec["primary"]["kind"] == "slope" and rec["seen"] == "" and len(rec["sha256"]) == 64
    assert rec["primary_call"] == 0 and rec["measure_calls"] == 2 and json.dumps(rec, allow_nan=False)
    with pytest.raises(L.Stop, match="NAME must be the file's name"):
        L.run_strategy(strategy(tmp_path, "other", GOOD.replace('"{name}"', '"not_other"')), lab())
    with pytest.raises(L.Stop, match="NAME must be the file's name"):
        L.run_strategy(strategy(tmp_path, "Upper"), lab())
    with pytest.raises(L.Stop, match="of kind alpha"):
        L.run_strategy(strategy(tmp_path, "alpha", GOOD.replace('KIND = "slope"', 'KIND = "alpha"')), lab())
    with pytest.raises(L.Stop, match="not a strategy file"):
        L.run_strategy(strategy(tmp_path, "bad", "import os\n" + GOOD), lab())
    with pytest.raises(L.Stop, match="has no SEEN"):
        L.run_strategy(strategy(tmp_path, "unseen", GOOD.replace('SEEN = "{seen}"\n', "")), lab())
    made = GOOD.replace('"primary": lab.slope(c, "car", "z", realized="day2")', '"primary": {{"kind": "slope", "estimate": 0.5, "t": 9.9, "p_value": 1e-9}}')
    with pytest.raises(L.Stop, match="must be the result of lab.slope"):
        L.run_strategy(strategy(tmp_path, "handmade", made), lab())
    verdict = GOOD.replace('"primary": lab.slope(c, "car", "z", realized="day2")', '"primary": lab.slope(c, "y", "z", realized="y_known")')
    with pytest.raises(L.Stop, match="explains an abnormal return"):
        L.run_strategy(strategy(tmp_path, "verdict", verdict), lab())
    drift = GOOD.replace('c["z"] = ', 'c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)\n    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")\n    c["z"] = ') \
                .replace('"primary": lab.slope(c, "car", "z", realized="day2")', '"primary": lab.slope(c, "drift", "z", realized="b")')
    assert L.run_strategy(strategy(tmp_path, "drift", drift), lab())["primary"]["y"] == "drift"
    short = GOOD.replace('against the abnormal return of\nits release; with the size control as a secondary. A test strategy.', "")
    with pytest.raises(L.Stop, match="full specification"):
        L.run_strategy(strategy(tmp_path, "short", short.replace("The claim's probability as a z-score against the earlier claims of its family, ", "p")), lab())


def test_the_lookahead_check_refuses_a_signal_that_changes_with_later_rows(tmp_path, data, monkeypatch):
    monkeypatch.setattr(L, "PIT_CUTS", (pd.Timestamp("2022-03-31"), pd.Timestamp("2021-09-30")))
    good = L.lookahead(strategy(tmp_path, "good"), data)
    assert good["ok"] is True and all(x["compared"] > 0 and x["differ"] == 0 for x in good["cuts"].values())
    bad = L.lookahead(strategy(tmp_path, "insample", INSAMPLE), data)
    assert bad["ok"] is False and all(x["differ"] > 0 for x in bad["cuts"].values())
    late = GOOD.replace("min_history=20)", "min_history=600)")                  # no row can be compared at the earlier cuts
    assert L.lookahead(strategy(tmp_path, "late", late), data)["ok"] is None
    a = [{"measure": "slope", "name": "x", "ids": ["a", "b", "c"], "t0": [pd.Timestamp("2020-01-02")] * 3, "values": [1.0, np.nan, 2.0]}]
    b = [{"measure": "slope", "name": "x", "ids": ["a", "b", "d"], "t0": [pd.Timestamp("2020-01-02")] * 3, "values": [1.0 + 1e-13, None, 2.0]}]
    assert L.compare_signals(a, b, pd.Timestamp("2020-12-31")) == {"calls": [1, 1], "compared": 1, "differ": 0, "one_run_only": 2}
    b[0]["values"][0] = 1.1
    assert L.compare_signals(a, b, pd.Timestamp("2020-12-31"))["differ"] == 1
    assert L.compare_signals(a, b, pd.Timestamp("2019-12-31"))["compared"] == 0


# ---- trial log, submissions, ledger, report -----------------------------------------------------------------------------------------
def submit(explore: Path, names: list[str]) -> None:
    trials = {t["name"]: t for t in L._lines(explore / "trials.jsonl") if "primary" in t}
    (explore / "submissions.json").write_text(json.dumps(
        [{"name": n, "sha256": trials[n]["sha256"], "family": trials[n]["family"], "kind": trials[n]["kind"], "seen": trials[n]["seen"]}
         for n in names]))


def test_every_search_run_is_a_line_of_the_trial_log(tmp_path, local, monkeypatch):
    monkeypatch.setattr(L, "PIT_CUTS", (pd.Timestamp("2022-03-31"), pd.Timestamp("2021-09-30")))
    monkeypatch.setenv(L.AGENT_ENV, "tester")
    frames = L.Lab.frames("search", local)
    rec = L.search_one(strategy(tmp_path, "a"), frames, tmp_path, local)
    assert rec["lookahead"]["ok"] is True
    with pytest.raises(L.Stop):
        L.search_one(strategy(tmp_path, "b", "import os\n" + GOOD), frames, tmp_path, local)
    with pytest.raises(KeyError):
        L.search_one(strategy(tmp_path, "c", GOOD.replace('c["z"] = ', 'c["z"] = c["nothing"] + ')), frames, tmp_path, local)
    L.search_one(strategy(tmp_path, "d", INSAMPLE), frames, tmp_path, local)
    rows = L._lines(tmp_path / "trials.jsonl")
    assert [r["name"] for r in rows] == ["a", "b", "c", "d"] and all(r["lab"] == "test-lab" and r["by"] == "tester" for r in rows)
    assert "primary" in rows[0] and rows[0]["secondary"]["with_size"]["kind"] == "slope" and rows[0]["lookahead"]["ok"] is True
    assert rows[1]["error"].startswith("Stop") and rows[2]["error"].startswith("KeyError") and rows[3]["lookahead"]["ok"] is False
    assert len(list((tmp_path / "tried").glob("*.py"))) == 4   # every searched file is kept by its hash


def test_the_batch_of_confirmation_runs(tmp_path, local, monkeypatch, capfd):
    monkeypatch.setattr(L, "PIT_CUTS", (pd.Timestamp("2022-03-31"), pd.Timestamp("2021-09-30")))
    frames = L.Lab.frames("search", local)
    with pytest.raises(L.Stop, match="no submissions.json"):
        L.confirm(tmp_path, local)
    a, b = strategy(tmp_path, "a"), strategy(tmp_path, "b", family="placebo")
    seen = strategy(tmp_path, "s", seen="V6b, seen on all development rows")
    crash = strategy(tmp_path, "crash", GOOD.replace("print(", 'c = c if len(c) < 1200 else c.nothing\n    print('))
    for f in (a, b, seen, crash):
        L.search_one(f, frames, tmp_path, local)
    bad = strategy(tmp_path, "insample", INSAMPLE)
    L.search_one(bad, frames, tmp_path, local)
    capfd.readouterr()
    submit(tmp_path, ["a", "insample"])
    with pytest.raises(L.Stop, match="look-ahead check did not pass"):
        L.confirm(tmp_path, local)
    submit(tmp_path, ["a", "b", "s", "crash"])
    a.write_text(a.read_text() + "\n# changed after the search\n")
    with pytest.raises(L.Stop, match="not the one in the list"):
        L.confirm(tmp_path, local)
    a.write_text(a.read_text().replace("\n# changed after the search\n", ""))
    assert not (local / "ledger.jsonl").exists()
    assert L.confirm(tmp_path, local) == ["a", "b", "s", "crash"]
    out = capfd.readouterr()
    assert out.out == "" and out.err == ""                     # nothing a strategy prints reaches the screen
    assert L.confirm(tmp_path, local) == []                    # a strategy is confirmed once
    rows = L._lines(local / "ledger.jsonl")
    assert [r["name"] for r in rows] == ["a", "b", "s", "crash"] and rows[3]["failed"] is True and "AttributeError" not in rows[3]
    assert L.unseal(rows[3]["sealed"])["failed"] == "AttributeError"            # what failed is sealed with the rest
    rec = L.unseal(rows[0]["sealed"])
    full = pd.read_parquet(local / "full" / "claims.parquet")
    released = pd.to_datetime(full.day2)
    assert rec["primary"]["n"] == int(((released > L.SEARCH_END) & (released <= L.CONFIRM_END)).sum())
    assert rows[0]["signals_of_search_rows"]["differ"] == 0 and rows[0]["signals_of_search_rows"]["compared"] > 0
    text = (local / "ledger.jsonl").read_text()
    assert rows[0]["search_primary"]["estimate"] != rec["primary"]["estimate"]
    for k in ("estimate", "se", "t", "p_value"):               # no confirmation number in the clear
        assert str(rec["primary"][k]) not in text, k
    assert "not_run" in L.unseal(rows[3]["sealed"])["primary"]

    md, table = L.report(tmp_path, local)
    by = {r["name"]: r for r in table}
    assert [by[n]["in_family"] for n in ("a", "b", "s", "crash")] == [True, False, False, True]
    assert by["crash"]["p_one_sided"] == 1.0 and by["crash"]["verdict"] == "inconclusive"       # a failed run counts in the family
    c, s = by["a"]["confirm"], by["a"]["search"]
    same = np.sign(c["estimate"]) == np.sign(s["estimate"])
    assert by["a"]["p_one_sided"] == pytest.approx(c["p_value"] / 2 if same else 1 - c["p_value"] / 2)
    assert by["a"]["holm"] == pytest.approx(min(1.0, 2 * by["a"]["p_one_sided"])) and by["crash"]["holm"] == 1.0
    assert by["b"]["verdict"] == "no verdict (outside the family)" and by["s"]["verdict"] == "no verdict (seen result)"
    assert "holm" not in by["b"] and "### The corrected family" in md and "| test | 4 | 0 | 4 | 4 | 8 |" in md and "| placebo | 1 |" in md
    (tmp_path / "ledger_opened.json").write_text("[]")
    with pytest.raises(L.Stop, match="ledger was opened"):
        L.confirm(tmp_path, local)


def test_the_corrected_family_is_capped(tmp_path, local, monkeypatch):
    monkeypatch.setattr(L, "PIT_CUTS", (pd.Timestamp("2022-03-31"),))
    monkeypatch.setattr(L, "CAP", 1)
    frames = L.Lab.frames("search", local)
    for n in ("a", "b"):
        L.search_one(strategy(tmp_path, n), frames, tmp_path, local)
    submit(tmp_path, ["a", "b"])
    with pytest.raises(L.Stop, match="more than 1"):
        L.confirm(tmp_path, local)


def test_reading_and_adjusted_p_values():
    holm, bh = L.adjust([0.01, 0.04, 0.03, 0.005])
    assert holm == pytest.approx([0.03, 0.06, 0.06, 0.02]) and bh == pytest.approx([0.02, 0.04, 0.04, 0.02])
    assert L.adjust([0.5]) == ([0.5], [0.5])
    s = {"estimate": 0.004, "se": 0.002}
    r = L.reading(s, {"estimate": 0.003, "se": 0.002, "p_value": 0.14}, False)
    assert r["p_one_sided"] == pytest.approx(0.07) and r["same_sign"] and not r["contradicted"]
    r = L.reading(s, {"estimate": -0.001, "se": 0.002, "p_value": 0.62}, False)
    assert r["p_one_sided"] == pytest.approx(0.69) and not r["same_sign"] and not r["contradicted"]
    assert L.reading(s, {"estimate": -0.005, "se": 0.002, "p_value": 0.013}, False)["contradicted"]      # the other sign, clearly
    assert L.reading(s, {"estimate": -0.004, "se": 0.003, "p_value": 0.18}, False)["contradicted"]       # too far from the search
    assert L.reading(s, {"not_run": "x"}, False) == {"p_one_sided": 1.0, "same_sign": None, "contradicted": False, "signal_changed": False}
    assert L.plain({"a": np.float64("nan"), 1: pd.Timestamp("2021-01-04"), "b": (np.int64(2), np.bool_(True), pd.NaT)}) == \
        {"a": None, "1": "2021-01-04T00:00:00", "b": [2, True, None]}
    with pytest.raises(L.Stop, match="json cannot write"):
        L.plain({"a": object()})


def test_cli_search_confirm_report(tmp_path, local, monkeypatch, capsys):
    monkeypatch.setattr(L, "PIT_CUTS", (pd.Timestamp("2022-03-31"), pd.Timestamp("2021-09-30")))
    path, common = strategy(tmp_path, "cli"), ["--local", str(local), "--explore", str(tmp_path)]
    broken = strategy(tmp_path, "broken", "import os\n" + GOOD)
    assert L.main(["search", str(broken), str(path), "--quiet", *common]) == 1       # one file fails, the other still runs
    out = capsys.readouterr()
    assert "FAILED broken.py" in out.err and "primary: " in out.out and "look-ahead ok: True" in out.out and "with_size" not in out.out
    assert L.main(["search", str(path), "--full", *common]) == 0                     # the whole record, as json
    assert json.loads(capsys.readouterr().out)["lookahead"]["ok"] is True
    assert L.main(["search", str(path), *common]) == 0                               # by default: one line per result
    out = capsys.readouterr().out
    assert out.count("\n") < 8 and "  with_size: " in out and "measure calls 2" in out
    assert L.main(["confirm", *common]) == 1 and "no submissions.json" in capsys.readouterr().err
    assert L.main(["report", "--open-ledger", *common]) == 1 and "no ledger to open" in capsys.readouterr().err
    assert not (tmp_path / "ledger_opened.json").exists()      # opening nothing does not close the confirmation
    assert L.main(["trials", *common]) == 0
    out = capsys.readouterr().out
    assert "| `cli` | test |" in out and "| `broken` |" in out and "### What the search tried" in out
    assert L.main(["trials", "--name", "cli", *common]) == 0 and "  with_size: " in capsys.readouterr().out
    assert L.main(["trials", "--by", "nobody", *common]) == 0 and "`cli`" not in capsys.readouterr().out
    assert L.main(["trials", "--name", "absent", *common]) == 1 and "no run of absent" in capsys.readouterr().err
    monkeypatch.delenv(L.AGENT_ENV, raising=False)             # the repository's trial log names the author of every line
    assert L.main(["search", str(path), "--local", str(local)]) == 1 and L.AGENT_ENV in capsys.readouterr().err
    submit(tmp_path, ["cli"])
    assert L.main(["confirm", *common]) == 0
    out = capsys.readouterr().out
    assert "recorded cli" in out and "estimate" not in out
    assert L.main(["report", *common]) == 1 and "--open-ledger" in capsys.readouterr().err
    assert L.main(["report", "--open-ledger", *common]) == 0
    assert "| `cli` | test | slope |" in (tmp_path / "report.md").read_text()
    assert json.loads((tmp_path / "ledger_opened.json").read_text())[0]["name"] == "cli"
    assert L.main(["confirm", *common]) == 1 and "ledger was opened" in capsys.readouterr().err
    other = tmp_path / "another_folder"                        # the opening is marked next to the ledger too
    other.mkdir()
    (other / "submissions.json").write_text("[]")
    assert L.main(["confirm", "--local", str(local), "--explore", str(other)]) == 1 and "ledger was opened" in capsys.readouterr().err
    assert L.main(["search", str(path), "--local", str(tmp_path / "none"), "--explore", str(tmp_path)]) == 1


# ---- after the second review --------------------------------------------------------------------------------------------------------
HEAD = ('import numpy as np\nimport pandas as pd\nNAME = "{name}"\nFAMILY = "{family}"\nKIND = "{kind}"\nSEEN = "{seen}"\n'
        'DESCRIPTION = """A test strategy, written only to exercise one behaviour of the lab on the synthetic world of the unit '
        'tests; it is not a strategy of the exploration."""\n\n\ndef run(lab):\n')
Z = '    c = lab.claims\n    c["z"] = lab.pit_standardize(c, "p", by="family", min_history=20)\n'
RET = '    return {"primary": lab.slope(c, "car", "z", realized="day2")}\n'
LEGS = '    c = lab.claims\n    c["leg"] = lab.pit_legs(c, "p", by="family", min_history=20)\n'


def written(folder: Path, name: str, body: str, kind: str = "slope", family: str = "test", seen: str = "") -> Path:
    path = folder / "strategies" / f"{name}.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HEAD.format(name=name, family=family, kind=kind, seen=seen) + body)
    return path


def test_the_lookahead_check_sees_what_a_review_would_miss(tmp_path, data, monkeypatch):
    look = lambda name, body, **kw: L.lookahead(written(tmp_path, name, body, **kw), data)     # noqa: E731
    cuts = lambda out: list(out["cuts"].values())                                                # noqa: E731
    assert look("honest", Z + RET)["ok"] is True and look("to_release", LEGS + '    return {"primary": lab.long_short(c, "leg")}\n', kind="alpha")["ok"] is True
    year = '    c = lab.claims\n    g = c.groupby([c.family, c.t0_date.dt.year]).p\n    c["z"] = (c.p - g.transform("mean")) / g.transform("std")\n' + RET
    out = look("year", year)                                   # a statistic over the calendar year of issue: later claims are in it
    assert out["ok"] is False and all(v["differ"] > 0 for v in cuts(out))
    kept = Z + '    c = c[c.car.notna()]\n    c["z"] = c.z + c.car\n' + RET
    out = look("kept", kept)                                   # the row's own outcome, on a frame filtered on that outcome
    assert out["ok"] is False and all(v["differ"] == 0 and v["one_run_only"] > 0 for v in cuts(out))
    calls = Z + ('    r = lab.slope(c, "car", "z", realized="day2")\n    if len(c) > 1000:\n'
                 '        return {"primary": r, "secondary": {"p": lab.slope(c, "car", "p", realized="day2")}}\n    return {"primary": r}\n')
    out = look("calls", calls)                                 # the number of measure calls depends on the data
    assert out["ok"] is False and all(v["differ"] == 0 and v["calls"] == [2, 1] for v in cuts(out))
    pick = Z + ('    a, b = lab.slope(c, "car", "z", realized="day2"), lab.slope(c, "car", "p", realized="day2")\n    first = len(c) > 1000\n'
                '    return {"primary": a if first else b, "secondary": {"other": b if first else a}}\n')
    out = look("pick", pick)                                   # which call is the primary depends on the data
    assert out["ok"] is False and all(v["differ"] == 0 and v["primary_call"] == [0, 1] for v in cuts(out))
    leave = '    c = lab.claims\n    c["leg"] = "long"\n    c["until"] = c.day2.where(c.car > 0, lab.shift(c.entry_day, 1))\n' \
            '    return {"primary": lab.long_short(c, "leg", last="until")}\n'
    out = look("leave", leave, kind="alpha")                   # the same leg and entry day, but the exit follows the outcome
    assert out["ok"] is False and all(v["differ"] > 0 for v in cuts(out))
    short = Z + '    if len(c) < 1000:\n        raise ValueError("too few rows")\n' + RET
    out = look("short", short)                                 # a file that fails on the shorter labs is not checked
    assert out["ok"] is None and all("error" in v for v in cuts(out))
    monkeypatch.setattr(L, "PIT_CUTS", (pd.Timestamp("2021-12-31"), pd.Timestamp("2020-12-31")))
    assert look("year", year)["ok"] is True                    # why the cuts are not ends of a year


def test_a_long_window_and_a_slope_within_the_period(labs, data):
    lab = labs["search"]
    c = lab.claims
    c["a"], c["b"], c["e"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20), lab.shift(c.entry_day, 3)
    with pytest.raises(L.Stop, match="window of 20 sessions"):                 # the intercept of the year before, charged 20 times
        lab.cars(c, "a", "b", name="drift")
    assert lab.cars(c, "a", "b").notna().any()                 # as a signal the column is the author's business
    lab.cars(c, "a", "e", name="short")                        # three sessions: Test 1's model as it is
    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")
    cik, day = CIKS[1], c.entry_day[c.cik == CIKS[1]].iloc[4]
    win, s, F = CAL.between(CAL.shift(day, 1), CAL.shift(day, 20)), data[1][CIKS[1]]["90001"][0], data[2]
    est = s[(s.index >= CAL.shift(win[0], -250)) & (s.index <= CAL.shift(win[0], -30))]
    fe = F.reindex(est.index)
    coef = np.linalg.lstsq(np.column_stack([np.ones(len(est)), fe[tt.FF3]]), est - fe.rf, rcond=None)[0]
    f = F.reindex(win)
    betas_only = float(((s.reindex(win) - f.rf) - f[tt.FF3].to_numpy() @ coef[1:]).sum())
    assert lab.car(cik, win[0], win[-1], "ff3b") == pytest.approx(betas_only, abs=1e-15)
    assert lab.car(cik, win[0], win[-1], "ff3") == pytest.approx(betas_only - 20 * coef[0], abs=1e-12)     # what the intercept takes
    plain = lab.slope(c, "car", "p", realized="day2", controls=["log_revenue_q"])
    within = lab.slope(c, "car", "p", realized="day2", controls=["log_revenue_q"], fe="M")
    d = c[c.car.notna()].copy()                                # by hand: month indicators as regressors
    d["month"] = d.day2.dt.to_period("M").astype(str)
    X = np.column_stack([np.ones(len(d)), (d.p - d.p.mean()) / d.p.std(ddof=1), d.log_revenue_q, pd.get_dummies(d.month, drop_first=True).to_numpy(float)])
    hand = np.linalg.lstsq(X, d.car.to_numpy(float), rcond=None)[0][1]
    assert within["estimate"] == pytest.approx(hand, rel=1e-8) and within["fe"] == "M" and within["periods"] == d.month.nunique()
    assert within["n"] == plain["n"] and within["estimate"] != pytest.approx(plain["estimate"], rel=1e-6) and plain["fe"] is None
    assert within["y_sd"] == plain["y_sd"] and within["x_sd"] == plain["x_sd"]
    with pytest.raises(L.Stop, match="unknown fe"):
        lab.slope(c, "car", "p", realized="day2", fe="W")


def test_a_slope_never_counts_an_outcome_realised_before_its_signal(labs):
    lab = labs["search"]
    ev = lab.events()
    ev["b"] = lab.shift(ev.entry_day, 2)                       # a signal complete two sessions after the entry
    inside = ev.car_first.notna() & ~(ev.first_day2 > ev.b)
    assert inside.sum() == 0                                    # the synthetic releases come 60 sessions after the entry
    ev.loc[ev.index[:40], "b"] = ev.first_day2[:40] + pd.Timedelta(days=1)    # a signal dated after the release it would explain
    res = lab.slope(ev, "car_first", "p_mean", realized="first_day2", t0="b")
    early = int((ev.car_first.notna() & ~(ev.first_day2 > ev.b)).sum())
    assert early > 0 and res["rows_realised_before_the_signal"] == early
    assert res["n"] == int(ev.car_first.notna().sum()) - early
    assert lab.slope(ev, "car_mkt_first", "p_mean", realized="first_day2")["n"] == int(ev.car_mkt_first.notna().sum())
    one = ev.set_index("event_id").iloc[5]
    c = lab.claims
    g = c[(c.cik == one.cik) & (c.t0_date == one.t0_date)].sort_values("day0")
    assert one.car_mkt_first == pytest.approx(g.car_mkt.iloc[0])
    with pytest.raises(L.Stop, match="became public on 'first_day2'"):
        lab.slope(ev, "car_mkt_first", "p_mean", realized="b")


def test_a_reaction_describes_the_release_and_is_never_a_strategy(labs, data, tmp_path, monkeypatch):
    lab = labs["search"]
    c = lab.claims
    c["s"] = c.y - c.p                                         # the verdict against the probability: known at y_known, after the release
    plain = lab.slope(c, "car", "s", realized="day2", t0="y_known")
    assert plain.get("n", 0) == 0 and plain["rows_realised_before_the_signal"] == int((c.car.notna() & c.s.notna()).sum())
    got = lab.reaction(c, "car", "s", realized="day2", t0="y_known")
    d = c[c.car.notna() & c.s.notna()]
    X = np.column_stack([np.ones(len(d)), (d.s - d.s.mean()) / d.s.std(ddof=1)])
    assert got["kind"] == "reaction" and got["n"] == len(d) and got["absolute"] is False
    assert got["estimate"] == pytest.approx(np.linalg.lstsq(X, d.car.to_numpy(float), rcond=None)[0][1], rel=1e-9)
    size = lab.reaction(c, "car", "s", realized="day2", t0="y_known", absolute=True)
    assert size["estimate"] == pytest.approx(np.linalg.lstsq(X, d.car.abs().to_numpy(float), rcond=None)[0][1], rel=1e-9)
    assert size["y_mean"] == pytest.approx(d.car.abs().mean()) and "|car|" in size["unit"]
    with pytest.raises(L.Stop, match="no longer holds the lab's values"):
        lab.reaction(c.assign(car=c.car.abs()), "car", "s", realized="day2", t0="y_known")
    conf = labs["confirm"]                                     # confirmation: what the search could not see, release or verdict
    cc = conf.claims
    cc["s"] = cc.y - cc.p
    res = conf.reaction(cc, "car", "s", realized="day2", t0="y_known")
    late = cc.car.notna() & cc.s.notna() & ((cc.day2 > L.SEARCH_END) | (cc.y_known > L.SEARCH_END))
    assert res["n"] == int(late.sum()) and (cc.car.notna() & cc.s.notna() & (cc.day2 <= L.SEARCH_END) & (cc.y_known > L.SEARCH_END)).any()
    body = '    c = lab.claims\n    c["s"] = c.y - c.p\n    return {"primary": lab.reaction(c, "car", "s", realized="day2", t0="y_known")}\n'
    rec = L.run_strategy(written(tmp_path, "event", body, kind="event"), L.Lab(*data, "search"))
    assert rec["kind"] == "event" and rec["primary"]["kind"] == "reaction"
    with pytest.raises(L.Stop, match="of kind slope"):          # a strategy's primary is never a reaction
        L.run_strategy(written(tmp_path, "as_slope", body), L.Lab(*data, "search"))
    with pytest.raises(L.Stop, match="of kind reaction"):
        L.run_strategy(written(tmp_path, "as_event", Z + RET, kind="event"), L.Lab(*data, "search"))
    same = {"calls": [1, 1], "compared": 9, "differ": 0, "one_run_only": 0}
    for name, kind in (("strategy", "slope"), ("description", "event")):
        L._append(tmp_path / "local" / "ledger.jsonl", {
            "name": name, "family": "test", "kind": kind, "seen": "", "sha256": "x", "search_primary": {"estimate": 0.004, "se": 0.002},
            "signals_of_search_rows": same,
            "sealed": L.seal({"primary": {"kind": kind, "estimate": 0.003, "se": 0.001, "p_value": 1e-6, "n": 500}, "secondary": {}})})
    by = {r["name"]: r for r in L.report(tmp_path, tmp_path / "local")[1]}
    assert by["strategy"]["in_family"] and by["strategy"]["holm"] == pytest.approx(5e-7)        # alone in the family
    assert not by["description"]["in_family"] and by["description"]["verdict"].startswith("no verdict (a description")


def test_compare_signals_reads_rows_values_and_positions():
    ts, limit = pd.Timestamp("2020-01-02"), pd.Timestamp("2020-12-31")
    sig = lambda ids, values, **kw: [{"measure": "slope", "name": "x", "ids": ids, "t0": [ts] * len(ids), "values": values, **kw}]   # noqa: E731
    out = L.compare_signals(sig(["a", "b"], [1.0, 2.0]), sig(["a", "b"], [1.0, np.nan]), limit)
    assert out == {"calls": [1, 1], "compared": 2, "differ": 1, "one_run_only": 0}       # a value against a missing one differs
    out = L.compare_signals(sig(["a", "b", "c"], [1.0, None, 3.0]), sig(["a"], [1.0]), limit)
    assert out["one_run_only"] == 1 and out["differ"] == 0     # a row without a signal that one run leaves out says nothing
    pos = lambda last: [{"measure": "positions", "name": "leg", "ids": ["a"], "t0": [ts], "values": ["long@2020-01-02"], "last": [last]}]   # noqa: E731
    late, never, early = pd.Timestamp("2021-03-01"), pd.NaT, pd.Timestamp("2020-06-30")
    assert L.compare_signals(pos(late), pos(never), limit)["differ"] == 0       # still open at the cut in both runs
    assert L.compare_signals(pos(late), pos(early), limit)["differ"] == 1       # closed before the cut in one run only
    assert L.compare_signals(pos(early), pos(early), limit) == {"calls": [1, 1], "compared": 1, "differ": 0, "one_run_only": 0}
    same = {"calls": [1, 1], "compared": 5, "differ": 0, "one_run_only": 0}
    assert not L.changed(same) and not L.changed(None) and not L.changed({"error": "ValueError", **same})
    for k, v in (("differ", 1), ("one_run_only", 1), ("calls", [2, 1]), ("primary_call", [0, 1])):
        assert L.changed({**same, k: v}), k


def test_an_outcome_is_used_on_the_day_it_became_public(labs, data):
    lab = labs["search"]
    c = lab.claims
    with pytest.raises(L.Stop, match="became public on 'day2'"):
        lab.pit_history(c, "car", "day0", by="cik")
    with pytest.raises(L.Stop, match="became public on 'y_known'"):
        lab.pit_history(c, "y", "day2", by="cik")
    n1, n5 = lab.pit_history(c, "y", "y_known", by="cik", stat="count"), lab.pit_history(c, "y", "y_known", by="cik", stat="count", min_history=5)
    assert (n1 == n5).all() and ((n1 > 0) & (n1 < 5)).any()    # a count is a count whatever the minimum history of a mean
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")
    with pytest.raises(L.Stop, match="pit_history"):           # a named return and an event outcome have no history by issue date
        lab.pit_standardize(c, "drift")
    with pytest.raises(L.Stop, match="pit_history"):
        lab.pit_legs(lab.events(), "car_first")
    with pytest.raises(L.Stop, match="became public on 'b'"):
        lab.slope(c, "drift", "p", realized="a")
    with pytest.raises(L.Stop, match="no longer holds the lab's values"):
        lab.slope(c.assign(drift=c.drift * np.sign(c.p - 0.5)), "drift", "p", realized="b")
    with pytest.raises(L.Stop, match="no column"):             # the window's days stay in the frame, so that the values can be checked
        lab.slope(c.drop(columns="a"), "drift", "p", realized="b")
    assert lab.slope(c, "drift", "p", realized="b")["n"] == int(c.drift.notna().sum())
    for name in ("car", "p"):
        with pytest.raises(L.Stop, match="choose another name"):
            lab.cars(c, "a", "b", name=name)
    with pytest.raises(L.Stop, match="choose another name"):   # one name, one window
        lab.cars(c, "a", "day2", name="drift")
    ev = lab.events()
    assert lab.slope(ev, "car_first", "p_mean", realized="first_day2")["n"] == int(ev.car_first.notna().sum())
    with pytest.raises(L.Stop, match="became public on 'first_day2'"):
        lab.slope(ev, "car_first", "p_mean", realized="entry_day")
    with pytest.raises(L.Stop, match="no longer holds the lab's values"):
        lab.slope(ev.assign(car_first=ev.car_first.fillna(0.0)), "car_first", "p_mean", realized="first_day2")
    claims = data[0].copy()                                    # an outcome of the lab's last day is known
    i = claims.index[0]
    claims.loc[i, ["day0", "day1", "day2", "resolved_at", "y_known"]] = [pd.Timestamp(x) for x in ("2022-12-28", "2022-12-29", "2022-12-30", "2022-12-30", "2022-12-30")]
    row = L.Lab(claims, *data[1:], "search").claims.set_index("claim_id").loc[claims.claim_id[i]]
    assert pd.notna(row.car) and row.day2 == pd.Timestamp("2022-12-30") and pd.notna(row.y) and row.y_known == pd.Timestamp("2022-12-30")


def test_walk_forward_trains_on_what_was_public_before_the_block(labs):
    lab = labs["search"]
    c = lab.claims
    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)
    c["drift"] = lab.cars(c, "a", "b", model="ff3b", name="drift")
    seen = []

    def fit_predict(train, test):
        start = test.t0_date.min().to_period("Y").start_time
        seen.append({"late_y": int((train.y.notna() & ~(train.y_known < start)).sum()), "y": int(train.y.notna().sum()),
                     "late_drift": int((train.drift.notna() & ~(train.b < start)).sum()), "car": int(train.car.notna().sum()), "rows": len(train),
                     "hidden": bool(test[["drift", "car", "y", "day2", "y_known"]].isna().all().all()),
                     "days": {str(test[k].dtype) for k in ("day0", "day2", "y_known", "resolved_at")}})
        return np.zeros(len(test))

    lab.walk_forward(c, fit_predict, realized="day2", min_train=50)
    assert seen and all(s["late_y"] == 0 and s["late_drift"] == 0 and 0 < s["y"] < s["car"] == s["rows"] and s["hidden"] for s in seen)
    assert all(len(s["days"]) == 1 and next(iter(s["days"])).startswith("datetime64") for s in seen)   # an emptied day is still a day
    seen.clear()
    lab.walk_forward(c, fit_predict, realized="y_known", min_train=50)       # trained on verdicts: every return of those rows is public
    assert seen and all(s["late_y"] == 0 and s["y"] == s["car"] == s["rows"] for s in seen)
    with pytest.raises(L.Stop, match="no column"):             # an outcome without its public day cannot be placed in time
        lab.walk_forward(c.drop(columns="day2"), fit_predict, realized="y_known", min_train=50)


def test_pit_boundaries_and_positions_edges(labs):
    lab = labs["search"]
    legs = lambda ones, twos, threes: lab.pit_legs(pd.DataFrame({                                                    # noqa: E731
        "t0_date": [pd.Timestamp("2021-01-04")] * 30 + [pd.Timestamp("2021-01-05")] * 3,
        "score": [1.0] * ones + [2.0] * twos + [3.0] * threes + [1.0, 2.0, 3.0]}), "score", min_history=30).tolist()[-3:]
    assert legs(11, 9, 10) == ["short", None, "long"]          # short: at or below the low quantile (here exactly 1)
    assert legs(10, 11, 9) == ["short", None, "long"]          # long: strictly above the high quantile (here exactly 2)
    df = pd.DataFrame({"x": [1.0, 1.0], "known": pd.to_datetime(["2021-03-01", None]), "t0_date": pd.to_datetime(["2021-01-04", "2021-03-31"])})
    assert lab.pit_history(df, "x", "known", stat="count", lookback_days=30).tolist() == [0.0, 1.0]     # the lookback includes its first day
    df = pd.DataFrame({"x": [1.0, 2.0, 3.0, 9.0], "t0_date": pd.to_datetime(["2021-01-04"] * 3 + ["2021-01-05"])})
    assert lab.pit_standardize(df, "x", kind="demean", min_history=3).tolist()[-1] == 7.0             # exactly the minimum history
    ev = lab.events()
    one = ev[ev.cik == CIKS[0]].head(2).copy()
    one["leg"], one["until"] = "long", one.entry_day + pd.Timedelta(days=150)
    pos, counts = lab.positions(one, "leg", last="until")      # two overlapping rows are two positions
    assert counts["merged"] == 0 and len(pos) == 2
    one["leg"], one["until"] = ["long", "short"], [one.entry_day.iloc[1], one.entry_day.iloc[1] + pd.Timedelta(days=60)]
    pos, counts = lab.positions(one, "leg", last="until")      # a roll into the other leg is not a merge
    assert counts["merged"] == 0 and sorted(pos.leg) == ["long", "short"] and counts["legs"] == ["long", "short"]
    c = lab.claims.head(1).copy()
    c["until"] = lab.shift(c.entry_day, 1)
    pos, counts = lab.positions(c, pd.Series("long", index=c.index, dtype=object), last="until")
    assert len(pos) == 1 and pos["first"].iloc[0] == pos["last"].iloc[0] and counts["not_held"] == {}     # one session is a holding period
    c = lab.claims
    c = c[(c.cik != CIKS[23]) & (c.t0_date > "2022-07-01")].assign(until=pd.Timestamp("2023-06-30"))
    pos, counts = lab.positions(c, pd.Series("long", index=c.index, dtype=object), last="until", merge_adjacent=False)
    assert counts["open_at_end"] == len(pos) == len(c) and counts["ended_with_the_returns"] == 0
    big = lab.claims
    base = lab.slope(big, "car", "p", realized="day2", controls=["log_revenue_q"])
    scaled = lab.slope(big.assign(size=big.log_revenue_q * 1e13), "car", "p", realized="day2", controls=["size"])
    assert scaled["controls_left_out"] == [] and scaled["estimate"] == pytest.approx(base["estimate"], abs=1e-12)
    assert (lab.early(big) == (big.t0_date <= "2020-12-31")).all() and lab.early(big).any() and not lab.early(big).all()


def test_every_statistic_of_a_file_is_returned_unchanged_and_counted(tmp_path, data):
    run = lambda name, body, **kw: L.run_strategy(written(tmp_path, name, body, **kw), L.Lab(*data, "search"))     # noqa: E731
    with pytest.raises(L.Stop, match="2 measure calls and 1 results"):
        run("hidden", Z + '    lab.slope(c, "car", "p", realized="day2")\n' + RET)
    with pytest.raises(L.Stop, match="return every result once"):
        run("twice", Z + '    r = lab.slope(c, "car", "z", realized="day2")\n    return {"primary": r, "secondary": {"again": r}}\n')
    with pytest.raises(L.Stop, match="changed after the lab returned it"):
        run("edited", Z + '    r = lab.slope(c, "car", "z", realized="day2")\n    r["t"] = 9.9\n    return {"primary": r}\n')
    with pytest.raises(L.Stop, match="every secondary is the result"):
        run("loose", Z + '    return {"primary": lab.slope(c, "car", "z", realized="day2"), "secondary": {"mean": {"car": float(c.car.mean())}}}\n')
    with pytest.raises(L.Stop, match="clustered by company"):
        run("cluster", Z + '    return {"primary": lab.slope(c, "car", "z", realized="day2", cluster="claim_id")}\n')
    raw = Z + '    c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)\n    c["ret"] = lab.cars(c, "a", "b", model="raw", name="ret")\n' \
              '    return {"primary": lab.slope(c, "ret", "z", realized="b")}\n'
    with pytest.raises(L.Stop, match="explains an abnormal return"):
        run("raw", raw)
    with pytest.raises(L.Stop, match="result of lab.long_short"):
        run("own_alpha", LEGS + '    pos, counts = lab.positions(c, "leg")\n    return {"primary": lab.alpha_of(lab.daily(pos))}\n', kind="alpha")
    with pytest.raises(L.Stop, match="default factors and min_positions"):
        run("thin", LEGS + '    return {"primary": lab.long_short(c, "leg", min_positions=5)}\n', kind="alpha")
    rec = run("both", LEGS + '    pos, counts = lab.positions(c, "leg")\n    return {"primary": lab.long_short(c, "leg"), '
                             '"secondary": {"net": lab.alpha_of(lab.daily(pos), 10.0)}}\n', kind="alpha")
    assert rec["measure_calls"] == 2 and rec["primary"]["cost_bps"] == 0 and rec["primary"]["min_positions"] == L.MIN_POSITIONS
    assert rec["primary"]["net_10bps"]["estimate"] == pytest.approx(rec["secondary"]["net"]["estimate"])
    before = (np.geterr(), list(warnings.filters))             # a file's settings end with its run
    run("settings", '    import warnings\n    np.seterr(all="raise")\n    warnings.simplefilter("error")\n' + Z + RET)
    assert (np.geterr(), list(warnings.filters)) == before
    with pytest.raises(TypeError):                             # the lab's column lists cannot be changed in place
        run("lists", '    cols = lab.T0_COLUMNS\n    cols += ["z"]\n' + Z + RET)
    assert isinstance(L.Lab.T0_COLUMNS, tuple) and isinstance(L.T0_COLUMNS, list) and "z" not in L.T0_COLUMNS
    a, b = run("noise", '    c = lab.claims\n    c["z"] = np.random.normal(size=len(c))\n' + RET), run("noise", '    c = lab.claims\n    c["z"] = np.random.normal(size=len(c))\n' + RET)
    assert a["primary"]["estimate"] == b["primary"]["estimate"]                # the generators are seeded before each run


@pytest.mark.parametrize("line, found", [
    ("x = '2021-06-30'", "the year or date"), ("k = 2022", "the year 2022"), ("raise SystemExit(3)", "the name SystemExit"),
    ("def run(lab):\n    lab.end = None", "an assignment to lab.end"), ("x = lab.frames('confirm')", "the attribute .frames"),
    ("import pandas as pd\npd.Series([1.0]).to_string('f')", "the attribute .to_string"), ("x = 'a.csv'", "the text '.csv'"),
    ("import pandas as pd\npd.DataFrame().eval('a')", "the attribute .eval"), ("quit()", "the name quit")])
def test_guard_reads_the_code(tmp_path, line, found):
    path = tmp_path / "s.py"
    path.write_text(line + "\n")
    assert any(found in f for f in L.guard(path)), L.guard(path)


def test_guard_leaves_texts_and_comments_alone(tmp_path):
    path = tmp_path / "s.py"
    path.write_text('"""The claims of 2021, as trials.jsonl logs them."""\nimport numpy as np\n# written to x.csv and y.parquet in 2022\n'
                    'DESCRIPTION = "the search rows end in 2022; nothing is read from ingest_outputs or a .csv"\nSEEN = "V6b of 2026"\n'
                    'def run(lab):\n    """The 2020 block."""\n    rng = np.random.default_rng([20261130, 7])\n    return rng.normal(size=2000)\n')
    assert L.guard(path) == []


def test_the_full_cache_and_a_cut_inside_the_confirmation_period(local, data, monkeypatch):
    with pytest.raises(L.Stop, match="`confirm` and `check` commands only"):
        L.Lab.frames("confirm", local)
    monkeypatch.setenv(L.OPEN_ENV, "1")
    full, cut = L.Lab(*L.Lab.frames("confirm", local), "confirm"), L.Lab(*data, "confirm", cut="2023-08-16")
    assert cut.end == pd.Timestamp("2023-08-16") and cut.claims.t0_date.max() <= cut.end < full.claims.t0_date.max()
    got, c = cut.slope(cut.claims, "car", "p", realized="day2"), full.claims
    assert got["n"] == int(((c.day2 > L.SEARCH_END) & (c.day2 <= cut.end)).sum()) > 0


def fake_ledger(local: Path, rows: list) -> None:
    for name, family, seen, p2, sig in rows:
        L._append(local / "ledger.jsonl", {
            "name": name, "family": family, "kind": "slope", "seen": seen, "sha256": "x", "search_primary": {"estimate": 0.004, "se": 0.002},
            "signals_of_search_rows": sig,
            "sealed": L.seal({"primary": {"kind": "slope", "estimate": 0.003, "se": 0.001, "p_value": p2, "n": 500}, "secondary": {}})})


def test_holm_decides_over_the_family_and_a_changed_signal_is_never_replicated(tmp_path):
    same = {"calls": [1, 1], "compared": 9, "differ": 0, "one_run_only": 0}
    fake_ledger(tmp_path / "one", [("a", "test", "", 0.04, same), ("b", "test", "", 0.04, same), ("c", "test", "", 0.04, same),
                                   ("s", "test", "seen before", 0.9, same), ("p", "placebo", "", 0.9, same)])
    by = {r["name"]: r for r in L.report(tmp_path, tmp_path / "one")[1]}
    assert all(by[n]["holm"] == pytest.approx(0.06) and by[n]["bh"] == pytest.approx(0.02) and by[n]["verdict"] == "inconclusive" for n in "abc")
    assert "holm" not in by["s"] and "holm" not in by["p"]     # three tests in the family, not five
    fake_ledger(tmp_path / "two", [("clean", "test", "", 1e-6, same), ("differ", "test", "", 1e-6, {**same, "differ": 3}),
                                   ("rows", "test", "", 1e-6, {**same, "one_run_only": 2}), ("calls", "test", "", 1e-6, {**same, "calls": [2, 1]}),
                                   ("primary", "test", "", 1e-6, {**same, "primary_call": [0, 1]}), ("blind", "test", "", 1e-6, {**same, "compared": 0})])
    md, rows = L.report(tmp_path, tmp_path / "two")
    by = {r["name"]: r for r in rows}
    assert all(r["holm"] < 0.05 for r in rows) and by["clean"]["verdict"] == "replicated"
    assert all(by[n]["verdict"] == "signal changes with later data" for n in ("differ", "rows", "calls", "primary"))
    assert by["blind"]["verdict"].startswith("not checked")
    assert "replicated: 1;" in md and "signal changes with later data: 4;" in md and "not checked: 1;" in md and "+0.003000" in md


def test_nothing_is_confirmed_unless_every_search_run_reproduces(tmp_path, local, monkeypatch):
    frames = L.Lab.frames("search", local)
    for n in ("a", "b"):
        L.search_one(written(tmp_path, n, Z + RET), frames, tmp_path, local)
    L.search_one(written(tmp_path, "s", Z + RET, seen="V6b, seen"), frames, tmp_path, local)
    L.search_one(written(tmp_path, "blind", Z.replace("min_history=20", "min_history=600") + RET), frames, tmp_path, local)
    rows = L._lines(tmp_path / "trials.jsonl")
    assert [r["lookahead"]["ok"] for r in rows] == [True, True, True, None] and all(r["measure_calls"] == 1 and r["primary_call"] == 0 for r in rows)
    submit(tmp_path, ["blind"])
    with pytest.raises(L.Stop, match="did not pass"):          # a check that compared nothing needs the reviewer's written reason
        L.confirm(tmp_path, local)
    submit(tmp_path, ["s"])
    subs = json.loads((tmp_path / "submissions.json").read_text())
    (tmp_path / "submissions.json").write_text(json.dumps([{**subs[0], "seen": ""}]))
    with pytest.raises(L.Stop, match="family, kind or seen"):  # the list cannot move a seen strategy into the corrected family
        L.confirm(tmp_path, local)
    (tmp_path / "submissions.json").write_text(json.dumps([subs[0], subs[0]]))
    with pytest.raises(L.Stop, match="in the list twice"):
        L.confirm(tmp_path, local)
    rows[1]["primary"]["estimate"] *= 1.01                      # the log of `b` no longer says what the file gives
    (tmp_path / "trials.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    submit(tmp_path, ["a", "b"])
    with pytest.raises(L.Stop, match="does not reproduce"):
        L.confirm(tmp_path, local)
    assert not (local / "ledger.jsonl").exists() and os.environ.get(L.OPEN_ENV) is None      # `a` was not confirmed either
    monkeypatch.setattr(L, "lab_version", lambda local=None: "another-lab")
    with pytest.raises(L.Stop, match="no search run with this lab"):
        L.confirm(tmp_path, local)
    a = {"kind": "slope", "estimate": 0.1, "se": 0.01, "t": 10.0, "n": 50, "p_value": 1e-9}
    assert L.reproduces(a, {**a, "estimate": 0.1 * (1 + 1e-9), "p_value": 2e-9}) and not L.reproduces(a, {**a, "estimate": 0.1001})
    assert not L.reproduces(a, {**a, "n": 51}) and not L.reproduces(a, {k: v for k, v in a.items() if k != "se"})


def test_the_confirmation_repeats_the_lookahead_check_inside_its_period(tmp_path, local, monkeypatch):
    frames = L.Lab.frames("search", local)
    L.search_one(written(tmp_path, "honest", Z + RET), frames, tmp_path, local)
    cheat = Z + ('    late = c.t0_date > c.t0_date.min() + pd.Timedelta(days=1100)\n'
                 '    c["z"] = c.z - (15.0 * c.car.fillna(0.0) * late if len(c) > 1500 else 0.0)\n') + RET
    L.search_one(written(tmp_path, "cheat", cheat), frames, tmp_path, local)   # honest on any lab the search can build
    L.search_one(written(tmp_path, "blind", Z.replace("min_history=20", "min_history=600") + RET), frames, tmp_path, local)
    L.search_one(written(tmp_path, "stopped", Z + RET), frames, tmp_path, local)
    submit(tmp_path, ["honest", "cheat", "blind", "stopped"])
    subs = json.loads((tmp_path / "submissions.json").read_text())
    subs[2]["unchecked"] = "the reviewer read the file: its histories are longer than the cut labs hold"
    (tmp_path / "submissions.json").write_text(json.dumps(subs))
    real = L.run_strategy

    def interrupted(path, lab):                                # a run that ends the process is a ledger row all the same
        if Path(path).stem == "stopped" and lab._mode == "confirm":
            raise SystemExit(3)
        return real(path, lab)
    monkeypatch.setattr(L, "run_strategy", interrupted)
    assert L.confirm(tmp_path, local) == ["honest", "cheat", "blind", "stopped"]
    rows = {r["name"]: r for r in L._lines(local / "ledger.jsonl")}
    inside = rows["honest"]["signals_inside_the_period"]
    assert sorted(inside) == sorted(k.date().isoformat() for k in L.CONFIRM_CUTS)
    assert all(v["compared"] > 0 and not L.changed(v) for v in inside.values()) and not L.changed(rows["honest"]["signals_of_search_rows"])
    assert not L.changed(rows["cheat"]["signals_of_search_rows"])               # the rows the search saw look the same
    assert any(L.changed(v) for v in rows["cheat"]["signals_inside_the_period"].values())
    assert rows["stopped"]["failed"] is True and L.unseal(rows["stopped"]["sealed"])["failed"] == "SystemExit"
    by = {r["name"]: r for r in L.report(tmp_path, local)[1]}
    assert by["cheat"]["verdict"] == "signal changes with later data" and by["blind"]["verdict"].startswith("not checked")
    assert by["honest"]["verdict"] in ("replicated", "contradicted", "inconclusive") and by["stopped"]["verdict"] == "inconclusive"
    assert by["stopped"]["p_one_sided"] == 1.0


def test_silence_covers_the_file_descriptors():
    r, w = os.pipe()
    saved = os.dup(1)
    os.dup2(w, 1)
    try:
        with L.silence():
            os.write(1, b"0.123 from a library\n")
    finally:
        os.dup2(saved, 1)
        os.close(saved)
        os.close(w)
    os.set_blocking(r, False)
    try:
        got = os.read(r, 100)
    except BlockingIOError:
        got = b""
    os.close(r)
    assert got == b""


# ---- this machine's caches and the committed strategies -----------------------------------------------------------------------------
@pytest.mark.skipif(not (L.LOCAL / "full" / "cache.json").exists(),
                    reason="no full cache of the lab (ingest_outputs/trading_local/lab_v2/full): it needs the licensed CRSP rows, "
                           "and it is not kept on disk while the search runs")
def test_the_cache_reproduces_the_committed_v6_numbers(monkeypatch):
    monkeypatch.setenv(L.OPEN_ENV, "1")
    res = L.check(L.LOCAL, L.REPO / "docs/evidence/ms4/trading/tests/results_development.json")
    assert res["ok"], res


def test_the_committed_strategies_are_strategy_files():
    files = sorted((L.EXPLORE / "strategies").glob("*.py"))
    assert files
    for f in files:
        assert L.guard(f) == [], f.name
        L._module(f)
