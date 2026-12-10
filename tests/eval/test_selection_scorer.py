"""M5-05.4: the selection-correction scorer of src/eval/selection_scorer.py (kind `selection_tables`). Offline: synthetic label rows,
no real label store, no held-out row of the project."""
import datetime as dt

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.eval import heldout as H
from src.eval import selection_scorer as S

CUTOFF = "2026-12-07"


def rows(n: int = 900, seed: int = 3) -> pd.DataFrame:
    """Held-out-like label rows: revenue, GAAP, tiers 1-3, issued 2025-2026, with scored, unverifiable, data-missing and outside rows."""
    rng = np.random.default_rng(seed)
    tier = rng.choice([1, 2, 3], size=n)
    kind = rng.choice(["scored", "unverifiable", "missing", "outside"], size=n, p=[0.6, 0.25, 0.05, 0.10])
    fulfilled = rng.random(n) < 0.8
    verdict = np.where(kind == "scored", np.where(fulfilled, "fulfilled", "not_fulfilled"), "indeterminate")
    reason = np.select([kind == "unverifiable", kind == "missing", kind == "outside"],
                       ["no_direction", "fact_missing", "not_yet_reported"], None)
    t0 = pd.to_datetime("2025-01-02") + pd.to_timedelta(rng.integers(0, 500, size=n), unit="D")   # outcomes before the cut-off
    resolved = pd.Series(t0 + pd.to_timedelta(120, unit="D")).where(kind == "scored")
    return pd.DataFrame({
        "proposition_id": [f"p{i}" for i in range(n)], "cik": rng.integers(0, 60, size=n).astype(str), "t0_date": t0.date,
        "doc_type": rng.choice(["8-K", "10-Q"], size=n), "section": rng.choice(["press_release", "mdna"], size=n),
        "metric_family": "revenue", "metric_basis": "GAAP", "extractor_tier": tier, "quarters_ahead": rng.integers(0, 4, size=n),
        "dir_verdict": verdict, "dir_verdict_source": np.where(kind == "scored", "xbrl", None), "dir_reason": reason,
        "dir_resolved_at": resolved, "quantity": "level",
    })


def ctx(protocol=None, settings=None, labels=None) -> H.Context:
    P = {"outcome_cutoff": CUTOFF, **(protocol or {})}
    return H.Context(P, "selection", {"kind": "selection_tables", "settings": settings or {"bootstrap_reps": 20, "seed": 1}}, None,
                     labels)


def test_registered_with_the_runner():
    assert "selection_tables" in H.all_scorers()


def test_cut_reads_a_verdict_public_after_the_cutoff_as_not_yet_reported():
    d = rows(50)
    i = d.index[d.dir_verdict.eq("fulfilled")][0]
    d.loc[i, "dir_resolved_at"] = pd.Timestamp("2026-12-08")
    out, n = S.cut(d, CUTOFF)
    assert n == 1
    assert out.loc[i, "dir_verdict"] == "indeterminate" and out.loc[i, "dir_reason"] == "not_yet_reported"
    assert d.loc[i, "dir_verdict"] == "fulfilled"                 # the input is not changed


def test_score_matches_the_population_and_leaves_late_verdicts_out():
    d = rows()
    late = d.index[d.dir_verdict.ne("indeterminate")][:5]
    d.loc[late, "dir_resolved_at"] = pd.Timestamp("2027-01-15")
    res = S.score(d, ctx())
    m = res["metrics"]
    kept = d.drop(index=late)
    in_n = ~(kept.dir_verdict.eq("indeterminate") & kept.dir_reason.isin(S.data.OUTSIDE))
    scored = kept[kept.dir_verdict.isin(["fulfilled", "not_fulfilled"])]
    assert m["recut_after_cutoff"] == 5 and m["rows_read"] == len(d) and m["rows_N"] == int(in_n.sum())
    row = m["summary"][0]
    assert row["scored_n"] == len(scored)
    assert row["naive"] == pytest.approx(scored.dir_verdict.eq("fulfilled").mean())
    assert row["manski_low"] <= row["naive"] <= row["manski_high"]
    assert set(res["tables"]) == {"summary", "ladder", "bounds", "ipw", "by_year", "missing_reasons"}
    assert m["assumptions"]["ipw"].startswith("checkable claims only")
    assert m["bootstrap_reps"] == 20 and m["issue_years"] == [2025, 2026]


def test_preflight_refuses_a_window_and_a_label_file_without_directional_columns(tmp_path):
    good = tmp_path / "good.parquet"
    pq.write_table(pa.Table.from_pandas(rows(10).assign(t0_date=lambda x: pd.to_datetime(x.t0_date))), good)
    assert S.preflight(ctx(labels=good))["record"] == {"bootstrap_reps": 20, "seed": 1, "families": ["revenue"]}
    with pytest.raises(H.Refused, match="outcome_after"):
        S.preflight(ctx({"outcome_after": dt.date(2026, 10, 29)}, labels=good))
    bad = tmp_path / "bad.parquet"
    pq.write_table(pa.Table.from_pandas(rows(10).drop(columns=["dir_reason"])), bad)
    with pytest.raises(H.Refused, match="dir_reason"):
        S.preflight(ctx(labels=bad))


def test_the_protocol_needs_no_artifacts_for_this_kind():
    P = {"frozen_at": "2026-12-10", "code": {"commit": "x", "paths": ["src/eval"]}, "labels": {"label_run_id": "l", "sha256": "s"},
         "outcome_cutoff": CUTOFF, "ledger": "gs://b/", "doc": "d.md", "candidates": {"selection": {"kind": "selection_tables"}}}
    assert H.missing_fields(P) == []
