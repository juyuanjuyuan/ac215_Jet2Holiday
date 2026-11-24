"""T1-5: fixed-horizon TabPFN v2 and LightGBM per evaluation point and selection fold (research, development only).

    source env.sh && $PY train.py --points 30 --years 2019 --tag smoke        # smoke test: one point, one fold
    source env.sh && $PY train.py                                             # all: points t0 90 30 7, folds 2019-2022

Per (point, fold) cell it writes outputs/tabpfn/parts/<tag>_P<point>_F<year>.parquet (sid, i, point, fold, cik, target_is_fy,
fulfilled, g_n_update, has_cons, p_<model>...; no c_* value), appends per-fit runtimes to timings_<tag>.csv, and at the end
concatenates the cells into pred.parquet (tag 'main') or pred_<tag>.parquet. Models (p_ columns):
  tpf_{dyn,both,cons}        TabPFN split like dynamic.KindModel: full-year claims by a model fitted on full-year claims (FY features),
                             single-quarter claims by a model fitted on all claims (Q features); fit on train, raw probabilities
  tpf_{...}_platt            same fit, Platt on the calibration year (FY: FY calibration claims; Q: all calibration claims, as KindModel)
  tpfkind_{dyn,both}[_platt] as tpf_ but single-quarter claims from a model fitted on single-quarter claims only
  tpfnt_{dyn,both}[_platt]   as tpf_ but the Q model without track_n and n_quarters_history (counts that trend with calendar time)
  tpf_{dyn,both}_tc          TabPFN split fit on train + calibration claims (all labels public before Y), raw
  tpfpool_{dyn,both}[_platt] one TabPFN on all claims, Q features + target_is_fy indicator
  lgbm_{dyn,both,cons}       dynamic.KindModel (set B, seeds 1-3, FY monotone + beta, Q Platt) on the same fixed table
  lgbm_{dyn,both}_mcs20      the same with min_child_samples 20 (one row per claim instead of ~30 snapshots per claim)
  lgbm_{dyn,both}_mcs20_nt   mcs20 with the Q model's features minus track_n, n_quarters_history (as tpfnt)
  lgbm_cons_mcs20            (group lgbmx, run separately as tag 'lgbmx') mcs20 on TIME+CONS: fixed-horizon control for tpf_cons
Seed check: --tag seed1 --seed 1 --groups tpf --points 30 (the primary TabPFN models with another random_state).
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
import torch

import common as C

GROUPS = ("tpf", "tpfkind", "tpfnt", "tpf_tc", "tpfpool", "lgbm", "lgbmx")
DEFAULT_GROUPS = ("tpf", "tpfkind", "tpfnt", "tpf_tc", "tpfpool", "lgbm")


def kind_rows(d: pd.DataFrame, kind: str) -> pd.DataFrame:
    return d[d.target_is_fy.astype(bool)] if kind == "fy" else d          # as KindModel._train_rows


def run_cell(D, X, point, year, groups, seed, log, timings) -> pd.DataFrame:
    tr, ca, te = C.tables(D, X, point, year)
    log.info(f"cell P={point} Y={year}: train {len(tr)} (fy {int(tr.target_is_fy.sum())}), calib {len(ca)}, test {len(te)} "
             f"(with consensus {int(te.c_rel.notna().sum())})")
    T = te[["sid", "i", "point", "cik", "target_is_fy", "fulfilled", "g_n_update"]].copy()
    T["has_cons"] = te.c_rel.notna().to_numpy()
    T["fold"] = year
    fy_te = te.target_is_fy.astype(bool).to_numpy()
    sets = {"dyn": (C.FY_NUMS, C.Q_NUMS), "both": (C.FY_NUMS + C.CONS, C.Q_NUMS + C.CONS), "cons": (C.TIME + C.CONS, C.TIME + C.CONS)}

    def rec(model, kind, m, n_pred):
        timings.append({"point": point, "fold": year, "model": model, "kind": kind, "n_train": m.n_train, "n_pred": n_pred,
                        "n_feat": m.n_feat, "fit_s": round(m.fit_s, 3), "pred_s": round(m.pred_s, 3)})
        log.info(f"  {model:<14s} {kind:<4s} n_train {m.n_train:5d} n_pred {n_pred:5d} feat {m.n_feat:3d} "
                 f"fit {m.fit_s:6.2f}s predict {m.pred_s:6.2f}s")

    if "tpf" in groups:
        for fs, (fyn, qn) in sets.items():
            raw, cal = np.full(len(te), np.nan), np.full(len(te), np.nan)
            for kind, nums in (("fy", fyn), ("q", qn)):
                mask = fy_te if kind == "fy" else ~fy_te
                trk, cak = kind_rows(tr, kind), kind_rows(ca, kind)
                m = C.TPF(nums, seed=seed).fit(trk)
                p = m.predict(pd.concat([cak, te[mask]]))
                rec(f"tpf_{fs}", kind, m, len(p))
                raw[mask] = p[len(cak):]
                cal[mask], _ = C.platt(p[:len(cak)], cak.fulfilled.astype(int).to_numpy(), p[len(cak):])
            T[f"p_tpf_{fs}"], T[f"p_tpf_{fs}_platt"] = raw, cal
    if "tpfkind" in groups:
        # single-quarter claims from a model whose context holds only single-quarter claims (Platt on single-quarter calibration
        # claims); full-year claims exactly as tpf_{fs} (needs group tpf)
        q_tr, q_ca = tr[~tr.target_is_fy.astype(bool)], ca[~ca.target_is_fy.astype(bool)]
        for fs in ("dyn", "both"):
            m = C.TPF(sets[fs][1], seed=seed).fit(q_tr)
            p = m.predict(pd.concat([q_ca, te[~fy_te]]))
            rec(f"tpfkind_{fs}", "q", m, len(p))
            raw, cal = T[f"p_tpf_{fs}"].to_numpy().copy(), T[f"p_tpf_{fs}_platt"].to_numpy().copy()
            raw[~fy_te] = p[len(q_ca):]
            cal[~fy_te], _ = C.platt(p[:len(q_ca)], q_ca.fulfilled.astype(int).to_numpy(), p[len(q_ca):])
            T[f"p_tpfkind_{fs}"], T[f"p_tpfkind_{fs}_platt"] = raw, cal
    if "tpfnt" in groups:
        # single-quarter claims from tpf's all-claims Q model without the calendar-trending counts C.NT_DROP (Platt on all
        # calibration claims, as tpf); full-year claims exactly as tpf_{fs} (needs group tpf)
        for fs in ("dyn", "both"):
            m = C.TPF([c for c in sets[fs][1] if c not in C.NT_DROP], seed=seed).fit(tr)
            p = m.predict(pd.concat([ca, te[~fy_te]]))
            rec(f"tpfnt_{fs}", "q", m, len(p))
            raw, cal = T[f"p_tpf_{fs}"].to_numpy().copy(), T[f"p_tpf_{fs}_platt"].to_numpy().copy()
            raw[~fy_te] = p[len(ca):]
            cal[~fy_te], _ = C.platt(p[:len(ca)], ca.fulfilled.astype(int).to_numpy(), p[len(ca):])
            T[f"p_tpfnt_{fs}"], T[f"p_tpfnt_{fs}_platt"] = raw, cal
    if "tpf_tc" in groups:
        tc = pd.concat([tr, ca])
        for fs in ("dyn", "both"):
            raw = np.full(len(te), np.nan)
            for kind, nums in (("fy", sets[fs][0]), ("q", sets[fs][1])):
                mask = fy_te if kind == "fy" else ~fy_te
                m = C.TPF(nums, seed=seed).fit(kind_rows(tc, kind))
                raw[mask] = m.predict(te[mask])
                rec(f"tpf_{fs}_tc", kind, m, int(mask.sum()))
            T[f"p_tpf_{fs}_tc"] = raw
    if "tpfpool" in groups:
        for fs in ("dyn", "both"):
            m = C.TPF(sets[fs][1], flag_fy=True, seed=seed).fit(tr)
            p = m.predict(pd.concat([ca, te]))
            rec(f"tpfpool_{fs}", "all", m, len(p))
            T[f"p_tpfpool_{fs}"] = p[len(ca):]
            T[f"p_tpfpool_{fs}_platt"], _ = C.platt(p[:len(ca)], ca.fulfilled.astype(int).to_numpy(), p[len(ca):])
    if "lgbm" in groups:
        nt = {fs: (sets[fs][0], [c for c in sets[fs][1] if c not in C.NT_DROP]) for fs in ("dyn", "both")}
        for name, (fyn, qn), params in [("lgbm_dyn", sets["dyn"], None), ("lgbm_both", sets["both"], None),
                                        ("lgbm_cons", sets["cons"], None), ("lgbm_dyn_mcs20", sets["dyn"], C.LGBM_MCS20),
                                        ("lgbm_both_mcs20", sets["both"], C.LGBM_MCS20),
                                        ("lgbm_dyn_mcs20_nt", nt["dyn"], C.LGBM_MCS20), ("lgbm_both_mcs20_nt", nt["both"], C.LGBM_MCS20)]:
            T[f"p_{name}"], s = C.lgbm_pair(tr, ca, te, fyn, qn, params)
            timings.append({"point": point, "fold": year, "model": name, "kind": "fy+q", "n_train": len(tr), "n_pred": len(te),
                            "n_feat": len(qn) + len(C.CATS), "fit_s": round(s, 3), "pred_s": np.nan})
            log.info(f"  {name:<16s} fy+q n_train {len(tr):5d} fit+calibrate (3 seeds x 2 kinds) {s:6.2f}s")
    if "lgbmx" in groups:
        # added after the 30-day look: the fixed-horizon LightGBM control for tpf_cons (is it the learner or the fixed horizon?)
        T["p_lgbm_cons_mcs20"], s = C.lgbm_pair(tr, ca, te, *sets["cons"], C.LGBM_MCS20)
        timings.append({"point": point, "fold": year, "model": "lgbm_cons_mcs20", "kind": "fy+q", "n_train": len(tr),
                        "n_pred": len(te), "n_feat": len(sets["cons"][1]) + len(C.CATS), "fit_s": round(s, 3), "pred_s": np.nan})
    pcols = [c for c in T.columns if c.startswith("p_")]
    if T[pcols].isna().any().any():
        raise AssertionError(f"missing predictions: {T[pcols].isna().sum()[lambda s: s > 0].to_dict()}")
    return T


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--points", nargs="+", default=list(C.POINTS))
    ap.add_argument("--years", nargs="+", type=int, default=list(C.SEL_YEARS))
    ap.add_argument("--groups", nargs="+", default=list(DEFAULT_GROUPS), choices=GROUPS)
    ap.add_argument("--seed", type=int, default=0, help="TabPFN random_state")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--tag", default="main")
    ap.add_argument("--resume", action="store_true", help="skip cells whose part file exists")
    a = ap.parse_args()
    if any(y not in C.SEL_YEARS for y in a.years):
        raise SystemExit("selection folds 2019-2022 only")
    torch.set_num_threads(a.threads)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log = C.logger(f"train.{a.tag}", f"train_{a.tag}_{stamp}.log")
    log.info(f"args {vars(a)}; env {json.dumps(C.env_info())}")
    t0 = time.time()
    D, X = C.load()
    log.info(f"loaded {len(D)} evaluation-point snapshots, {len(X)} claims ({time.time() - t0:.0f} s)")
    parts_dir = C.OUT / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    tim_path = C.OUT / f"timings_{a.tag}.csv"
    parts = []
    for point in a.points:
        for year in a.years:
            f = parts_dir / f"{a.tag}_P{point}_F{year}.parquet"
            if a.resume and f.exists():
                log.info(f"skip P={point} Y={year} (exists)")
                parts.append(pd.read_parquet(f))
                continue
            timings: list[dict] = []
            tc = time.time()
            T = run_cell(D, X, point, year, a.groups, a.seed, log, timings)
            T.to_parquet(f)
            pd.DataFrame(timings).to_csv(tim_path, mode="a", header=not tim_path.exists(), index=False)
            parts.append(T)
            log.info(f"cell P={point} Y={year} done in {time.time() - tc:.0f} s ({len(T)} rows) -> {f.name}")
    P = pd.concat(parts, ignore_index=True)
    out = C.OUT / ("pred.parquet" if a.tag == "main" else f"pred_{a.tag}.parquet")
    P.to_parquet(out)
    meta = {"alias": "tabpfn", "tag": a.tag, "args": vars(a), "env": C.env_info(), "rows": len(P),
            "models": [c[2:] for c in P.columns if c.startswith("p_")],
            "features": {"FY": C.FY_NUMS, "Q": C.Q_NUMS, "CONS": C.CONS, "TIME": C.TIME, "CATS": C.CATS},
            "lgbm_setB": C.dynamic.LGBM, "lgbm_mcs20": C.LGBM_MCS20, "seconds": round(time.time() - t0, 1)}
    (C.OUT / f"train_meta_{a.tag}.json").write_text(json.dumps(meta, indent=2, default=str))
    log.info(f"wrote {out} ({len(P)} rows) in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
