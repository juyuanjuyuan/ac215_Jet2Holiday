"""Stage A orchestration: clean -> filings / dim_company / rejects."""
from __future__ import annotations

import csv
import json

from . import clean, filings
from .common import INVENTORY, RunDir, jdump, write_parquet
from .gates import Gates


def load_inventory() -> list[dict]:
    return [json.loads(line) for line in open(INVENTORY)]


def stage_clean(run: RunDir, gates: Gates, workers: int = 10) -> None:
    inv = load_inventory()
    ok, rejects = clean.run_clean(run, inv, workers)
    df, dim, evidence = filings.build(ok, inv, gates)
    write_parquet(df, run.table("filings"))
    write_parquet(dim, run.table("dim_company"))
    with open(run.root / "rejects.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["object", "cik", "accession", "reason"])
        w.writeheader()
        w.writerows(sorted(rejects, key=lambda r: r["object"]))
    jdump({"universe": filings.universe_facts(), **evidence}, run.work / "clean_evidence.json")
    print(f"filings={len(df)} dim_company={len(dim)} rejects={len(rejects)}")
    print(json.dumps(evidence["t0_minus_filing_date_days"]))
    gates.raise_if_failed("A3")
