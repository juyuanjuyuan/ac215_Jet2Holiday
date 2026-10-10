#!/usr/bin/env python3
"""Build the committed sample of the processed layer (M2-01.4, decision D3 = B of ADR-0002).

Reads the OWNER'S LOCAL COPY of a processed run (default ingest_outputs/processed_local/proc_20261002_r2/; it is gitignored and not
in the repository) and keeps only the rows of the first N included universe companies by rank (default 5: AAPL, GOOG, MSFT, AMZN, FB).
Nothing is read from or written to the bucket. Output: data/sample/processed/<table>.parquet (same columns as the run) and
data/sample/SAMPLE.json (source run id, manifest sha256, companies, per-table rows and sha256). The output is deterministic: no timestamps.

    uv run --project src/process python scripts/make_sample.py --out /tmp/sample_probe      # measure first, nothing is committed
    uv run --project src/process python scripts/make_sample.py                              # writes data/sample/

After writing, set the `sample` layer in data_versions.yaml (id, status, hash = `python scripts/data_version_line.py --tree data/sample`)
in the same PR (docs/data-versioning.md). Refuses to write more than --max-mb of parquet so that the sample stays committable.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parents[1]
DEFAULT_RUN = REPO / "ingest_outputs" / "processed_local" / "proc_20261002_r2"
DEFAULT_UNIVERSE = REPO / "data" / "universe" / "universe.csv"
DEFAULT_OUT = REPO / "data" / "sample"
TABLES = ("dim_company", "filings", "sentences", "fin_periods", "filing_context")  # the published tables (src/process/upload.py)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def first_companies(universe_csv: Path, n: int) -> list[dict]:
    """The first n INCLUDED companies by rank: [{rank, ticker, cik}]. Keyed by CIK (AGENTS.md section 5)."""
    with universe_csv.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["included"] == "true"]
    rows.sort(key=lambda r: int(r["rank"]))
    return [{"rank": int(r["rank"]), "ticker": r["ticker_2015"], "cik": r["cik"]} for r in rows[:n]]


def filter_table(table: pa.Table, ciks: list[str], name: str) -> pa.Table:
    if "cik" not in table.column_names:
        raise SystemExit(f"make_sample: table {name} has no 'cik' column (columns: {table.column_names}); refusing to guess a join")
    return table.filter(pc.is_in(table["cik"], value_set=pa.array(ciks, type=table.schema.field("cik").type)))


def build(run_dir: Path, universe_csv: Path, out_dir: Path, n: int, max_mb: float) -> dict:
    companies = first_companies(universe_csv, n)
    ciks = [c["cik"] for c in companies]
    manifest = run_dir / "manifest.json"
    if not manifest.is_file():
        raise SystemExit(f"make_sample: {manifest} not found. This script needs the local copy of the processed run "
                         f"(python -m src.process.run, or restore it from the owner's machine); it never reads the bucket.")
    run_id = json.loads(manifest.read_text())["run_id"]

    tables, total = {}, 0
    filtered = {}
    for name in TABLES:
        src = run_dir / f"{name}.parquet"
        if not src.is_file():
            raise SystemExit(f"make_sample: {src} not found")
        filtered[name] = filter_table(pq.read_table(src), ciks, name)
        if filtered[name].num_rows == 0:
            raise SystemExit(f"make_sample: no rows of table {name} for CIKs {ciks}")

    pdir = out_dir / "processed"
    pdir.mkdir(parents=True, exist_ok=True)
    for name, t in filtered.items():
        path = pdir / f"{name}.parquet"
        pq.write_table(t, path, compression="zstd")
        size = path.stat().st_size
        total += size
        tables[name] = {"rows": t.num_rows, "bytes": size, "sha256": sha256_file(path)}
    if total > max_mb * 1024 * 1024:
        for name in tables:  # do not leave an over-size sample behind
            (pdir / f"{name}.parquet").unlink()
        raise SystemExit(f"make_sample: {total / 1e6:.1f} MB of parquet exceeds --max-mb {max_mb}; "
                         f"per table (MB): { {k: round(v['bytes'] / 1e6, 1) for k, v in tables.items()} }. Nothing was kept.")

    forms = {}
    if "form" in filtered["filings"].column_names:
        forms = {str(v["values"]): v["counts"] for v in pc.value_counts(filtered["filings"]["form"]).to_pylist()}
    info = {
        "source_run_id": run_id,
        "source_manifest_sha256": sha256_file(manifest),
        "selection": f"first {n} included companies of data/universe/universe.csv by rank; rows with cik in this set, all columns kept",
        "companies": companies,
        "filings_by_form": dict(sorted(forms.items())),
        "tables": tables,
        "not_covered": "no company of src/process/config/t0_overrides.yaml (the t0-override path is not exercised); no text/ files; no raw layer",
    }
    (out_dir / "SAMPLE.json").write_text(json.dumps(info, indent=2, sort_keys=True) + "\n")
    return info


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    ap.add_argument("--universe", type=Path, default=DEFAULT_UNIVERSE)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--first-n", type=int, default=5)
    ap.add_argument("--max-mb", type=float, default=50.0)
    args = ap.parse_args(argv)
    info = build(args.run_dir, args.universe, args.out, args.first_n, args.max_mb)
    print(f"sample from {info['source_run_id']}: " + ", ".join(f"{c['ticker']}({c['cik']})" for c in info["companies"]))
    for name, t in info["tables"].items():
        print(f"  {name:15s} {t['rows']:>9,d} rows {t['bytes'] / 1e6:8.2f} MB")
    print(f"  filings by form: {info['filings_by_form']}")
    print(f"wrote {args.out}/processed/*.parquet and SAMPLE.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
