"""The raw state an audit run reads: an object inventory (a saved manifest or a fresh bucket listing), the CIKs to audit,
and read access to the object bytes (local cache first, then a read-only, generation-pinned download from the bucket).

Inventory records have the shape src/process/fetch_raw.py writes to `_inventory_raw.jsonl`:
{name, size, generation, sha256, metadata{...}}. Only metadata is read from a listing; nothing is ever written to the bucket.
"""
from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from .common import EIGHT_K_TYPES, FILING_INDEX_PREFIX, FILING_INDEX_TYPE, FILING_TYPES, RAW_EDGAR_PREFIXES, sha256_file

BUCKET = "claimledger"
PROJECT = "ac215-508218"
REQUIRED_META = ("cik", "accession", "filing_date", "published_at")


def load_jsonl(path: Path) -> list[dict]:
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def list_bucket(prefixes=RAW_EDGAR_PREFIXES, bucket: str = BUCKET) -> list[dict]:
    """Metadata-only listing under the operator's Application Default Credentials (ADR-0017 B1). Read-only."""
    from google.cloud import storage  # imported here so the offline tests never need the client

    client = storage.Client(project=PROJECT)
    out = []
    for p in prefixes:
        for b in client.list_blobs(bucket, prefix=p):
            md = b.metadata or {}
            out.append({"name": b.name, "size": b.size, "generation": b.generation, "sha256": md.get("sha256"), "metadata": md})
    return sorted(out, key=lambda r: r["name"])


def raw_digest(records: list[dict]) -> dict:
    """Version digest of the raw/edgar* objects in the inventory: the formula of scripts/raw_digest.py and of the processed
    manifests (sha256 over sorted "name|generation|sha256|size" lines), so it can be compared with data_versions.yaml."""
    recs = sorted((r for r in records if r["name"].startswith(RAW_EDGAR_PREFIXES)), key=lambda r: r["name"])
    h = hashlib.sha256()
    for r in recs:
        h.update(f"{r['name']}|{r['generation']}|{r.get('sha256') or ''}|{r['size']}\n".encode())
    return {"objects": len(recs), "bytes": sum(int(r["size"]) for r in recs),
            "fetchers": dict(sorted(Counter((r.get("metadata") or {}).get("fetcher") or "?" for r in recs).items())),
            "digest_sha256_of_name_generation_sha256_size": h.hexdigest()}


def form_of(md: dict) -> str:
    """SEC form of a raw filing object: its `form` metadata, else derived from the source type (every 8-K type is form 8-K)."""
    st = md["source_type"]
    return md.get("form") or ("8-K" if st in EIGHT_K_TYPES else st)


