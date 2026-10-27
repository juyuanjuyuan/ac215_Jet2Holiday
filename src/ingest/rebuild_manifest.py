#!/usr/bin/env python3
"""
Rebuild the raw-layer manifest from the bucket alone, and audit object metadata.

If this script can reconstruct the manifest, the raw layer is self-describing: the structured
layer (Supabase manifest table) can always be regenerated from it.

Usage:
  python rebuild_manifest.py --bucket claimledger-xxxx [--prefix raw/] [--out manifest.csv]
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter

from google.cloud import storage

FIELDS = ["path", "size", "source_type", "cik", "ticker", "accession", "form", "items",
          "filing_date", "published_at", "report_date", "source_url", "license",
          "sha256", "retrieved_at", "fetcher", "release_rule", "release_doc", "release_match"]
REQUIRED = ("source_type", "source_url", "license", "sha256", "retrieved_at", "fetcher")
REQUIRED_FOR_COMPANY = ("cik",)
REQUIRED_FOR_FILINGS = ("accession", "published_at")
# Market/industry objects that belong to no single company (ADR-0003): no cik.
NON_COMPANY_TYPES = ("kenfrench-", "crsp-links", "macro-")
FILING_TYPES = {"10-K", "10-Q", "8-K-2.02", "8-K-earnings", "8-K-guidance"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bucket", required=True)
    ap.add_argument("--prefix", default="raw/")
    ap.add_argument("--out", default="manifest.csv")
    args = ap.parse_args()

    bucket = args.bucket.removeprefix("gs://").strip("/")
    n, bad = 0, 0
    by_type: Counter = Counter()
    with open(args.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for b in storage.Client().list_blobs(bucket, prefix=args.prefix):
            md = b.metadata or {}
            st = md.get("source_type") or ""
            required = (REQUIRED + (() if st.startswith(NON_COMPANY_TYPES) else REQUIRED_FOR_COMPANY)
                        + (REQUIRED_FOR_FILINGS if st in FILING_TYPES else ()))
            missing = [k for k in required if not md.get(k)]
            if missing:
                bad += 1
                print(f"[MISSING {','.join(missing)}] {b.name}")
            w.writerow({"path": b.name, "size": b.size, **md})
            by_type[(md.get("ticker", "?"), md.get("source_type", "?"))] += 1
            n += 1

    print(f"\n{n} objects -> {args.out}; {bad} with missing required metadata")
    for (ticker, st), c in sorted(by_type.items()):
        print(f"  {ticker:6s} {st:14s} {c}")


if __name__ == "__main__":
    main()
