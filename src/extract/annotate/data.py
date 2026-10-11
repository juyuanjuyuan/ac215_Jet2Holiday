"""Inputs of the annotation tools: the frozen manifest, the seed sentences and the fiscal context shown to annotators.

Everything is read from local copies (`ingest_outputs/extract_cache/<processed_run>/`, see src/extract/README.md); nothing is
fetched. Rule features of the seed rows (`sampling`, pre-tier, cues) are dropped here so no tool can show them to an annotator.
"""
from __future__ import annotations

import calendar
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
MANIFEST = REPO / "data" / "annotation" / "m2_04_manifest_v1.json"
CACHE = REPO / "ingest_outputs" / "extract_cache"
WORK = REPO / "ingest_outputs" / "annotation_work"
ITEM_KEYS = ("sent_id", "cik", "accession", "form", "section", "t0_date", "char_start", "char_end", "text", "prev_sentence",
             "next_sentence")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def load_manifest(path: Path = MANIFEST) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def run_dir(manifest: dict, cache: Path | None = None) -> Path:
    return (cache or CACHE) / manifest["inputs"]["processed_run"]


def fiscal_context(run: Path) -> tuple[dict, dict]:
    """(accession -> {fiscal_year, fiscal_quarter, period_end}, cik -> {ticker, name, fye_month}) from filings / dim_company."""
    import pyarrow.parquet as pq

    filings = {r["accession"]: r for r in pq.read_table(run / "filings.parquet", columns=[
        "accession", "fiscal_year", "fiscal_quarter", "period_end"]).to_pylist()}
    companies = {r["cik"]: {"ticker": r["ticker_2015"], "name": r["name_universe"], "fye_month": r["fye_month"]}
                 for r in pq.read_table(run / "dim_company.parquet", columns=["cik", "ticker_2015", "name_universe", "fye_month"]).to_pylist()}
    return filings, companies


def describe_period(f: dict | None) -> str:
    if not f or f.get("fiscal_year") is None:
        return "unknown"
    q = f.get("fiscal_quarter")
    label = f"FY{int(f['fiscal_year'])}" + (f"Q{int(q)}" if q and int(q) < 4 else "")
    if q and int(q) == 4:
        label += " (full year / Q4)"
    end = str(f.get("period_end") or "")[:10]
    return f"{label}, period ending {end}" if end else label


def items(manifest: dict, cache: Path | None = None, seed_rows: list[dict] | None = None, with_context: bool = True) -> dict[str, dict]:
    """sent_id -> manifest row joined with the seed sentence (no rule features) and, if asked, the fiscal context."""
    run = run_dir(manifest, cache)
    rows = seed_rows if seed_rows is not None else read_jsonl(run / "annotations" / "seed_v0" / "seed_candidates.jsonl")
    seed = {r["sent_id"]: r for r in rows}
    filings, companies = fiscal_context(run) if with_context else ({}, {})
    out = {}
    for m in manifest["items"]:
        s = seed.get(m["sent_id"])
        if s is None:
            raise KeyError(f"manifest sent_id {m['sent_id']} is not in the seed file")
        it = {**m, **{k: s[k] for k in ITEM_KEYS}}
        if with_context:
            c = companies.get(s["cik"], {})
            it["company"] = f"{c.get('ticker', '?')} ({c.get('name', '?')})"
            it["fye_month"] = calendar.month_name[int(c["fye_month"])] if c.get("fye_month") else "unknown"
            it["filing_reports"] = describe_period(filings.get(s["accession"]))
        out[m["sent_id"]] = it
    return out