def resolve_ciks(spec: str, records: list[dict], universe_csv: Path) -> list[str]:
    """`all` = every CIK with an object under raw/edgar/ (what src/process reads); `universe` = the included rows of
    data/universe/universe.csv; a path = a file with one CIK per line (or a csv with a `cik` column); else a comma list."""
    if spec == "all":
        ciks = {r["name"].split("/")[2] for r in records if r["name"].startswith("raw/edgar/")}
    elif spec == "universe":
        with open(universe_csv, newline="") as f:
            ciks = {r["cik"] for r in csv.DictReader(f) if r["included"] == "true"}
    elif Path(spec).is_file():
        text = Path(spec).read_text()
        if text.lstrip().lower().startswith("cik"):
            ciks = {r["cik"] for r in csv.DictReader(text.splitlines())}
        else:
            ciks = {line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")}
    else:
        ciks = {c.strip() for c in spec.split(",") if c.strip()}
    return sorted(c.zfill(10) for c in ciks)


def select(records: list[dict], ciks: list[str]) -> tuple[list[dict], dict[str, dict], list[dict]]:
    """Filing objects of the CIKs (sorted by object name), the latest companyfacts snapshot per CIK, and the objects under
    raw/edgar/ that are not usable filings (unsupported source type or missing metadata), each with a reason."""
    want = set(ciks)
    filings, problems = [], []
    facts: dict[str, dict] = {}
    for r in sorted(records, key=lambda r: r["name"]):
        md = r.get("metadata") or {}
        parts = r["name"].split("/")
        cik = md.get("cik") or (parts[2] if len(parts) > 2 else "")
        if cik not in want:
            continue
        if r["name"].startswith("raw/edgar-xbrl/companyfacts/") and md.get("source_type") == "companyfacts":
            facts[cik] = r  # names end in the snapshot date, so the last one in name order is the latest
            continue
        if not r["name"].startswith("raw/edgar/"):
            continue
        st = md.get("source_type")
        if st not in FILING_TYPES:
            problems.append({"object": r["name"], "cik": cik, "reason": f"unsupported_source_type:{st}"})
            continue
        missing = [k for k in REQUIRED_META if not md.get(k)]
        if missing or not r.get("sha256"):
            problems.append({"object": r["name"], "cik": cik, "reason": f"missing_metadata:{','.join(missing) or 'sha256'}"})
            continue
        filings.append({"name": r["name"], "size": int(r["size"]), "generation": r["generation"], "sha256": r["sha256"],
                        "cik": cik, "ticker": md.get("ticker") or "", "accession": md["accession"], "source_type": st,
                        "form": form_of(md), "filing_date": md["filing_date"], "report_date": md.get("report_date") or "",
                        "published_at": md["published_at"], "fetcher": md.get("fetcher") or ""})
    return filings, facts, problems


def select_index_pages(records: list[dict], ciks: list[str]) -> tuple[dict[str, dict], list[dict]]:
    """The stored EDGAR filing-index pages of the CIKs (ingest edgar-v0.5, ADR-0019), by accession, and the objects under the
    filing-index prefix that are not usable pages (wrong source type, missing accession or sha256, or a second page for one accession)."""
    want = set(ciks)
    pages: dict[str, dict] = {}
    problems: list[dict] = []
    for r in sorted(records, key=lambda r: r["name"]):
        if not r["name"].startswith(FILING_INDEX_PREFIX):
            continue
        md = r.get("metadata") or {}
        cik = md.get("cik") or r["name"].split("/")[3]
        if cik not in want:
            continue
        acc = md.get("accession") or ""
        if md.get("source_type") != FILING_INDEX_TYPE or not acc or not r.get("sha256"):
            problems.append({"object": r["name"], "cik": cik, "reason": "unusable_filing_index_page"})
            continue
        if acc in pages:
            problems.append({"object": r["name"], "cik": cik, "reason": "second_filing_index_page"})
            continue
        pages[acc] = {"name": r["name"], "size": int(r["size"]), "generation": r["generation"], "sha256": r["sha256"], "cik": cik,
                      "accession": acc, "filing_date": md.get("filing_date") or ""}
    return pages, problems


class RawReader:
    """Bytes of raw objects: the first cache directory that holds the object at the listed size, else (when allowed) a
    read-only download pinned to the listed generation into `download_to`. Every object is checked against its sha256."""

    def __init__(self, caches: list[Path], download_to: Path | None):
        self.caches = caches
        self.download_to = download_to
        self.downloaded = {"objects": 0, "bytes": 0}

    def local_path(self, rec: dict) -> Path | None:
        for c in self.caches:
            p = c / rec["name"]
            if p.is_file() and p.stat().st_size == int(rec["size"]):
                return p
        return None

    def missing(self, recs: list[dict]) -> list[dict]:
        return [r for r in recs if self.local_path(r) is None]

    def download(self, recs: list[dict], log=print) -> None:
        if not recs:
            return
        if self.download_to is None:
            raise SystemExit(f"STOP: {len(recs)} raw object(s) are not in the cache and downloads are off (--offline):\n  "
                             + "\n  ".join(r["name"] for r in recs[:20]))
        from google.cloud import storage

        bucket = storage.Client(project=PROJECT).bucket(BUCKET)
        for i, r in enumerate(recs, 1):
            dest = self.download_to / r["name"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            bucket.blob(r["name"], generation=r["generation"]).download_to_filename(str(tmp))
            n = tmp.stat().st_size
            if n != int(r["size"]) or sha256_file(tmp) != r["sha256"]:
                tmp.unlink()
                raise SystemExit(f"STOP: {r['name']} generation {r['generation']}: size or sha256 differs from its metadata")
            tmp.rename(dest)
            self.downloaded["objects"] += 1
            self.downloaded["bytes"] += n
            if i % 20 == 0 or i == len(recs):
                log(f"  downloaded {i}/{len(recs)} ({self.downloaded['bytes'] / 1e6:.1f} MB)")
