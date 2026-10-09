"""Inputs of the extract stage: a local copy of processed/<run_id>/ (sentences + the annotation seed set).

The local copy lives in ingest_outputs/extract_cache/<run_id>/ (gitignored). Fetch it once with
    gcloud storage cp gs://claimledger/processed/<run_id>/{sentences.parquet,manifest.json} <cache>/<run_id>/
    gcloud storage cp gs://claimledger/processed/<run_id>/qc/seed_strata.json <cache>/<run_id>/qc/
    gcloud storage cp gs://claimledger/annotations/seed_v0/seed_candidates.jsonl <cache>/<run_id>/annotations/seed_v0/
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pyarrow.compute as pc
import pyarrow.parquet as pq

# sentences.parquet columns the baselines read (src/process/README.md, "Sentences")
FEATURE_COLUMNS = ["sent_id", "cik", "accession", "form", "t0_date", "fiscal_year", "fiscal_quarter", "section", "block_type",
                   "char_start", "char_end", "text", "is_candidate_fls", "is_safe_harbor", "fls_cues", "future_time_cue",
                   "metric_candidates", "in_scope_metric", "direction_cue", "numbers", "has_quantified_magnitude",
                   "horizon_cue_text", "horizon_kind", "horizon_quarters_heuristic", "hedge_proxy", "is_conditional_heuristic",
                   "conditional_cues", "pre_tier", "level_guidance_flag"]


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _plain(v):
    """numpy/pyarrow values -> plain Python (lists, dicts, int, float, str, None), so records are JSON-serialisable."""
    if isinstance(v, np.ndarray):
        return [_plain(x) for x in v.tolist()]
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, np.generic):
        return v.item()
    if isinstance(v, float) and v != v:  # NaN
        return None
    return v


def load_sentences(sentences_parquet: Path, sent_ids: list[str]) -> dict[str, dict]:
    """Feature rows for the given sent_ids, read with a pushed-down filter (the full table has 1.67M rows)."""
    t = pq.read_table(sentences_parquet, columns=FEATURE_COLUMNS, filters=pc.field("sent_id").isin(sent_ids))
    rows = {}
    for r in t.to_pylist():
        r = {k: _plain(v) for k, v in r.items()}
        r["t0_date"] = r["t0_date"].isoformat() if hasattr(r["t0_date"], "isoformat") else str(r["t0_date"])
        rows[r["sent_id"]] = r
    return rows


def load_seed(run_dir: Path, seed_file: str) -> list[dict]:
    """The seed sentences joined to their rule features. Order = the seed file's order. A missing join is an error, not a skip."""
    seed = read_jsonl(run_dir / seed_file)
    feats = load_sentences(run_dir / "sentences.parquet", [r["sent_id"] for r in seed])
    missing = [r["sent_id"] for r in seed if r["sent_id"] not in feats]
    if missing:
        raise ValueError(f"{len(missing)} seed sentences not found in sentences.parquet, e.g. {missing[:3]}")
    out = []
    for r in seed:
        f = feats[r["sent_id"]]
        if f["text"] != r["text"]:
            raise ValueError(f"text mismatch for {r['sent_id']}: seed file and sentences.parquet disagree")
        out.append({**f, "sampling": r.get("sampling"), "annotation": r.get("annotation"),
                    "prev_sentence": r.get("prev_sentence"), "next_sentence": r.get("next_sentence")})
    return out
