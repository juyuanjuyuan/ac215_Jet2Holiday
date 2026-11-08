"""Build the API's serving bundle from a published label store (M3-05.2). Offline and deterministic.

    uv run --project src/api python -m src.api.bundle \\
        --labels  <dir>/labels/labels.parquet            (gs://claimledger/labels/<label_run_id>/labels.parquet, ADR-0023)
        --label-manifest <dir>/labels/manifest.json      (its manifest: the row counts and input sha256s are checked)
        --processed <dir>/processed                      (dim_company.parquet and filings.parquet of the label run's processed run)
        --records <dir>/extractions/<run>/*.records.jsonl (the extraction records the label store was built from)
        --out out/api_bundle
        [--include-heldout]                              (ADR-0025; deploy/cloudrun/deploy.sh bundle passes it while INCLUDE_HELDOUT=1)

Rows come only from `src.resolve.split.read_split`. Without --include-heldout: "development", "purged" and "live" only. The parquet
reader filters on t0, so a held-out row (t0 from 2025-01-01, with an outcome or no outcome to wait for) is never loaded. With
--include-heldout (the M3-05 owner's decision of 2026-11-08, ADR-0025): also "heldout", read with `final_evaluation=True` and the
purpose HELDOUT_PURPOSE. split.py logs that read to ingest_outputs/heldout_access.jsonl, so every build that serves held-out claims
leaves a line naming why.
The resolver columns of each row are joined with its extraction record by `rows.flat_row`, the same join the API runs in sample mode;
the source sentence is the record's `raw_span` (the label store has no sentence text).

Writes into --out (created; existing files with these names are replaced, nothing else is touched):
  claims.parquet     one flat row per served claim (rows.FLAT_COLUMNS, then `split` and `extraction_run`), sorted by proposition_id
  companies.parquet  the processed run's dim_company columns the API reads, plus ff12 and inclusion_prob, sorted by cik
  filings.parquet    accession, cik, form, filing_date, t0_date of the filings the served claims cite, sorted by accession
  bundle.json        input and output sha256s, counts by split, the data version line, the notice, code commit
The same inputs and code give byte-identical files (no timestamps; fixed schemas; sorted rows).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from src.resolve import split as splitmod

from .rows import FLAT_COLUMNS, RESOLVER_COLUMNS, flat_row

BUNDLE_VERSION = "api_bundle_v1"
SERVED_SPLITS = ("development", "purged", "live")
HELDOUT_PURPOSE = ("M3-05 API serving, not an evaluation: the public API shows held-out claims and their verdicts by the M3-05 "
                   "owner's decision of 2026-11-08 (ADR-0025); predictions for them stay withheld")
LABEL_COLUMNS = RESOLVER_COLUMNS + ["extraction_run", "label_run_id", "processed_run", "schema_version"]
COMPANY_COLUMNS = ["cik", "ticker_2015", "name_universe", "name_sec_now", "fye_month", "n_10k", "n_10q", "n_8k", "ff12", "inclusion_prob"]
FILING_COLUMNS = ["accession", "cik", "form", "filing_date", "t0_date"]
_FLOAT = {"value", "low", "high", "realized_value", "base_value"}
_DATE = {"t0_date", "fact_filed_date"}
CLAIMS_SCHEMA = pa.schema([(c, pa.float64() if c in _FLOAT else pa.date32() if c in _DATE else pa.string())
                           for c in FLAT_COLUMNS + ["split", "extraction_run"]])
NOTICE = ("Claims from the label store {label_run_id} ({n_companies} companies, issued before 2025-01-01, plus open claims issued since). "
          "Claims issued from 2025-01-01 whose outcome is known are held out for the final evaluation and not shown. "
          "Extracted by an LLM; no person checked each claim.")
NOTICE_WITH_HELDOUT = ("Claims from the label store {label_run_id} ({n_companies} companies). Claims issued from 2025-01-01 whose outcome "
                       "is known are the held-out test set of the final evaluation: their verdicts are shown, their predictions are "
                       "withheld, and they must not be used to build or tune a model (ADR-0025). Extracted by an LLM; no person checked "
                       "each claim.")


class BundleError(RuntimeError):
    """The inputs do not match each other or the label store's manifest."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, check=True, cwd=Path(__file__).resolve().parents[2]).stdout
    except (OSError, subprocess.CalledProcessError):
        return None


def _scalar(v: Any) -> Any:
    """pandas missing values (NaN, NaT, None) as None; everything else as it is."""
    try:
        return None if v is None or v != v else v
    except (TypeError, ValueError):   # pd.NA and arrays do not compare
        return None if str(v) in ("<NA>", "NaT") else v


