"""M4-01 group B on development (docs/experiments/ms4-predictor-protocol.md, sections 3, 5 and 6 item 7): B0, B2 and B2p at the
evaluation points (t0, 90, 30 and 7 days before the release), the seed check, and the pooled-vs-split re-test (rule fixed in
docs/worklog/longtimenos/1120.md before any result). B1, group A's frozen candidate (`--b1`), is scored at t0 on the claims it
shares with B2 (`add_b1`, `b1_t0`). `--withdrawn` names the runs' handling, checked against their run.json: `drop` (the runs of
2026-11-20, which left withdrawn claims out, so B1's are left out too) or `not_fulfilled` (protocol section 2: withdrawn claims count as
not fulfilled, at each point while still open; B1 keeps its withdrawn claims).

At each point, for B0 (the fold's base rate, M2-09 B2), B2 (`tpfnt_dyn_xg_px_cons`) and B2p (`tpfnt_dyn_xg`):
  - Brier with its Murphy decomposition (`points.decomposition`: REL, RES, UNC), ECE (`dynamic.ece`) and the reliability table, all
    with 10 equal-width bins;
  - B2 and B2p minus B0 on the same claims, with a company-clustered 95% interval (`dynamic.cluster_ci`, 1,000 draws, seed 20261104);
  - breakdowns with n: quantity (level, yoy_pct), test year, company group (original 50, added 300) and claim kind (full-year,
    single-quarter); a cell with fewer than 30 claims is left out.
Seed check: `b2select.seed_check` over the runs of each seed. Pooled vs split: for each model, the pooled run minus the split run at
each point, and their mean over the four points with an interval from company-clustered draws shared by the four points
(`cluster_ci_mean`). The split stays unless that mean is below 0 and its whole interval is below 0.

Inputs are local prediction tables (rows built from licensed data stay on the member's machine); outputs are aggregates.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.resolve import split

from . import b2select, dynamic, freeze, points, predictor

MODELS = (freeze.SERVED["B2"], freeze.SERVED["B2p"])
NAMES = {v: k for k, v in freeze.SERVED.items()}           # model -> protocol id (B2, B2p)
KEY = b2select.KEY
BINS = 10
MIN_CELL = 30
BREAKDOWNS = {"quantity": "quantity", "test_year": "fold", "company_group": "company_group", "claim_kind": "claim_kind"}
RULE = ("keep the split unless the pooled model's Brier averaged over the four points is lower, with a paired company-clustered 95% "
        "interval entirely below 0 (docs/worklog/longtimenos/1120.md)")


def reliability(p: np.ndarray, y: np.ndarray, bins: int = BINS) -> list[dict]:
    """The reliability table with `dynamic.ece`'s equal-width bins: n, mean probability and observed rate of each non-empty bin."""
    k = np.clip((p * bins).astype(int), 0, bins - 1)
    return [{"bin": [b / bins, (b + 1) / bins], "n": int((k == b).sum()), "mean_p": float(p[k == b].mean()),
             "observed": float(y[k == b].mean())} for b in range(bins) if (k == b).any()]


def scores(p: np.ndarray, y: np.ndarray) -> dict:
    return {"brier": float(np.mean((p - y) ** 2)), "murphy": points.decomposition(p, y, BINS), "ece": dynamic.ece(p, y, BINS),
            "reliability": reliability(p, y)}


def cluster_ci_mean(parts: list[tuple[np.ndarray, np.ndarray]], n: int, seed: int) -> list[float]:
    """The mean over `parts` (pairs of differences and companies, e.g. one per point) of each part's mean difference, with a 95%
    interval from company-clustered bootstrap draws: a draw resamples the companies once and weights every part with the same draw.
    With one part it equals `dynamic.cluster_ci`."""
    comps = np.unique(np.concatenate([np.asarray(c) for _, c in parts]))
    rng = np.random.default_rng(seed)
    w = rng.multinomial(len(comps), np.full(len(comps), 1 / len(comps)), size=n)
    est, draws = [], []
    for d, c in parts:
        g = pd.DataFrame({"d": d, "c": c}).groupby("c").d.agg(["sum", "count"]).reindex(comps, fill_value=0)
        s, k = g["sum"].to_numpy(dtype=float), g["count"].to_numpy(dtype=float)
        est.append(s.sum() / k.sum())
        with np.errstate(invalid="ignore", divide="ignore"):
            draws.append((w @ s) / (w @ k))
    st = np.mean(draws, axis=0)
    return [float(np.mean(est)), float(np.nanpercentile(st, 2.5)), float(np.nanpercentile(st, 97.5))]


def company_groups(labels: str) -> pd.Series:
    """proposition_id -> company group (ADR-0020), from the development split only."""
    g = split.read_split(labels, "development", columns=["proposition_id", "company_group"])
    return g.drop_duplicates("proposition_id").set_index("proposition_id").company_group


