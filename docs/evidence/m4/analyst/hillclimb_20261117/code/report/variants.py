"""Every evaluated variant on the selection folds: Brier at t0 / 90 / 30 / 7 days (all claims with a consensus), from each run's
metrics_selection.json (smoke, partial and superseded files excluded)."""
import json, sys
from pathlib import Path
import pandas as pd
RUNS = Path(sys.argv[1])
rows = []
for f in sorted(list(RUNS.glob("outputs/*/metrics_selection.json")) + list(RUNS.glob("outputs/xguide/variants/*/metrics_selection.json"))):
    alias = ("xguide/" if f.parent.parent.name == "variants" else "") + f.parent.name
    if alias.endswith("_smoke") or alias == "ptstack":
        continue
    M = json.loads(f.read_text())
    allg = M.get("all", {})
    models = sorted({m for pt in allg.values() for m in pt.get("brier", {})} - {"base"})
    for m in models:
        r = {"run": alias, "model": m}
        for pt in ("t0", "90", "30", "7"):
            x = allg.get(pt)
            r[f"n_{pt}"] = x["n_claims"] if x else None
            r[f"brier_{pt}"] = x["brier"].get(m) if x else None
            d = (x or {}).get("d_vs_consensus", {}).get(m)
            r[f"d_cons_{pt}"] = d[0] if d else None
            r[f"lo_{pt}"] = d[1] if d else None
            r[f"hi_{pt}"] = d[2] if d else None
        rows.append(r)
V = pd.DataFrame(rows)
V.to_csv(RUNS / "report" / "variants_selection.csv", index=False)
print(len(V), "variant rows;", V.run.nunique(), "runs; n at 30d:", sorted(V.n_30.dropna().unique()))
print(V[["run", "model", "brier_t0", "brier_90", "brier_30", "brier_7", "d_cons_30", "lo_30", "hi_30"]].round(4).to_string(index=False))
