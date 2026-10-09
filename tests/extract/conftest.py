"""Offline fixtures for src/extract: 20 real seed sentences (public SEC text, no labels) and a temporary mini processed run."""
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

FIXTURE = Path(__file__).parent / "fixtures" / "seed_rows_20.jsonl"


@pytest.fixture
def seed_rows():
    with open(FIXTURE, encoding="utf-8") as f:
        return [json.loads(l) for l in f]


@pytest.fixture
def mini_run(tmp_path, seed_rows):
    """A processed/<run_id>/ look-alike holding only the fixture sentences, the seed file and seed_strata.json."""
    from src.extract.data import FEATURE_COLUMNS

    run = tmp_path / "proc_20261002_r2"
    (run / "qc").mkdir(parents=True)
    (run / "annotations" / "seed_v0").mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([{c: r[c] for c in FEATURE_COLUMNS} for r in seed_rows]), run / "sentences.parquet")
    (run / "manifest.json").write_text(json.dumps({"run_id": "proc_20261002_r2"}))
    strata = {}
    for r in seed_rows:
        s = r["sampling"]
        k = f"{s['form']}|{s['section']}|{s['in_scope_metric']}|{s['pre_tier']}"
        strata.setdefault(k, {"available": 0, "quota": 0})
        strata[k]["available"] += 10
        strata[k]["quota"] += 1
    (run / "qc" / "seed_strata.json").write_text(json.dumps({"strata": strata}))
    keep = ("sent_id", "cik", "accession", "form", "section", "t0_date", "block_type", "char_start", "char_end", "text",
            "sampling", "annotation", "prev_sentence", "next_sentence")
    (run / "annotations" / "seed_v0" / "seed_candidates.jsonl").write_text(
        "".join(json.dumps({k: r[k] for k in keep}) + "\n" for r in seed_rows))
    return run
