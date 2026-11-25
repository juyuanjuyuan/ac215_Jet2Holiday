"""ADR-0041: the dynamic model against the analysts' consensus, on development data.

I/B/E/S (WRDS, licensed) is read from `--ibes-dir` on the member's machine and never leaves it: outputs written to `--out` that hold
consensus-derived rows (`rolling_consensus.parquet`) stay local; only aggregates (`metrics.json`, `run.json`) may be committed. Only
the development pull (`ibes_sal_summary.parquet`, statpers before 2025-01-01) is read; the held-out pull is not.

At each snapshot of `dynamic.build`, the latest revenue consensus for the claim's target period with statpers on or before the
snapshot (ported from the research branch's `asof.consensus_block`):
  c_rel        the consensus median relative to the claim's threshold (percent for level claims; for growth claims the consensus
               growth over the prior period's announced actual, minus the threshold in points)
  c_vs_guide   c_rel minus the latest guidance midpoint relative to the threshold (`g_latest_mid_rel`)
  c_disp       dispersion, 100 x standard deviation / median
  c_numest     analysts
  c_net_rev    (revisions up - revisions down) / analysts
  c_chg_1m     change of the median since the previous statistics month, percent
  c_age_days   days since the statistics date
Three models on the same folds, LightGBM set B, seeds 1-3, full-year monotone with beta calibration, single-quarter Platt (as the
research's held-out comparison): consensus only (time + consensus), dynamic (`dynamic.py`), dynamic + consensus.
"""
from __future__ import annotations

import argparse
import glob
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import dataset, dynamic, features, predictor

DEV_FILE = "ibes_sal_summary.parquet"
LINKS_FILE = "ibes_links.parquet"
DEV_END = pd.Timestamp(dataset.data.DEV_END)
CONS = ["c_rel", "c_vs_guide", "c_disp", "c_numest", "c_net_rev", "c_chg_1m", "c_age_days"]
PERIOD_TOL = pd.Timedelta(days=20)       # an I/B/E/S period end within this of the target period's nominal end
MODELS = ("consensus", "dynamic", "both")
GROUPS = ("all", "full_year", "single_quarter", "not_revised", "full_year_not_revised")


