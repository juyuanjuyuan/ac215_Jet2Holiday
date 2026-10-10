"""Recompute the version digest of one or more raw/ prefixes from bucket metadata (read-only; M2-02.1).

Same formula as the processed manifests (`src/process/manifest.py`, `input_summary`): sha256 over the lines
"name|generation|sha256|size\n" of every object, sorted by name, where sha256 is the object's own `sha256` metadata.
Only the object listing is read (a few list requests); no object is downloaded and nothing is written.

    uv run --project src/ingest python scripts/raw_digest.py raw/edgar/ raw/edgar-index/ raw/edgar-xbrl/
    uv run --project src/ingest python scripts/raw_digest.py raw/kenfrench/

Prints one JSON object: prefixes, objects, bytes, fetchers, generation range, digest, and the objects that have no
sha256 metadata (they enter the digest with an empty sha256 and are listed so the gap is visible).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter

BUCKET = "claimledger"


def digest(records: list[dict]) -> dict:
    """records: dicts with name, generation, sha256, size and optionally fetcher. Pure; the tests call it directly."""
    h = hashlib.sha256()
    for r in sorted(records, key=lambda r: r["name"]):
        h.update(f"{r['name']}|{r['generation']}|{r['sha256']}|{r['size']}\n".encode())
    gens = [int(r["generation"]) for r in records]
    return {"objects": len(records), "bytes": sum(int(r["size"]) for r in records),
            "fetchers": dict(sorted(Counter(r.get("fetcher") or "?" for r in records).items())),
            "generation_min": min(gens) if gens else None, "generation_max": max(gens) if gens else None,
            "digest_sha256_of_name_generation_sha256_size": h.hexdigest(),
            "objects_without_sha256": sorted(r["name"] for r in records if not r["sha256"])}


def list_records(prefixes: list[str], bucket: str) -> list[dict]:
    from google.cloud import storage  # imported here so the tests run without the GCS client

    client = storage.Client()
    out = []
    for p in prefixes:
        for b in client.list_blobs(bucket, prefix=p):
            md = b.metadata or {}
            out.append({"name": b.name, "generation": b.generation, "sha256": md.get("sha256", ""), "size": b.size,
                        "fetcher": md.get("fetcher")})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Version digest of raw/ prefixes from bucket metadata (read-only)")
    ap.add_argument("prefixes", nargs="+", help="object prefixes, e.g. raw/edgar/ (trailing slash matters)")
    ap.add_argument("--bucket", default=BUCKET)
    args = ap.parse_args(argv)
    records = list_records(args.prefixes, args.bucket)
    print(json.dumps({"bucket": f"gs://{args.bucket}", "prefixes": args.prefixes, **digest(records)}, indent=1))
    return 0 if records else 1


if __name__ == "__main__":
    sys.exit(main())
