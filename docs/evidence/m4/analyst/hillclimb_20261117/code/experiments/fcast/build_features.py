"""Build the fcast feature block (one row per snapshot sid) for the analyst-benchmark harness. Research, development only.

    OMP_NUM_THREADS=1 python build_features.py [--W 4] [--limit-claims N] [--out-name features.parquet] [--alias fcast]
Reads RUNS/cache (quarters, claims thresholds, calendar, dim, snapshot keys only: sid, i, tau). Never reads labels, c_* columns, or
anything dated after a snapshot. Writes RUNS/outputs/<alias>/<out-name>, xs_models.json (model sizes and cutoffs), analog_errors.parquet
(diagnostics), and logs to RUNS/logs/<alias>/build_<timestamp>.log."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fcast_lib as L  # noqa: E402

RUNS = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alias", default="fcast")
    ap.add_argument("--cache-dir", default=str(RUNS / "cache"))
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--W", type=int, default=1, help="srw drift window (quarters); 1 = best one-step accuracy before 2019 (diag)")
    ap.add_argument("--limit-claims", type=int, default=0, help="smoke test: only the first N claims (others NaN)")
    ap.add_argument("--out-name", default="features.parquet")
    ap.add_argument("--quarters", default=None, help="point-in-time test only: a perturbed copy of quarters.parquet")
    ap.add_argument("--keep-late", action="store_true", help="test only: keep quarters public after the last snapshot")
    a = ap.parse_args()
    out = Path(a.output_dir or RUNS / "outputs" / a.alias)
    out.mkdir(parents=True, exist_ok=True)
    log = L.logger(RUNS / "logs" / a.alias / f"build_{time.strftime('%Y%m%d_%H%M%S')}.log", f"build.{a.alias}")
    t_start = time.time()
    cache = Path(a.cache_dir)

    Q = pd.read_parquet(a.quarters or cache / "quarters.parquet")
    X = pd.read_parquet(cache / "claims.parquet", columns=["cik", "quantity", "side", "guided_low", "guided_high", "tolerance",
                                                          "target_is_fy"])
    C = pd.read_parquet(cache / "calendar.parquet")
    dim = pd.read_parquet(cache / "dim.parquet")
    S = pd.read_parquet(cache / "snapshots.parquet", columns=["sid", "i", "tau"])          # keys only
    tau_max = S.tau.max()
    assert tau_max < pd.Timestamp("2025-01-01"), "a snapshot outside development"
    late = Q.known > tau_max          # 2025-26 rows (held-out claims' outcomes): no snapshot may use them, so they are never loaded
    if a.keep_late:                   # test only: must give bit-identical features (no inclusion rule may depend on later filings)
        late = late & False
    Q = Q[~late]
    log.info(f"loaded {len(Q)} quarters public by {tau_max.date()} ({Q.cik.nunique()} companies; {int(late.sum())} later rows dropped), "
             f"{len(X)} claims, {len(S)} snapshots; W={a.W}")

    P = L.panel(Q, dict(zip(dim.cik, dim.sic2)))
    peers = L.Peers(P)
    log.info(f"panel and peers built ({time.time() - t_start:.0f} s)")

    # ---- engine 2: expanding-window models ----------------------------------------------------------------------------------------
    O = L.xs_origin_table(P, peers)
    R = L.xs_training_rows(P, O)
    log.info(f"xs origins {len(O)}, training rows {len(R)} ({time.time() - t_start:.0f} s)")
    cq_last = int(L.cq_of_day(L.days([tau_max]))[0])
    models = L.fit_xs_models(R, list(range(L.CQ_MIN, cq_last + 1)), log)
    log.info(f"xs models fitted: {len(models)} ({time.time() - t_start:.0f} s)")
    # real-time predictions of every origin: the model of the origin day's calendar quarter (fitted before that quarter began)
    O["cq"] = L.cq_of_day(O.origin_day.to_numpy())
    O["lo_t"] = [P[c].lo + t for c, t in zip(O.cik, O.t)]
    xs_pred = {}
    for cq, g in O.groupby("cq"):
        if cq not in models:
            continue
        yh = L.predict_all_h(models[cq][0], g[[f for f in L.XS_FEATS if f not in ("h", "tq")]], None, g.lo_t.to_numpy())
        for (c, t, od), y in zip(zip(g.cik, g.t, g.origin_day), yh):
            xs_pred[(c, int(t))] = (y, int(od))
    log.info(f"real-time xs predictions for {len(xs_pred)} origins ({time.time() - t_start:.0f} s)")

    # ---- historical errors -> sigma ---------------------------------------------------------------------------------------------------
    A = L.analog_errors(P, a.W, xs_pred)
    A.to_parquet(out / "analog_errors.parquet")
    sig = L.Sigma(A)
    log.info(f"analog errors: {len(A)} ({A.groupby('engine').size().to_dict()}) ({time.time() - t_start:.0f} s)")

    # ---- snapshots ------------------------------------------------------------------------------------------------------------------
    X = X.join(C[["fy", "fq"]])
    claims = X.index if not a.limit_claims else X.index[: a.limit_claims]
    S = S[S.i.isin(claims)].reset_index(drop=True)
    S["tau_day"] = L.days(S.tau)
    S["cq"] = L.cq_of_day(S.tau_day.to_numpy())
    n = len(S)
    t_pos = np.full(n, -1, dtype=np.int64)
    kd = np.full(n, -1, dtype=np.int64)
    feat_rows = [None] * n
    for i, idx in S.groupby("i").indices.items():
        r = X.loc[i]
        co = P.get(r.cik)
        if co is None or pd.isna(r.fy):
            continue
        for j in idx:
            av = co.avail(tau_day=int(S.tau_day.iat[j]))
            if not av.any():
                continue
            t = int(np.flatnonzero(av).max())
            t_pos[j], kd[j] = t, int(co.kn[av].max())
            f, k = L.xs_features(co, r.cik, av, t, peers, int(S.tau_day.iat[j]))
            feat_rows[j] = (f, k)
    ok = t_pos >= 0
    log.info(f"snapshot origins: {ok.sum()} of {n} ({time.time() - t_start:.0f} s)")
    base_cols = [f for f in L.XS_FEATS if f not in ("h", "tq")]
    Fm = pd.DataFrame([feat_rows[j][0] if ok[j] else {c: np.nan for c in base_cols} for j in range(n)])[base_cols]
    kx = np.array([feat_rows[j][1] if ok[j] else -1 for j in range(n)], dtype=np.int64)
    lo_t = np.array([P[X.at[i, "cik"]].lo + t if t >= 0 else 0 for i, t in zip(S.i, t_pos)])
    YH = np.full((n, L.HMAX), np.nan)
    kmodel = np.full(n, -1, dtype=np.int64)
    for cq, idx in S.groupby("cq").indices.items():
        idx = idx[ok[idx]]
        if cq not in models or not len(idx):
            continue
        YH[idx] = L.predict_all_h(models[cq][0], Fm.iloc[idx], None, lo_t[idx])
        kmodel[idx] = models[cq][2]
    log.info(f"xs snapshot predictions done ({time.time() - t_start:.0f} s)")

    cols = {f"fc_{e}_{v}": np.full(n, np.nan) for e in ("srw", "xs") for v in ("rel", "z", "p", "sig")}
    known = np.full(n, -1, dtype=np.int64)
    state_col = np.full(n, None, dtype=object)
    for i, idx in S.groupby("i").indices.items():
        r = X.loc[i]
        co = P.get(r.cik)
        if co is None or pd.isna(r.fy):
            continue
        thr = L.threshold_level(r)
        qs = L.target_quarters(co, int(r.fy), int(r.fq), bool(r.target_is_fy))
        bqs = [q - 4 for q in qs]                                  # the prior-year period (growth claims' base)
        for j in idx:
            if not ok[j]:
                continue
            tau_d, t = int(S.tau_day.iat[j]), int(t_pos[j])
            av = co.avail(tau_day=tau_d)
            st = L.state_of(co, av, t, qs, bool(r.target_is_fy))
            if st is None:
                continue
            state_col[j] = st
            cut = L.cq_start_day(int(S.cq.iat[j]))
            ks = [kd[j]]
            # engine 1
            g, kg = L.srw_drift(co, av, t, a.W)
            qf1 = lambda q: L.srw_quarter(co, av, t, q, g)
            F1, k1 = L.target_forecast(co, av, t, qs, qf1)
            B1, kb1 = L.target_forecast(co, av, t, bqs, qf1)
            s1, _, ksig1 = sig.get("srw", st, r.cik, tau_d, cut)
            rel, z, p = L.claim_feats(F1, s1, thr, r.quantity, r.side, B1)
            cols["fc_srw_rel"][j], cols["fc_srw_z"][j], cols["fc_srw_p"][j], cols["fc_srw_sig"][j] = rel, z, p, 100 * s1
            ks += [kg, k1, kb1, ksig1]
            # engine 2
            if kmodel[j] >= 0:
                yh = YH[j]
                qf2 = lambda q: L.xs_quarter(co, av, t, q, yh, kx[j])
                F2, k2 = L.target_forecast(co, av, t, qs, qf2)
                B2, kb2 = L.target_forecast(co, av, t, bqs, qf2)
                s2, _, ksig2 = sig.get("xs", st, r.cik, tau_d, cut)
                rel, z, p = L.claim_feats(F2, s2, thr, r.quantity, r.side, B2)
                cols["fc_xs_rel"][j], cols["fc_xs_z"][j], cols["fc_xs_p"][j], cols["fc_xs_sig"][j] = rel, z, p, 100 * s2
                ks += [kx[j], kmodel[j], k2, kb2, ksig2]
            known[j] = max(ks)
    out_df = pd.DataFrame({"sid": S.sid.to_numpy(), **cols})
    kn = pd.Series(known).where(known >= 0)
    out_df["fcast_known"] = pd.to_datetime(kn.map(lambda d: L.day_to_ts(d) if d == d else pd.NaT))
    bad = out_df.fcast_known.notna() & (out_df.fcast_known > S.tau.to_numpy())
    if bad.any():
        raise AssertionError(f"{int(bad.sum())} rows use information dated after the snapshot")
    # every sid (NaN for the rest), as the harness expects
    full = pd.read_parquet(cache / "snapshots.parquet", columns=["sid"])
    out_df = full.merge(out_df, on="sid", how="left")
    out_df.to_parquet(out / a.out_name)
    S["state"] = state_col
    S[["sid", "state"]].to_parquet(out / ("states_" + a.out_name))
    cov = {c: float(out_df[c].notna().mean()) for c in cols}
    meta = {"alias": a.alias, "W": a.W, "rows": len(out_df), "rows_built": n, "coverage_all_sids": cov,
            "xs_models": {f"{cq // 4}Q{cq % 4 + 1}": {"rows": m[1], "latest_row": str(L.day_to_ts(m[2]).date())} for cq, m in models.items()},
            "analog_errors": A.groupby(["engine", "state"]).size().to_dict().__repr__(), "seconds": round(time.time() - t_start, 1)}
    (out / ("meta_" + a.out_name.replace(".parquet", ".json"))).write_text(json.dumps(meta, indent=2, default=str))
    log.info(f"wrote {out / a.out_name}: {len(out_df)} rows; coverage {json.dumps({k: round(v, 3) for k, v in cov.items()})} "
             f"({time.time() - t_start:.0f} s)")


if __name__ == "__main__":
    main()
