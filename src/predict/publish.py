"""M3-04.7: publish one predictor run to GCS, create-only, under `models/<run_id>/` (D17, ADR-0017 C2; AGENTS.md section 5).

    uv run --project src/predict python -m src.predict.publish --run-dir ingest_outputs/predict_m304/<run_id>             # dry run
    uv run --project src/predict python -m src.predict.publish --run-dir ingest_outputs/predict_m304/<run_id> --execute

Writes `manifest.json` into the run directory: every published file with its sha256 and size, and the run's model version, label run,
processed run and code commit. With `--execute` it then uploads those files and the manifest to gs://claimledger/models/<run_id>/ with
`gcloud storage cp --no-clobber`. It stops before any upload if the prefix already holds an object or cannot be listed (for example
when gcloud needs a new login), and after the upload it downloads every object again and checks its sha256. Nothing is overwritten or
deleted. `rolling.parquet` (the development evaluation's rows, with outcomes) is not published.

A frozen dynamic-probability bundle (`python -m src.predict.freeze fit`, M4-01.6) is published the same way: `--run-dir` names a
directory with `bundle.json`, `context.parquet` and `run.json`. A bundle built from licensed data (CRSP prices or the I/B/E/S
consensus, as B2's) is refused before anything is written: such rows never go to the bucket.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from .predictor import sha256

BUCKET = "gs://claimledger/models/"
FILES = ["predictions.parquet", "metrics.json", "run.json", "model_card.md"]
BUNDLE_FILES = ["bundle.json", "context.parquet", "run.json"]


def is_bundle(run_dir: Path) -> bool:
    return (run_dir / "bundle.json").is_file()


def licensed_inputs(run: dict) -> list[str]:
    """Why a bundle's rows are built from licensed data (CRSP prices, the I/B/E/S consensus); empty when they are not."""
    why = [k for k in ("crsp_last_date", "ibes_statpers_max") if run.get(k)]
    return why + [f"model block {b}" for b in ("px", "cons") if b in str(run.get("model", "")).split("_")]


def files_of(run_dir: Path) -> list[str]:
    """The run's files to publish, relative to `run_dir`: FILES and everything under model/ (a bundle: BUNDLE_FILES)."""
    if is_bundle(run_dir):
        missing = [r for r in BUNDLE_FILES if not (run_dir / r).is_file()]
        if missing:
            raise SystemExit(f"{run_dir} is not a complete bundle: missing {missing}")
        return list(BUNDLE_FILES)
    rel = FILES + sorted(str(p.relative_to(run_dir)) for p in (run_dir / "model").glob("*") if p.is_file())
    missing = [r for r in rel if not (run_dir / r).is_file()]
    if missing or not any(r.startswith("model/") for r in rel):
        raise SystemExit(f"{run_dir} is not a complete predictor run: missing {missing or ['model/*']}")
    return rel


def manifest(run_dir: Path, rel: list[str]) -> dict:
    run = json.loads((run_dir / "run.json").read_text())
    files = {r: {"sha256": sha256(run_dir / r), "bytes": (run_dir / r).stat().st_size} for r in rel}
    if is_bundle(run_dir):
        why = licensed_inputs(run)
        if why:
            raise SystemExit(f"{run_dir} is built from licensed data ({', '.join(why)}); it is never uploaded")
        i = run["inputs"]
        return {"run_id": run_dir.name, "destination": BUCKET + run_dir.name + "/", "kind": "frozen dynamic-probability bundle",
                "model": run["model"], "label_run_id": Path(i["labels"]).parent.name, "processed_run": Path(i["processed_dir"]).name,
                "labels_sha256": run.get("inputs_sha256", {}).get("labels"), "withdrawn": run.get("withdrawn"),
                "code_commit": run["code_commit"], "files": files}
    return {"run_id": run_dir.name, "destination": BUCKET + run_dir.name + "/", "model_version": run["model_version"],
            "label_run_id": run["inputs"]["label_run_id"], "processed_run": run["inputs"]["processed_run"],
            "code_commit": run["code_commit"], "features": run["features"]["variant"],
            "files": files}


def gcloud(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["gcloud", "storage", *args], capture_output=True, text=True)


def prefix_is_empty(dest: str) -> bool:
    """True if nothing is stored under `dest`; raises if the listing fails for any other reason."""
    r = gcloud("ls", dest)
    if r.returncode == 0:
        return not r.stdout.strip()
    if "matched no objects" in (r.stderr or ""):
        return True
    raise SystemExit(f"cannot list {dest}; nothing uploaded: {(r.stderr or '').strip()[:300]}")


def publish(run_dir: Path, execute: bool) -> dict:
    run_dir = Path(run_dir)
    rel = files_of(run_dir)
    man = manifest(run_dir, rel)
    (run_dir / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    dest = man["destination"]
    if not execute:
        return {"executed": False, **man}
    if not prefix_is_empty(dest):
        raise SystemExit(f"{dest} already holds objects; nothing uploaded (create-only)")
    for r in rel + ["manifest.json"]:
        res = gcloud("cp", "--no-clobber", str(run_dir / r), dest + r)
        if res.returncode != 0:
            raise SystemExit(f"upload of {r} failed: {(res.stderr or '').strip()[:300]}")
    with tempfile.TemporaryDirectory() as td:
        for r in rel + ["manifest.json"]:
            local = Path(td) / r
            local.parent.mkdir(parents=True, exist_ok=True)
            res = gcloud("cp", dest + r, str(local))
            want = sha256(run_dir / r)
            if res.returncode != 0 or sha256(local) != want:
                raise SystemExit(f"read-back of {dest + r} failed or differs from the local file")
    return {"executed": True, "manifest_sha256": sha256(run_dir / "manifest.json"), **man}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.publish")
    ap.add_argument("--run-dir", required=True, type=Path)
    ap.add_argument("--execute", action="store_true", help="upload; without it, only write manifest.json and print the plan")
    a = ap.parse_args(argv)
    out = publish(a.run_dir, a.execute)
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
