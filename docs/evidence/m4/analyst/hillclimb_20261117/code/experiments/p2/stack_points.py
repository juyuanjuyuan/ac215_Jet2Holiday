"""Per-point stacks (research, development only). For each fold and evaluation point (t0, 90, 30, 7): a logistic regression (C=1e4)
on the calibration-year claims of that fold (one row per claim at the point; labels public before the test year) over the logits of
member forecasts, applied to the test claims at the same point. Consensus-type members (consensus, tpf_cons) enter as logit x
has-consensus plus a has-consensus flag, as in run_stack.py.

Members: LightGBM snapshot models from outputs/stack2 (consensus, dynamic, dx_xg, dx_xgpx) and per-point TabPFN models from
outputs/tpfpts (tpf_cons, tpfnt_dyn, tpfnt_both, tpfnt_dyn_px, tpfnt_both_px).

    python stack_points.py --split selection [--allow-partial]
Writes outputs/ptstack/pred_<split>.parquet in the harness format (stack2 test rows at the four points + TabPFN members + stacks)."""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench"))
import harness as H  # noqa: E402

RUNS = H.CACHE.parent
POINTS = ("t0", "90", "30", "7")
CONS_TYPE = {"consensus", "tpf_cons"}
STACKS = {
    "pt_tc": ["tpf_cons"],                                   # control: TabPFN consensus-only, recalibrated
    "pt_lc": ["consensus"],                                  # control: LightGBM consensus-only, recalibrated per point
    "pt_tc_dx": ["tpf_cons", "dx_xg"],
    "pt_tc_dxp": ["tpf_cons", "dx_xgpx"],
    "pt_tc_tdp": ["tpf_cons", "tpfnt_dyn_px"],
    "pt_tc_tdp_dxp": ["tpf_cons", "tpfnt_dyn_px", "dx_xgpx"],
    "pt_lc_dxp": ["consensus", "dx_xgpx"],
    "pt_tbp_dxp": ["tpfnt_both_px", "dx_xgpx"],
    "pt_td_dx": ["tpfnt_dyn", "dx_xg"],                      # no analyst data
    "pt_tdp_dxp": ["tpfnt_dyn_px", "dx_xgpx"],               # no analyst data
}
lg = lambda p: np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))


def design(d: pd.DataFrame, members: list[str]) -> np.ndarray:
    has = d.has_cons.to_numpy().astype(float)
    cols = [lg(d[f"p_{m}"].to_numpy()) * (has if m in CONS_TYPE else 1.0) for m in members]
    if any(m in CONS_TYPE for m in members):
        cols.append(has)
    return np.column_stack(cols)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["selection", "confirmation"], required=True)
    ap.add_argument("--allow-partial", action="store_true", help="stack only the TabPFN cells that exist (smoke tests)")
    a = ap.parse_args()
    years = H.SEL_YEARS if a.split == "selection" else H.CONF_YEARS
    lgbm = ["consensus", "dynamic", "dx_xg", "dx_xgpx"]
    TE = pd.read_parquet(RUNS / "outputs" / "stack2" / "pred.parquet")
    TE = TE[TE.fold.isin(years) & TE.point.isin(POINTS)].copy()
    TE["has_cons"] = TE.c_rel.notna()
    CA = pd.read_parquet(RUNS / "outputs" / "stack2" / "calib.parquet")
    CA = CA[CA.fold.isin(years) & CA.point.isin(POINTS)]
    out = []
    for y in years:
        for pt in POINTS:
            f = RUNS / "outputs" / "tpfpts" / f"{a.split}_P{pt}_F{y}.parquet"
            if not f.exists():
                if a.allow_partial:
                    continue
                raise SystemExit(f"missing {f}")
            P = pd.read_parquet(f)
            tp = [c for c in P.columns if c.startswith("p_")]
            c_rows = P[P.role == "calib"][["sid", "fulfilled", "has_cons"] + tp].merge(
                CA[(CA.fold == y) & (CA.point == pt)][["sid"] + [f"p_{m}" for m in lgbm]], on="sid", how="inner")
            t_rows = TE[(TE.fold == y) & (TE.point == pt)].merge(P[P.role == "test"][["sid"] + tp], on="sid", how="inner")
            assert len(t_rows) == ((TE.fold == y) & (TE.point == pt)).sum(), "TabPFN test rows do not match the stack2 rows"
            assert len(c_rows) == (P.role == "calib").sum(), "calibration rows do not match"
            yc = c_rows.fulfilled.astype(int).to_numpy()
            for name, mem in STACKS.items():
                lr = LogisticRegression(C=1e4, max_iter=5000).fit(design(c_rows, mem), yc)
                t_rows[f"p_{name}"] = lr.predict_proba(design(t_rows, mem))[:, 1]
            out.append(t_rows)
    R = pd.concat(out, ignore_index=True)
    dst = RUNS / "outputs" / "ptstack"
    dst.mkdir(parents=True, exist_ok=True)
    R.to_parquet(dst / f"pred_{a.split}.parquet")
    print(f"wrote {dst / f'pred_{a.split}.parquet'}: {len(R)} rows, cells {R.groupby(['fold', 'point']).size().to_dict()}")


if __name__ == "__main__":
    main()
