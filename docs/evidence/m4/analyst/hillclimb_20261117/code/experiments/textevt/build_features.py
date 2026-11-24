"""One row per snapshot (sid): text-change measures of the latest 10-K/10-Q accepted by tau, and 8-K events up to tau.

Inputs: cache/snapshots.parquet (sid, i, tau), cache/claims.parquet (cik, t0_date), outputs/textevt/text_filings.parquet
(build_text.py), outputs/textevt/events_8k.parquet (build_events.py), the processed layer's MD&A QC flag.

Point in time: a filing or 8-K enters a snapshot only if its acceptance date (US Eastern) is <= tau, the same day-level rule as the
harness's own blocks (searchsorted side='right'). Text measures compare a filing with an EARLIER filing, so they are public at the
later filing's acceptance date; the company-history deviation averages only filings accepted before the current one. 8-K windows:
(t0, tau] and (tau - 90 days, tau]. `textevt_known` = the latest acceptance date among the filing and 8-Ks the row used.

Blocks (all named tx_*):
  text   tx_cos, tx_cos_idf, tx_jac, tx_new, tx_del, tx_dlen, tx_d_netdown (MD&A), tx_sh_cos, tx_sh_new, tx_sh_dlen (safe harbor),
         tx_cos_idf_dev, tx_new_dev (vs the company's earlier same-form filings), tx_is10k, tx_days_filing
  events tx_i<item>_t0 / tx_i<item>_90 for items 1.01 1.02 2.01 2.03 2.05 2.06 4.02 5.02 7.01 8.01; tx_bad_t0 / tx_bad_90 (item
         occurrences of 1.02 2.05 2.06 4.02 5.02); tx_n8k_t0 / tx_n8k_90 (any 8-K); tx_i202_t0 (earnings-release 8-Ks since issue);
         tx_days_last_8k
    python build_features.py --runs RUNS [--variant full|compact]
Writes RUNS/outputs/textevt/features.parquet (full) or features_<variant>.parquet."""
import argparse
import logging
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("<REPO>")
ITEMS = ["1.01", "1.02", "2.01", "2.03", "2.05", "2.06", "4.02", "5.02", "7.01", "8.01"]
BAD = ["1.02", "2.05", "2.06", "4.02", "5.02"]
MDNA = ["cos", "cos_idf", "jac", "new", "del", "dlen", "d_netdown"]
SH = ["sh_cos", "sh_new", "sh_dlen"]
COMPACT = ["tx_cos_idf", "tx_new", "tx_dlen", "tx_cos_idf_dev", "tx_days_filing", "tx_bad_t0", "tx_bad_90", "tx_i502_90",
           "tx_i201_t0", "tx_i701_t0", "tx_i801_t0", "tx_n8k_t0", "tx_i202_t0", "tx_days_last_8k"]
# post hoc (designed after the first four variants): within-company text changes only, no firm-specific similarity levels
TEXTDEV = ["tx_cos_idf_dev", "tx_new_dev", "tx_dlen", "tx_d_netdown"]
DAY = np.timedelta64(1, "D")


def setup(runs: Path) -> logging.Logger:
    (runs / "logs/textevt").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(runs / "logs/textevt/build_features.log"), logging.StreamHandler()])
    return logging.getLogger("features")


