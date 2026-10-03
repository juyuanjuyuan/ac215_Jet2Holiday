"""One-time pull of gs://claimledger/raw/ into the local, gitignored cache (ingest_outputs/raw_cache/).

Writes ingest_outputs/raw_cache/_inventory_raw.jsonl (one line per object: name, size, generation, md5,
crc32c, sha256, metadata). Every downloaded file is checked against the object's own sha256 metadata.
Resumable: files already in the cache with the right size are skipped (and not re-read from GCS).

    uv run python -m src.process.fetch_raw            # run from the repo root, or via PYTHONPATH
"""
from __future__ import annotations

import json
import sys

from . import gcs


def main() -> None:
    gcs.CACHE.mkdir(parents=True, exist_ok=True)
    inv_path = gcs.CACHE / "_inventory_raw.jsonl"
    recs = gcs.list_objects("raw/")
    print(f"listed {len(recs)} raw objects, {sum(r['size'] for r in recs)/1e9:.3f} GB", flush=True)
    with open(inv_path, "w") as f:
        for r in sorted(recs, key=lambda r: r["name"]):
            f.write(json.dumps(r, sort_keys=True) + "\n")
    n = gcs.download_all(recs, kind="raw", log=lambda s: print(s, flush=True))
    print(f"downloaded {n/1e9:.3f} GB this invocation; meter={gcs.meter()}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