def load_ibes(ibes_dir: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The development summary pull and the links. Stops if a statistics date is on or after the held-out start."""
    summ = pd.read_parquet(Path(ibes_dir) / DEV_FILE)
    for c in ("statpers", "fpedats", "anndats_act"):
        summ[c] = pd.to_datetime(summ[c])
    if (summ.statpers >= DEV_END).any():
        raise AssertionError("the I/B/E/S development pull holds statistics from the held-out period")
    links = pd.read_parquet(Path(ibes_dir) / LINKS_FILE)
    links = links[links.score <= 2].assign(sdate=lambda d: pd.to_datetime(d.sdate), edate=lambda d: pd.to_datetime(d.edate))
    return summ, links


def load_ibes_serving(ibes_dir: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """M4-11.6, serving only (no model is fitted on it): every summary pull in `ibes_dir` (the development pull and every later pull,
    `ibes_sal_summary*.parquet`), one row per ticker, statistics date, period type and period end; the links with an open end where
    a link ends on the link table's last date (the table is cut there, the link is not), as the research branch's `open_links` did."""
    files = sorted(Path(ibes_dir).glob("ibes_sal_summary*.parquet"))
    if not files:
        raise FileNotFoundError(f"no I/B/E/S summary pull in {ibes_dir}")
    summ = pd.concat([pd.read_parquet(p) for p in files], ignore_index=True)
    for col in ("statpers", "fpedats", "anndats_act"):
        summ[col] = pd.to_datetime(summ[col])
    summ = summ.drop_duplicates(["ticker", "statpers", "fiscalp", "fpedats"], keep="last")
    links = pd.read_parquet(Path(ibes_dir) / LINKS_FILE)
    links = links[links.score <= 2].assign(sdate=lambda d: pd.to_datetime(d.sdate), edate=lambda d: pd.to_datetime(d.edate))
    links.loc[links.edate >= links.edate.max(), "edate"] = pd.Timestamp("2099-12-31")
    return summ, links


def consensus_block(S: pd.DataFrame, X: pd.DataFrame, cal: pd.DataFrame, summ: pd.DataFrame, links: pd.DataFrame,
                    lag_days: int = 0) -> pd.DataFrame:
    """The consensus features of each snapshot (NaN when the company has no link or no consensus for the period). `c_known` is the
    statistics date used; a prior actual counts only from its announcement date. `lag_days` (M4-11.6, the staleness test): only
    statistics dated at least that many days before the snapshot are used, as if the consensus had stopped updating then; the
    consensus age `c_age_days` grows accordingly."""
    lag = pd.Timedelta(days=int(lag_days))
    by_tk = {k: g.sort_values("statpers", kind="mergesort") for k, g in summ.groupby("ticker")}
    lk_by = {c: g for c, g in links.groupby("cik10")}
    out = np.full((len(S), len(CONS)), np.nan)
    known = np.full(len(S), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    for i, idx in S.groupby("i").indices.items():
        r, E = X.loc[i], cal.at[i, "period_end"]
        L = lk_by.get(r.cik)
        if L is None or pd.isna(E):
            continue
        fiscalp, thr = ("ANN" if bool(r.target_is_fy) else "QTR"), dynamic.threshold_level(r)
        for j in idx:
            tau = S.tau.iat[j]
            lt = L[(L.sdate <= tau) & (L.edate >= tau)].sort_values("score", kind="mergesort")
            if lt.empty or lt.ticker.iat[0] not in by_tk:
                continue
            tk = by_tk[lt.ticker.iat[0]]
            g = tk[(tk.fiscalp == fiscalp) & ((tk.fpedats - E).abs() <= PERIOD_TOL) & (tk.statpers <= tau - lag)]
            if g.empty:
                continue
            last = g.iloc[-1]
            med = float(last.medest)
            if not med:
                continue
            if r.quantity == "level":
                rel = 100.0 * (med * 1e6 / thr - 1.0)
            else:
                prev = tk[(tk.fiscalp == fiscalp) & ((tk.fpedats - (E - pd.DateOffset(years=1))).abs() <= PERIOD_TOL)
                          & (tk.anndats_act <= tau) & tk.actual.notna()]
                if prev.empty or not float(prev.actual.iat[-1]):
                    continue
                rel = 100.0 * (med / float(prev.actual.iat[-1]) - 1.0) - thr
            prev_m = g.iloc[-2] if len(g) >= 2 else None
            out[j] = [rel, rel - S.g_latest_mid_rel.iat[j],
                      100.0 * float(last.stdev) / med if last.stdev == last.stdev else np.nan, float(last.numest),
                      float((last.numup or 0) - (last.numdown or 0)) / float(last.numest) if last.numest else np.nan,
                      100.0 * (med / float(prev_m.medest) - 1.0) if prev_m is not None and prev_m.medest else np.nan,
                      float((tau - last.statpers).days)]
            known[j] = np.datetime64(last.statpers, "ns")
    D = pd.DataFrame(out, columns=CONS, index=S.index)
    D["c_known"] = known
    return D


def model_features(name: str, qn: list[str]) -> tuple[list[str], list[str]]:
    """(full-year features, single-quarter features) of a model."""
    if name == "consensus":
        return dynamic.TIME + CONS, dynamic.TIME + CONS
    if name == "dynamic":
        return dynamic.FY_NUMS, qn
    if name == "both":
        return dynamic.FY_NUMS + CONS, qn + CONS
    raise ValueError(name)


def fit_models(D: pd.DataFrame, X: pd.DataFrame, train: pd.Series, calib: pd.Series, fy_nums: list[str], q_nums: list[str],
               seeds=dynamic.SEEDS) -> dict:
    tr, ca = D[D.i.isin(X.index[train])], D[D.i.isin(X.index[calib])]
    return {"fy": dynamic.KindModel("fy", fy_nums).fit(tr, ca, seeds), "q": dynamic.KindModel("q", q_nums).fit(tr, ca, seeds)}


def rolling(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], seeds=dynamic.SEEDS) -> pd.DataFrame:
    """Out-of-fold P(fulfilled) of the three models for the evaluation snapshots of every claim issued in a fold year, with the fold's
    base rate by kind."""
    parts = []
    for y, f in dataset.folds(X).items():
        te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
        if te.empty:
            continue
        T = te[["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled", "g_n_update", "c_rel"]].copy()
        for name in MODELS:
            T[f"p_{name}"] = dynamic.predict_pair(fit_models(D, X, f["train"], f["calib"], *model_features(name, qn), seeds), te)
        known = X[f["train"] | f["calib"]]
        rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
        T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float)
        T["fold"] = y
        parts.append(T)
    return pd.concat(parts, ignore_index=True)


def _group(T: pd.DataFrame, name: str) -> pd.DataFrame:
    fy, cur = T.target_is_fy.astype(bool), T.g_n_update == 0
    return {"all": T, "full_year": T[fy], "single_quarter": T[~fy], "not_revised": T[cur], "full_year_not_revised": T[fy & cur]}[name]


def compare(s: pd.DataFrame, n_boot: int, seed: int, cols: tuple[str, ...]) -> dict:
    from sklearn.metrics import roc_auc_score
    y = s.fulfilled.astype(int).to_numpy()
    br = {c: (s[f"p_{c}"].to_numpy() - y) ** 2 for c in cols}
    two = len(np.unique(y)) == 2
    out = {"n_snapshots": int(len(s)), "n_claims": int(s.i.nunique()), "n_companies": int(s.cik.nunique()),
           "fulfilled_rate": float(y.mean()), "brier": {c: float(br[c].mean()) for c in cols},
           "auc": {c: (float(roc_auc_score(y, s[f"p_{c}"])) if two else None) for c in cols if c != "base"}}
    pairs = [("dynamic", "consensus"), ("both", "consensus"), ("both", "dynamic")] if "consensus" in cols else [("dynamic", "base")]
    out["d_brier"] = {f"{a} - {b}": dynamic.cluster_ci(br[a] - br[b], s.cik.to_numpy(), n_boot, seed) for a, b in pairs}
    return out


def metrics(T: pd.DataFrame, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """Per group and evaluation point: snapshots with a consensus (the three models and the base rate; the headline set of
    ADR-0041), and snapshots without one (dynamic model against the base rate)."""
    out: dict = {"coverage": {pt: float(T[T.point == pt].c_rel.notna().mean()) for pt in dynamic.POINTS}}
    for name in GROUPS:
        g = _group(T, name)
        out[name] = {"with_consensus": {}, "without_consensus": {}}
        for pt in dynamic.POINTS:
            s = g[g.point == pt]
            w, wo = s[s.c_rel.notna()], s[s.c_rel.isna()]
            if len(w) >= 30:
                out[name]["with_consensus"][pt] = compare(w, n_boot, seed, ("consensus", "dynamic", "both", "base"))
            if len(wo) >= 30:
                out[name]["without_consensus"][pt] = compare(wo, n_boot, seed, ("dynamic", "base"))
    h = out["all"]["with_consensus"].get("30")
    if h:
        d = h["d_brier"]
        out["headline_adr_0041"] = {"point": "30", "claims": "all with a consensus", "n_claims": h["n_claims"],
                                    **{k: d[k] for k in ("dynamic - consensus", "both - consensus")},
                                    "beats_consensus": {k: d[k][2] < 0 for k in ("dynamic - consensus", "both - consensus")}}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.consensus")
    ap.add_argument("--labels", required=True)
    ap.add_argument("--processed-dir", required=True)
    ap.add_argument("--records", nargs="+", required=True)
    ap.add_argument("--ibes-dir", default="ingest_outputs/ibes_local", help="local I/B/E/S (licensed; never committed)")
    ap.add_argument("--features", choices=list(features.VARIANTS), default="base")
    ap.add_argument("--macro-dir", default="ingest_outputs/macro_rt")
    ap.add_argument("--out", required=True, help="a local directory under ingest_outputs/ (consensus-derived rows stay local)")
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before = predictor.heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))
    P = Path(a.processed_dir)

    dev, dcounts, drecs, drows = dataset.development_claims(a.labels, recs_paths)
    dev = dev[dev.metric_family == dynamic.METRIC_FAMILY]
    macro_dir = a.macro_dir if a.features == "base+macro" else None
    Xd = features.build(dev.reset_index(drop=True), drecs, str(P), macro_dir)
    dataset.assert_point_in_time(Xd, predictor.known_cols(Xd))
    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(P / "dim_company.parquet")
    Q = dynamic.quarters(pd.read_parquet(P / "fin_periods.parquet"))
    qn = dynamic.q_nums(a.features)
    cal = dynamic.calendar(Xd, dim, dynamic.release_dates(filings))
    D = dynamic.build(Xd, drows, cal, Q, dict(zip(dim.cik, dim.sic2)), qn)

    summ, links = load_ibes(a.ibes_dir)
    C = consensus_block(D, Xd, cal, summ, links)
    if (C.c_known.notna() & (C.c_known > D.tau)).any():
        raise AssertionError("a consensus dated after its snapshot")
    D = pd.concat([D, C.drop(columns="c_known")], axis=1)
    print(f"snapshots {len(D)}, with a consensus {D.c_rel.notna().mean():.3f} ({time.time() - t_start:.0f} s)", flush=True)

    T = rolling(D, Xd, qn)
    T.to_parquet(out / "rolling_consensus.parquet")              # consensus-derived rows: local only, never committed
    M = metrics(T, a.bootstrap)
    (out / "metrics.json").write_text(json.dumps(M, indent=2))
    print(json.dumps(M.get("headline_adr_0041"), indent=1), flush=True)
    run = {"stage": "ADR-0041 analyst benchmark (research, development only)", "config": {"features": a.features, "cons": CONS,
           "models": {m: dict(zip(("fy", "q"), model_features(m, qn))) for m in MODELS}, "seeds": list(dynamic.SEEDS),
           "lgbm": dynamic.LGBM, "bootstrap": a.bootstrap},
           "inputs_sha256": {"labels": predictor.sha256(a.labels), "ibes_summary": predictor.sha256(Path(a.ibes_dir) / DEV_FILE),
                             "ibes_links": predictor.sha256(Path(a.ibes_dir) / LINKS_FILE),
                             **{f: predictor.sha256(P / f) for f in ("filings.parquet", "fin_periods.parquet", "dim_company.parquet")},
                             "records": {p: predictor.sha256(p) for p in recs_paths}},
           "ibes_statpers_max": str(summ.statpers.max().date()), **predictor.git_state(),
           "counts": {"claims": int(Xd.shape[0]), "snapshots": int(len(D)), "rolling_rows": int(len(T)),
                      "snapshots_with_consensus": int(D.c_rel.notna().sum())},
           "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()},
           "seconds": round(time.time() - t_start, 1)}
    if run["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(run, indent=2, default=str))
    print(f"done in {run['seconds']} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
