"""Pooled view of the M4-02 held-out test and the MS5 prospective set (M5-05.3; docs/experiments/ms5-final-protocol.md section 5).

Reads only the committed prediction tables of the two runs (A0 `claims.parquet`, B2 `snapshots.parquet`), never a label run. Before it
pools, it recomputes each part alone with the frozen scorers' own functions (`src.eval.scoring.cell`, `src.predict.groupb.evaluate`) and
stops unless every recomputed number equals the part's committed run record (B2's unrounded floats to a relative 1e-9). The pooled numbers are labelled "pooled" and never replace
either part. A0's pinball loss is not pooled: the claims table keeps 3 of the 19 quantiles.

    PYTHONPATH=. uv run --project src/eval python scripts/pool_heldout.py \
        --out docs/evidence/ms5/pooled/pooled.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from src.eval import scoring
from src.predict import groupb

REPO = Path(__file__).resolve().parents[1]
PARTS = {"m4_02": "docs/evidence/ms4/heldout", "ms5_prospective": "docs/evidence/ms5/prospective"}
A0_PAIRS = [("candidate", "b3", "mae"), ("candidate", "b4", "mae"), ("candidate", "b2", "brier")]


def a0_frame(c: pd.DataFrame) -> pd.DataFrame:
    """The per-claim frame of `src.eval.candidates.score` rebuilt from a committed A0 claims table (every column but pinball)."""
    ip = c.inclusion_prob.astype(float)
    y = c.target.to_numpy(float)
    d = pd.DataFrame({
        "cik": c.cik.to_numpy(), "quantity": c.quantity.to_numpy(), "year": pd.to_datetime(c.t0_date).dt.year.to_numpy(),
        "company_group": c.company_group.astype(str).to_numpy(),
        "w": np.where((c.company_group == "added_300") & (ip > 0), 1.0 / ip.where(ip > 0, 1.0), 1.0),
        "f": (c.verdict == "fulfilled").to_numpy(float), "withdrawn": (c.verdict == "withdrawn").to_numpy(bool),
        "value_ok": c.value_ok.to_numpy(bool)})
    q10, q50, q90 = (c[f"candidate_q{k}"].to_numpy(float) for k in (10, 50, 90))
    d["candidate.ae"], d["candidate.se"] = np.abs(y - q50), (y - q50) ** 2
    d["candidate.cov"], d["candidate.width"] = ((y >= q10) & (y <= q90)).astype(float), q90 - q10
    d["candidate.p"] = c.candidate_p.to_numpy(float)
    d["b1.p"], d["b2.p"] = 1.0, c.b2_p.to_numpy(float)
    d["b3.ae"], d["b3.se"] = np.abs(y), y ** 2                      # B3 predicts the guidance midpoint: 0 on the target scale
    b4 = c.b4_pred.to_numpy(float)
    d["b4.ae"], d["b4.se"] = np.abs(y - b4), (y - b4) ** 2
    return d


def b2_table(path: Path) -> pd.DataFrame:
    T = pd.read_parquet(path)
    T["point"] = T.point.astype(str)
    T["i"] = T.proposition_id                                       # groupb counts claims by `i`
    return T


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _check_a0(name: str, d: pd.DataFrame, run: dict) -> int:
    got, ref = scoring.cell(d, A0_PAIRS), run["metrics"]["main"]["pooled"]
    keys = [k for k in got if k in ref and k != "weighted"]
    bad = [k for k in keys if got[k] != ref[k]]
    if bad or set(ref) - set(got) - {"candidate.pinball"}:
        raise SystemExit(f"{name} A0: the claims table does not reproduce the run record: {bad or sorted(set(ref) - set(got))}")
    return len(keys)


REL_TOL = 1e-9   # the B2 run record keeps unrounded floats; another platform's summation may differ in the last digits


def close(a, b) -> bool:
    """Equal, floats to within REL_TOL, recursively through lists and dicts."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(a, b, rel_tol=REL_TOL, abs_tol=1e-12)
    return a == b


def _check_b2(name: str, T: pd.DataFrame, run: dict) -> int:
    got, ref, n = groupb.evaluate(T), run["metrics"]["points"], 0
    for pt, r in ref.items():
        g = got["points"][pt]
        for k in ("n_claims", "n_companies", "fulfilled_rate"):
            n += 1
            if not close(g[k], r[k]):
                raise SystemExit(f"{name} B2 {pt}: {k} {g[k]} != {r[k]}")
        for m in ("B0", "B2", "B2p"):
            n += 1
            if not close(g[m]["brier"], r[m]["brier"]) or (m != "B0" and not close(g[m]["d_vs_b0"], r[m]["d_vs_b0"])):
                raise SystemExit(f"{name} B2 {pt}: {m} differs from the run record: {g[m]['brier']!r} vs {r[m]['brier']!r}")
    return n


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    sources, checks, a0, b2 = {}, {}, [], []
    for name, base in PARTS.items():
        for cand, table in (("a0", "claims.parquet"), ("b2", "snapshots.parquet")):
            p = REPO / base / cand / table
            sources[f"{name}/{cand}"] = {"table": str(p.relative_to(REPO)), "sha256": _sha(p),
                                         "run_record": f"{base}/{cand}/run.json", "run_sha256": _sha(REPO / base / cand / "run.json")}
        run_a0 = json.loads((REPO / base / "a0/run.json").read_text())
        run_b2 = json.loads((REPO / base / "b2/run.json").read_text())
        d = a0_frame(pd.read_parquet(REPO / base / "a0/claims.parquet"))
        T = b2_table(REPO / base / "b2/snapshots.parquet")
        checks[name] = {"a0_numbers_equal": _check_a0(name, d, run_a0), "b2_numbers_equal": _check_b2(name, T, run_b2)}
        a0.append(d.assign(part=name))
        b2.append(T.assign(part=name))
    A, B = pd.concat(a0, ignore_index=True), pd.concat(b2, ignore_index=True)
    ids = [set(x.i) for x in b2]
    if len(ids[0] & ids[1]):
        raise SystemExit("the two parts share claims; the pooled view needs disjoint sets")
    out = {
        "what": "POOLED: M4-02 held-out test + MS5 prospective set (disjoint claims); shown next to its two parts, never instead of them",
        "code_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip(),
        "sources": sources,
        "reproduced": checks,
        "settings": {"bootstrap_draws": scoring.N_BOOT, "seed": scoring.SEED, "min_cell": scoring.MIN_CELL, "cluster": "cik",
                     "not_pooled": ["A0 pinball (the claims table keeps q10, q50, q90 only)"]},
        "a0": {"pooled": scoring.cell(A, A0_PAIRS), "parts_n": {k: int((A.part == k).sum()) for k in PARTS}},
        "b2": {**groupb.evaluate(B), "parts_n": {k: {pt: int(B[(B.part == k) & (B.point == pt)].i.nunique()) for pt in ("t0", "90", "30", "7")}
                                                  for k in PARTS}},
    }
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1, default=float) + "\n")
    print(json.dumps({"reproduced": checks, "a0_n": out["a0"]["pooled"]["n"]}, indent=1))


if __name__ == "__main__":
    main()
