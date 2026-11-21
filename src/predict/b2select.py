"""M4-11.4: choose B2, the dynamic model of the M4-01 protocol's group B, on development (rule fixed in
`docs/worklog/longtimenos/1118.md` before any all-claims result was read).

Candidates: `lgbm_dyn` (the M4-11 model, `dynamic.py`), the TabPFN models of `points.M411` and `stack_x` (the hill-climb's logit
stack; its predictions come from the code as run, `docs/evidence/m4/analyst/hillclimb_20261117/code/`). Every development claim at
t0 and 90, 30 and 7 days before the release, rolling folds 2019-2024.

Rule: the lowest mean of the four per-point Brier scores. B2 is the best candidate; B2p the best without licensed data (no `px`, no
`cons`). Reported per point: Brier, the difference to B0 (the fold's base rate, M2-09 B2; protocol group B) and to the base rate by
kind, each with a company-clustered 95% interval, ECE, and the protocol's display check (section 6 item 7: the difference to B0 below
zero and ECE at most B0's + 0.01).

Seed check (`--seed-runs`): the chosen model rerun with other seeds must keep the sign of every significant difference to B0.

Inputs are local prediction tables (rows built from licensed data stay on the member's machine); outputs are aggregates.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import dynamic, points, predictor

KEY = ["i", "point"]
PUBLIC = ("lgbm_dyn",) + points.PUBLIC
DISPLAY_ECE_MARGIN = 0.01


def load(points_dirs: list[str], m411_dir: str, stack_file: str | None) -> pd.DataFrame:
    """One row per (claim, point) at `points.POINTS`, with p_<candidate>, the outcome, the fold, B0 (`b0`) and the base rate by
    kind (`base_kind`). Stops if the sources disagree on the rows, outcomes or base rates."""
    M = pd.read_parquet(Path(m411_dir) / "rolling_dynamic.parquet")
    M = M[M.point.astype(str).isin(points.POINTS)]
    T = M[["i", "point", "cik", "fold", "target_is_fy", "g_n_update", "fulfilled", "p_dynamic", "b2_p", "b2_kind_p"]
          + (["withdrawn"] if "withdrawn" in M.columns else [])].rename(
        columns={"p_dynamic": "p_lgbm_dyn", "b2_p": "b0", "b2_kind_p": "base_kind"})
    T["point"] = T.point.astype(str)
    preds: dict = {}
    for d in points_dirs:                          # runs may split the fold years; a model's rows are pooled across them
        P = pd.read_parquet(Path(d) / "points_predictions.parquet")
        P["point"] = P.point.astype(str)
        chk = T.merge(P[KEY + ["fulfilled", "p_base"]], on=KEY, how="inner", suffixes=("", "_p"))
        if len(chk) != len(P) or not (chk.fulfilled.astype(bool) == chk.fulfilled_p.astype(bool)).all() \
                or not np.allclose(chk.base_kind, chk.p_base):
            raise AssertionError(f"{d}: rows, outcomes or base rates differ from the M4-11 run")
        for m in points.M411:
            if f"p_{m}" in P:
                preds.setdefault(m, []).append(P[KEY + [f"p_{m}"]])
    for m, parts in preds.items():
        Pm = pd.concat(parts, ignore_index=True)
        if Pm.duplicated(KEY).any():
            raise AssertionError(f"{m}: the same rows come from two runs")
        T = T.merge(Pm, on=KEY, how="left")
    if stack_file:
        S = pd.read_parquet(stack_file)
        S["point"] = S.point.astype(str)
        chk = T.merge(S[KEY + ["fulfilled"]], on=KEY, how="inner", suffixes=("", "_s"))
        if len(chk) != len(T) or not (chk.fulfilled.astype(bool) == chk.fulfilled_s.astype(bool)).all():
            raise AssertionError("stack predictions: rows or outcomes differ from the M4-11 run")
        T = T.merge(S[KEY + ["p_stack_x"]], on=KEY, how="left")
    if T.filter(like="p_").isna().any().any():
        raise AssertionError("a candidate lacks predictions for some rows: " + str(T.filter(like="p_").isna().sum()[lambda s: s > 0]))
    return T


def evaluate(T: pd.DataFrame, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    cands = [c[2:] for c in T.columns if c.startswith("p_")]
    out: dict = {"candidates": cands, "public": [c for c in cands if c in PUBLIC], "points": {}}
    for pt in points.POINTS:
        s = T[T.point == pt]
        y, cik = s.fulfilled.astype(int).to_numpy(), s.cik.to_numpy()
        b0, bk = (s.b0.to_numpy() - y) ** 2, (s.base_kind.to_numpy() - y) ** 2
        e0 = dynamic.ece(s.b0.to_numpy(), y)
        r = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()), "brier_b0": float(b0.mean()),
             "brier_base_kind": float(bk.mean()), "ece_b0": e0, "models": {}}
        for m in cands:
            p = s[f"p_{m}"].to_numpy()
            br = (p - y) ** 2
            d0 = dynamic.cluster_ci(br - b0, cik, n_boot, seed)
            ece = dynamic.ece(p, y)
            r["models"][m] = {"brier": float(br.mean()), "d_vs_b0": d0, "d_vs_base_kind": dynamic.cluster_ci(br - bk, cik, n_boot, seed),
                              "ece": ece, "display": bool(d0[2] < 0 and ece <= e0 + DISPLAY_ECE_MARGIN)}
        out["points"][pt] = r
    out["mean4"] = {m: float(np.mean([out["points"][pt]["models"][m]["brier"] for pt in points.POINTS])) for m in cands}
    rank = sorted(cands, key=out["mean4"].get)
    pub = [m for m in rank if m in PUBLIC]
    out["ranking"] = rank
    out["B2"], out["B2p"] = rank[0], (pub[0] if pub else None)
    for k in ("B2", "B2p"):
        best = out[k]
        if best is None:
            continue
        nxt = [m for m in (rank if k == "B2" else pub) if m != best][:1]
        if nxt:
            out[f"{k}_vs_next"] = {"next": nxt[0], **{pt: dynamic.cluster_ci(
                (T.loc[T.point == pt, f"p_{best}"] - T.loc[T.point == pt].fulfilled.astype(int)).to_numpy() ** 2
                - (T.loc[T.point == pt, f"p_{nxt[0]}"] - T.loc[T.point == pt].fulfilled.astype(int)).to_numpy() ** 2,
                T.loc[T.point == pt].cik.to_numpy(), n_boot, seed) for pt in points.POINTS}}
        out[f"{k}_by_year"] = {int(y): {pt: float(((g.loc[g.point == pt, f"p_{best}"] - g.loc[g.point == pt].fulfilled.astype(int)) ** 2).mean())
                                        for pt in points.POINTS} for y, g in T.groupby("fold")}
    return out


def by_group(T: pd.DataFrame, models: list[str], n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """Descriptive, after the rule: Brier and the difference to B0 by claim kind and for guidance not yet revised, per point."""
    from .consensus import _group
    out: dict = {}
    for g in ("full_year", "single_quarter", "not_revised", "full_year_not_revised"):
        G = _group(T, g)
        out[g] = {}
        for pt in points.POINTS:
            s = G[G.point == pt]
            if len(s) < 30:
                continue
            y = s.fulfilled.astype(int).to_numpy()
            b0 = (s.b0.to_numpy() - y) ** 2
            out[g][pt] = {"n_claims": int(s.i.nunique()), "brier_b0": float(b0.mean()), **{m: {
                "brier": float(((s[f"p_{m}"].to_numpy() - y) ** 2).mean()),
                "d_vs_b0": dynamic.cluster_ci((s[f"p_{m}"].to_numpy() - y) ** 2 - b0, s.cik.to_numpy(), n_boot, seed)} for m in models}}
    return out


def seed_check(T: pd.DataFrame, model: str, seed_dirs: list[str], n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """The difference to B0 at each point for `model` rerun with each seed (`points_predictions.parquet` in each dir; runs of the
    same seed are pooled); `stable` is true when every point whose difference is significant under some seed has the same sign
    under all seeds."""
    by_seed: dict = {}
    for d in seed_dirs:                            # a seed's fold years may be split over several runs
        P = pd.read_parquet(Path(d) / "points_predictions.parquet")
        P["point"] = P.point.astype(str)
        run = json.loads((Path(d) / "run.json").read_text())
        by_seed.setdefault(str(run["config"]["seed"]), []).append(P[KEY + [f"p_{model}"]])
    res = {}
    for sd, parts in by_seed.items():
        P = pd.concat(parts, ignore_index=True)
        if P.duplicated(KEY).any():
            raise AssertionError(f"seed {sd}: the same rows come from two runs")
        S = T[KEY + ["cik", "fulfilled", "b0"]].merge(P, on=KEY, how="inner")
        if len(S) != len(T):
            raise AssertionError(f"seed {sd}: rows differ")
        r = {}
        for pt in points.POINTS:
            s = S[S.point == pt]
            y = s.fulfilled.astype(int).to_numpy()
            br = (s[f"p_{model}"].to_numpy() - y) ** 2
            r[pt] = {"brier": float(br.mean()), "d_vs_b0": dynamic.cluster_ci(br - (s.b0.to_numpy() - y) ** 2, s.cik.to_numpy(), n_boot, seed)}
        r["mean4"] = float(np.mean([r[pt]["brier"] for pt in points.POINTS]))
        res[sd] = r
    stable = True
    for pt in points.POINTS:
        ds = [v[pt]["d_vs_b0"] for v in res.values()]
        if any(lo > 0 or hi < 0 for _, lo, hi in ds) and len({np.sign(m) for m, _, _ in ds}) > 1:
            stable = False
    spread = {pt: float(np.ptp([v[pt]["brier"] for v in res.values()])) for pt in points.POINTS}
    return {"model": model, "seeds": res, "stable": stable, "brier_spread": spread}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.b2select")
    ap.add_argument("--points-runs", nargs="+", required=True, help="local `points` output dirs (seed 0)")
    ap.add_argument("--m411-run", required=True, help="local `dynamic` run dir (rolling_dynamic.parquet)")
    ap.add_argument("--stack-pred", help="local prediction table of the hill-climb stack (p_stack_x)")
    ap.add_argument("--seed-runs", nargs="*", default=[], help="MODEL=DIR pairs: the chosen models rerun with other seeds")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    t, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before = predictor.heldout_log_lines()
    T = load(a.points_runs, a.m411_run, a.stack_pred)
    M = evaluate(T, a.bootstrap)
    seeds: dict = {}
    for m, d in (x.split("=", 1) for x in a.seed_runs):
        seeds.setdefault(m, []).append(d)
    M["seed_check"] = {m: seed_check(T, m, ds, a.bootstrap) for m, ds in seeds.items()}
    M["by_group"] = by_group(T, list(dict.fromkeys([M["B2"], M["B2p"], "lgbm_dyn"])), a.bootstrap)
    (out / "metrics.json").write_text(json.dumps(M, indent=2))
    files = [Path(d) / "points_predictions.parquet" for d in a.points_runs] + [Path(a.m411_run) / "rolling_dynamic.parquet"]
    files += [Path(a.stack_pred)] if a.stack_pred else []
    files += [Path(x.split("=", 1)[1]) / "points_predictions.parquet" for x in a.seed_runs]
    info = {"stage": "M4-11.4 choice of B2 (development only)", "rows": int(len(T)), "claims": int(T.i.nunique()),
            "inputs_sha256": {str(p): predictor.sha256(p) for p in files}, "bootstrap": a.bootstrap,
            "bootstrap_seed": predictor.models.SEED, **predictor.git_state(),
            "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()},
            "seconds": round(time.time() - t, 1)}
    if info["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str))
    print(json.dumps({k: M[k] for k in ("B2", "B2p", "mean4")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
