"""M4-11.6 staleness test: how B2 and the consensus-only model degrade when the consensus is 0, 30, 60 or 90 days old, against B2p, on
the development folds (points.py jobs m4116_lag<L>_y<year>; seed 20261104; labels_20261123_r2; prices from Compustat). Aggregates only.

Decision rules, fixed before any result (docs/worklog/longtimenos/1124.md and 1125.md, entries "M4-11.6"):
- combined number: if B2 with a 90-day-old consensus beats B2p (Brier difference with a company-clustered 95% interval below 0) at
  every evaluation point, it is used with the consensus date shown; else, if B2 without the consensus (B2px) beats B2p the same way,
  B2px is the combined number while the consensus is stale; else the combined number is "not available" while the consensus is stale.
- analyst number: shown up to the oldest tested age at which the consensus-only model beats the base rate (interval below 0) at every
  point; older consensus -> "not available". The serving gate (serve.py --consensus-max-age-days) is that age plus 30 days: I/B/E/S
  statistics are monthly, so a consensus taken L days back is L to L + 30 days old when it is used.
All claims at each point for B2/B2px/B2p; claims with a consensus at that age for the consensus-only model.

    PYTHONPATH=. uv run --project src/predict python docs/evidence/m4/analyst_serving/staleness.py ingest_outputs/predict_local
"""
import json
import sys
from pathlib import Path

import pandas as pd

from src.predict import families

ROOT = Path(sys.argv[1])
LAGS = (0, 30, 60, 90)
POINTS = ("t0", "90", "30", "7")
B2P, B2, B2PX = "p_tpfnt_dyn_xg", "p_tpfnt_dyn_xg_px_cons", "p_tpfnt_dyn_xg_px"


def table(lag: int) -> pd.DataFrame:
    parts = [pd.read_parquet(p / "points_predictions.parquet") for p in sorted(ROOT.glob(f"m4116_lag{lag}_y*"))]
    if len(parts) != 6:
        raise SystemExit(f"STOP: lag {lag} has {len(parts)} of 6 fold years")
    return pd.concat(parts, ignore_index=True)


T0 = table(0)
key = ["proposition_id", "point", "tau"]
base = T0[key + ["cik", "fulfilled", "p_base", B2P, B2, B2PX, "p_consensus", "c_rel"]].rename(
    columns={B2: "b2_lag0", "p_consensus": "cons_lag0", "c_rel": "c_rel_lag0"})
for lag in LAGS[1:]:
    t = table(lag)[key + [B2, "p_consensus", "c_rel"]].rename(columns={B2: f"b2_lag{lag}", "p_consensus": f"cons_lag{lag}",
                                                                      "c_rel": f"c_rel_lag{lag}"})
    base = base.merge(t, on=key, how="inner", validate="one_to_one")
if len(base) != len(T0):
    raise SystemExit(f"STOP: the lag tables do not cover the same snapshots ({len(base)} of {len(T0)})")

out = {"snapshots": int(len(base)), "claims": int(base.proposition_id.nunique()), "companies": int(base.cik.nunique()), "points": {}}
for pt in POINTS:
    d = base[base.point == pt]
    y = d.fulfilled.astype(float).to_numpy()
    br = lambda c, s=d, yy=y: (s[c].to_numpy(float) - yy) ** 2  # noqa: E731
    cols = {f"b2_lag{lag} - b2p": br(f"b2_lag{lag}") - br(B2P) for lag in LAGS} | {"b2px - b2p": br(B2PX) - br(B2P)}
    ci = families.cluster_cis(d.cik.to_numpy(), cols, families.N_BOOT, families.BOOT_SEED)
    res = {"n": int(len(d)), "brier": {"b2p": float(br(B2P).mean()), "b2px": float(br(B2PX).mean()),
                                       **{f"b2_lag{lag}": float(br(f"b2_lag{lag}").mean()) for lag in LAGS}},
           "vs_b2p [mean, 95% low, high]": ci, "consensus_only": {}}
    for lag in LAGS:
        s = d[d[f"c_rel_lag{lag}"].notna()]
        ys = s.fulfilled.astype(float).to_numpy()
        diff = (s[f"cons_lag{lag}"].to_numpy(float) - ys) ** 2 - (s.p_base.to_numpy(float) - ys) ** 2
        c = families.cluster_cis(s.cik.to_numpy(), {"cons - base": diff}, families.N_BOOT, families.BOOT_SEED)["cons - base"]
        res["consensus_only"][str(lag)] = {"n": int(len(s)), "minus_base_rate [mean, 95% low, high]": c}
    out["points"][pt] = res

below = lambda ci: ci[2] < 0  # noqa: E731
b2_90 = all(below(out["points"][p]["vs_b2p [mean, 95% low, high]"]["b2_lag90 - b2p"]) for p in POINTS)
b2px = all(below(out["points"][p]["vs_b2p [mean, 95% low, high]"]["b2px - b2p"]) for p in POINTS)
combined = "B2 with the consensus date shown" if b2_90 else ("B2px while the consensus is stale" if b2px else "not available while stale")
ok_lags = [lag for lag in LAGS if all(below(out["points"][p]["consensus_only"][str(lag)]["minus_base_rate [mean, 95% low, high]"])
                                      for p in POINTS)]
analyst_max_age = max((lag for lag in LAGS if all(x in ok_lags for x in LAGS if x <= lag)), default=None)
out["decision"] = {"combined": combined, "b2_lag90_beats_b2p_at_every_point": b2_90, "b2px_beats_b2p_at_every_point": b2px,
                   "analyst_max_age_days": analyst_max_age, "gate_max_age_days": None if analyst_max_age is None else analyst_max_age + 30, "consensus_only_beats_base_rate_at_every_point_for_lags": ok_lags}
print(json.dumps(out, indent=1))
