"""Stage A orchestration: clean -> filings / dim_company / rejects."""
from __future__ import annotations

import csv
import json

from . import auditrun, clean, filings
from .common import INVENTORY, RunDir, jdump, write_parquet
from .gates import Gates


def load_inventory() -> list[dict]:
    return [json.loads(line) for line in open(INVENTORY)]


def split_held_by_audit(inv: list[dict], ar: auditrun.AuditRun) -> tuple[list[dict], list[dict]]:
    """(inventory without the raw/edgar/ objects of the companies the audit run held, their reject rows) (ADR-0017 D2)."""
    keep, rejects = [], []
    for r in inv:
        parts = r["name"].split("/")
        if parts[:2] == ["raw", "edgar"] and len(parts) > 2 and parts[2] in ar.held:
            rejects.append({"object": r["name"], "cik": parts[2], "accession": (r.get("metadata") or {}).get("accession") or parts[3],
                            "reason": f"held_by_audit:{ar.run_id}:{'+'.join(ar.held[parts[2]]['gates'])}"})
        else:
            keep.append(r)
    return keep, rejects


def stage_clean(run: RunDir, gates: Gates, workers: int = 10) -> None:
    inv = load_inventory()
    ar = auditrun.current()
    inv, held_rejects = split_held_by_audit(inv, ar)
    gates.record("A4.companies_held_by_audit", not ar.held, f"no company held by audit run {ar.run_id}", f"{len(ar.held)} held",
                 detail="; ".join(f"{c} {h.get('ticker')} {'+'.join(h['gates'])}" for c, h in ar.held.items()),
                 held={c: f"held by audit run {ar.run_id}: {', '.join(h['gates'])}" for c, h in ar.held.items()})
    ok, rejects = clean.run_clean(run, inv, workers)
    rejects += held_rejects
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
