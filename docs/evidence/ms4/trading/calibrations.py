"""M4-04.9: which calibration of M4-15's unified TabPFN 3.5 model `p_families` is, and how much the choice moves a claim.

Reads the claim id, family, fold and the four `p_uni_tpfn35_*` columns of M4-15's rolling-fold predictions (development claims; the
outcome column `y` is not read), M4-15's committed selection and bundle records, and the committed event table. Prints aggregates
only. No return is read, so nothing here can choose a calibration by its trading result.

    PYTHONPATH=. uv run --project src/eval --frozen python docs/evidence/ms4/trading/calibrations.py \
        ingest_outputs/predict_local/m415_unified_20261124_b/predictions.parquet > docs/evidence/ms4/trading/calibrations.txt
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.eval import trading_events as te
from src.predict import families as fm

M415 = Path("docs/evidence/m4/multi_family")
SELECTION = M415 / "m415_unified_20261124_r1"          # the run whose rule kept a variant (M4-15.10)
BUNDLE = M415 / "m415_bundle_20261124_r1"              # the bundle the API serves since 2026-11-25
EVENTS = Path("docs/evidence/ms4/trading/events.parquet")
VARIANT, KEPT = te.FAMILY_MODEL.rsplit("_", 1)         # unified_tpfn35, platt
CALS = list(fm.UNIFIED_CALIBRATIONS)                   # raw, platt, fint, fplatt
OTHERS = [c for c in CALS if c != KEPT]
COL = {c: fm.UNIFIED_MODELS[f"{VARIANT}_{c}"] for c in CALS}


def tercile(p: pd.Series, bp: dict) -> np.ndarray:
    """Test 2's rule (`te.breakpoints`): 0 at or below `low`, 2 above `high`, else 1."""
    return np.where(p <= bp["low"], 0, np.where(p > bp["high"], 2, 1))


def rank_corr(a: pd.Series, b: pd.Series) -> float:
    return float(a.rank().corr(b.rank()))


def row(name: str, values, fmt: str) -> str:
    return f"{name:14s}" + "".join(f"{format(v, fmt):>10s}" for v in values)


path = Path(sys.argv[1])
sha = hashlib.sha256(path.read_bytes()).hexdigest()
listed = {r["predictions_sha256"]: r["run_id"] for r in json.loads((SELECTION / "run.json").read_text())["runs"]}
if sha not in listed:
    raise SystemExit(f"{path} is not a predictions file of {SELECTION / 'run.json'}")
metrics = json.loads((SELECTION / "metrics.json").read_text())
best = metrics["selection_by_performance"]["best"]
served = json.loads((BUNDLE / "run.json").read_text())["selection_run"]["kept_model"]

print("1. Which variant")
print(f"predictions file: run {listed[sha]}, sha256 {sha}")
print(f"M4-04 reads (src/eval/trading_events.py, FAMILY_MODEL):         {te.FAMILY_MODEL}")
print(f"M4-15's rule kept ({SELECTION.name}, selection_by_performance): {best}")
print(f"the served bundle fits ({BUNDLE.name}, kept_model):            {served}")
print(f"all three equal: {'yes' if te.FAMILY_MODEL == best == served else 'NO'}")

print("\n2. M4-15's committed development metrics of the four calibrations of this model (rolling folds 2019-2024)")
print(row("", CALS, "s"))
allf = metrics["all_families"]
for k in ("brier", "ece", "auc"):
    print(row(f"all, {k}", [allf["models"][f"{VARIANT}_{c}"][k] for c in CALS], ".6f" if k != "ece" else ".4f"))
for f in fm.FAMILIES:
    d = metrics["by_family"][f]
    print(row(f"{f}", [d["models"][f"{VARIANT}_{c}"]["brier"] for c in CALS], ".6f") + f"   Brier, n {d['n']}")

P = pd.read_parquet(path, columns=["proposition_id", "family", "fold", *COL.values()]).sort_values("proposition_id")
P = P.rename(columns={v: k for k, v in COL.items()}).reset_index(drop=True)
ev = pd.read_parquet(EVENTS, columns=["claim_id", "split", "p_families"])
ev = ev[ev.split == "development"].set_index("claim_id").p_families
same = P.set_index("proposition_id")[KEPT]
print(f"\n3. The table\nclaims in the file {len(P)}, development rows of {EVENTS} {len(ev)}, the same claims: "
      f"{'yes' if set(ev.index) == set(same.index) else 'NO'}")
print(f"largest |p_families - {COL[KEPT]}|: {float((ev - same.reindex(ev.index)).abs().max()):.1e}")

print(f"\n4. Order of the claims: rank correlation with `{KEPT}`")
mono = [bool((np.diff(g.sort_values("raw")[KEPT].to_numpy()) >= 0).all()) for _, g in P.groupby("fold")]
print(f"within a fold `{KEPT}` keeps the order of `raw` (one increasing map per fold): {sum(mono)} of {len(mono)} folds")
print(row("", OTHERS, "s"))
print(row("all claims", [rank_corr(P[KEPT], P[c]) for c in OTHERS], ".4f"))
for f in fm.FAMILIES:
    g = P[P.family == f]
    print(row(f, [rank_corr(g[KEPT], g[c]) for c in OTHERS], ".4f"))

print("\n5. Mean probability by family")
print(row("", CALS, "s"))
for f in fm.FAMILIES:
    print(row(f, [P.loc[P.family == f, c].mean() for c in CALS], ".3f"))

print("\n6. Terciles (Test 2: short at or below `low`, long above `high`)")
pooled = {c: te.breakpoints(P[c]) for c in CALS}
T = {c: tercile(P[c], pooled[c]) for c in CALS}
W = {c: np.concatenate([tercile(g[c], te.breakpoints(g[c])) for _, g in P.groupby("family", sort=True)]) for c in CALS}
print(row("", CALS, "s"))
print(row("pooled low", [pooled[c]["low"] for c in CALS], ".6f"))
print(row("pooled high", [pooled[c]["high"] for c in CALS], ".6f"))
print(f"share of the {len(P)} claims in the same tercile as under `{KEPT}`")
print(row("", OTHERS, "s"))
print(row("pooled", [float((T[c] == T[KEPT]).mean()) for c in OTHERS], ".4f"))
print(row("within family", [float((W[c] == W[KEPT]).mean()) for c in OTHERS], ".4f"))
print(f"share of a family's claims in the pooled terciles of `{KEPT}`")
print(row("", ["low", "middle", "high"], "s"))
for f in fm.FAMILIES:
    t = T[KEPT][(P.family == f).to_numpy()]
    print(row(f, [float((t == k).mean()) for k in (0, 1, 2)], ".3f"))
