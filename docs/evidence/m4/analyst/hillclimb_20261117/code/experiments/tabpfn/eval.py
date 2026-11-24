"""T1-5 evaluation on the selection folds (2019-2022) only: Brier / AUC / ECE per evaluation point for claims with a consensus at that
point, company-clustered bootstrap 95% intervals (dynamic.cluster_ci, 1000 resamples, the harness seed) of Brier differences vs the
consensus-only model (base, snapshot-trained LightGBM), vs fixed-horizon LightGBM, and vs the snapshot-trained dynamic / both models.

    source env.sh && $PY eval.py [--tag main]
Reads outputs/tabpfn/pred[_<tag>].parquet and outputs/base/pred.parquet (sid, fold, p_consensus, p_dynamic, p_both; rows of the
selection folds only, filtered at read time). Writes outputs/tabpfn/metrics_selection[_<tag>].json and logs/tabpfn/eval_*.log."""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd

import common as C

SEED, NBOOT = 20261104, 1000
BASE = ["consensus", "dynamic", "both"]       # snapshot-trained LightGBM of the harness (base run)
BASE_RATE = "base"                             # the harness's fold base rate by kind (p_base of the base run)
COUNTER = {"dyn": ("lgbm_dyn", "dynamic"), "both": ("lgbm_both", "both"), "cons": ("lgbm_cons", "consensus")}


def family(m: str) -> str | None:
    for fs in ("dyn", "both", "cons"):
        if f"_{fs}" in m:
            return fs
    return None


def metrics(s: pd.DataFrame, models: list[str]) -> dict:
    from sklearn.metrics import roc_auc_score
    y = s.fulfilled.astype(int).to_numpy()
    cik = s.cik.to_numpy()
    br = {m: (s[f"p_{m}"].to_numpy() - y) ** 2 for m in models}
    two = len(np.unique(y)) == 2
    out = {"n_claims": int(s.i.nunique()), "n_companies": int(s.cik.nunique()), "fulfilled_rate": float(y.mean()),
           "brier": {m: float(br[m].mean()) for m in models},
           "auc": {m: (float(roc_auc_score(y, s[f"p_{m}"])) if two else None) for m in models},
           "ece": {m: C.dynamic.ece(s[f"p_{m}"].to_numpy(), y) for m in models},
           "d_vs_consensus": {m: C.dynamic.cluster_ci(br[m] - br["consensus"], cik, NBOOT, SEED) for m in models if m != "consensus"},
           "d_vs_base_rate": {m: C.dynamic.cluster_ci(br[m] - br[BASE_RATE], cik, NBOOT, SEED) for m in models
                              if BASE_RATE in br and m != BASE_RATE},
           "d_vs_lgbm_fixed": {}, "d_vs_snapshot": {},
           # the strongest consensus-only control (TabPFN on TIME+CONS at the same point): does anything beat a better-fitted
           # consensus model, not only the base LightGBM one?
           "d_vs_tpf_cons": {m: C.dynamic.cluster_ci(br[m] - br["tpf_cons"], cik, NBOOT, SEED) for m in models
                             if "tpf_cons" in br and m != "tpf_cons"},
           "d_vs_tpf_cons_platt": {m: C.dynamic.cluster_ci(br[m] - br["tpf_cons_platt"], cik, NBOOT, SEED) for m in models
                                   if "tpf_cons_platt" in br and m != "tpf_cons_platt"}}
    for m in models:
        fs = family(m)
        if fs is None:
            continue
        fixed, snap = COUNTER[fs]
        if m.startswith("tpf") and fixed in br:
            out["d_vs_lgbm_fixed"][m] = C.dynamic.cluster_ci(br[m] - br[fixed], cik, NBOOT, SEED)
            if f"lgbm_{fs}_mcs20" in br:
                out["d_vs_lgbm_fixed"][m + "|vs_mcs20"] = C.dynamic.cluster_ci(br[m] - br[f"lgbm_{fs}_mcs20"], cik, NBOOT, SEED)
            if m.startswith("tpfnt") and f"lgbm_{fs}_mcs20_nt" in br:
                out["d_vs_lgbm_fixed"][m + "|vs_mcs20_nt"] = C.dynamic.cluster_ci(br[m] - br[f"lgbm_{fs}_mcs20_nt"], cik, NBOOT, SEED)
        if m not in BASE + [BASE_RATE]:
            out["d_vs_snapshot"][m] = C.dynamic.cluster_ci(br[m] - br[snap], cik, NBOOT, SEED)
    return out


