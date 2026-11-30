"""M4-04.10: the lab of the exploration (`src/eval/trading_lab.py`). Offline: synthetic claims, returns and factors.

What these tests hold the lab to: search mode holds nothing after SEARCH_END; the other modes are closed without the switch; no
held-out claim enters; the two measures are Test 1's and Test 2's estimators and count only the rows of their mode; the
point-in-time helpers see strictly earlier rows; a strategy file reads data only through the lab; a strategy is confirmed once, on
the file that was searched, into a ledger that shows no number; the report's corrections are right.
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
DAYS = CAL.days[(CAL.days >= "2019-01-02") & (CAL.days <= "2024-12-31")]
CIKS = [f"{i:010d}" for i in range(1, 25)]


def world(seed: int = 0):
    """24 companies with daily returns 2019 to 2024 (company 24 ends in mid-2022), factors, links, and four claims a quarter and
    company issued from 2020-03 to 2024-06, each released 60 sessions after its entry day and resolved 30 sessions after that."""
    rng = np.random.default_rng(seed)
    F = pd.DataFrame(rng.normal(0, 0.008, (len(DAYS), 9)), index=DAYS, columns=["mktrf", "smb", "hml", "mktrf5", "smb5", "hml5", "rmw", "cma", "mom"])
    F["rf"], F["rf5"] = 0.0001, 0.0001
    prices = {}
    for i, cik in enumerate(CIKS):
        days = DAYS if i < 23 else DAYS[DAYS <= "2022-06-30"]
        prices[cik] = {f"9{i:04d}": (pd.Series(rng.normal(0.0004, 0.02, len(days)), index=days), set())}
    links = pd.DataFrame({"cik10": CIKS, "permno": [f"9{i:04d}" for i in range(len(CIKS))], "start": pd.Timestamp("2000-01-03"),
                          "end": pd.NaT})
    rows = []
    for q in pd.date_range("2020-03-02", "2024-06-03", freq="QS-MAR"):
        for i, cik in enumerate(CIKS):
            entry = CAL.days[CAL.days.searchsorted(q + pd.Timedelta(days=i % 7))]
            day0 = CAL.shift(entry, 60)
            for k, fam in enumerate(["revenue", "nongaap", "non_numeric", "capex"]):
                rows.append({"claim_id": f"{cik}-{entry.date()}-{k}", "family": fam, "cik": cik, "company_group": "original_50",
                             "inclusion_prob": 1.0, "quantity": "level", "target_label": "FY", "guided_low": 1.0, "guided_high": 2.0,
                             "guidance_accession": f"a{len(rows)}", "t0_at": entry - pd.Timedelta(hours=8), "t0_date": entry - pd.Timedelta(days=1),
                             "entry_day": entry, "target_fy": 2020, "target_fq": 1, "target_is_fy": True, "period_end": entry,
                             "p": rng.uniform(0.2, 0.95), "p_a": np.nan, **{c: rng.uniform(0.2, 0.9) for c in L.MODEL_COLUMNS.values()},
                             "log_revenue_q": 20.0 + i / 10, "day0": day0, "day1": CAL.shift(day0, 1), "day2": CAL.shift(day0, 2),
                             "hold_sessions": 62.0, "release_basis": "earnings_8k", "car": rng.normal(0, 0.05),
                             "car_mkt": rng.normal(0, 0.05), "y": float(rng.random() < 0.7), "resolved_at": CAL.shift(day0, 30)})
    return pd.DataFrame(rows), prices, F, links


@pytest.fixture(scope="module")
def data():
    return world()


@pytest.fixture()
def labs(data, monkeypatch):
    monkeypatch.setenv(L.OPEN_ENV, "1")
    return {m: L.Lab(*data, m) for m in L.MODES}


# ---- modes --------------------------------------------------------------------------------------------------------------------------
def test_search_mode_holds_nothing_after_the_cut(data):
    lab = L.Lab(*data, "search")
    c = lab.claims
    assert lab.end == pd.Timestamp("2022-12-30") and c.t0_date.max() <= L.SEARCH_END
    assert max(s.index.max() for by in lab._prices.values() for s, _ in by.values()) <= L.SEARCH_END
    assert lab.F.index.max() <= L.SEARCH_END
    later = c.day2.isna()
    assert later.any() and (c.day2.dropna() <= L.SEARCH_END).all()
    for col in L.OUTCOME_COLUMNS:                              # a claim still open at the cut has no outcome of any kind
        assert c.loc[later, col].isna().all(), col
    known = c.resolved_at.notna()                              # the verdict is known only when it was resolved by the cut
    assert (c.resolved_at.dropna() <= L.SEARCH_END).all() and c.y[~known].isna().all() and c.y[known].notna().all()
    assert (c.day2.notna() & ~known).any()                     # released before the cut, resolved after it: return yes, verdict no
    full = data[0]
    assert len(c) == int((pd.to_datetime(full.t0_date) <= L.SEARCH_END).sum())
    assert np.isnan(lab.car(CIKS[0], "2022-12-28", "2023-01-04"))          # a window that ends after the cut has no return


def test_the_other_modes_need_the_switch(data, monkeypatch):
    monkeypatch.delenv(L.OPEN_ENV, raising=False)
    for mode in ("confirm", "all"):
        with pytest.raises(L.Stop, match="opened by"):
            L.Lab(*data, mode)
    with pytest.raises(L.Stop, match="unknown mode"):
        L.Lab(*data, "heldout")


def test_the_lab_refuses_a_heldout_claim(data):
    claims = data[0].copy()
    claims.loc[claims.index[-1], "t0_date"] = pd.Timestamp("2025-01-02")
    with pytest.raises(L.Stop, match="development claims only"):
        L.Lab(claims, *data[1:], "search")


def test_evaluated_rows_by_mode(labs):
    t = pd.Series(pd.to_datetime(["2022-12-31", "2023-01-01"]))
    assert labs["search"].evaluated(t).tolist() == [True, False]
    assert labs["confirm"].evaluated(t).tolist() == [False, True]
    assert labs["all"].evaluated(t).tolist() == [True, True]


# ---- returns ------------------------------------------------------------------------------------------------------------------------
def test_car_is_test_1s_abnormal_return(labs, data):
    lab, (_, prices, F, _) = labs["all"], data
    cik, day0 = CIKS[3], pd.Timestamp("2021-06-15")
    s = prices[cik]["90003"][0]
    want = tt.car(s, day0, CAL.shift(day0, 2), CAL.shift(day0, -250), CAL.shift(day0, -30), F, CAL, "ff3")[0]
    assert lab.car(cik, day0, CAL.shift(day0, 2)) == pytest.approx(want, abs=1e-15)
    win = CAL.between(day0, CAL.shift(day0, 9))
    f = F.reindex(win)
    assert lab.car(cik, win[0], win[-1], "market") == pytest.approx(float((s.reindex(win) - f.mktrf - f.rf).sum()), abs=1e-15)
    assert lab.car(cik, win[0], win[-1], "raw") == pytest.approx(float((s.reindex(win) - f.rf).sum()), abs=1e-15)
    assert np.isnan(lab.car(CIKS[23], "2022-06-28", "2022-07-05"))         # the company's returns end inside the window
    assert np.isnan(lab.car("0000009999", win[0], win[-1])) and np.isnan(lab.car(cik, pd.NaT, win[-1]))
    df = pd.DataFrame({"cik": [cik, cik], "a": [win[0], pd.NaT], "b": [win[-1], win[-1]]})
    assert lab.cars(df, "a", "b", "raw").notna().tolist() == [True, False]


def test_shift_counts_sessions(labs):
    out = labs["all"].shift(pd.Series(pd.to_datetime(["2021-07-03", "2021-07-06", None])), 1)      # a Saturday before a holiday
    assert out.tolist()[:2] == [pd.Timestamp("2021-07-07"), pd.Timestamp("2021-07-07")] and pd.isna(out[2])
    assert labs["all"].shift(pd.Series(pd.to_datetime(["2021-07-06"])), -1)[0] == pd.Timestamp("2021-07-02")


# ---- point in time ------------------------------------------------------------------------------------------------------------------
def test_pit_helpers_see_strictly_earlier_rows(labs):
    lab = labs["all"]
    c = lab.claims.copy()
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


def test_walk_forward_trains_on_rows_realised_before_the_block(labs):
    lab = labs["all"]
    c = lab.claims.copy()
    seen = []

    def fit_predict(train, test):
        seen.append((train.day2.max(), test.t0_date.min(), test.t0_date.max(), len(train)))
        return np.full(len(test), train.car.mean())

    pred = lab.walk_forward(c, fit_predict, min_train=50)
    assert seen and all(last_train < first_test.to_period("Y").start_time for last_train, first_test, _, _ in seen)
    assert all(a.year == b.year for _, a, b, _ in seen)
    assert pred[c.t0_date.dt.year == 2020].isna().all() and pred[c.t0_date.dt.year == 2022].notna().all()
    y22 = c[c.day2 < "2022-01-01"].car.mean()
    assert pred[c.t0_date.dt.year == 2022].iloc[0] == pytest.approx(y22)
    quarters = lab.walk_forward(c, fit_predict, freq="Q", min_train=50)
    assert quarters.notna().sum() > pred.notna().sum()
    with pytest.raises(L.Stop, match="fit_predict returned"):
        lab.walk_forward(c, lambda train, test: np.zeros(1), min_train=50)


# ---- the two measures ---------------------------------------------------------------------------------------------------------------
def test_slope_is_test_1s_estimator_on_the_rows_of_its_mode(labs):
    c = labs["all"].claims
    for mode, rows in [("search", (c.t0_date <= L.SEARCH_END) & (c.day2 <= "2022-12-30")), ("confirm", c.t0_date > L.SEARCH_END)]:
        lab = labs[mode]
        got = lab.slope(lab.claims, "car", "p", controls=["log_revenue_q"], standardize=False)
        d = c[rows]
        want = tt.test1(d.assign(car_model="ff3"), "p", ["log_revenue_q"])
        assert got["n"] == len(d) == want["claims"] and got["clusters"] == d.cik.nunique()
        assert got["estimate"] == pytest.approx(want["b"]["coef"]) and got["se"] == pytest.approx(want["b"]["se"])
        assert got["p_value"] == pytest.approx(want["b"]["p_value"]) and got["ci95"] == pytest.approx(want["b"]["ci95"])
        per_sd = lab.slope(lab.claims, "car", "p", controls=["log_revenue_q"])
        assert per_sd["estimate"] == pytest.approx(got["estimate"] * d.p.std(ddof=1)) and per_sd["t"] == pytest.approx(got["t"])
    few = labs["search"].slope(labs["search"].claims.head(20), "car", "p")
    assert "not_run" in few and "estimate" not in few


def test_positions_and_alpha_follow_test_2(labs, data):
    c = labs["all"].claims
    leg = pd.Series(np.where(c.p > 0.7, "long", np.where(c.p <= 0.45, "short", None)), index=c.index, dtype=object)
    lab = labs["confirm"]
    pos, counts = lab.positions(lab.claims, leg)
    rows = c[c.t0_date > L.SEARCH_END]
    assert counts["rows"] == len(rows) and set(pos.claim_id) <= set(rows.claim_id)
    alive = rows[rows.cik != CIKS[23]]                         # company 24 has no return after 2022-06-30
    assert counts["held"] == {k: int((leg[alive.index] == k).sum()) for k in L.LEGS} and counts["open_at_end"] == 0
    assert counts["not_held"] == {"series_ends_before_holding_period": int(leg[rows.index].isin(L.LEGS).sum()) - len(pos)}
    one = pos.iloc[0]
    src = c.set_index("claim_id").loc[one.claim_id]
    assert one.entry_day == src.entry_day and one["first"] == CAL.shift(src.entry_day, 1) and one["last"] == src.day2
    daily = lab.daily(pos)
    assert daily.index[0] == pos.entry_day.min() and daily.index[-1] == pos["last"].max()
    got, want = lab.alpha_of(daily, 10.0), tt.test2(daily, data[2], 10.0, "ff3_mom")
    assert got["estimate"] == pytest.approx(want["alpha_annual"]["coef"]) and got["t"] == want["alpha_daily"]["t"]
    both = lab.long_short(lab.claims, leg)
    assert both["estimate"] == pytest.approx(lab.alpha_of(daily)["estimate"]) and both["net_10bps"]["estimate"] == pytest.approx(got["estimate"])
    assert both["positions"] == counts

    s = labs["search"]
    sc = s.claims
    sleg = leg[: len(sc)].set_axis(sc.index)
    spos, scounts = s.positions(sc, sleg)
    assert spos["last"].max() == s.end and scounts["open_at_end"] == int((sc.day2.isna() & sleg.isin(L.LEGS) & (sc.cik != CIKS[23])).sum())
    gone = spos[spos.cik == CIKS[23]]                         # its returns end on 2022-06-30: held to that day, then out
    assert gone["last"].max() == pd.Timestamp("2022-06-30") and scounts["ended_with_the_returns"] > 0
    assert s.daily(spos).index[-1] <= L.SEARCH_END
    none = s.long_short(sc, pd.Series(None, index=sc.index, dtype=object))
    assert "not_run" in none


def test_events_are_one_row_per_company_and_day_of_issue(labs):
    lab = labs["search"]
    c, ev = lab.claims, lab.events()
    assert len(ev) == c.groupby(["cik", "t0_date"]).ngroups and ev.event_id.is_unique
    row = ev.iloc[5]
    g = c[(c.cik == row.cik) & (c.t0_date == row.t0_date)]
    assert row.n_claims == len(g) == 4 and row.n_families == 4 and row.p_mean == pytest.approx(g.p.mean())
    assert row.p_revenue == pytest.approx(g.p[g.family == "revenue"].mean()) and row.n_gross_margin == 0 and pd.isna(row.p_gross_margin)
    assert row.first_day0 == g.day0.min() and row.car_first == pytest.approx(g.sort_values("day0").car.iloc[0])
    open_ = ev[ev.n_resolved < ev.n_claims]
    assert len(open_) and open_.last_day2.isna().all() and open_.car_mean.isna().all()


# ---- strategy files, trial log, ledger ----------------------------------------------------------------------------------------------
GOOD = '''
import numpy as np
NAME = "{name}"
FAMILY = "test"
KIND = "slope"
DESCRIPTION = """The claim's probability against the release's abnormal return."""


def run(lab):
    c = lab.claims
    return {{"primary": lab.slope(c, "car", "p"), "secondary": {{"with_size": lab.slope(c, "car", "p", controls=["log_revenue_q"])}}}}
'''


def strategy(tmp_path: Path, name: str, text: str = GOOD) -> Path:
    path = tmp_path / f"{name}.py"
    path.write_text(text.format(name=name))
    return path


@pytest.mark.parametrize("line, found", [
    ("import os", "import os"), ("from pathlib import Path", "from pathlib import"), ("x = open('f')", "the name open"),
    ("import pandas as pd\nx = pd.read_parquet('f')", "the attribute .read_parquet"), ("x = lab._prices", "the attribute ._prices"),
    ("if lab.mode == 'search': pass", "the attribute .mode"), ("x = 'ingest_outputs/x'", "the text 'ingest_outputs'"),
    ("x = getattr(lab, 'claims')", "the name getattr"), ("import numpy as np\nx = np.load('f')", "the attribute .load")])
def test_guard_refuses_what_is_not_a_strategy(tmp_path, line, found):
    path = tmp_path / "s.py"
    path.write_text(line + "\n")
    assert found in L.guard(path)


def test_run_strategy_checks_the_file(tmp_path, labs):
    rec = L.run_strategy(strategy(tmp_path, "good"), labs["search"])
    assert rec["name"] == "good" and rec["primary"]["kind"] == "slope" and rec["mode"] == "search" and len(rec["sha256"]) == 64
    assert L.guard(strategy(tmp_path, "good")) == []
    with pytest.raises(L.Stop, match="NAME must be the file's name"):
        L.run_strategy(strategy(tmp_path, "other", GOOD.replace('"{name}"', '"not_other"')), labs["search"])
    with pytest.raises(L.Stop, match="primary result of kind"):
        L.run_strategy(strategy(tmp_path, "alpha", GOOD.replace('KIND = "slope"', 'KIND = "alpha"')), labs["search"])
    with pytest.raises(L.Stop, match="not a strategy file"):
        L.run_strategy(strategy(tmp_path, "bad", "import os\n" + GOOD), labs["search"])


def test_a_strategy_is_confirmed_once_into_a_sealed_ledger(tmp_path, labs):
    trials, ledger = tmp_path / "trials.jsonl", tmp_path / "ledger.jsonl"
    a, b = strategy(tmp_path, "a"), strategy(tmp_path, "b")
    with pytest.raises(L.Stop, match="no search run"):
        L.confirm([str(a)], labs["confirm"], trials, ledger)
    found = L.search([str(a), str(b), str(a)], labs["search"], trials)
    assert [t["name"] for t in L._lines(trials)] == ["a", "b", "a"]
    assert L.confirm([str(a)], labs["confirm"], trials, ledger) == ["a"]
    with pytest.raises(L.Stop, match="confirmed once"):
        L.confirm([str(a)], labs["confirm"], trials, ledger)
    b.write_text(b.read_text() + "\n# changed after the search\n")
    with pytest.raises(L.Stop, match="no search run"):
        L.confirm([str(b)], labs["confirm"], trials, ledger)
    row = L._lines(ledger)
    assert len(row) == 1 and set(row[0]) == {"at", "name", "family", "kind", "sha256", "search_primary", "sealed"}
    rec = L.unseal(row[0]["sealed"])
    assert rec["mode"] == "confirm" and rec["primary"]["n"] == int((labs["all"].claims.t0_date > L.SEARCH_END).sum())
    text = ledger.read_text()
    assert row[0]["search_primary"]["estimate"] == found[0]["primary"]["estimate"] != rec["primary"]["estimate"]
    for k in ("estimate", "se", "t", "p_value"):               # no confirmation number in the clear
        assert str(rec["primary"][k]) not in text, k

    md, rows = L.report(trials, ledger)
    assert len(rows) == 1 and rows[0]["name"] == "a" and rows[0]["holm"] == pytest.approx(rows[0]["confirm"]["p_value"])
    assert rows[0]["replicates"] == (rows[0]["same_sign"] and rows[0]["holm"] < 0.05)
    assert "| `a` | test | slope |" in md and "| test | 3 | 2 | 2 |" in md and "Strategies in the ledger: 1" in md


def test_adjusted_p_values():
    holm, bh = L.adjust([0.01, 0.04, 0.03, 0.005])
    assert holm == pytest.approx([0.03, 0.06, 0.06, 0.02]) and bh == pytest.approx([0.02, 0.04, 0.04, 0.02])
    holm, bh = L.adjust([0.5])
    assert holm == [0.5] and bh == [0.5]


def test_cli_search_confirm_report(tmp_path, data, monkeypatch, capsys):
    local = tmp_path / "local"
    local.mkdir()
    claims, prices, F, links = data
    claims.to_parquet(local / "claims.parquet")
    pd.concat([pd.DataFrame({"cik": cik, "permno": p, "day": s.index, "ret": s.to_numpy(), "delist": False})
               for cik, by in prices.items() for p, (s, _) in by.items()]).to_parquet(local / "returns.parquet")
    F.to_parquet(local / "factors.parquet")
    links.to_parquet(local / "links.parquet")
    (local / "cache.json").write_text("{}")
    monkeypatch.delenv(L.OPEN_ENV, raising=False)
    path, common = strategy(tmp_path, "cli"), ["--local", str(local), "--trials", str(tmp_path / "t.jsonl")]
    assert L.main(["search", str(path), *common]) == 0
    assert json.loads(capsys.readouterr().out)["primary"]["n"] > 0
    assert L.main(["confirm", str(path), *common]) == 0
    out = capsys.readouterr().out
    assert "recorded cli" in out and "estimate" not in out
    assert L.main(["confirm", str(path), *common]) == 1 and "confirmed once" in capsys.readouterr().err
    assert L.main(["report", "--out", str(tmp_path / "out"), *common]) == 1 and "--open-ledger" in capsys.readouterr().err
    assert L.main(["report", "--open-ledger", "--out", str(tmp_path / "out"), *common]) == 0
    assert "| `cli` | test | slope |" in (tmp_path / "out" / "report.md").read_text()
    assert json.loads((tmp_path / "out" / "ledger_opened.json").read_text())[0]["name"] == "cli"
    assert L.main(["search", str(tmp_path / "missing_cache.py"), "--local", str(tmp_path / "none")]) == 1


# ---- the local cache, when this machine has one -------------------------------------------------------------------------------------
@pytest.mark.skipif(not (L.LOCAL / "cache.json").exists(), reason="no local cache of the lab (ingest_outputs/trading_local/lab_v1): it needs the licensed CRSP rows")
def test_the_cache_reproduces_the_committed_v6_numbers(monkeypatch):
    monkeypatch.setenv(L.OPEN_ENV, "1")
    res = L.check(L.LOCAL, L.REPO / "docs/evidence/ms4/trading/tests/results_development.json", L.REPO / "docs/evidence/ms4/trading/manifest.json")
    assert res["ok"], res


def test_the_committed_strategies_are_strategy_files():
    files = sorted((L.EXPLORE / "strategies").glob("*.py"))
    assert files
    for f in files:
        assert L.guard(f) == [], f.name