def load(points_runs: list[str], m411_run: str, pooled_runs: list[str] = ()) -> pd.DataFrame:
    """`b2select.load`'s table for B2 and B2p (B0 = `b0`, the fold's base rate) with each claim's quantity, id and kind from the M4-11
    run, and the pooled runs' predictions as `p_<model>_pooled`. Stops if a pooled run is not pooled, or its rows or outcomes differ."""
    T = b2select.load(points_runs, m411_run, None).drop(columns="p_lgbm_dyn")
    missing = [m for m in MODELS if f"p_{m}" not in T]
    if missing:
        raise AssertionError(f"the points runs lack {missing}")
    M = pd.read_parquet(Path(m411_run) / "rolling_dynamic.parquet", columns=KEY + ["quantity", "proposition_id"])
    M["point"] = M.point.astype(str)
    T = T.merge(M, on=KEY, how="left", validate="1:1")
    T["claim_kind"] = np.where(T.target_is_fy.astype(bool), "full_year", "single_quarter")
    parts: dict = {}
    for d in pooled_runs:
        run = json.loads((Path(d) / "run.json").read_text())
        if run["config"].get("context") != "pooled":
            raise AssertionError(f"{d}: not a pooled run")
        P = pd.read_parquet(Path(d) / "points_predictions.parquet")
        P["point"] = P.point.astype(str)
        chk = T.merge(P[KEY + ["fulfilled"]], on=KEY, how="inner", suffixes=("", "_p"))
        if len(chk) != len(P) or not (chk.fulfilled.astype(bool) == chk.fulfilled_p.astype(bool)).all():
            raise AssertionError(f"{d}: rows or outcomes differ from the split runs")
        for m in MODELS:
            if f"p_{m}" in P:
                parts.setdefault(m, []).append(P[KEY + [f"p_{m}"]].rename(columns={f"p_{m}": f"p_{m}_pooled"}))
    for m, ps in parts.items():
        Pm = pd.concat(ps, ignore_index=True)
        if Pm.duplicated(KEY).any() or len(Pm) != len(T):
            raise AssertionError(f"{m}: the pooled runs do not cover the split runs' rows exactly once")
        T = T.merge(Pm, on=KEY, how="left", validate="1:1")
    return T


def _arrays(s: pd.DataFrame) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    return s.fulfilled.astype(int).to_numpy(), s.cik.to_numpy(), s.b0.to_numpy()


def evaluate(T: pd.DataFrame, models=MODELS, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """Per point: n, the fulfilled rate, B0's scores and each model's scores with its difference to B0."""
    out: dict = {"models": {NAMES.get(m, m): m for m in models}, "points": {}}
    for pt in points.POINTS:
        s = T[T.point == pt]
        y, cik, b0 = _arrays(s)
        r = {"n_claims": int(s.i.nunique()), "n_companies": int(s.cik.nunique()), "fulfilled_rate": float(y.mean()), "B0": scores(b0, y)}
        for m in models:
            p = s[f"p_{m}"].to_numpy()
            r[NAMES.get(m, m)] = {**scores(p, y), "d_vs_b0": dynamic.cluster_ci((p - y) ** 2 - (b0 - y) ** 2, cik, n_boot, seed)}
        out["points"][pt] = r
    ids = ["B0"] + [NAMES.get(m, m) for m in models]
    out["mean4_brier"] = {k: float(np.mean([out["points"][pt][k]["brier"] for pt in points.POINTS])) for k in ids}
    return out


def breakdowns(T: pd.DataFrame, models=MODELS, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """Per breakdown level and point (cells of at least `MIN_CELL` claims): n, B0's Brier and ECE, each model's Brier, ECE and
    difference to B0."""
    out: dict = {}
    for name, col in BREAKDOWNS.items():
        if col not in T:
            continue
        out[name] = {}
        for level, G in T.groupby(col, sort=True):
            cells = {}
            for pt in points.POINTS:
                s = G[G.point == pt]
                if s.i.nunique() < MIN_CELL:
                    continue
                y, cik, b0 = _arrays(s)
                b0sq = (b0 - y) ** 2
                c = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()), "brier_b0": float(b0sq.mean()),
                     "ece_b0": dynamic.ece(b0, y)}
                for m in models:
                    p = s[f"p_{m}"].to_numpy()
                    br = (p - y) ** 2
                    c[NAMES.get(m, m)] = {"brier": float(br.mean()), "ece": dynamic.ece(p, y),
                                          "d_vs_b0": dynamic.cluster_ci(br - b0sq, cik, n_boot, seed)}
                cells[pt] = c
            out[name][str(level)] = cells
    return out


