"""M4-04.10: the lab of the exploration (`src/eval/trading_lab.py`). Offline: synthetic claims, returns and factors.

What these tests hold the lab to: search mode holds nothing after SEARCH_END (claims, outcomes, returns, factors, link ends); the
other modes are closed without the switch and stop before the held-out period; no held-out claim enters; the two measures are
Test 1's and Test 2's estimators and count, in confirmation mode, only what the search could not see; the point-in-time helpers
see strictly earlier rows and never order an outcome by its issue date; the look-ahead check refuses a fit on every row; a
strategy reads data only through the lab and its primary is a lab measure of an abnormal return; a strategy is confirmed once, in
one batch, from a committed list, on the file that was searched, into a ledger that shows no number; the report's reading is right.
"""
import json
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
    with pytest.raises(L.Stop, match="realised day"):
        s.slope(sc.assign(when=pd.NaT), "car", "p", realized="when")
    with pytest.raises(L.Stop, match="realised day"):
        s.slope(sc.assign(when=pd.Timestamp("2024-01-02")), "car", "p", realized="when")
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
    with pytest.raises(L.Stop, match="search period"):
        conf.alpha_of(tt.portfolio(cpos, conf._prices, conf._F, conf.cal))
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
            "secondary": {{"with_size": lab.slope(c, "car", "z", realized="day2", controls=["log_revenue_q"]), "n": np.int64(3)}}}}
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
    assert rec["secondary"]["n"] == 3 and json.dumps(rec, allow_nan=False)       # numpy values are written as plain ones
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
    drift = GOOD.replace('c["z"] = ', 'c["a"], c["b"] = lab.shift(c.entry_day, 1), lab.shift(c.entry_day, 20)\n    c["drift"] = lab.cars(c, "a", "b", name="drift")\n    c["z"] = ') \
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
    crash = strategy(tmp_path, "crash", GOOD.replace("print(", 'c = c[c.t0_date < "2023-01-01"] if len(c) < 1200 else c.nothing\n    print('))
    for f in (a, b, seen, crash):
        L.search_one(f, frames, tmp_path, local)
    bad = strategy(tmp_path, "insample", INSAMPLE)
    L.search_one(bad, frames, tmp_path, local)
    capfd.readouterr()
    submit(tmp_path, ["a", "insample"])
    with pytest.raises(L.Stop, match="look-ahead check failed"):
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
    assert [r["name"] for r in rows] == ["a", "b", "s", "crash"] and rows[3]["failed"] == "AttributeError"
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
    assert "FAILED broken.py" in out.err and json.loads(out.out[out.out.index("{"):])["lookahead"]["ok"] is True
    assert L.main(["confirm", *common]) == 1 and "no submissions.json" in capsys.readouterr().err
    submit(tmp_path, ["cli"])
    assert L.main(["confirm", *common]) == 0
    out = capsys.readouterr().out
    assert "recorded cli" in out and "estimate" not in out
    assert L.main(["report", *common]) == 1 and "--open-ledger" in capsys.readouterr().err
    assert L.main(["report", "--open-ledger", *common]) == 0
    assert "| `cli` | test | slope |" in (tmp_path / "report.md").read_text()
    assert json.loads((tmp_path / "ledger_opened.json").read_text())[0]["name"] == "cli"
    assert L.main(["confirm", *common]) == 1 and "ledger was opened" in capsys.readouterr().err
    assert L.main(["search", str(path), "--local", str(tmp_path / "none"), "--explore", str(tmp_path)]) == 1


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
