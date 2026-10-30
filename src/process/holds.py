"""ADR-0017 D2: the companies a run holds leave the run at the end of stage D, before coverage, seed and manifest are written.

Held are the companies the audit run held (gate A4.companies_held_by_audit; their raw objects never entered the run) and the companies a
`process` gate held. Their rows leave every published table, their text files are deleted, and their raw objects are listed in
rejects.csv with the reason `held_by_process:<gates>`, so every raw object stays explained. qc/held_companies.csv lists each held
company with the gates and what failed; the qc evidence files keep their rows, since they show why the company was held.
"""
from __future__ import annotations

import csv

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .common import RunDir, write_arrow
from .filings import load_universe
from .gates import Gates
from .manifest import PUBLISHED_TABLES

FIELDS = ["cik", "ticker_2015", "universe_source", "held_by", "gates", "what_failed"]


def held_rows(gates: Gates, dim: pd.DataFrame, audit_ciks: set[str]) -> list[dict]:
    """One row per held company (sorted by CIK). A company the audit held is not in dim_company: its labels come from the universe lists."""
    uni = load_universe()
    tick = {c: u["ticker_2015"] for c, u in uni.items()} | dict(zip(dim.cik, dim.ticker_2015))
    src = {c: u["universe_source"] for c, u in uni.items()} | dict(zip(dim.cik, dim.universe_source))
    what: dict[str, list[str]] = {}
    for i in sorted(gates.items, key=lambda i: i["gate"]):
        for cik, w in (i.get("held") or {}).items():
            if not i["ok"]:
                what.setdefault(cik, []).append(f"{i['gate']}: {w}")
    return [{"cik": cik, "ticker_2015": tick.get(cik), "universe_source": src.get(cik), "held_by": "audit" if cik in audit_ciks else "process",
             "gates": "+".join(g), "what_failed": " | ".join(what.get(cik, []))} for cik, g in gates.held().items()]


def remove(run: RunDir, gates: Gates, audit_ciks: set[str], log=print) -> list[dict]:
    """Drop the held companies from the published tables and text files; write qc/held_companies.csv. Returns its rows."""
    dim = pd.read_parquet(run.table("dim_company"))
    rows = held_rows(gates, dim, audit_ciks)
    held = {r["cik"] for r in rows}
    with open(run.qc / "held_companies.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    if not held:
        return rows
    f = pd.read_parquet(run.table("filings"), columns=["cik", "accession", "raw_object", "text_path"])
    gone = f[f.cik.isin(held)]
    for p in gone.text_path.dropna():
        (run.root / p).unlink(missing_ok=True)
    by_gate = {r["cik"]: r["gates"] for r in rows}
    with open(run.root / "rejects.csv", newline="") as fh:
        rej = list(csv.DictReader(fh))
    rej += [{"object": r.raw_object, "cik": r.cik, "accession": r.accession, "reason": f"held_by_process:{by_gate[r.cik]}"}
            for r in gone.itertuples()]
    with open(run.root / "rejects.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["object", "cik", "accession", "reason"])
        w.writeheader()
        w.writerows(sorted(rej, key=lambda r: r["object"]))
    for name in PUBLISHED_TABLES:
        t = pq.read_table(run.table(name))
        keep = pc.invert(pc.is_in(t["cik"], value_set=pa.array(sorted(held), type=t.schema.field("cik").type)))
        write_arrow(t.filter(keep), run.table(name))
    log(f"held {len(held)} companies: {sorted(held)}; {len(gone)} filings and their text files removed from the published run")
    return rows
