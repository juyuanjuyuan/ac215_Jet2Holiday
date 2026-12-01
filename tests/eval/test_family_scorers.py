"""src/eval/family_scorers.py (M4-15.11): the held-out claim table, the tolerant origin, the metrics and the registration. Offline,
synthetic rows only; no TabPFN, no label store."""
import numpy as np
import pandas as pd
import pytest

from src.eval import family_scorers as fs
from src.eval import heldout
from src.predict import families as fam


def _claims(rows):
    base = {c: None for c in ["accession", "target_label", "quantity", "op", "low", "high", "dir_window", "dir_direction", "ng_target",
                              "measure", "ng_direction"]}
    d = pd.DataFrame([{**base, **r} for r in rows])
    d["t0_date"], d["resolved_at"] = pd.to_datetime(d.t0_date), pd.to_datetime(d.resolved_at)
    d["y"] = d.verdict.map(fam.Y_OF).astype(int)
    return d


def test_heldout_table_dates_cutoff_overlap_and_keys():
    c = _claims([
        # kept, scored
        {"proposition_id": "a", "family": "revenue", "verdict": "fulfilled", "cik": "1", "t0_date": "2025-02-01",
         "resolved_at": "2025-05-01", "accession": "x1", "target_label": "FY2025", "quantity": "level", "op": "between", "low": 1, "high": 2},
        # a later mention of the same key: collapsed into "a"
        {"proposition_id": "b", "family": "revenue", "verdict": "fulfilled", "cik": "1", "t0_date": "2025-03-01",
         "resolved_at": "2025-05-01", "accession": "x2", "target_label": "FY2025", "quantity": "level", "op": "between", "low": 1, "high": 2},
        # outcome after the cut-off: prospective
        {"proposition_id": "c", "family": "capex", "verdict": "not_fulfilled", "cik": "2", "t0_date": "2026-01-05",
         "resolved_at": "2026-11-15", "accession": "x3", "target_label": "FY2026", "quantity": "capex_level_usd", "op": "<=", "low": 0, "high": 5},
        # issued before the held-out start: dropped
        {"proposition_id": "d", "family": "capex", "verdict": "fulfilled", "cik": "2", "t0_date": "2024-12-30",
         "resolved_at": "2025-03-01", "accession": "x4", "target_label": "FY2024", "quantity": "capex_level_usd", "op": "<=", "low": 0, "high": 5},
        # outcome not after t0: dropped
        {"proposition_id": "e", "family": "non_numeric", "verdict": "fulfilled", "cik": "3", "t0_date": "2025-04-01",
         "resolved_at": "2025-04-01"},
        # in two families: kept in the first of FAMILIES (revenue before directional)
        {"proposition_id": "f", "family": "directional", "verdict": "fulfilled", "cik": "4", "t0_date": "2025-06-01",
         "resolved_at": "2025-09-01", "dir_window": "Q3", "quantity": "yoy_pct", "dir_direction": "up"},
        {"proposition_id": "f", "family": "revenue", "verdict": "fulfilled", "cik": "4", "t0_date": "2025-06-01",
         "resolved_at": "2025-09-01", "accession": "x6", "target_label": "Q3-2025", "quantity": "yoy_pct", "op": ">=", "low": 3, "high": None},
        # a non-numeric claim (its key is the proposition): kept
        {"proposition_id": "g", "family": "non_numeric", "verdict": "fulfilled", "cik": "5", "t0_date": "2025-07-01",
         "resolved_at": "2025-10-01"},
    ])
    T, cnt = fs.heldout_table(c, "2026-10-29")
    assert list(T.proposition_id) == ["a", "f", "g", "c"]
    assert dict(zip(T.proposition_id, T.eval_group)) == {"a": "scored", "f": "scored", "g": "scored", "c": "after_cutoff"}
    assert T.loc[T.proposition_id == "f", "family"].item() == "revenue"
    assert cnt["dropped_no_outcome_after_t0"]["capex"] == 1 and cnt["dropped_no_outcome_after_t0"]["non_numeric"] == 1
    assert cnt["propositions_in_more_than_one_family"] == 1
    assert cnt["mentions_collapsed"] == 1


def test_heldout_table_drops_conflicting_keys():
    row = {"family": "revenue", "cik": "1", "t0_date": "2025-02-01", "resolved_at": "2025-05-01", "target_label": "FY2025",
           "quantity": "level", "op": "between", "low": 1, "high": 2}
    c = _claims([{**row, "proposition_id": "a", "verdict": "fulfilled", "accession": "x1"},
                 {**row, "proposition_id": "b", "verdict": "not_fulfilled", "accession": "x2"}])
    T, cnt = fs.heldout_table(c, "2026-10-29")
    assert T.empty and cnt["conflicting_keys"]["revenue"] == 1


def test_origin_tolerant_counts_instead_of_stopping():
    runs = {"nongaap_full": ["ng1"], "nongaap_direction": ["ngd1"], "non_numeric": ["nn1"]}
    lab = pd.DataFrame({"source_run": [None, "nn1", "zzz", "nn1"], "verdict_source": ["xbrl", "web", "web", "xbrl"],
                        "verdict": ["fulfilled"] * 4})
    o = fs.origin_tolerant(lab, runs)
    assert list(o) == ["xbrl", "non_numeric", "unmapped", "unmapped"]
    with pytest.raises(SystemExit):                     # the development function stops on the same rows
        fam.origin(lab, runs)


def test_block_and_metrics():
    rng = np.random.default_rng(0)
    n = 200
    y = rng.integers(0, 2, n)
    D = pd.DataFrame({"proposition_id": [f"p{i}" for i in range(n)], "cik": [str(i % 20) for i in range(n)],
                      "family": np.where(np.arange(n) % 2 == 0, "revenue", "capex"), "y": y,
                      "p_fulfilled": np.clip(y * 0.6 + 0.2, 0, 1), "base_rate": 0.5,
                      "eval_group": np.where(np.arange(n) < 180, "scored", "after_cutoff"), "fit": "tabpfn35"})
    m = fs.metrics(D, n_boot=50)
    assert m["pooled"]["n"] == 180
    assert m["pooled"]["model"]["brier"] < m["pooled"]["b0"]["brier"]
    lo, hi = m["pooled"]["model_minus_b0 [mean, 95% low, high]"][1:]
    assert hi < 0
    assert m["by_family"]["non_numeric"] == {"n": 0, "companies": 0, "share_fulfilled": None}
    assert m["claims_by_group_and_family"]["after_cutoff"]["revenue"] + m["claims_by_group_and_family"]["after_cutoff"]["capex"] == 20


def test_registered_and_columns():
    s = heldout.all_scorers()["families_bundle"]
    assert s.columns is None and s.preflight is fs.prepare


def test_evidence_files_must_name_every_table():
    ctx = heldout.Context({}, "u", {"inputs": {"evidence": {"nongaap_full": ["a"]}}}, None, None)
    with pytest.raises(heldout.Refused):
        fs.evidence_files(ctx)
