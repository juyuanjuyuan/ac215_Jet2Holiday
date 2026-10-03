"""Publish a finished, fully green run: create-only uploads to gs://claimledger/processed/<run_id>/ and
gs://claimledger/annotations/seed_v0/seed_candidates.jsonl. Existing objects are never overwritten or deleted
(`if_generation_match=0`). Refuses to run when any gate failed or a manifest is missing."""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from google.api_core.exceptions import PreconditionFailed

from . import gcs
from .common import CODE_VERSION, RunDir, jdump, sha256_file
from .gates import Gates

CT = {".parquet": "application/octet-stream", ".csv": "text/csv", ".json": "application/json", ".jsonl": "application/x-ndjson",
      ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8"}


def _targets(run: RunDir) -> list[tuple[Path, str]]:
    prefix = f"processed/{run.run_id}/"
    out: list[tuple[Path, str]] = []
    for name in ("dim_company", "filings", "sentences", "fin_periods", "filing_context"):
        out.append((run.table(name), prefix + f"{name}.parquet"))
    out += [(run.root / "rejects.csv", prefix + "rejects.csv"), (run.root / "manifest.json", prefix + "manifest.json")]
    for p in sorted(run.text.rglob("*.txt")):
        out.append((p, prefix + "text/" + str(p.relative_to(run.text))))
    for p in sorted(run.qc.rglob("*")):
        if p.is_file() and p.name != "upload_report.json":
            out.append((p, prefix + "qc/" + str(p.relative_to(run.qc))))
    seed_dir = run.root / "annotations" / "seed_v0"
    if (seed_dir / "seed_strata.json").exists():
        out.append((seed_dir / "seed_strata.json", prefix + "qc/seed_strata.json"))
    return out


def _put(bucket, local: Path, name: str, run_id: str, sha: str | None = None) -> tuple[str, str]:
    sha = sha or sha256_file(local)
    blob = bucket.blob(name)
    blob.metadata = {"sha256": sha, "run_id": run_id, "code_version": CODE_VERSION, "license": "derived_from_sec_public"}
    try:
        blob.upload_from_filename(str(local), content_type=CT.get(local.suffix, "application/octet-stream"), if_generation_match=0)
        return name, "created"
    except PreconditionFailed:
        cur = bucket.get_blob(name)
        same = cur is not None and (cur.metadata or {}).get("sha256") == sha
        return name, "exists_same" if same else "exists_DIFFERENT"


def stage_upload(run: RunDir, gates: Gates, workers: int = 16) -> None:
    if gates.failed():
        raise SystemExit("STOP: refusing to upload while gates are failing: " + ", ".join(i["gate"] for i in gates.failed()))
    if not (run.root / "manifest.json").exists():
        raise SystemExit("STOP: no manifest.json; run --stage qc first")
    client = gcs.client()
    bucket = client.bucket(gcs.BUCKET)
    targets = _targets(run)
    seed_local = run.root / "annotations" / "seed_v0" / "seed_candidates.jsonl"
    print(f"upload: {len(targets)} objects under processed/{run.run_id}/ (+ seed_candidates.jsonl)", flush=True)
    results = []
    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(_put, bucket, p, n, run.run_id) for p, n in targets]
        for i, f in enumerate(futs, 1):
            results.append(f.result())
            if i % 500 == 0:
                print(f"  {i}/{len(futs)}", flush=True)
    seed_res = _put(bucket, seed_local, "annotations/seed_v0/seed_candidates.jsonl", run.run_id) if seed_local.exists() else ("", "missing")
    status = {}
    for _, s in results + [seed_res]:
        status[s] = status.get(s, 0) + 1
    # verify against the bucket listing: same object set and sizes
    listed = {b.name: b.size for b in client.list_blobs(gcs.BUCKET, prefix=f"processed/{run.run_id}/")}
    want = {n: p.stat().st_size for p, n in targets}
    missing = sorted(set(want) - set(listed))
    wrong = sorted(n for n in want if n in listed and listed[n] != want[n])
    report = {"run_id": run.run_id, "objects_planned": len(targets), "status": status, "missing_after_upload": missing[:20],
              "size_mismatch": wrong[:20], "seed": {"name": seed_res[0], "status": seed_res[1]}, "bucket_listing_count": len(listed)}
    jdump(report, run.qc / "upload_report.json")
    _put(bucket, run.qc / "upload_report.json", f"processed/{run.run_id}/qc/upload_report.json", run.run_id)
    print(json.dumps(report, indent=1))
    gates.record("U.upload_complete_and_consistent", not missing and not wrong and "exists_DIFFERENT" not in status and seed_res[1] in ("created", "exists_same"),
                 "all objects present with equal size, none overwritten", report, kind="gate")
