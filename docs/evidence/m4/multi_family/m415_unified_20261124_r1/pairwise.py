"""Supplementary paired Brier differences between variants of the combined run (not part of the selection rule), with the run's
company-clustered bootstrap (`families.cluster_cis`, N_BOOT draws, BOOT_SEED), on the claims that have a base rate.

    PYTHONPATH=. uv run --project src/predict python docs/evidence/m4/multi_family/m415_unified_20261124_r1/pairwise.py \
        ingest_outputs/predict_local/m415_unified_20261124_r1/predictions.parquet
"""
import sys

import pandas as pd

from src.predict import families as fm

P = pd.read_parquet(sys.argv[1])
D = P[P.p_b0.notna()]
y = D.y.to_numpy(float)


def br(c):
    return (D[c].to_numpy(float) - y) ** 2


PAIRS = [("p_uni_tpfn35_platt", "p_uni_tpfn25_platt"), ("p_uni_tpfn35_platt", "p_uni_tpfn10k_platt"),
         ("p_uni_tpfn25_platt", "p_uni_tpfn10k_platt"), ("p_uni_tpfn35_platt", "p_uni_lgbm_platt"),
         ("p_uni_tpfn35_platt", "p_uni_tpfn35_raw"), ("p_uni_tpfn35_platt", "p_pool_raw"), ("p_uni_tpfn35_platt", "p_fam_raw")]
ci = fm.cluster_cis(D.cik.to_numpy(), {f"{a} - {b}": br(a) - br(b) for a, b in PAIRS}, fm.N_BOOT, fm.BOOT_SEED)
print(f"claims {len(D)}, companies {D.cik.nunique()}; Brier difference, mean [95% low, high]")
for k, v in ci.items():
    print(f"{k}: {v[0]:+.4f} [{v[1]:+.4f}, {v[2]:+.4f}]")
