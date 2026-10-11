"""Make `src.extract` importable when the tests run from the repository root."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


import json  # noqa: E402

import pytest  # noqa: E402

ANNOTATE_FIXTURE = Path(__file__).parent / "fixtures" / "annotate_seed_rows.jsonl"


@pytest.fixture
def ann_rows():
    """12 public seed sentences that belong to no M2-04 role, with their fiscal context; no labels."""
    return [json.loads(line) for line in ANNOTATE_FIXTURE.read_text().splitlines()]


@pytest.fixture
def ann_cache(tmp_path, ann_rows):
    """A look-alike of ingest_outputs/extract_cache/<run>/ with the seed file, seed_strata.json, filings and dim_company."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    run = tmp_path / "cache" / "proc_test"
    (run / "qc").mkdir(parents=True)
    (run / "annotations" / "seed_v0").mkdir(parents=True)
    seed = [{k: v for k, v in r.items() if not k.startswith("fixture_")} for r in ann_rows]
    (run / "annotations" / "seed_v0" / "seed_candidates.jsonl").write_text("".join(json.dumps(r) + "\n" for r in seed))
    strata = {}
    for r in seed:
        s = r["sampling"]
        k = f"{s['form']}|{s['section']}|{s['in_scope_metric']}|{s['pre_tier']}"
        strata.setdefault(k, {"available": 0, "quota": 0})
        strata[k]["available"] += 7
        strata[k]["quota"] += 1
    (run / "qc" / "seed_strata.json").write_text(json.dumps({"strata": strata}))
    pq.write_table(pa.Table.from_pylist([{"accession": r["accession"], **r["fixture_filing"]} for r in ann_rows]), run / "filings.parquet")
    comp = {r["cik"]: {"cik": r["cik"], **r["fixture_company"]} for r in ann_rows}
    pq.write_table(pa.Table.from_pylist(list(comp.values())), run / "dim_company.parquet")
    return run