def decomposition(p: np.ndarray, y: np.ndarray, bins: int = 10) -> dict:
    k = np.clip((p * bins).astype(int), 0, bins - 1)
    yb, n = y.mean(), len(y)
    rel = sum(((p[k == b].mean() - y[k == b].mean()) ** 2) * (k == b).sum() for b in range(bins) if (k == b).any()) / n
    res = sum(((y[k == b].mean() - yb) ** 2) * (k == b).sum() for b in range(bins) if (k == b).any()) / n
    return {"brier": float(np.mean((p - y) ** 2)), "rel": float(rel), "res": float(res), "unc": float(yb * (1 - yb))}


def fmt(v) -> str:
    return f"{v[0]:+.4f} [{v[1]:+.4f},{v[2]:+.4f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="main")
    ap.add_argument("--from-parts", action="store_true", help="evaluate the finished cells of a running job (parts/<tag>_*)")
    ap.add_argument("--merge", nargs="*", default=[], help="other tags whose p_ columns are joined on sid (renamed <model>@<tag> "
                                                          "when the name exists); a model is scored only where it has predictions")
    a = ap.parse_args()
    log = C.logger(f"eval.{a.tag}", f"eval_{a.tag}_{time.strftime('%Y%m%d_%H%M%S')}.log")
    if a.from_parts:
        P = pd.concat([pd.read_parquet(f) for f in sorted((C.OUT / "parts").glob(f"{a.tag}_P*_F*.parquet"))], ignore_index=True)
        a.tag = f"{a.tag}_partial"
    else:
        P = pd.read_parquet(C.OUT / ("pred.parquet" if a.tag == "main" else f"pred_{a.tag}.parquet"))
    for t in a.merge:
        E = pd.read_parquet(C.OUT / f"pred_{t}.parquet")
        if not E.fold.isin(C.SEL_YEARS).all():
            raise AssertionError(f"{t}: non-selection fold")
        E = E[["sid"] + [c for c in E.columns if c.startswith("p_")]]
        E = E.rename(columns={c: (f"{c}@{t}" if c in P.columns else c) for c in E.columns if c.startswith("p_")})
        P = P.merge(E, on="sid", how="left", validate="1:1")
    if not P.fold.isin(C.SEL_YEARS).all():
        raise AssertionError("non-selection fold in the predictions")
    B = pd.read_parquet(C.RUNS / "outputs" / "base" / "pred.parquet", columns=["sid", "fold", "point"] + [f"p_{m}" for m in BASE + [BASE_RATE]],
                        filters=[("fold", "in", list(C.SEL_YEARS))])
    assert B.fold.isin(C.SEL_YEARS).all()
    mine = [c[2:] for c in P.columns if c.startswith("p_")]
    M = P.merge(B.drop(columns=["fold", "point"]), on="sid", how="left", validate="1:1")
    models = BASE + [BASE_RATE] + mine
    out: dict = {"folds": sorted(int(y) for y in P.fold.unique()), "models": models, "n_boot": NBOOT, "seed": SEED,
                 "note": "rows: claims with a consensus at the point (c_rel not null), selection folds; consensus/dynamic/both = base run"}
    # the evaluated rows must be exactly the base evaluation rows (claims with a consensus at the point)
    for pt in sorted(P.point.unique()):
        n_mine = int(((M.point == pt) & M.has_cons).sum())
        if M[(M.point == pt) & M.has_cons][[f"p_{m}" for m in BASE + [BASE_RATE]]].isna().any().any():
            raise AssertionError(f"point {pt}: rows without a base prediction")
        log.info(f"point {pt}: {n_mine} claims with a consensus in folds {out['folds']}")
    for g in ("all", "full_year", "single_quarter", "not_revised"):
        G = M if g == "all" else (M[M.target_is_fy.astype(bool)] if g == "full_year" else
                                  M[~M.target_is_fy.astype(bool)] if g == "single_quarter" else M[M.g_n_update == 0])
        out[g] = {}
        for pt in C.POINTS:
            s = G[(G.point == pt) & G.has_cons]
            if len(s) >= 30:
                out[g][pt] = metrics(s, [m for m in models if s[f"p_{m}"].notna().all()])
    s30 = M[(M.point == "30") & M.has_cons]
    if len(s30):
        m30 = [m for m in models if s30[f"p_{m}"].notna().all()]
        out["decomposition_30"] = {m: decomposition(s30[f"p_{m}"].to_numpy(), s30.fulfilled.astype(int).to_numpy()) for m in m30}
        out["by_year_30"] = {int(y): {m: float(((g[f"p_{m}"] - g.fulfilled) ** 2).mean()) for m in m30} for y, g in s30.groupby("fold")}
    name = "metrics_selection.json" if a.tag == "main" else f"metrics_selection_{a.tag}.json"
    (C.OUT / name).write_text(json.dumps(out, indent=2, default=float))

    lines = []
    for g in ("all", "full_year", "single_quarter", "not_revised"):
        for pt in C.POINTS:
            m = out[g].get(pt)
            if not m:
                continue
            lines.append(f"\n== {g} @ {pt}: n={m['n_claims']} claims, {m['n_companies']} companies, fulfilled {m['fulfilled_rate']:.3f}")
            lines.append(f"   {'model':<20s} {'Brier':>7s} {'AUC':>6s} {'ECE':>6s}  {'d vs consensus [95% CI]':<28s} "
                         f"{'d vs LGBM-fixed setB':<28s} {'d vs LGBM-fixed mcs20':<28s} {'d vs snapshot LGBM':<28s} "
                         f"{'d vs tpf_cons':<28s}")
            for k in [k for k in models if k in m["brier"]]:
                dc = fmt(m["d_vs_consensus"][k]) if k in m["d_vs_consensus"] else ""
                dl = fmt(m["d_vs_lgbm_fixed"][k]) if k in m["d_vs_lgbm_fixed"] else ""
                dl2 = fmt(m["d_vs_lgbm_fixed"][k + "|vs_mcs20"]) if k + "|vs_mcs20" in m["d_vs_lgbm_fixed"] else ""
                ds = fmt(m["d_vs_snapshot"][k]) if k in m["d_vs_snapshot"] else ""
                dt = fmt(m["d_vs_tpf_cons"][k]) if k in m.get("d_vs_tpf_cons", {}) else ""
                auc = f"{m['auc'][k]:.3f}" if m["auc"][k] is not None else "  -  "
                lines.append(f"   {k:<20s} {m['brier'][k]:.4f} {auc:>6s} {m['ece'][k]:.4f}  {dc:<28s} {dl:<28s} {dl2:<28s} {ds:<28s} "
                             f"{dt:<28s}")
    if "decomposition_30" in out:
        lines.append("\n== decomposition at 30 days (brier, rel, res, unc): " + "; ".join(
            f"{k} {v['brier']:.4f} {v['rel']:.4f} {v['res']:.4f} {v['unc']:.4f}" for k, v in out["decomposition_30"].items()))
        lines.append("== Brier at 30 days by fold: " + json.dumps({y: {k: round(v, 4) for k, v in d.items()} for y, d in out["by_year_30"].items()}))
    log.info(f"tabpfn [{a.tag}] selection folds {out['folds']}" + "\n".join(lines))


if __name__ == "__main__":
    main()