def pooled_vs_split(T: pd.DataFrame, models=MODELS, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """For each model with pooled predictions: the pooled minus the split Brier at each point and averaged over the four points
    (`cluster_ci_mean`), and the verdict of `RULE`."""
    out: dict = {"rule": RULE}
    for m in models:
        if f"p_{m}_pooled" not in T:
            continue
        r: dict = {}
        parts = []
        for pt in points.POINTS:
            s = T[T.point == pt]
            y, cik, _ = _arrays(s)
            bs, bp = (s[f"p_{m}"].to_numpy() - y) ** 2, (s[f"p_{m}_pooled"].to_numpy() - y) ** 2
            r[pt] = {"n_claims": int(s.i.nunique()), "brier_split": float(bs.mean()), "brier_pooled": float(bp.mean()),
                     "d_pooled_minus_split": dynamic.cluster_ci(bp - bs, cik, n_boot, seed)}
            parts.append((bp - bs, cik))
        d4 = cluster_ci_mean(parts, n_boot, seed)
        r["mean4"] = {"brier_split": float(np.mean([r[pt]["brier_split"] for pt in points.POINTS])),
                      "brier_pooled": float(np.mean([r[pt]["brier_pooled"] for pt in points.POINTS])), "d_pooled_minus_split": d4}
        r["verdict"] = "pooled" if d4[0] < 0 and d4[2] < 0 else "split"
        out[NAMES.get(m, m)] = r
    return out


def add_b1(T: pd.DataFrame, path: str, keep_withdrawn: bool = False) -> tuple[pd.DataFrame, dict]:
    """B1, group A's frozen candidate at t0 (a per-claim table: proposition_id, fold, fulfilled, withdrawn, p_fulfilled), as `p_B1` on
    the t0 rows of the claims both pipelines have. Its withdrawn claims are left out unless `keep_withdrawn` (group B runs that keep
    them as not fulfilled). Stops if a shared claim's outcome or fold differs."""
    B = pd.read_parquet(path, columns=["proposition_id", "fold", "fulfilled", "withdrawn", "p_fulfilled"])
    n_all, n_wd = len(B), int(B.withdrawn.astype(bool).sum())
    if not keep_withdrawn:
        B = B[~B.withdrawn.astype(bool)]
    t0 = (T.point == "t0").to_numpy()
    m = T.loc[t0, ["proposition_id", "fold", "fulfilled"]].merge(B, on="proposition_id", how="left", suffixes=("", "_b1"),
                                                                 validate="1:1")
    both = m.p_fulfilled.notna().to_numpy()
    if not ((m.fulfilled[both].astype(bool).to_numpy() == m.fulfilled_b1[both].astype(bool).to_numpy()).all()
            and (m.fold[both].to_numpy() == m.fold_b1[both].to_numpy()).all()):
        raise AssertionError("B1: a shared claim's outcome or fold differs from group B's")
    T = T.copy()
    T["p_B1"] = np.nan
    T.loc[T.index[t0], "p_B1"] = m.p_fulfilled.to_numpy()
    cover = {"b1_claims": int(n_all), "b1_withdrawn": n_wd, "b1_withdrawn_left_out": 0 if keep_withdrawn else n_wd,
             "b1_claims_kept": int(len(B)), "b2_t0_claims": int(t0.sum()),
             "shared": int(both.sum()), "b1_only": int(len(B) - both.sum()), "b2_only": int(t0.sum() - both.sum())}
    return T, cover


def b1_t0(T: pd.DataFrame, models=MODELS, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """At t0, on the claims B1 and B2 share: B0's and B1's scores, B1 minus B0, and each model minus B0 and minus B1."""
    s = T[(T.point == "t0") & T.p_B1.notna()]
    y, cik, b0 = _arrays(s)
    p1 = s.p_B1.to_numpy()
    b0sq, b1sq = (b0 - y) ** 2, (p1 - y) ** 2
    r = {"n_claims": int(len(s)), "n_companies": int(s.cik.nunique()), "fulfilled_rate": float(y.mean()), "B0": scores(b0, y),
         "B1": {**scores(p1, y), "d_vs_b0": dynamic.cluster_ci(b1sq - b0sq, cik, n_boot, seed)}}
    for m in models:
        br = (s[f"p_{m}"].to_numpy() - y) ** 2
        r[NAMES.get(m, m)] = {"brier": float(br.mean()), "d_vs_b0": dynamic.cluster_ci(br - b0sq, cik, n_boot, seed),
                              "d_vs_b1": dynamic.cluster_ci(br - b1sq, cik, n_boot, seed)}
    return r


def counts(T: pd.DataFrame) -> dict:
    t0 = T[T.point == "t0"]
    wd = T.withdrawn.astype(bool) if "withdrawn" in T else pd.Series(False, index=T.index)
    return {"rows": int(len(T)), "claims": int(T.i.nunique()), "companies": int(T.cik.nunique()),
            "claims_by_point": {pt: int((T.point == pt).sum()) for pt in points.POINTS},
            "withdrawn_by_point": {pt: int(((T.point == pt) & wd).sum()) for pt in points.POINTS},
            "withdrawn_by_test_year_t0": {int(k): int(v) for k, v in t0[wd[t0.index]].fold.value_counts().sort_index().items()},
            "claims_by_test_year": {int(k): int(v) for k, v in t0.fold.value_counts().sort_index().items()},
            **{f"claims_by_{c}": {str(k): int(v) for k, v in t0[c].value_counts().sort_index().items()}
               for c in ("quantity", "claim_kind", "company_group") if c in t0},
            "fulfilled_rate_t0": float(t0.fulfilled.astype(int).mean())}


def check_withdrawn(runs: list[str], handling: str) -> None:
    """Every run's recorded withdrawn handling must be `handling` (a run without the field predates it: `drop`)."""
    for r in runs:
        info = json.loads((Path(r) / "run.json").read_text())
        got = info.get("config", {}).get("withdrawn", "drop")
        if got != handling:
            raise AssertionError(f"{r}: withdrawn handling {got!r}, expected {handling!r}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.groupb")
    ap.add_argument("--points-runs", nargs="+", required=True, help="split `points` runs of B2 and B2p (seed 20261104)")
    ap.add_argument("--m411-run", required=True, help="a `dynamic` run on the same label run (B0: the fold's base rate)")
    ap.add_argument("--labels", required=True, help="the label store (company group; development split only)")
    ap.add_argument("--seed-runs", nargs="*", default=[], help="MODEL=DIR pairs: B2 and B2p with each seed of the seed check")
    ap.add_argument("--pooled-runs", nargs="*", default=[], help="`points --context pooled` runs (seed 20261104)")
    ap.add_argument("--b1", help="B1: group A's frozen candidate, per-claim t0 predictions (rolling folds)")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--withdrawn", choices=("drop", "not_fulfilled"), default="drop",
                    help="the runs' withdrawn handling (checked against their run.json; drop: the runs of 2026-11-20)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    t, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before, git0 = predictor.heldout_log_lines(), predictor.git_state()
    check_withdrawn([a.m411_run] + a.points_runs + a.pooled_runs + [x.split("=", 1)[1] for x in a.seed_runs], a.withdrawn)
    T = load(a.points_runs, a.m411_run, a.pooled_runs)
    T["company_group"] = T.proposition_id.map(company_groups(a.labels))
    if T.company_group.isna().any():
        raise AssertionError("a claim has no company group")
    M = evaluate(T, n_boot=a.bootstrap)
    M["breakdowns"] = breakdowns(T, n_boot=a.bootstrap)
    seeds: dict = {}
    for m, d in (x.split("=", 1) for x in a.seed_runs):
        seeds.setdefault(freeze.SERVED.get(m, m), []).append(d)
    M["seed_check"] = {NAMES.get(m, m): b2select.seed_check(T, m, ds, a.bootstrap) for m, ds in seeds.items()}
    if a.pooled_runs:
        M["pooled_vs_split"] = pooled_vs_split(T, n_boot=a.bootstrap)
    if a.b1:
        T, cover = add_b1(T, a.b1, keep_withdrawn=a.withdrawn == "not_fulfilled")
        M["b1_t0"] = {"coverage": cover, **b1_t0(T, n_boot=a.bootstrap)}
    M["counts"] = counts(T)
    (out / "metrics.json").write_text(json.dumps(M, indent=2))
    files = [Path(d) / "points_predictions.parquet" for d in a.points_runs + a.pooled_runs] + [Path(a.m411_run) / "rolling_dynamic.parquet"]
    files += [Path(x.split("=", 1)[1]) / "points_predictions.parquet" for x in a.seed_runs]
    info = {"stage": "M4-01 group B (development only)", "rows": int(len(T)), "claims": int(T.i.nunique()),
            "inputs_sha256": {"labels": predictor.sha256(a.labels), **({"b1": predictor.sha256(a.b1)} if a.b1 else {}),
                              **{str(p): predictor.sha256(p) for p in dict.fromkeys(files)}},
            "b1_file": a.b1, "withdrawn": a.withdrawn,
            "bootstrap": a.bootstrap, "bootstrap_seed": predictor.models.SEED, **git0,
            "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()}, "seconds": round(time.time() - t, 1)}
    if info["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str))
    print(json.dumps({"mean4_brier": M["mean4_brier"], **({"pooled_vs_split": {k: v["verdict"] for k, v in M["pooled_vs_split"].items()
                      if isinstance(v, dict)}} if a.pooled_runs else {})}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
