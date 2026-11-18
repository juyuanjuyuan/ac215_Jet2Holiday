"""ADR-0041 (proposed), ADR-0003: market-price features of each snapshot, from the CRSP daily files on the member's machine.

CRSP is licensed (Harvard WRDS): returns are read from `crsp_dir` and never leave the machine; rows built from them stay local and
only aggregates are committed. Prices lead earnings (Beaver, Lambert and Morse 1980; Kothari and Sloan 1992): the market's reaction
since the guidance was issued is information about meeting it that does not come from analysts.

Point in time: every window ends at the close of the last trading day strictly before the snapshot date tau (`px_known` < tau), and
every t0 window starts at the close of the last trading day strictly before the issue date. A snapshot dated more than `COVER_DAYS`
after the files' last trading day gets NaN, not the last close (`raw/crsp/` ends 2026-09-30 since 2026-11-18). Returns are CRSP daily total returns
(`dlyret`) of the company's primary PERMNO within its reviewed link intervals (ADR-0003). Market: equal-weighted mean over the
universe companies with a return that day. Industry: equal-weighted mean over the other universe companies with the same 2-digit SIC
that day (CRSP `siccd` of that day; NaN with fewer than 3).

  px_car_t0      company minus market log return since t0
  px_iar_t0      company minus industry log return since t0
  px_mkt_t0      market log return since t0
  px_ind_t0      industry log return since t0
  px_car_20      company minus market over the last 20 trading days
  px_car_pre60   company minus market over the 60 trading days before t0 (known at t0)
  px_car_period  company minus market since the start of the target period (0 if the period starts after the last close)
  px_vol_60      annualised volatility of daily log returns over the last 60 trading days (at least 40 returns)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

CRSP_DIR = "ingest_outputs/crsp_local/raw/crsp"
PX = ["px_car_t0", "px_iar_t0", "px_mkt_t0", "px_ind_t0", "px_car_20", "px_car_pre60", "px_car_period", "px_vol_60"]
MAX_GAP = 5          # trading days a company may lack a return at a window end before the window is NaN
MIN_PEERS = 3
COVER_DAYS = 5       # calendar days after CRSP's last trading day that a snapshot may fall and still count as covered (weekend + holiday)


def load_links(crsp_dir: str | Path) -> pd.DataFrame:
    """Reviewed primary CIK -> PERMNO links (every `_links/<date>/crsp_links*.csv`), one row per connected interval."""
    files = sorted(Path(crsp_dir).glob("_links/*/crsp_links*.csv"))
    if not files:
        raise FileNotFoundError(f"no CRSP link table under {crsp_dir}/_links")
    L = pd.concat([pd.read_csv(p, dtype={"cik10": str, "permno": "Int64"}) for p in files], ignore_index=True)
    L = L[L.permno.notna() & (L.primary.astype(str).str.lower() == "true")].copy()
    L["link_start"] = pd.to_datetime(L.link_start)
    L["link_end"] = pd.to_datetime(L.link_end).fillna(pd.Timestamp("2099-12-31"))
    return L.drop_duplicates(["cik10", "permno", "link_start", "link_end"])


def load_returns(crsp_dir: str | Path = CRSP_DIR) -> pd.DataFrame:
    """Daily returns of each linked company: cik, date, ret, siccd (the latest pull per company; the largest-cap PERMNO when two
    linked securities trade the same day)."""
    L = load_links(crsp_dir)
    parts = []
    for cik, g in L.groupby("cik10"):
        files = sorted((Path(crsp_dir) / cik).glob("*/daily.csv"))
        if not files:
            continue
        d = pd.read_csv(files[-1], usecols=["permno", "dlycaldt", "dlyret", "siccd", "dlycap"], low_memory=False)
        d["dlycaldt"] = pd.to_datetime(d.dlycaldt)
        d["dlyret"] = pd.to_numeric(d.dlyret, errors="coerce")
        d["dlycap"] = pd.to_numeric(d.dlycap, errors="coerce")
        keep = np.zeros(len(d), bool)
        for _, r in g.iterrows():
            keep |= (d.permno.to_numpy() == int(r.permno)) & (d.dlycaldt >= r.link_start).to_numpy() & (d.dlycaldt <= r.link_end).to_numpy()
        d = d[keep].sort_values("dlycap", ascending=False).drop_duplicates("dlycaldt")
        parts.append(pd.DataFrame({"cik": cik, "date": d.dlycaldt.to_numpy(), "ret": d.dlyret.to_numpy(), "siccd": d.siccd.to_numpy()}))
    if not parts:
        raise FileNotFoundError(f"no CRSP daily file for any linked company under {crsp_dir}")
    return pd.concat(parts, ignore_index=True)


def price_block(S: pd.DataFrame, X: pd.DataFrame, R: pd.DataFrame) -> pd.DataFrame:
    """The price features of each snapshot (index aligned with S; NaN when the company has no returns). S needs i, tau and
    days_to_period_end; X (indexed by i) needs cik, t0_date and target_is_fy; R is `load_returns`. `px_known` is the last close
    used; it stops if any window ends on or after its snapshot date."""
    dates = np.array(sorted(R.date.unique()), dtype="datetime64[ns]")
    ciks = sorted(R.cik.unique())
    ci = {c: k for k, c in enumerate(ciks)}
    row = pd.Series(np.arange(len(dates)), index=pd.DatetimeIndex(dates))
    ret = np.full((len(dates), len(ciks)), np.nan)
    sic = np.full((len(dates), len(ciks)), -1)
    rr, cc = row.loc[pd.DatetimeIndex(R.date)].to_numpy(), R.cik.map(ci).to_numpy()
    ret[rr, cc] = R.ret.to_numpy()
    sic[rr, cc] = (pd.to_numeric(R.siccd, errors="coerce").fillna(-100).to_numpy() // 100).astype(int)
    valid = ~np.isnan(ret)
    mkt = np.log1p(np.nanmean(np.where(valid, ret, np.nan), axis=1))
    peer = np.full_like(ret, np.nan)
    for t in range(len(dates)):
        ok = valid[t] & (sic[t] >= 0)
        if not ok.any():
            continue
        s, r = sic[t][ok], ret[t][ok]
        tot = pd.Series(r).groupby(s).transform("sum").to_numpy()
        n = pd.Series(r).groupby(s).transform("size").to_numpy()
        peer[t, np.flatnonzero(ok)] = np.where(n - 1 >= MIN_PEERS, (tot - r) / np.maximum(n - 1, 1), np.nan)
    lr = np.log1p(ret)
    CF = np.nancumsum(np.nan_to_num(lr, nan=0.0), axis=0)
    CM = np.cumsum(np.nan_to_num(mkt))
    CI = np.nancumsum(np.nan_to_num(np.log1p(peer), nan=0.0), axis=0)
    last_valid = np.maximum.accumulate(np.where(valid, np.arange(len(dates))[:, None], -1), axis=0)
    first_valid = np.array([np.flatnonzero(valid[:, k])[0] if valid[:, k].any() else len(dates) for k in range(len(ciks))])
    plast = np.maximum.accumulate(np.where(~np.isnan(peer), np.arange(len(dates))[:, None], -1), axis=0)

    cik = S.i.map(X.cik)
    has = cik.isin(ci).to_numpy()
    k = cik.map(ci).fillna(0).astype(int).to_numpy()
    tau = S.tau.to_numpy().astype("datetime64[ns]")
    t0 = pd.to_datetime(S.i.map(X.t0_date)).to_numpy().astype("datetime64[ns]")
    fy = S.i.map(X.target_is_fy).astype(bool).to_numpy()
    b = np.searchsorted(dates, tau, side="left") - 1            # last close strictly before tau
    a = np.searchsorted(dates, t0, side="left") - 1             # last close strictly before t0
    b = np.maximum(b, a)
    days = lambda v: np.asarray(v).astype("timedelta64[D]").astype("timedelta64[ns]")
    pend = tau + days(S.days_to_period_end.fillna(0).to_numpy())
    ap = np.searchsorted(dates, pend - days(np.where(fy, 365, 91)), side="left") - 1

    def ok_end(e):
        return has & (e >= 0) & (e - last_valid[np.clip(e, 0, None), k] <= MAX_GAP)

    def ok_start(s):
        return s >= first_valid[k]

    def win(C, s, e, by_firm=True):
        s, e = np.clip(s, 0, None), np.clip(e, 0, None)
        return C[e, k] - C[s, k] if by_firm else C[e] - C[s]

    def ind(s, e):
        v = win(CI, s, e)
        e = np.clip(e, 0, None)
        return np.where(e - plast[e, k] <= MAX_GAP, v, np.nan)

    good = ok_end(b) & ok_start(a)
    F = pd.DataFrame(index=S.index)
    F["px_car_t0"] = np.where(good, win(CF, a, b) - win(CM, a, b, False), np.nan)
    F["px_iar_t0"] = np.where(good, win(CF, a, b) - ind(a, b), np.nan)
    F["px_mkt_t0"] = np.where(b >= a, win(CM, a, b, False), np.nan)
    F["px_ind_t0"] = np.where(good, ind(a, b), np.nan)
    s20, s60 = b - 20, a - 60
    F["px_car_20"] = np.where(ok_end(b) & ok_start(s20), win(CF, s20, b) - win(CM, s20, b, False), np.nan)
    F["px_car_pre60"] = np.where(ok_end(a) & ok_start(s60), win(CF, s60, a) - win(CM, s60, a, False), np.nan)
    sp = np.minimum(ap, b)
    F["px_car_period"] = np.where(ok_end(b) & ok_start(sp), win(CF, sp, b) - win(CM, sp, b, False), np.nan)
    vol = np.full(len(S), np.nan)
    for j in np.flatnonzero(ok_end(b) & ok_start(b - 59)):
        x = lr[b[j] - 59:b[j] + 1, k[j]]
        x = x[~np.isnan(x)]
        if len(x) >= 40:
            vol[j] = x.std(ddof=1) * np.sqrt(252)
    F["px_vol_60"] = vol
    F["px_known"] = pd.to_datetime(np.where(b >= 0, dates[np.clip(b, 0, None)], np.datetime64("NaT", "ns")))
    # A snapshot after the files' last trading day (+ COVER_DAYS) would reuse an old close: its windows are not covered, so NaN.
    limit = dates[-1] + np.timedelta64(COVER_DAYS, "D")
    late_tau, late_t0 = F.index[tau > limit], F.index[t0 > limit]
    F.loc[late_tau, [c for c in PX if c != "px_car_pre60"]] = np.nan
    F.loc[late_t0, "px_car_pre60"] = np.nan               # its window ends before t0
    F.loc[late_tau, "px_known"] = pd.NaT
    if not (F.px_known.isna() | (F.px_known.to_numpy() < tau)).all():
        raise AssertionError("a price window ends on or after its snapshot date")
    return F
