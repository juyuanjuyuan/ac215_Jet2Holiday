"""Build the extraction reproduction input data/extraction/repro_cache/ (2026-11-12) from a local copy of proc_20261002_r2's extraction
cache (ingest_outputs/extract_cache/proc_20261002_r2: sentences, filings, dim_company).

It keeps the rows of (a) the 13 filings the frozen few-shot examples are cut from (src/extract/config/extraction.yaml examples.ids;
the runner rebuilds every example from processed text and checks its sha256) and (b) the reproduction targets: the first TARGETS in-scope
filings of the committed sample (data/sample/processed), by t0. Their ext_doc_v1 records are in data/sample/extractions/, so a container
run can be compared with them. The shard list data/extraction/shards_repro.json holds the targets only, so `run --pilot` never extracts
an example's own filing.

    uv run --project src/extract python scripts/extract_repro_cache.py [--source ingest_outputs/extract_cache/proc_20261002_r2]
"""
import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data/extraction/repro_cache"
SHARDS = ROOT / "data/extraction/shards_repro.json"
TARGETS = 3


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="ingest_outputs/extract_cache/proc_20261002_r2")
    src = ROOT / ap.parse_args().source
    cfg = yaml.safe_load((ROOT / "src/extract/config/extraction.yaml").read_text())
    ex = {json.loads(l)["example_id"]: json.loads(l) for l in (ROOT / cfg["examples"]["file"]).read_text().splitlines()}
    ex_accs = sorted({ex[i]["accession"] for i in cfg["examples"]["ids"]})
    sample = pd.read_parquet(ROOT / "data/sample/processed/filings.parquet")
    sample = sample[sample.in_scope & sample.fiscal_year.notna()].sort_values(["t0_date", "accession"], kind="mergesort")
    targets = list(sample.accession[:TARGETS])
    keep = sorted(set(ex_accs) | set(targets))
    OUT.mkdir(parents=True, exist_ok=True)
    filings = pq.read_table(src / "filings.parquet", filters=[("accession", "in", keep)]).to_pandas()
    filings.to_parquet(OUT / "filings.parquet", index=False)
    pq.read_table(src / "sentences.parquet", filters=[("accession", "in", keep)]).to_pandas().to_parquet(OUT / "sentences.parquet", index=False)
    pq.read_table(src / "dim_company.parquet", filters=[("cik", "in", sorted(set(filings.cik)))]).to_pandas() \
        .to_parquet(OUT / "dim_company.parquet", index=False)
    meta = filings.set_index("accession")
    manifest = {"source": str(src.relative_to(ROOT)), "source_manifest_sha256": sha(src / "manifest.json") if (src / "manifest.json").exists() else None,
                "source_sha256": {n: sha(src / n) for n in ("sentences.parquet", "filings.parquet", "dim_company.parquet")},
                "example_filings": ex_accs, "targets": targets, "files": {n: sha(OUT / n) for n in ("sentences.parquet", "filings.parquet", "dim_company.parquet")}}
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    shards = {"processed_run": cfg["processed_run"], "seed": None, "n": 1, "filings": len(targets),
              "rule": "reproduction targets: the first in-scope filings of data/sample/processed by t0 (scripts/extract_repro_cache.py)",
              "counts": {"1": meta.loc[targets, "form"].value_counts().to_dict()}, "shards": {"1": targets}}
    SHARDS.write_text(json.dumps(shards, indent=1) + "\n")
    lists = SHARDS.with_suffix("")
    lists.mkdir(exist_ok=True)
    rows = ["accession,ticker,form,t0_date,filing_reports"]
    dim = pd.read_parquet(OUT / "dim_company.parquet").set_index("cik")
    for a in targets:
        r = meta.loc[a]
        q = f"Q{int(r.fiscal_quarter)}" if r.form != "10-K" and pd.notna(r.fiscal_quarter) else ""
        rows.append(f"{a},{dim.loc[r.cik, 'ticker_2015']},{r.form},{r.t0_date},FY{int(r.fiscal_year)}{q}")
    (lists / "shard_1.csv").write_text("\n".join(rows) + "\n")
    print(f"{len(keep)} filings ({len(ex_accs)} example filings, targets {targets}) -> {OUT}; shard list -> {SHARDS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
