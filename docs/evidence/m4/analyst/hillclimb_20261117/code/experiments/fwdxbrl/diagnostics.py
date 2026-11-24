"""Diagnostics for the fwdxbrl block on the selection folds 2019-2022 (research, development only; no confirmation split).

1. Per fold and claim kind at 30 days: Brier of dynamic vs dyn+x for every variant (where does the block hurt?).
2. Derived 'block in the single-quarter model only' variants, built from saved predictions without refitting: the harness fits
   the full-year and single-quarter models separately (predict_pair), so FY rows of `dynamic` + single-quarter rows of `dyn+x` are
   exactly what a refit with the block only in the single-quarter model would give (same seeds, same data).
3. Residual information: logit(fulfilled) on logit(p_dynamic) + one standardised, winsorised (1/99%) block feature at a time, per
   claim kind and point, company-cluster bootstrap 95% interval of the feature's coefficient (in-sample on out-of-fold p_dynamic).
Writes RUNS/outputs/fwdxbrl/diagnostics_selection.json; logs RUNS/logs/fwdxbrl/diagnostics_<timestamp>.log."""
from __future__ import annotations

import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

RUNS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUNS / "bench"))
import harness as H  # noqa: E402

ALIASES = ["fwdxbrl", "fwdxbrl_v2", "fwdxbrl_v3", "fwdxbrl_v4", "fwdxbrl_v5", "fwdxbrl_placebo"]
FEATS = ["fx_has_cl", "fx_has_rpo", "fx_has_ar", "fx_has_inv", "fx_cl_to_rev", "fx_cl_yoy", "fx_cl_gap", "fx_rpo_to_rev",
         "fx_rpo_yoy", "fx_rpo_to_thr", "fx_ar_gap", "fx_inv_gap", "fx_cl_req", "fx_rpo_req"]


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def resid_coef(s: pd.DataFrame, f: str, n_boot: int = 200, seed: int = 1):
    from sklearn.linear_model import LogisticRegression
    s = s[s[f].notna()]
    if len(s) < 100 or s[f].nunique() < 2:
        return None
    x = s[f].to_numpy(float)
    lo, hi = np.percentile(x, [1, 99])
    x = np.clip(x, lo, hi)
    x = (x - x.mean()) / (x.std() or 1.0)
    Z, y = np.column_stack([logit(s.p_dynamic.to_numpy()), x]), s.fulfilled.astype(int).to_numpy()
    fit = lambda idx: LogisticRegression(C=1e4, max_iter=2000).fit(Z[idx], y[idx]).coef_[0][1]
    est = fit(np.arange(len(y)))
    cik = s.cik.to_numpy(); u = np.unique(cik); rng = np.random.default_rng(seed)
    pos = {c: np.flatnonzero(cik == c) for c in u}
    boots = []
    for _ in range(n_boot):
        idx = np.concatenate([pos[c] for c in rng.choice(u, len(u))])
        if len(np.unique(y[idx])) == 2:
            boots.append(fit(idx))
    return [float(est), float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5)), int(len(s)), int(s.cik.nunique())]


def main() -> None:
    ts = time.strftime("%Y%m%d_%H%M%S")
    lp = RUNS / "logs" / "fwdxbrl" / f"diagnostics_{ts}.log"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(lp), logging.StreamHandler()])
    log = logging.getLogger("diag")
    out: dict = {}
    # 1. per fold
    lines = []
    for a in ALIASES:
        p = RUNS / "outputs" / a / "pred.parquet"
        if not p.exists():
            continue
        T = pd.read_parquet(p)
        T = T[T.fold.isin(H.SEL_YEARS) & T.c_rel.notna() & (T.point == "30")]
        out.setdefault("per_fold_30", {})[a] = {}
        for (y, fy), g in T.groupby(["fold", T.target_is_fy.astype(bool)]):
            b = {m: float(((g[f"p_{m}"] - g.fulfilled) ** 2).mean()) for m in ("consensus", "dynamic", "dyn+x", "both", "both+x")}
            out["per_fold_30"][a][f"{y}_{'fy' if fy else 'q'}"] = {"n": int(len(g)), **b}
            lines.append(f"{a:16s} fold {y} {'FY' if fy else 'Q '} n={len(g):4d} | cons {b['consensus']:.4f} dyn {b['dynamic']:.4f} "
                         f"dyn+x {b['dyn+x']:.4f} ({b['dyn+x'] - b['dynamic']:+.4f}) both {b['both']:.4f} both+x {b['both+x']:.4f} "
                         f"({b['both+x'] - b['both']:+.4f})")
    log.info("per fold at 30 days (selection folds, snapshots with a consensus)\n" + "\n".join(lines))
    # 2. derived single-quarter-only variants
    for a in ALIASES:
        p = RUNS / "outputs" / a / "pred.parquet"
        if not p.exists():
            continue
        T = pd.read_parquet(p)
        fy = T.target_is_fy.astype(bool)
        T["p_dynq+x"] = np.where(fy, T.p_dynamic, T["p_dyn+x"])
        T["p_bothq+x"] = np.where(fy, T.p_both, T["p_both+x"])
        models = ["consensus", "dynamic", "both", "dynq+x", "bothq+x"]
        M = H.evaluate(T, models, H.SEL_YEARS, n_boot=1000, points=("t0", "90", "30", "7"),
                       groups=("all", "full_year", "single_quarter"))
        out.setdefault("q_only", {})[a] = {g: M[g] for g in ("all", "single_quarter")}
        log.info(f"{a}: block in the single-quarter model only (derived, no refit)\n" + H.table(M, models, ("t0", "90", "30", "7")))
    # 3. residual information
    T = pd.read_parquet(RUNS / "outputs" / "fwdxbrl" / "pred.parquet")
    T = T[T.fold.isin(H.SEL_YEARS) & T.c_rel.notna()]
    dg = pd.read_parquet(RUNS / "outputs" / "fwdxbrl" / "diag.parquet", columns=["sid"] + FEATS).set_index("sid")
    T = T.join(dg, on="sid")
    lines = []
    for pt in ("90", "30"):
        for kind, g in (("FY", T[T.target_is_fy.astype(bool)]), ("Q", T[~T.target_is_fy.astype(bool)])):
            s = g[g.point == pt]
            for f in FEATS:
                r = resid_coef(s, f)
                if r is None:
                    continue
                out.setdefault("residual", {})[f"{pt}_{kind}_{f}"] = r
                flag = " *" if r[1] > 0 or r[2] < 0 else ""
                lines.append(f"{pt:>3s} {kind:2s} {f:14s} coef {r[0]:+.3f} [{r[1]:+.3f},{r[2]:+.3f}] n={r[3]:4d} cos={r[4]:3d}{flag}")
    log.info("residual information beyond logit(p_dynamic) (one feature at a time; * = interval excludes 0)\n" + "\n".join(lines))
    H.save(out, RUNS / "outputs" / "fwdxbrl" / "diagnostics_selection.json")
    log.info("done")


if __name__ == "__main__":
    main()
