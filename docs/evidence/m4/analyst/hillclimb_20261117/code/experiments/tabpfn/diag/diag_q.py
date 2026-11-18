"""Diagnostic (selection fold 2019, 30 days, single-quarter claims only): why does a Q-only TabPFN predict below its context rate?"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd, torch
import common as C
from sklearn.metrics import roc_auc_score
torch.set_num_threads(4)
log = C.logger("diag", f"diag_q_{time.strftime('%Y%m%d_%H%M%S')}.log")
D, X = C.load()
year = int(sys.argv[1]) if len(sys.argv) > 1 else 2019
tr, ca, te = C.tables(D, X, "30", year)
q = lambda d: d[~d.target_is_fy.astype(bool)]
tr, ca, te = q(tr), q(ca), q(te)
trend = ["track_n", "n_quarters_history", "log_revenue_q"]
sets = {"Q_NUMS": C.Q_NUMS, "Q_NUMS-trend": [c for c in C.Q_NUMS if c not in trend], "FY_NUMS": C.FY_NUMS,
        "TIME+GUIDE": C.TIME + list(C.dynamic.GUIDE)}
for name, nums in sets.items():
    for cats in (C.CATS, []):
        m = C.TPF(nums, cats=cats).fit(tr)
        p = m.predict(pd.concat([tr, ca, te]))
        ptr, pca, pte = p[:len(tr)], p[len(tr):len(tr) + len(ca)], p[len(tr) + len(ca):]
        a = lambda d, pp: roc_auc_score(d.fulfilled, pp)
        log.info(f"{name:<14s} cats={len(cats)} | mean p train(in-sample) {ptr.mean():.3f} (rate {tr.fulfilled.mean():.3f}) AUC {a(tr, ptr):.3f} | "
                 f"calib {pca.mean():.3f} (rate {ca.fulfilled.mean():.3f}) AUC {a(ca, pca):.3f} | test {pte.mean():.3f} (rate {te.fulfilled.mean():.3f}) "
                 f"AUC {a(te, pte):.3f} Brier {np.mean((pte - te.fulfilled) ** 2):.4f}")
