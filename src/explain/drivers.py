"""Drivers of the dynamic probability (M4-10.3) by occlusion. B2p (`tpfnt_dyn_xg`) is TabPFN, with no built-in attribution and no
tree member. So for each feature group, the group's values are replaced by the context's typical values: the median for numbers, the
most common value for categories, taken over the bundle context of the same issue-year context, evaluation point and claim kind.
The snapshot is then predicted again:

    effect(group) = p(snapshot) - p(snapshot with the group at its typical values)

A positive effect means the group "raises" the probability above a typical claim's; a negative one means it "lowers" it. Groups with
|effect| below `min_effect` are not listed.

The groups follow the model's feature blocks (`src/predict/dynamic.py`, `xguide.py`). The step runs under the predict stage's
environment:

    uv run --project src/predict --group research --frozen python -m src.explain.drivers \
        --bundle <B2p bundle dir> --snapshots <snapshots.parquet from serve.py dynamic --snapshots-out> --out drivers.parquet

`occlude` takes any `predict(S) -> p` function, so the tests run without TabPFN.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

# feature group -> (label shown to the reader, column prefixes or names)
GROUPS: dict[str, tuple[str, tuple[str, ...]]] = {
    "time": ("how much of the target period had passed", ("days_since_t0", "days_to_period_end", "frac_elapsed")),
    "guidance_updates": ("whether the company repeated or changed this guidance since", ("g_",)),
    "reported_so_far": ("what the company had already reported for the period", ("o_",)),
    "peers": ("how peer companies' results came in for the same quarter", ("pq_",)),
    "guidance_context": ("how this guidance compares with the company's other guidance and its history of raises and cuts", ("xg_",)),
    "claim_form": ("the form of the claim (point or range, document type, conditions)", ("quantity", "op", "doc_type", "conditionality")),
}
KEYS = ["year", "point", "target_is_fy"]


# TabPFN's p moves with the size of the predict batch (0.008 measured for 327 vs 2,289 rows on one machine); same bound as
# run.py attach uses against the served p.
MAX_GAP = 0.02


def group_of(col: str) -> str | None:
    for g, (_, cols) in GROUPS.items():
        if any(col == c or (c.endswith("_") and col.startswith(c)) for c in cols):
            return g
    return None


def typical(context: pd.DataFrame, cols: list[str], cats: list[str]) -> pd.DataFrame:
    """Typical values per (context year, point, kind): the median of each number, the most common value of each category."""
    C = context.assign(year=context.context_year)
    rows = []
    for key, g in C.groupby(KEYS, sort=True):
        r = dict(zip(KEYS, key))
        for c in cols:
            if c in cats:
                m = g[c].dropna().mode()
                r[c] = m.iloc[0] if len(m) else np.nan
            else:
                r[c] = pd.to_numeric(g[c], errors="coerce").median()
        rows.append(r)
    return pd.DataFrame(rows)


def occlude(S: pd.DataFrame, predict: Callable[[pd.DataFrame], np.ndarray], fill: pd.DataFrame, cols: list[str],
            min_effect: float = 0.02) -> pd.DataFrame:
    """One row per (snapshot, group) with p, p without the group, the effect and its sign. `fill` holds the typical values per KEYS;
    the single-quarter rows of a full-year context fall back to the context's own key. The snapshots and every occluded copy go
    through one `predict` call: a TabPFN call costs about the same for 300 or 2,000 test rows, since its context dominates."""
    S = S.reset_index(drop=True)
    F = S[KEYS].merge(fill, on=KEYS, how="left")
    copies, groups = [S], []
    for g in GROUPS:
        gc = [c for c in cols if group_of(c) == g and c in S]
        if not gc:
            continue
        T = S.copy()
        for c in gc:
            T[c] = F[c].to_numpy()
        copies.append(T)
        groups.append(g)
    allp = np.asarray(predict(pd.concat(copies, ignore_index=True)), dtype=float).reshape(len(copies), len(S))
    p = allp[0]
    out = []
    for g, q in zip(groups, allp[1:]):
        for i in range(len(S)):
            e = p[i] - q[i]
            out.append({"row": i, "group": g, "label": GROUPS[g][0], "p": p[i], "p_typical": q[i], "effect": e,
                        "sign": "raises" if e > 0 else "lowers", "listed": bool(abs(e) >= min_effect)})
    return pd.DataFrame(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--bundle", required=True, help="the frozen B2p bundle (bundle.json, context.parquet)")
    ap.add_argument("--snapshots", required=True, help="serve.py dynamic --snapshots-out: the served snapshot of each claim")
    ap.add_argument("--out", required=True)
    ap.add_argument("--min-effect", type=float, default=0.02)
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args(argv)
    t = time.time()
    import torch                                            # noqa: PLC0415  (the predict stage's research group)

    from src.predict import dynamic, freeze                 # noqa: PLC0415
    torch.set_num_threads(a.threads)
    frozen = freeze.Frozen.load(a.bundle)
    S = pd.read_parquet(a.snapshots)
    cols = frozen.columns
    fill = typical(frozen.context, cols, list(dynamic.CATS))
    fill = fill.assign(point=fill.point.astype(str), target_is_fy=fill.target_is_fy.astype(bool))
    S = S.assign(point=S.point.astype(str), target_is_fy=S.target_is_fy.astype(bool),
                 year=np.clip(S.year.astype(int).to_numpy(), min(frozen.years), max(frozen.years)))
    R = occlude(S, frozen.predict, fill, cols, a.min_effect)
    R["proposition_id"] = S.proposition_id.to_numpy()[R.row.to_numpy()]
    R["served_p"] = S.p.to_numpy()[R.row.to_numpy()]
    gap = float((R.p - R.served_p).abs().max()) if len(R) else 0.0
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    R.drop(columns="row").to_parquet(out, index=False)
    meta = {"bundle": Path(a.bundle).name, "model": frozen.model, "snapshots": len(S), "rows": len(R),
            "listed": int(R.listed.sum()), "min_effect": a.min_effect, "max_gap_to_served_p": gap, "seconds": round(time.time() - t, 1)}
    out.with_suffix(".json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta))
    if gap > MAX_GAP:                                       # written first, so a failed check keeps the hour of TabPFN work
        raise AssertionError(f"the refitted bundle does not reproduce the served probability (max gap {gap} > {MAX_GAP})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
