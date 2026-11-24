"""Markdown tables from outputs/tabpfn/metrics_selection[_<tag>].json (selection folds only) and the per-fit runtimes.

    source env.sh && $PY summarize.py [--tag main] [--group all]"""
import argparse
import json

import pandas as pd

import common as C

MAIN = ["consensus", "dynamic", "both", "tpf_dyn", "tpf_dyn_platt", "tpf_both", "tpf_both_platt", "lgbm_dyn", "lgbm_both",
        "lgbm_dyn_mcs20", "lgbm_both_mcs20"]


def ci(v):
    return f"{v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="main")
    ap.add_argument("--group", default="all")
    ap.add_argument("--models", nargs="*", default=None)
    a = ap.parse_args()
    M = json.loads((C.OUT / ("metrics_selection.json" if a.tag == "main" else f"metrics_selection_{a.tag}.json")).read_text())
    G = M[a.group]
    models = a.models or [m for m in M["models"]]
    pts = [p for p in C.POINTS if p in G]
    print(f"### {a.group}: Brier (difference vs consensus-only [95% company-clustered CI]); folds {M['folds']}")
    print("| model | " + " | ".join(f"{p} (n={G[p]['n_claims']})" for p in pts) + " |")
    print("|---|" + "---|" * len(pts))
    for m in models:
        cells = []
        for p in pts:
            g = G[p]
            if m not in g["brier"]:
                cells.append("-")
                continue
            d = g["d_vs_consensus"].get(m)
            cells.append(f"{g['brier'][m]:.4f}" + (f" ({ci(d)})" if d else ""))
        print(f"| {m} | " + " | ".join(cells) + " |")
    print(f"\n### {a.group}: TabPFN minus fixed-horizon LightGBM (set B | mcs20 | mcs20_nt where defined)")
    print("| model | " + " | ".join(pts) + " |")
    print("|---|" + "---|" * len(pts))
    for m in models:
        if not m.startswith("tpf"):
            continue
        cells = []
        for p in pts:
            dl = G[p]["d_vs_lgbm_fixed"]
            parts = [ci(dl[k]) for k in (m, m + "|vs_mcs20", m + "|vs_mcs20_nt") if k in dl]
            cells.append(" ; ".join(parts))
        print(f"| {m} | " + " | ".join(cells) + " |")
    print(f"\n### {a.group}: difference vs the TabPFN consensus-only control tpf_cons (raw) [95% CI]")
    print("| model | " + " | ".join(pts) + " |")
    print("|---|" + "---|" * len(pts))
    for m in models:
        if m == "tpf_cons" or not any(m in G[p].get("d_vs_tpf_cons", {}) for p in pts):
            continue
        print(f"| {m} | " + " | ".join(ci(G[p]["d_vs_tpf_cons"][m]) if m in G[p].get("d_vs_tpf_cons", {}) else "-" for p in pts) + " |")
    print(f"\n### {a.group}: difference vs the fold base rate by kind (harness p_base) [95% CI]")
    print("| model | " + " | ".join(f"{p} (base {G[p]['brier'].get('base', float('nan')):.4f})" for p in pts) + " |")
    print("|---|" + "---|" * len(pts))
    for m in models:
        if m == "base" or not any(m in G[p].get("d_vs_base_rate", {}) for p in pts):
            continue
        print(f"| {m} | " + " | ".join(ci(G[p]["d_vs_base_rate"][m]) if m in G[p].get("d_vs_base_rate", {}) else "-" for p in pts) + " |")
    print(f"\n### {a.group}: AUC")
    print("| model | " + " | ".join(pts) + " |")
    print("|---|" + "---|" * len(pts))
    for m in models:
        print(f"| {m} | " + " | ".join(f"{G[p]['auc'][m]:.3f}" if m in G[p]["auc"] else "-" for p in pts) + " |")
    tim = C.OUT / f"timings_{a.tag}.csv"
    if tim.exists():
        T = pd.read_csv(tim)
        T["total_s"] = T.fit_s + T.pred_s.fillna(0)
        print("\n### runtime per fit (seconds; TabPFN 'fit' = preprocessing, 'predict' = forward passes on calibration+test rows)")
        print(T.groupby("model").agg(fits=("total_s", "size"), n_train_mean=("n_train", "mean"), fit_s=("fit_s", "mean"),
                                     pred_s=("pred_s", "mean"), total_mean=("total_s", "mean"), total_max=("total_s", "max"),
                                     total_sum=("total_s", "sum")).round(2).to_string())


if __name__ == "__main__":
    main()
