"""Price block (research, development only; CRSP is licensed: values stay local, outputs carry derived features only).

Hypothesis: prices lead earnings (Beaver, Lambert and Morse 1980; Kothari and Sloan 1992). The market's reaction since the guidance was
issued is non-analyst information about whether the company will meet it.

Every window ends at the close of the last trading day STRICTLY BEFORE the snapshot date tau (px_known = that day, so px_known < tau),
and every t0 window starts at the close of the last trading day strictly before the issue date t0_date. Returns are CRSP daily total
returns (dlyret) of the claim company's primary PERMNO within its reviewed link interval (ADR-0003 link tables).
Market = equal-weighted mean over the universe firms with a return that day; industry = equal-weighted mean over the OTHER universe
firms with the same 2-digit SIC that day (CRSP siccd of that day; NaN when fewer than 3 peers).

Columns (one row per snapshot sid):
  px_car_t0      company minus market log return since t0
  px_iar_t0      company minus industry log return since t0
  px_mkt_t0      market log return since t0
  px_ind_t0      industry log return since t0
  px_car_20      company minus market over the last 20 trading days
  px_car_pre60   company minus market over the 60 trading days before t0 (known at t0)
  px_car_period  company minus market since the start of the target period (0 if the period starts after the last close)
  px_vol_60      annualised volatility of daily log returns over the last 60 trading days
  px_known       the last close used (< tau)

    python build_features.py <runs/cache> <out.parquet>
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("<REPO>")
CRSP = REPO / "ingest_outputs" / "crsp_local" / "raw" / "crsp"
LINKS = [CRSP / "_links" / "2026-10-14" / "crsp_links.csv", CRSP / "_links" / "2026-10-30" / "crsp_links_d25.csv"]
MAX_GAP = 5          # trading days a firm may lack a return at a window end before the window is NaN


def load_links() -> pd.DataFrame:
    L = pd.concat([pd.read_csv(p, dtype={"cik10": str, "permno": "Int64"}) for p in LINKS], ignore_index=True)
    L = L[L.permno.notna() & (L.primary.astype(str).str.lower() == "true")].copy()
    L["link_start"] = pd.to_datetime(L.link_start)
    L["link_end"] = pd.to_datetime(L.link_end).fillna(pd.Timestamp("2099-12-31"))
    return L


def load_daily(L: pd.DataFrame) -> pd.DataFrame:
    parts = []
    for cik, g in L.groupby("cik10"):
        files = sorted((CRSP / cik).glob("*/daily.csv"))
        if not files:
            continue
        d = pd.read_csv(files[-1], usecols=["permno", "dlycaldt", "dlyret", "siccd", "dlycap"], low_memory=False)
        d["dlycaldt"] = pd.to_datetime(d.dlycaldt)
        d["dlyret"] = pd.to_numeric(d.dlyret, errors="coerce")
        d["dlycap"] = pd.to_numeric(d.dlycap, errors="coerce")
        keep = np.zeros(len(d), bool)
        for _, r in g.iterrows():
            keep |= (d.permno.to_numpy() == int(r.permno)) & (d.dlycaldt >= r.link_start).to_numpy() & (d.dlycaldt <= r.link_end).to_numpy()
        d = d[keep]
        d = d.sort_values("dlycap", ascending=False).drop_duplicates("dlycaldt")
        d["cik"] = cik
        parts.append(d[["cik", "dlycaldt", "dlyret", "siccd"]])
    return pd.concat(parts, ignore_index=True)


def cum(lr: np.ndarray) -> np.ndarray:
    """Cumulative log index per column, NaN treated as 0 (validity handled separately)."""
    return np.nancumsum(np.nan_to_num(lr, nan=0.0), axis=0)


def main(cache: Path, out: Path) -> None:
    X = pd.read_parquet(cache / "claims.parquet")
    S = pd.read_parquet(cache / "snapshots.parquet", columns=["sid", "i", "tau", "days_to_period_end"])
    L = load_links()
    R = load_daily(L)
    dates = np.array(sorted(R.dlycaldt.unique()), dtype="datetime64[ns]")
    ciks = sorted(R.cik.unique())
    ci = {c: k for k, c in enumerate(ciks)}
    di = pd.Series(np.arange(len(dates)), index=pd.DatetimeIndex(dates))
    ret = np.full((len(dates), len(ciks)), np.nan)
    sic = np.full((len(dates), len(ciks)), -1)
    rr, cc = di.loc[R.dlycaldt].to_numpy(), R.cik.map(ci).to_numpy()
    ret[rr, cc] = R.dlyret.to_numpy()
    sic[rr, cc] = (pd.to_numeric(R.siccd, errors="coerce").fillna(-100).to_numpy() // 100).astype(int)
    valid = ~np.isnan(ret)
    # market: equal-weighted simple return over firms with a return that day
    mkt = np.log1p(np.nanmean(np.where(valid, ret, np.nan), axis=1))
    # industry: equal-weighted simple return of the other firms with the same 2-digit SIC that day
    peer = np.full_like(ret, np.nan)
    for t in range(len(dates)):
        ok = valid[t] & (sic[t] >= 0)
        if not ok.any():
            continue
        s, r = sic[t][ok], ret[t][ok]
        tot = pd.Series(r).groupby(s).transform("sum").to_numpy()
        n = pd.Series(r).groupby(s).transform("size").to_numpy()
        pr = np.where(n - 1 >= 3, (tot - r) / np.maximum(n - 1, 1), np.nan)
        peer[t, np.flatnonzero(ok)] = pr
    lr = np.log1p(ret)
    CF, CM, CI = cum(lr), np.cumsum(np.nan_to_num(mkt)), cum(np.log1p(peer))
    vi = valid.astype(int).cumsum(axis=0)                     # number of valid days up to t (for gap checks)
    last_valid = np.where(valid, np.arange(len(dates))[:, None], -1)
    last_valid = np.maximum.accumulate(last_valid, axis=0)
    first_valid = np.array([np.flatnonzero(valid[:, k])[0] if valid[:, k].any() else len(dates) for k in range(len(ciks))])
    pvalid = ~np.isnan(peer)
    plast = np.maximum.accumulate(np.where(pvalid, np.arange(len(dates))[:, None], -1), axis=0)

    S = S.copy()
    S["cik"] = S.i.map(X.cik)
    S["t0"] = pd.to_datetime(S.i.map(X.t0_date))
    S["fy"] = S.i.map(X.target_is_fy).astype(bool)
    has = S.cik.isin(ci).to_numpy()
    k = S.cik.map(ci).fillna(0).astype(int).to_numpy()
    tau = S.tau.to_numpy().astype("datetime64[ns]")
    t0 = S.t0.to_numpy().astype("datetime64[ns]")
    b = np.searchsorted(dates, tau, side="left") - 1          # last close strictly before tau
    a = np.searchsorted(dates, t0, side="left") - 1           # last close strictly before t0
    b = np.maximum(b, a)
    pend = tau + S.days_to_period_end.fillna(0).to_numpy().astype("timedelta64[D]").astype("timedelta64[ns]")
    plen = np.where(S.fy.to_numpy(), 365, 91).astype("timedelta64[D]").astype("timedelta64[ns]")
    ap = np.searchsorted(dates, pend - plen, side="left") - 1

    def ok_end(e):
        return has & (e >= 0) & (e - last_valid[np.clip(e, 0, None), k] <= MAX_GAP)

    def ok_start(s):
        return (s >= first_valid[k])

    def firm(s, e):
        s, e = np.clip(s, 0, None), np.clip(e, 0, None)
        return CF[e, k] - CF[s, k]

    def market(s, e):
        s, e = np.clip(s, 0, None), np.clip(e, 0, None)
        return CM[e] - CM[s]

    def ind(s, e):
        s, e = np.clip(s, 0, None), np.clip(e, 0, None)
        v = CI[e, k] - CI[s, k]
        return np.where(e - plast[e, k] <= MAX_GAP, v, np.nan)

    nan = np.nan
    good = ok_end(b) & ok_start(a)
    F = pd.DataFrame({"sid": S.sid.to_numpy()})
    F["px_car_t0"] = np.where(good, firm(a, b) - market(a, b), nan)
    F["px_iar_t0"] = np.where(good, firm(a, b) - ind(a, b), nan)
    F["px_mkt_t0"] = np.where(b >= a, market(a, b), nan)
    F["px_ind_t0"] = np.where(good, ind(a, b), nan)
    s20 = b - 20
    F["px_car_20"] = np.where(ok_end(b) & ok_start(s20), firm(s20, b) - market(s20, b), nan)
    s60 = a - 60
    F["px_car_pre60"] = np.where(ok_end(a) & ok_start(s60), firm(s60, a) - market(s60, a), nan)
    sp = np.minimum(ap, b)
    F["px_car_period"] = np.where(ok_end(b) & ok_start(sp), firm(sp, b) - market(sp, b), nan)
    # volatility over the last 60 trading days (rows b-59..b)
    vol = np.full(len(S), nan)
    for j in np.flatnonzero(ok_end(b) & ok_start(b - 59)):
        x = lr[b[j] - 59:b[j] + 1, k[j]]
        x = x[~np.isnan(x)]
        if len(x) >= 40:
            vol[j] = x.std(ddof=1) * np.sqrt(252)
    F["px_vol_60"] = vol
    F["px_known"] = pd.to_datetime(np.where(b >= 0, dates[np.clip(b, 0, None)], np.datetime64("NaT", "ns")))
    assert (F.px_known.isna() | (F.px_known.to_numpy() < tau)).all(), "a window ends on or after its snapshot date"
    out.parent.mkdir(parents=True, exist_ok=True)
    F.to_parquet(out)
    cov = F.drop(columns=["sid", "px_known"]).notna().mean().round(3).to_dict()
    print(f"wrote {out}: {len(F)} rows, {len(ciks)} firms with prices, claim companies covered "
          f"{S.cik[has].nunique()}/{S.cik.nunique()}; non-missing share {cov}")
    print(F.drop(columns=["sid", "px_known"]).describe().T.round(4).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
