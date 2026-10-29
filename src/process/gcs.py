"""GCS access for the processed layer: a one-time read-through cache of raw/, and create-only uploads.

Auth: the Python client uses Application Default Credentials (same as src/ingest). Project and bucket
are fixed. Reads are metered into a JSON file so the cumulative amount read from the bucket is auditable
(the task budget is 15 GB; raw/ itself is ~7.8 GB and is read exactly once).
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from google.api_core.exceptions import PreconditionFailed
from google.cloud import storage

PROJECT = "ac215-508218"
BUCKET = "claimledger"
READ_BUDGET_BYTES = 80 * 10**9  # cumulative over the meter; 80 GB since ADR-0020 item 8 (15 GB before)

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / "ingest_outputs" / "raw_cache"
METER = CACHE / "_read_meter.json"

_lock = threading.Lock()


def client() -> storage.Client:
    return storage.Client(project=PROJECT)


def _meter_add(kind: str, nbytes: int, nobjects: int) -> None:
    with _lock:
        CACHE.mkdir(parents=True, exist_ok=True)
        m = json.loads(METER.read_text()) if METER.exists() else {"total_bytes": 0, "by_kind": {}}
        m["total_bytes"] += nbytes
        k = m["by_kind"].setdefault(kind, {"bytes": 0, "objects": 0})
        k["bytes"] += nbytes
        k["objects"] += nobjects
        METER.write_text(json.dumps(m, indent=1, sort_keys=True))


def meter() -> dict:
    return json.loads(METER.read_text()) if METER.exists() else {"total_bytes": 0, "by_kind": {}}


def _blob_record(b: storage.Blob) -> dict:
    md = b.metadata or {}
    return {
        "name": b.name, "size": b.size, "generation": b.generation, "metageneration": b.metageneration,
        "md5": b.md5_hash, "crc32c": b.crc32c, "time_created": b.time_created.isoformat(),
        "sha256": md.get("sha256"), "metadata": md,
    }


def list_objects(prefix: str) -> list[dict]:
    """Metadata-only listing (a few MB of response; counted in the meter as listing bytes)."""
    recs = [_blob_record(b) for b in client().list_blobs(BUCKET, prefix=prefix)]
    est = sum(len(json.dumps(r)) for r in recs)
    _meter_add("listing", est, 0)
    return recs


def _download_one(c: storage.Client, rec: dict, kind: str, verify: bool = True) -> int:
    dest = CACHE / rec["name"]
    if dest.exists() and dest.stat().st_size == rec["size"]:
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    blob = c.bucket(BUCKET).blob(rec["name"], generation=rec["generation"])
    last = None
    for attempt in range(4):
        try:
            blob.download_to_filename(str(tmp))  # client verifies crc32c/md5 itself
            break
        except Exception as e:  # noqa: BLE001 - retried, then re-raised
            last = e
            time.sleep(2 ** attempt)
    else:
        raise RuntimeError(f"download failed for {rec['name']}: {last}")
    n = tmp.stat().st_size
    if n != rec["size"]:
        raise RuntimeError(f"size mismatch {rec['name']}: {n} != {rec['size']}")
    if verify and rec.get("sha256"):
        h = hashlib.sha256()
        with open(tmp, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if h.hexdigest() != rec["sha256"]:
            raise RuntimeError(f"sha256 mismatch {rec['name']}")
    tmp.rename(dest)
    _meter_add(kind, n, 1)
    return n


def pending(recs: list[dict]) -> list[dict]:
    """The records whose cached copy is missing or has another size (what `_download_one` would read)."""
    out = []
    for r in recs:
        dest = CACHE / r["name"]
        if not (dest.exists() and dest.stat().st_size == r["size"]):
            out.append(r)
    return out


def download_all(recs: list[dict], kind: str, workers: int = 16, log=print) -> int:
    """Download the given records (pinned to the generation listed) into CACHE, resumable."""
    c = client()
    total = done = 0
    t0 = time.time()
    todo = pending(recs)  # objects already cached with the right size are not read again, so they do not count against the budget
    if meter()["total_bytes"] + sum(r["size"] for r in todo) > READ_BUDGET_BYTES:
        raise SystemExit(f"GCS read budget ({READ_BUDGET_BYTES // 10**9} GB) would be exceeded; stop and ask")
    log(f"  {len(recs) - len(todo)} of {len(recs)} objects already cached; {len(todo)} to download, {sum(r['size'] for r in todo)/1e9:.3f} GB")
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(_download_one, c, r, kind): r for r in todo}
        for f in as_completed(futs):
            total += f.result()
            done += 1
            if done % 200 == 0:
                log(f"  {done}/{len(todo)} objects, {total/1e9:.2f} GB, {time.time()-t0:.0f}s")
    return total


def upload_create_only(local: Path, name: str, content_type: str | None = None) -> str:
    """Upload with if_generation_match=0: never overwrites. Returns 'created' or 'exists'."""
    blob = client().bucket(BUCKET).blob(name)
    try:
        blob.upload_from_filename(str(local), content_type=content_type, if_generation_match=0)
        return "created"
    except PreconditionFailed:
        return "exists"
