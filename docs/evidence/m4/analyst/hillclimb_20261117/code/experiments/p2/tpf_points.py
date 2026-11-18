"""Per-point TabPFN v2 (raw) predictions on calibration AND test claims, so per-point stacks can be fitted on the calibration year
(research, development only). Same split and fixed-horizon tables as T1-5 (experiments/tabpfn/common.py): one snapshot per claim
at the point; full-year claims from a model fitted on full-year claims (FY features), single-quarter claims from a model fitted on
all claims (Q features); TabPFN v2 weights, random_state 0, raw probabilities.

Models:
  tpf_cons       TIME + CONS                                       (consensus only: the strong benchmark from T1-5)
  tpfnt_dyn      FY_NUMS | Q_NUMS minus NT_DROP                    (no analyst data)
  tpfnt_both     tpfnt_dyn + CONS
  tpfnt_dyn_px   tpfnt_dyn + price block, both kinds              (no analyst data)
  tpfnt_both_px  tpfnt_dyn + CONS + price block

    source ../tabpfn/env.sh && $PY tpf_points.py --split selection [--points 30] [--years 2019]
--split confirmation (folds 2023-2024) is for the final, declared run only. Writes outputs/tpfpts/<split>_P<point>_F<year>.parquet
(sid, i, point, fold, role calib|test, cik, target_is_fy, fulfilled, g_n_update, has_cons, p_<model>; no licensed value)."""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "tabpfn"))
sys.path.insert(0, str(HERE.parents[1] / "bench"))
import common as C   # noqa: E402
import harness as H  # noqa: E402

PRICE = HERE.parents[1] / "outputs" / "price" / "features.parquet"
OUT = HERE.parents[1] / "outputs" / "tpfpts"


def models(px: list[str]) -> dict:
    fy, q = C.FY_NUMS, [c for c in C.Q_NUMS if c not in C.NT_DROP]
    return {"tpf_cons": (C.TIME + C.CONS, C.TIME + C.CONS), "tpfnt_dyn": (fy, q), "tpfnt_both": (fy + C.CONS, q + C.CONS),
            "tpfnt_dyn_px": (fy + px, q + px), "tpfnt_both_px": (fy + C.CONS + px, q + C.CONS + px)}


def fit_predict(nums, tr, ca, te, seed):
    fy_ca, fy_te = ca.target_is_fy.astype(bool).to_numpy(), te.target_is_fy.astype(bool).to_numpy()
    pc, pt = np.full(len(ca), np.nan), np.full(len(te), np.nan)
    secs = 0.0
    for kind, cols in (("fy", nums[0]), ("q", nums[1])):
        trk = tr[tr.target_is_fy.astype(bool)] if kind == "fy" else tr
        m = C.TPF(cols, seed=seed).fit(trk)
        mc, mt = (fy_ca, fy_te) if kind == "fy" else (~fy_ca, ~fy_te)
        p = m.predict(pd.concat([ca[mc], te[mt]]))
        pc[mc], pt[mt] = p[:mc.sum()], p[mc.sum():]
        secs += m.fit_s + m.pred_s
    return pc, pt, secs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["selection", "confirmation"], required=True)
    ap.add_argument("--points", nargs="+", default=list(C.POINTS))
    ap.add_argument("--years", nargs="+", type=int)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    years = a.years or list(H.SEL_YEARS if a.split == "selection" else H.CONF_YEARS)
    allowed = H.SEL_YEARS if a.split == "selection" else H.CONF_YEARS
    if any(y not in allowed for y in years):
        raise SystemExit(f"years {years} are not all in the {a.split} folds {allowed}")
    torch.set_num_threads(a.threads)
    log = H.logger(HERE.parents[1] / "logs" / "tpfpts" / f"{a.split}.log", f"tpfpts.{a.split}")
    D, X, px = H.load(H.CACHE, [str(PRICE)])           # asserts px_known <= tau
    D = D[D.point.isin(C.POINTS)].copy()
    assert not D.duplicated(["i", "point"]).any()
    for k in C.KNOWN:
        assert not (D[k].notna() & (pd.to_datetime(D[k]) > D.tau)).any(), k
    M = models(px)
    OUT.mkdir(parents=True, exist_ok=True)
    log.info(f"split {a.split} years {years} points {a.points}; price columns {px}")
    for point in a.points:
        for year in years:
            f = OUT / f"{a.split}_P{point}_F{year}.parquet"
            if f.exists():
                log.info(f"skip {f.name}")
                continue
            t = time.time()
            tr, ca, te = C.tables(D, X, point, year)
            rows = pd.concat([ca.assign(role="calib"), te.assign(role="test")])
            T = rows[["sid", "i", "point", "role", "cik", "target_is_fy", "fulfilled", "g_n_update"]].copy()
            T["has_cons"] = rows.c_rel.notna().to_numpy()
            T["fold"] = year
            for name, nums in M.items():
                pc, pt, s = fit_predict(nums, tr, ca, te, a.seed)
                T[f"p_{name}"] = np.concatenate([pc, pt])
                log.info(f"  P={point} Y={year} {name:<14s} train {len(tr)} calib {len(ca)} test {len(te)} {s:6.1f} s")
            assert not T.filter(like="p_").isna().any().any()
            T.to_parquet(f)
            log.info(f"cell P={point} Y={year} done in {time.time() - t:.0f} s -> {f.name}")


if __name__ == "__main__":
    main()