def served_label_rows(labels: Path, include_heldout: bool = False) -> list[dict[str, Any]]:
    """The development, purged and live rows of a label store, plus the held-out rows when `include_heldout` (ADR-0025), through
    read_split only. Each row gets its `split`."""
    out: list[dict[str, Any]] = []
    for which in served_splits(include_heldout):
        if which == "heldout":
            df = splitmod.read_split(labels, which, columns=LABEL_COLUMNS, final_evaluation=True, purpose=HELDOUT_PURPOSE)
        else:
            df = splitmod.read_split(labels, which, columns=LABEL_COLUMNS)
        for rec in df.to_dict("records"):
            row = {k: _scalar(v) for k, v in rec.items()}
            row["split"] = which
            out.append(row)
    start = splitmod.HELDOUT_START
    for r in out:   # the reader filter already guarantees this; checked again because the image must hold only what was asked for
        if (r["t0_date"] >= start and r["split"] != "heldout"
                and not (r["split"] == "live" and r["reason"] == splitmod.OPEN_REASON)):
            raise BundleError(f"a held-out row was read outside the held-out split: {r['proposition_id']}")
    return out


def served_splits(include_heldout: bool) -> tuple[str, ...]:
    return SERVED_SPLITS + ("heldout",) if include_heldout else SERVED_SPLITS


def load_records(paths: list[Path], wanted: set[str]) -> dict[str, dict[str, Any]]:
    """The extraction records whose proposition_id is wanted; stops on a duplicate id."""
    recs: dict[str, dict[str, Any]] = {}
    for path in paths:
        with open(path) as f:
            for line in f:
                if not line.strip():
                    continue
                rec = json.loads(line)
                pid = rec.get("proposition_id")
                if pid not in wanted:
                    continue
                if pid in recs:
                    raise BundleError(f"proposition_id {pid} is in more than one record")
                recs[pid] = rec
    return recs


def _write(table: pa.Table, path: Path) -> None:
    pq.write_table(table, path, compression="zstd", write_statistics=True)


