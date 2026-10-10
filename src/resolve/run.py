"""resolve stage SKELETON (M2-01). It resolves nothing: the resolver (verdicts from first-reported XBRL facts) is M2-06.

What it does so far: checks that the sample processed layer is readable, counts rows per table, and writes
<out-dir>/stage_status.json with "implemented": false. That file lets compose chain the stages and lets the
API and the docs say plainly that no verdict exists yet.

    uv run --project src/resolve python -m src.resolve.run --sample-dir data/sample/processed --out-dir out/resolve
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

NOTE = "skeleton (M2-01): no verdict is computed; the resolver is M2-06"


def table_rows(sample_dir: Path) -> dict[str, int]:
    """Row count of every parquet file under sample_dir (read from the file footer, no data loaded)."""
    return {str(p.relative_to(sample_dir)): pq.ParquetFile(p).metadata.num_rows for p in sorted(sample_dir.rglob("*.parquet"))}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sample-dir", default="data/sample/processed", type=Path)
    ap.add_argument("--out-dir", default="out/resolve", type=Path)
    args = ap.parse_args(argv)

    rows = table_rows(args.sample_dir) if args.sample_dir.is_dir() else {}
    if not rows:
        print(f"resolve: no parquet tables under {args.sample_dir} (build the sample with scripts/make_sample.py)", file=sys.stderr)
        return 2
    args.out_dir.mkdir(parents=True, exist_ok=True)
    status = {"stage": "resolve", "implemented": False, "note": NOTE, "tables": rows}
    (args.out_dir / "stage_status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
    print(f"resolve (skeleton): read {len(rows)} table(s), {sum(rows.values())} rows; wrote {args.out_dir / 'stage_status.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
