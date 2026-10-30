"""CLI:  python -m src.process.run --stage {clean,text,xbrl,qc,all} --run-id <id>   (from the repo root)

Stages (each reads what the previous ones left in ingest_outputs/processed_local/<run-id>/):
  clean  A  raw -> cleaned text, filings.parquet, dim_company.parquet, rejects.csv
  text   B  sentences.parquet (+ seed_candidates.jsonl)
  xbrl   C  fin_periods.parquet, filing_context.parquet (+ gm_resolvable back-filled into dim_company)
  qc     D  automated QC gates, coverage_report.md, known_gaps.csv, manifest.json
  all       the four above in order; stops at the first stage with a failed gate
Upload to gs://claimledger/processed/<run-id>/ is a separate, explicit step:  --stage upload
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from . import common
from .gates import Gates


def _n_companies(run: common.RunDir, gates: Gates) -> int | None:
    """Companies of the run, for the limit on holds (ADR-0017 D2): dim_company plus the companies the audit run held."""
    p = run.table("dim_company")
    if not p.exists():
        return None
    import pandas as pd

    return len(set(pd.read_parquet(p, columns=["cik"]).cik) | set(gates.held())) or None


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m src.process.run")
    ap.add_argument("--stage", required=True, choices=["clean", "text", "xbrl", "qc", "all", "upload"])
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--compare-with", help="qc: run id of an earlier run on the same input; every table and text file must be byte-identical")
    ap.add_argument("--audit-run", help="the src/audit run to read (default: the one passed run whose raw digest equals the inventory's); "
                                        "a named run must match too (ADR-0019)")
    args = ap.parse_args(argv)

    common.need_inputs()
    if args.stage != "upload":
        from . import auditrun
        ar = auditrun.load([json.loads(line) for line in open(common.INVENTORY)], args.audit_run)
        print(f"audit run {ar.run_id} (raw digest {ar.digest[:12]}; tables checked against its manifest)", flush=True)
    run = common.RunDir(args.run_id)
    gates = Gates(run.qc / "gates.json")
    stages = ["clean", "text", "xbrl", "qc"] if args.stage == "all" else [args.stage]
    for st in stages:
        t = time.time()
        print(f"== stage {st} (run {args.run_id})", flush=True)
        if st == "clean":
            from .stage_clean import stage_clean
            stage_clean(run, gates, args.workers)
        elif st == "text":
            from .stage_text import stage_text
            stage_text(run, gates, args.workers)
        elif st == "xbrl":
            from .stage_xbrl import stage_xbrl
            stage_xbrl(run, gates)
        elif st == "qc":
            from .stage_qc import stage_qc
            stage_qc(run, gates, args.workers, args.compare_with)
        elif st == "upload":
            from .upload import stage_upload
            stage_upload(run, gates)
        print(f"== stage {st} done in {time.time()-t:.0f}s", flush=True)
        gates.raise_if_failed(n_companies=_n_companies(run, gates))


if __name__ == "__main__":
    main()
