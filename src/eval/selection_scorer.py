"""M5-05.4 / M4-03.6: the selection-correction tables of `src/selection` on the held-out claims, as a scorer of `src/eval/heldout.py`
(kind `selection_tables`).

The same population and estimates as M4-03 on development claims (`src/selection/README.md`): the naive rate of scored claims next to
the ladder extrapolation, IPW on the checkable claims (two learners) and the bounds, each with its assumption. Here the rows are the
held-out claims (issued from 2025-01-01) that the runner reads once through `split.read_split(..., final_evaluation=True)`. A
directional verdict whose outcome became public after the protocol's `outcome_cutoff` (`dir_resolved_at`) counts as not yet reported,
as on the cut-off date. Descriptive tables only: nothing here selects a model, a feature or a prompt.

    uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms5_selection.yaml --candidate selection \\
        --labels <labels_20261207_r1 labels.parquet> --out docs/evidence/ms5/selection/heldout/
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from src.selection import data
from src.selection import run as selection_run

from . import heldout

COLUMNS = sorted(set(data.COLUMNS) | {"quantity"})


def _settings(ctx: heldout.Context) -> tuple[int, int]:
    s = ctx.candidate.get("settings") or {}
    return int(s.get("bootstrap_reps", 300)), int(s.get("seed", 20261129))


def preflight(ctx: heldout.Context) -> dict:
    """Refuses before the attempt is reserved unless the label file has the directional columns (reads the schema, no row)."""
    import pyarrow.parquet as pq
    have = set(pq.read_schema(ctx.labels).names)
    if miss := sorted(set(data.COLUMNS) - have):
        raise heldout.Refused(f"{ctx.labels} lacks {miss} (directional verdict of ADR-0027, label_store_v4 or later)")
    if ctx.protocol.get("outcome_after") not in (None, ""):
        raise heldout.Refused("selection_tables uses every held-out claim up to outcome_cutoff: the protocol must not set outcome_after")
    reps, seed = _settings(ctx)
    return {"record": {"bootstrap_reps": reps, "seed": seed, "families": list(data.FAMILIES)}}


def cut(rows: pd.DataFrame, outcome_cutoff) -> tuple[pd.DataFrame, int]:
    """A copy where a directional verdict first public after the cut-off reads as not yet reported; and how many rows changed."""
    d = rows.copy()
    late = pd.to_datetime(d["dir_resolved_at"], errors="coerce") > pd.Timestamp(outcome_cutoff)
    d.loc[late, "dir_verdict"] = "indeterminate"
    d.loc[late, "dir_reason"] = "not_yet_reported"
    d.loc[late, "dir_resolved_at"] = pd.NaT
    return d, int(late.sum())


def _clean(v):
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(v) if math.isfinite(v) else str(float(v))
    return v


def _records(t: pd.DataFrame) -> list[dict]:
    return [{k: _clean(v) for k, v in r.items()} for r in t.to_dict("records")]


def score(rows: pd.DataFrame, ctx: heldout.Context) -> dict:
    reps, seed = _settings(ctx)
    d, recut = cut(rows, ctx.protocol["outcome_cutoff"])
    pop = data.population(d)
    if pop.empty:
        raise ValueError("no population rows among the held-out claims")
    summary, tables, diag = selection_run.summarize(pop, reps=reps, seed=seed)
    metrics = {
        "rows_read": int(len(rows)), "rows_N": int(len(pop)), "recut_after_cutoff": recut,
        "issue_years": sorted(int(y) for y in pop["year"].unique()),
        "summary": _records(summary), "by_year": _records(tables["by_year"]),
        "overlap": json.loads(json.dumps(diag, default=float)),
        "assumptions": selection_run.ASSUMPTIONS, "outside_reasons": sorted(data.OUTSIDE),
        "unverifiable_reasons": sorted(data.UNVERIFIABLE), "bootstrap_reps": reps, "seed": seed,
    }
    return {"metrics": metrics, "tables": {"summary": summary, **tables}}


SCORERS = {"selection_tables": heldout.Scorer(columns=COLUMNS, score=score, preflight=preflight)}
