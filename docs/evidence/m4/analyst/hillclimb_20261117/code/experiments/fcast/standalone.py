"""Standalone value of the engines' probabilities: Brier / AUC of fc_*_p alone against the consensus-only model, selection folds
2019-2022 only, on the harness's comparison rows (evaluation point, claims with a consensus) where the engine has a probability.
  raw    fc p as built (no fitting at all)
  platt  fc p recalibrated per fold by a logistic regression on logit(p), fitted on the snapshots at the same point of the fold's
         training and calibration claims (resolved before the test year; never the test claims)
Company-clustered bootstrap 95% intervals for the Brier difference vs the consensus-only model on the same rows.

    python standalone.py --alias fcast [--points 90 30 7]"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

REPO = Path("<REPO>")
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from src.predict import dataset, dynamic  # noqa: E402
import fcast_lib as L  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))
import harness as H  # noqa: E402  (read-only use of its encompassing test)

RUNS = Path(__file__).resolve().parents[2]
SEL = (2019, 2020, 2021, 2022)


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alias", default="fcast")
    ap.add_argument("--features", default=None)
    ap.add_argument("--points", nargs="*", default=["90", "30", "7"])
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args()
    out = RUNS / "outputs" / a.alias
    log = L.logger(RUNS / "logs" / a.alias / f"standalone_{time.strftime('%Y%m%d_%H%M%S')}.log", f"standalone.{a.alias}")
    T = pd.read_parquet(out / "pred.parquet")
    T = T[T.fold.isin(SEL)]
    Fe = pd.read_parquet(a.features or out / "features.parquet").set_index("sid")
    pcols = [c for c in Fe.columns if c.endswith("_p")]
    T = T.join(Fe[pcols], on="sid")
    X = pd.read_parquet(RUNS / "cache" / "claims.parquet", columns=["t0_date", "resolved_at", "year", "fulfilled", "target_is_fy"])
    S = pd.read_parquet(RUNS / "cache" / "snapshots.parquet", columns=["sid", "i", "point"]).join(Fe[pcols], on="sid")
    S = S[S.point.notna()]
    S["fulfilled"] = S.i.map(X.fulfilled)
    S["target_is_fy"] = S.i.map(X.target_is_fy)
    folds = dataset.folds(X, years=SEL)
    res = {}
    lines = []
    for pt in a.points:
        for grp in ("all", "full_year", "single_quarter"):
            s = T[(T.point == pt) & T.c_rel.notna()]
            if grp != "all":
                s = s[s.target_is_fy.astype(bool) == (grp == "full_year")]
            for pc in pcols:
                ss = s[s[pc].notna()].copy()
                if len(ss) < 30:
                    continue
                cal = np.full(len(ss), np.nan)
                for y, f in folds.items():
                    m = (ss.fold == y).to_numpy()
                    if not m.any():
                        continue
                    fit = S[(S.point == pt) & S.i.isin(X.index[f["train"] | f["calib"]]) & S[pc].notna()]
                    if grp != "all":
                        fit = fit[fit.target_is_fy.astype(bool) == (grp == "full_year")]
                    lr = LogisticRegression(C=1e4, max_iter=2000).fit(logit(fit[pc].to_numpy())[:, None], fit.fulfilled.astype(int))
                    cal[m] = lr.predict_proba(logit(ss.loc[m, pc].to_numpy())[:, None])[:, 1]
                y = ss.fulfilled.astype(int).to_numpy()
                b_c = (ss.p_consensus.to_numpy() - y) ** 2
                b_r = (ss[pc].to_numpy() - y) ** 2
                b_p = (cal - y) ** 2
                r = {"n_claims": int(ss.i.nunique()), "coverage_of_comparison_rows": round(len(ss) / max(len(s), 1), 4),
                     "brier_consensus": float(b_c.mean()), "brier_raw": float(b_r.mean()), "brier_platt": float(b_p.mean()),
                     "auc_consensus": float(roc_auc_score(y, ss.p_consensus)), "auc_fc": float(roc_auc_score(y, ss[pc])),
                     "d_raw_vs_cons": dynamic.cluster_ci(b_r - b_c, ss.cik.to_numpy(), a.bootstrap, 20261104),
                     "d_platt_vs_cons": dynamic.cluster_ci(b_p - b_c, ss.cik.to_numpy(), a.bootstrap, 20261104)}
                for extra in ("p_dynamic", "p_dyn+x"):
                    if extra in ss:
                        r[f"auc_{extra[2:]}"] = float(roc_auc_score(y, ss[extra]))
                        r[f"brier_{extra[2:]}"] = float(((ss[extra].to_numpy() - y) ** 2).mean())
                if pt in ("90", "30"):
                    # encompassing: outcome on logit(consensus-only p) and logit(recalibrated fc p); weight ~0 = adds nothing
                    enc = H.encompassing(ss.assign(p_fc=cal), "fc", "consensus", n_boot=200)
                    r["encompassing"] = enc
                res[f"{grp}@{pt}:{pc}"] = r
                d1, d2 = r["d_raw_vs_cons"], r["d_platt_vs_cons"]
                lines.append(f"{grp:14s} {pt:>3s} {pc:9s} n={r['n_claims']:4d} cov={r['coverage_of_comparison_rows']:.3f} | "
                             f"AUC fc {r['auc_fc']:.3f} cons {r['auc_consensus']:.3f} | Brier raw {r['brier_raw']:.4f} "
                             f"platt {r['brier_platt']:.4f} cons {r['brier_consensus']:.4f} | raw-cons {d1[0]:+.4f}[{d1[1]:+.4f},{d1[2]:+.4f}] "
                             f"platt-cons {d2[0]:+.4f}[{d2[1]:+.4f},{d2[2]:+.4f}]"
                             + (" | encompass w_fc {0[0]:.2f}[{0[1]:.2f},{0[2]:.2f}] w_cons {1[0]:.2f}[{1[1]:.2f},{1[2]:.2f}]".format(
                                 r["encompassing"]["w_fc"], r["encompassing"]["w_consensus"]) if "encompassing" in r else ""))
    (out / "standalone_selection.json").write_text(json.dumps(res, indent=2))
    log.info(f"standalone fc probabilities vs consensus-only [selection folds {list(SEL)}]\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
