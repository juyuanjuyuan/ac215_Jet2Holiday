#!/usr/bin/env python3
"""Build the committed sample of the extractions layer (M2-06.5): the records of the sample companies.

Reads local copies of `extractions/ext_doc_v1/shard_<k>/shard_<k>.records.jsonl` (default ingest_outputs/resolve_cache/ext_doc_v1/) and keeps the
records whose CIK is one of the companies in data/sample/SAMPLE.json. Output: data/sample/extractions/ext_doc_v1.records.jsonl (lines copied
unchanged, sorted by proposition_id) and data/sample/extractions/EXTRACTIONS.json (source shard sha256, companies, record count, output sha256).
Deterministic, no timestamps. Nothing is read from or written to the bucket.

    uv run --project src/resolve python scripts/make_sample_extractions.py

After writing, update the `sample` layer hash in data_versions.yaml (`python scripts/data_version_line.py --tree data/sample`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_SRC = REPO / "ingest_outputs" / "resolve_cache" / "ext_doc_v1"
DEFAULT_SAMPLE = REPO / "data" / "sample"
RUN_ID = "ext_doc_v1"


def build(src_dir: Path, sample_dir: Path) -> dict:
    companies = json.loads((sample_dir / "SAMPLE.json").read_text())["companies"]
    ciks = {c["cik"] for c in companies}
    shards = sorted(src_dir.glob("shard_*.records.jsonl"))
    if not shards:
        sys.exit(f"no shard_*.records.jsonl under {src_dir}")
    keep: dict[str, str] = {}
    for p in shards:
        for line in p.read_text().splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r["cik"] in ciks:
                if r["proposition_id"] in keep:
                    sys.exit(f"duplicate proposition_id {r['proposition_id']}")
                keep[r["proposition_id"]] = line
    out_dir = sample_dir / "extractions"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{RUN_ID}.records.jsonl"
    out.write_text("".join(keep[k] + "\n" for k in sorted(keep)))
    info = {
        "source_run": RUN_ID,
        "source_shards": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in shards},
        "companies": companies,
        "records": len(keep),
        "output": out.name,
        "output_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
    }
    (out_dir / "EXTRACTIONS.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n")
    return info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", type=Path, default=DEFAULT_SRC)
    ap.add_argument("--sample-dir", type=Path, default=DEFAULT_SAMPLE)
    args = ap.parse_args(argv)
    info = build(args.src, args.sample_dir)
    print(f"wrote {info['records']} records of {len(info['companies'])} companies to {args.sample_dir / 'extractions'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