def text_table(runs: Path, log) -> pd.DataFrame:
    """Filings with measures; MD&A measures blanked when either filing's MD&A is flagged short by the processed layer."""
    F = pd.read_parquet(runs / "outputs/textevt/text_filings.parquet")
    flag = pd.read_parquet(REPO / "ingest_outputs/processed_gcs/proc_20261104_r1/filings.parquet", columns=["accession", "mdna_flag"])
    short = set(flag.accession[flag.mdna_flag == "short"])
    F = F[F.prior_accession.notna()].copy()
    bad = F.accession.isin(short) | F.prior_accession.isin(short)
    F.loc[bad, MDNA] = np.nan
    log.info(f"text: {len(F)} filings with a prior-year match; MD&A measures blanked for {int(bad.sum())} (short MD&A flag)")
    F = F.sort_values(["cik", "t0_date", "accession"], kind="mergesort").reset_index(drop=True)
    # deviation from the company's own earlier filings of the same form (strictly earlier acceptance dates)
    for v in ("cos_idf", "new"):
        dev = np.full(len(F), np.nan)
        for _, g in F.groupby(["cik", "form"]):
            d, x = g.t0_date.to_numpy(), g[v].to_numpy()
            for n, j in enumerate(g.index):
                prev = x[:n][(d[:n] < d[n]) & ~np.isnan(x[:n])]
                if len(prev) and not np.isnan(x[n]):
                    dev[j] = x[n] - prev.mean()
        F[f"{v}_dev"] = dev
    return F


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--variant", choices=["full", "compact", "text", "events", "textdev"], default="full")
    a = ap.parse_args()
    runs = Path(a.runs)
    log = setup(runs)
    t = time.time()
    S = pd.read_parquet(runs / "cache/snapshots.parquet", columns=["sid", "i", "tau", "point"])
    X = pd.read_parquet(runs / "cache/claims.parquet", columns=["cik", "t0_date"])
    S["cik"] = S.i.map(X.cik)
    S["t0"] = S.i.map(X.t0_date.dt.normalize()).astype("datetime64[ns]")
    S["tau"] = S.tau.astype("datetime64[ns]")
    F = text_table(runs, log)
    E = pd.read_parquet(runs / "outputs/textevt/events_8k.parquet")
    E = E[E.form == "8-K"].copy()
    E["known"] = E.known.astype("datetime64[ns]")
    E["set"] = E["items"].map(lambda s: {x.strip() for x in s.split(",") if x.strip()})
    log.info(f"events: {len(E)} 8-Ks; item occurrences {[(c, int(E.set.map(lambda z: c in z).sum())) for c in ITEMS + ['2.02']]}")

    tcols = MDNA + SH + ["cos_idf_dev", "new_dev"]
    out = {f"tx_{c}": np.full(len(S), np.nan) for c in tcols + ["is10k", "days_filing"]}
    ecols = ([f"tx_i{c.replace('.', '')}_{w}" for c in ITEMS for w in ("t0", "90")] + ["tx_bad_t0", "tx_bad_90", "tx_n8k_t0", "tx_n8k_90",
             "tx_i202_t0", "tx_days_last_8k"])
    out.update({c: np.full(len(S), np.nan) for c in ecols})
    known_t = np.full(len(S), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    known_e = np.full(len(S), np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    Fg, Eg = {c: g for c, g in F.groupby("cik")}, {c: g for c, g in E.groupby("cik")}
    for cik, idx in S.groupby("cik").indices.items():
        tau, t0 = S.tau.to_numpy()[idx], S.t0.to_numpy()[idx]
        g = Fg.get(cik)
        if g is not None:
            d = g.t0_date.to_numpy().astype("datetime64[ns]")
            k = np.searchsorted(d, tau, side="right") - 1
            ok = k >= 0
            for c in tcols:
                v = g[c].to_numpy(dtype=float)
                out[f"tx_{c}"][idx[ok]] = v[k[ok]]
            out["tx_is10k"][idx[ok]] = (g.form.to_numpy() == "10-K")[k[ok]].astype(float)
            out["tx_days_filing"][idx[ok]] = (tau[ok] - d[k[ok]]) / DAY
            known_t[idx[ok]] = d[k[ok]]
        e = Eg.get(cik)
        ed = e.known.to_numpy() if e is not None else np.array([], dtype="datetime64[ns]")
        sets = e.set.tolist() if e is not None else []

        def window(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
            dd = ed[mask]
            hi = np.searchsorted(dd, tau, side="right")
            return hi - np.searchsorted(dd, t0, side="right"), hi - np.searchsorted(dd, tau - 90 * DAY, side="right")

        bad_t0, bad_90 = np.zeros(len(idx)), np.zeros(len(idx))
        for c in ITEMS:
            n_t0, n_90 = window(np.array([c in z for z in sets], dtype=bool))
            out[f"tx_i{c.replace('.', '')}_t0"][idx], out[f"tx_i{c.replace('.', '')}_90"][idx] = n_t0, n_90
            if c in BAD:
                bad_t0, bad_90 = bad_t0 + n_t0, bad_90 + n_90
        out["tx_bad_t0"][idx], out["tx_bad_90"][idx] = bad_t0, bad_90
        out["tx_n8k_t0"][idx], out["tx_n8k_90"][idx] = window(np.ones(len(ed), dtype=bool))
        out["tx_i202_t0"][idx] = window(np.array(["2.02" in z for z in sets], dtype=bool))[0]
        last = np.searchsorted(ed, tau, side="right") - 1
        has = last >= 0
        out["tx_days_last_8k"][idx[has]] = (tau[has] - ed[last[has]]) / DAY
        known_e[idx[has]] = ed[last[has]]
    R = pd.DataFrame({"sid": S.sid.to_numpy(), **out})
    known = np.where(np.isnat(known_t), known_e, np.where(np.isnat(known_e), known_t, np.maximum(known_t, known_e)))
    R["textevt_known"] = pd.to_datetime(known)
    if (R.textevt_known.notna() & (R.textevt_known.to_numpy() > S.tau.to_numpy())).any():
        raise AssertionError("a snapshot uses a filing accepted after tau")
    keep = {"full": [c for c in R.columns if c.startswith("tx_")], "compact": COMPACT,
            "text": [c for c in R.columns if c.startswith("tx_") and c not in ecols],
            "events": ecols, "textdev": TEXTDEV}[a.variant]
    R = R[["sid"] + keep + ["textevt_known"]]
    # coverage at the evaluation points
    P = S.point.to_numpy()
    for pt in ("t0", "90", "30", "7"):
        m = P == pt
        cov = {c: round(float(R.loc[m, c].notna().mean()), 3) for c in ("tx_cos_idf", "tx_sh_cos", "tx_days_last_8k") if c in R}
        nz = {c: round(float((R.loc[m, c] > 0).mean()), 3) for c in ("tx_bad_t0", "tx_bad_90", "tx_n8k_t0", "tx_i202_t0") if c in R}
        log.info(f"point {pt}: n={int(m.sum())} non-missing {cov}; share > 0 {nz}")
    dest = runs / "outputs/textevt" / ("features.parquet" if a.variant == "full" else f"features_{a.variant}.parquet")
    R.to_parquet(dest, index=False)
    log.info(f"wrote {dest}: {len(R)} rows, {len(keep)} feature columns, {time.time() - t:.0f} s")
    log.info("summary at 30 days:\n" + R[P == "30"].drop(columns=["sid", "textevt_known"]).describe().T[
        ["count", "mean", "std", "min", "50%", "max"]].round(3).to_string())


if __name__ == "__main__":
    main()
