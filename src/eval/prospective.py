"""M5-04.7: the prospective-set manifest (ADR-0036, D13), as a scorer of `src/eval/heldout.py` (kind `prospective_manifest`).

The prospective set is every held-out claim (issued from 2025-01-01) whose outcome was first reported after the M4-02 data cut-off
(protocol `outcome_after`, 2026-10-29) and on or before the final cut-off (`outcome_cutoff`, 2026-12-04). The manifest is one attempt of
the frozen MS5 protocol (`docs/experiments/ms5-final-protocol.md`): one logged read of the held-out rows through the runner, like
M4-02.2's `manifest`. It writes the rows' identity, dates and group, never a verdict or a realized value, for every metric family
(the window does not depend on the protocol's claim scope), and the counts. `window_ids_sha256` identifies the set: every later
attempt of the protocol records the same hash over its own rows (`heldout.window_record`), so the report can show that each candidate
was evaluated on the frozen set.

    uv run --project src/eval python -m src.eval.heldout run --protocol src/eval/config/ms5_prospective.yaml --candidate manifest \\
        --labels <evaluation labels.parquet> --training-labels <labels_20261123_r2 labels.parquet> --out docs/evidence/ms5/prospective/manifest/
"""
from __future__ import annotations

import pandas as pd

from . import heldout

COLUMNS = ["proposition_id", "cik", "accession", "metric_family", "quantity", "target_label", "company_group", "inclusion_prob",
           "t0_date", "resolved_at", "eval_group"]


def preflight(ctx: heldout.Context) -> dict:
    """Refuses before the attempt is reserved unless the protocol defines the window (no held-out row is read here)."""
    P = ctx.protocol
    if P.get("outcome_after") in (None, ""):
        raise heldout.Refused("a prospective manifest needs `outcome_after` (the earlier protocol's cut-off) in the protocol")
    if pd.Timestamp(P["outcome_after"]) >= pd.Timestamp(P["outcome_cutoff"]):
        raise heldout.Refused("outcome_after must be before outcome_cutoff")
    return {"record": {"outcome_after": str(P["outcome_after"]), "outcome_cutoff": str(P["outcome_cutoff"])}}


def _vc(s: pd.Series) -> dict:
    return {str(k): int(v) for k, v in s.value_counts().sort_index().items()}


def manifest(rows: pd.DataFrame, P: dict) -> tuple[pd.DataFrame, dict]:
    """The window's rows (identity, dates, group; no verdict, no value) and their counts. `rows` carry `eval_group` (heldout.partition)."""
    w = heldout.in_window(rows, P)
    tab = rows.loc[w, [c for c in COLUMNS if c in rows]].copy()
    tab = tab.sort_values(["t0_date", "proposition_id"], kind="mergesort").reset_index(drop=True)
    resolved = pd.to_datetime(rows["resolved_at"], errors="coerce")
    year = pd.to_datetime(tab["t0_date"], errors="coerce").dt.year
    metrics = {
        "rows": int(len(tab)), "propositions": int(tab.proposition_id.nunique()), "companies": int(tab.cik.nunique()),
        "window_ids_sha256": heldout.ids_sha256(tab.proposition_id),
        "outcome_after": str(P["outcome_after"]), "outcome_cutoff": str(P["outcome_cutoff"]),
        "by_metric_family": _vc(tab.metric_family), "by_metric_family_and_quantity": {
            f: _vc(g.quantity) for f, g in tab.groupby("metric_family", sort=True)},
        "by_company_group": _vc(tab.company_group), "by_issue_year": _vc(year),
        "by_eval_group": _vc(tab.eval_group),            # scored = in the protocol's claim scope, out_of_scope = another family
        "outside_window": {"before_window": int((resolved.notna() & (resolved <= pd.Timestamp(P["outcome_after"]))).sum()),
                           "after_cutoff": int((resolved > pd.Timestamp(P["outcome_cutoff"])).sum()),
                           "no_outcome_date": int(resolved.isna().sum())},
    }
    return tab, metrics


def score(rows: pd.DataFrame, ctx: heldout.Context) -> dict:
    tab, metrics = manifest(rows, ctx.protocol)
    return {"metrics": metrics, "tables": {"manifest": tab}}


SCORERS = {"prospective_manifest": heldout.Scorer(columns=["accession", "target_label"], score=score, preflight=preflight)}
