"""Offline tests of the price block (src/predict/price.py) on a synthetic CRSP-shaped folder: no licensed data, no network."""
import sys

import numpy as np
import pandas as pd
import pytest

from src.predict import price

DATES = pd.bdate_range("2020-01-02", periods=60)
FIRMS = {"0000000001": (11, 3571), "0000000002": (12, 3572), "0000000003": (13, 3576), "0000000004": (14, 3577),
         "0000000005": (15, 2834)}      # cik -> (permno, siccd): four firms in SIC 35, one alone in SIC 28


def _ret(k: int, t: int) -> float:
    return 0.001 * ((k + 1) * (t % 7) - 3) + 0.0005 * k


def write_crsp(root, stop=None, extra_permno=False, bump_from=None):
    """CRSP-shaped folder: _links/<date>/crsp_links.csv and <cik>/<date>/daily.csv. `stop` ends one firm's rows early; `bump_from`
    adds 5% to every return from that date on."""
    links = []
    for k, (cik, (permno, sic)) in enumerate(FIRMS.items()):
        days = DATES if not (stop and cik == stop[0]) else DATES[:stop[1]]
        r = np.array([_ret(k, t) for t in range(len(days))])
        if bump_from is not None:
            r = r + np.where(days >= bump_from, 0.05, 0.0)
        d = pd.DataFrame({"permno": permno, "dlycaldt": days.strftime("%Y-%m-%d"), "dlyret": r, "siccd": sic, "dlycap": 1e9})
        if extra_permno and k == 0:   # a second, unlinked security of the same company with absurd returns
            d = pd.concat([d, d.assign(permno=99, dlyret=0.5, dlycap=1e12)])
        (root / cik / "2026-01-01").mkdir(parents=True)
        d.to_csv(root / cik / "2026-01-01" / "daily.csv", index=False)
        links.append({"cik10": cik, "permno": permno, "primary": "true", "link_start": "2010-01-01", "link_end": ""})
    (root / "_links" / "2026-01-01").mkdir(parents=True)
    pd.DataFrame(links).to_csv(root / "_links" / "2026-01-01" / "crsp_links.csv", index=False)
    return root


def claims_and_snapshots():
    X = pd.DataFrame({"cik": ["0000000001", "0000000005", "0000000002"], "t0_date": pd.to_datetime([DATES[10]] * 3),
                      "target_is_fy": [False, False, True]})
    S = pd.DataFrame({"i": [0, 0, 1, 2], "tau": [DATES[10], DATES[25], DATES[25], DATES[40]],
                      "days_to_period_end": [40.0, 20.0, 20.0, 30.0]})
    return X, S


def block(tmp_path, name="crsp", **kw):
    X, S = claims_and_snapshots()
    return price.price_block(S, X, price.load_returns(write_crsp(tmp_path / name, **kw))), X, S


def test_windows_end_before_the_snapshot_and_later_returns_change_nothing(tmp_path):
    F, X, S = block(tmp_path)
    assert (F.px_known < S.tau).all()
    G, _, _ = block(tmp_path, "bumped", bump_from=DATES[25])     # every return on or after the second snapshot's date changes
    pd.testing.assert_frame_equal(F.loc[[0, 1, 2]], G.loc[[0, 1, 2]])  # snapshots dated on or before that day are unchanged
    assert not np.isclose(F.loc[3, "px_mkt_t0"], G.loc[3, "px_mkt_t0"])


def test_market_adjusted_return_since_issue(tmp_path):
    F, X, S = block(tmp_path)
    r = np.array([[_ret(k, t) for k in range(len(FIRMS))] for t in range(len(DATES))])
    a, b = 9, 24                       # last closes before t0 (DATES[10]) and before the snapshot (DATES[25])
    mkt = np.log1p(r[a + 1:b + 1].mean(axis=1)).sum()
    own = np.log1p(r[a + 1:b + 1, 0]).sum()
    assert F.loc[1, "px_mkt_t0"] == pytest.approx(mkt)
    assert F.loc[1, "px_car_t0"] == pytest.approx(own - mkt)
    assert F.loc[0, "px_car_t0"] == pytest.approx(0.0)    # at t0 the window is empty
    peers = np.log1p(r[a + 1:b + 1, 1:4].mean(axis=1)).sum()
    assert F.loc[1, "px_iar_t0"] == pytest.approx(own - peers)


def test_industry_needs_three_peers(tmp_path):
    F, _, _ = block(tmp_path)
    assert F.loc[1, ["px_iar_t0", "px_ind_t0"]].notna().all()     # SIC 35: three other firms
    assert F.loc[2, ["px_iar_t0", "px_ind_t0"]].isna().all()      # SIC 28: alone
    assert F.loc[2, "px_car_t0"] == F.loc[2, "px_car_t0"]         # its own market-adjusted return is still there


def test_a_company_without_recent_returns_gets_nan(tmp_path):
    F, _, _ = block(tmp_path, stop=("0000000002", 20))           # firm 2 stops trading 20 days in
    assert np.isnan(F.loc[3, "px_car_t0"]) and np.isnan(F.loc[3, "px_vol_60"])
    assert F.loc[3, "px_mkt_t0"] == F.loc[3, "px_mkt_t0"]         # the market return does not need the company


def test_unlinked_securities_are_ignored(tmp_path):
    F, _, _ = block(tmp_path)
    G, _, _ = block(tmp_path, "extra", extra_permno=True)
    pd.testing.assert_frame_equal(F, G)


def test_a_snapshot_after_the_files_end_gets_nan_not_the_last_close(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "DATES", pd.bdate_range("2020-01-02", periods=120))   # long enough for px_car_pre60
    R = price.load_returns(write_crsp(tmp_path / "crsp"))
    end = DATES[-1]
    X = pd.DataFrame({"cik": ["0000000001"] * 2, "t0_date": pd.to_datetime([DATES[80], end + pd.Timedelta(days=20)]),
                      "target_is_fy": [False, False]})
    S = pd.DataFrame({"i": [0, 0, 1], "tau": [end + pd.Timedelta(days=price.COVER_DAYS), end + pd.Timedelta(days=price.COVER_DAYS + 1),
                                              end + pd.Timedelta(days=40)],
                      "days_to_period_end": [20.0, 20.0, 20.0]})
    F = price.price_block(S, X, R)
    assert F.loc[0, "px_known"] == end and F.loc[0, ["px_car_t0", "px_mkt_t0", "px_vol_60"]].notna().all()   # covered: last close
    assert F.loc[1, [c for c in price.PX if c != "px_car_pre60"]].isna().all() and pd.isna(F.loc[1, "px_known"])
    assert np.isfinite(F.loc[1, "px_car_pre60"]) and F.loc[1, "px_car_pre60"] == F.loc[0, "px_car_pre60"]   # known at t0, covered
    assert F.loc[2, price.PX].isna().all()                                  # issued after the files end