def build(labels: Path, processed: Path, records: list[Path], out: Path, label_manifest: Path | None = None,
          include_heldout: bool = False) -> dict[str, Any]:
    """Build the bundle into `out` and return bundle.json's content. `include_heldout` adds the held-out claims (ADR-0025)."""
    manifest = json.loads(label_manifest.read_text()) if label_manifest else None
    if manifest is not None:
        if manifest.get("outputs", {}).get("labels.parquet") not in (None, sha256(labels)):
            raise BundleError("labels.parquet does not match the label store manifest")
        expected = {name: sha for files in manifest.get("extraction_inputs", {}).values() for name, sha in files.items()}
        for p in records:
            want = manifest.get("extraction_inputs", {}).get(p.parent.name, {}).get(p.name)
            if want is not None and want != sha256(p):
                raise BundleError(f"{p.parent.name}/{p.name} does not match the label store manifest")
        if expected and len(records) != sum(len(f) for f in manifest["extraction_inputs"].values()):
            raise BundleError(f"{len(records)} records files given, the label store was built from "
                              f"{sum(len(f) for f in manifest['extraction_inputs'].values())}")
        for name in ("dim_company.parquet", "filings.parquet"):
            want = manifest.get("processed_inputs", {}).get(name)
            if want is not None and want != sha256(processed / name):
                raise BundleError(f"{name} does not match the label store manifest")

    splits = served_splits(include_heldout)
    rows = served_label_rows(labels, include_heldout)
    recs = load_records(records, {r["proposition_id"] for r in rows})
    missing = [r["proposition_id"] for r in rows if r["proposition_id"] not in recs]
    if missing:
        raise BundleError(f"{len(missing)} served claim(s) have no extraction record, e.g. {missing[:3]}")
    flat = []
    for r in rows:
        f = flat_row(r, recs[r["proposition_id"]])
        f["split"], f["extraction_run"] = r["split"], r["extraction_run"]
        for c in _FLOAT:
            f[c] = None if f[c] is None else float(f[c])
        flat.append(f)
    flat.sort(key=lambda f: f["proposition_id"])
    if len({f["proposition_id"] for f in flat}) != len(flat):
        raise BundleError("duplicate proposition_id in the served rows")

    runs = {(r["label_run_id"], r["processed_run"], r["schema_version"]) for r in rows}
    if len(runs) != 1:
        raise BundleError(f"rows from more than one label run: {sorted(runs)}")
    label_run_id, processed_run, schema_version = runs.pop()

    companies = pq.read_table(processed / "dim_company.parquet", columns=COMPANY_COLUMNS).to_pylist()
    companies.sort(key=lambda c: c["cik"])
    cited = {f["accession"] for f in flat if f["accession"]}
    filings = [f for f in pq.read_table(processed / "filings.parquet", columns=FILING_COLUMNS).to_pylist() if f["accession"] in cited]
    filings.sort(key=lambda f: f["accession"])
    known = {c["cik"] for c in companies}
    if any(f["cik"] not in known for f in flat):
        raise BundleError("a served claim's company is not in dim_company")

    out.mkdir(parents=True, exist_ok=True)
    _write(pa.Table.from_pylist(flat, schema=CLAIMS_SCHEMA), out / "claims.parquet")
    company_schema = pq.read_schema(processed / "dim_company.parquet")
    _write(pa.Table.from_pylist(companies, schema=pa.schema([company_schema.field(c) for c in COMPANY_COLUMNS])), out / "companies.parquet")
    filing_schema = pq.read_schema(processed / "filings.parquet")
    _write(pa.Table.from_pylist(filings, schema=pa.schema([filing_schema.field(c) for c in FILING_COLUMNS])), out / "filings.parquet")

    by_split = {s: sum(f["split"] == s for f in flat) for s in splits}
    scored = {s: sum(f["split"] == s and f["verdict"] in ("fulfilled", "not_fulfilled") for f in flat) for s in splits}
    if manifest is not None:
        published = {s: manifest["split_by_verdict"][s]["total"] for s in splits if s in manifest.get("split_by_verdict", {})}
        if published and published != by_split:
            raise BundleError(f"rows by split {by_split} differ from the label store manifest {published}")
    outputs = {name: sha256(out / name) for name in ("claims.parquet", "companies.parquet", "filings.parquet")}
    with_claims = len({f["cik"] for f in flat})
    extraction_runs = sorted({f["extraction_run"] for f in flat})
    commit = (_git("rev-parse", "HEAD") or "unknown").strip()
    dirty = bool((_git("status", "--porcelain", "--", "src/api", "src/resolve") or "").strip())
    meta = {
        "bundle_version": BUNDLE_VERSION,
        "label_run_id": label_run_id,
        "processed_run": processed_run,
        "label_schema_version": schema_version,
        "rule_version": sorted({f["resolver_version"] for f in flat if f["resolver_version"]}),
        "extraction_runs": extraction_runs,
        "served_splits": list(splits),
        "heldout_rows_read": by_split.get("heldout", 0),
        "heldout_read_purpose": HELDOUT_PURPOSE if include_heldout else None,
        "rows": len(flat),
        "rows_by_split": by_split,
        "scored_rows_by_split": scored,
        "companies": len(companies),
        "companies_with_claims": with_claims,
        "filings": len(filings),
        "text_source": "extraction record raw_span",
        "peer_group": "all other served companies, same metric family x horizon, unweighted",
        "inputs": {
            "labels.parquet": sha256(labels),
            "dim_company.parquet": sha256(processed / "dim_company.parquet"),
            "filings.parquet": sha256(processed / "filings.parquet"),
            "records": {f"{p.parent.name}/{p.name}": sha256(p) for p in sorted(records, key=lambda p: (p.parent.name, p.name))},
        },
        "outputs": outputs,
        "data_version": (f"DATA_VERSION container=api profile=label_store reads=labels:{label_run_id}@{sha256(labels)[:12]},"
                         f"processed:{processed_run},extractions:{'+'.join(extraction_runs)} writes=- "
                         f"bundle={BUNDLE_VERSION}@{outputs['claims.parquet'][:12]}"),
        "notice": (NOTICE_WITH_HELDOUT if include_heldout else NOTICE).format(label_run_id=label_run_id, n_companies=with_claims),
        "code_commit": commit,
        "code_dirty": dirty,
    }
    (out / "bundle.json").write_text(json.dumps(meta, indent=1, sort_keys=False) + "\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--label-manifest", type=Path)
    ap.add_argument("--processed", type=Path, required=True)
    ap.add_argument("--records", type=Path, nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=Path("out/api_bundle"))
    ap.add_argument("--include-heldout", action="store_true",
                    help="also serve the held-out claims (ADR-0025); the read is logged by split.py with its purpose")
    a = ap.parse_args(argv)
    meta = build(a.labels, a.processed, a.records, a.out, a.label_manifest, include_heldout=a.include_heldout)
    print(json.dumps({k: meta[k] for k in ("label_run_id", "served_splits", "rows", "rows_by_split", "companies_with_claims",
                                           "filings", "outputs", "code_dirty")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
