"""M5-03 in GitHub Actions (.github/workflows/ml-workflow.yml, docs/ci-credentials.md): what the workflow runs between the checkout and
the Vertex AI submission. Read-only on the bucket; the held-out split is never read (the predictor and the gate read development rows
through `split.read_split`).

    python -m src.predict.ci newest-labels                     # the newest current label run in data_versions.yaml
    python -m src.predict.ci inputs --labels-run <id> --dest <dir>     # its labels, processed tables and record files, as its manifest lists
    python -m src.predict.ci current --dest <dir>              # the model the newest pointer names: its run.json and metrics.json
    python -m src.predict.ci should-retrain --labels-run <id>  # prints `retrain` when that label file is not the current model's
    python -m src.predict.ci evaluate --inputs <dir> --current <dir> --out <dir>   # the candidate --evaluate-only, then steps.gate
    python -m src.predict.ci budget                            # M5-03.8: exit 1 when the 7-day pipeline cap (config/ml_workflow.yaml) is used up

Every download is checked against the label manifest's sha256 (labels, processed tables, records).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

BUCKET = "gs://claimledger"
POINTERS = f"{BUCKET}/models/_pointers/predictor/"
PROCESSED_FILES = ("dim_company.parquet", "filing_context.parquet", "fin_periods.parquet", "sentences.parquet")
ROOT = Path(__file__).resolve().parents[2]
LABEL_RUN = re.compile(r"^labels_(\d{8})_r(\d+)$")
PIPELINE_ROOT = f"{BUCKET}/runs/vertex_pipelines/"
PIPELINE_RUN = re.compile(r"claimledger-predictor-train-(\d{14})/?$")   # KFP's job directory: the pipeline name and its UTC start time
LIMITS = Path(__file__).parent / "config" / "ml_workflow.yaml"


def _gcloud(*args: str) -> str:
    return subprocess.run(["gcloud", "storage", *args], capture_output=True, text=True, check=True).stdout


def _ls(url: str) -> str:
    """`gcloud storage ls`, with an empty prefix as an empty listing (gcloud exits 1 on "matched no objects")."""
    r = subprocess.run(["gcloud", "storage", "ls", url], capture_output=True, text=True)
    if r.returncode and "matched no objects" not in r.stderr:
        raise subprocess.CalledProcessError(r.returncode, r.args, r.stdout, r.stderr)
    return r.stdout if r.returncode == 0 else ""


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def newest_labels(versions: Path = ROOT / "data_versions.yaml") -> str:
    """The newest label run in data_versions.yaml: the largest labels_<YYYYMMDD>_r<N> among the `labels*` layers with status `current`.
    (The `labels` layer itself names the run the M3 consumers read, which can be older.)"""
    layers = yaml.safe_load(versions.read_text())["layers"]
    runs = [(m.group(1), int(m.group(2)), m.group(0)) for k, v in layers.items()
            if k.startswith("labels") and v.get("status") == "current" and (m := LABEL_RUN.match(str(v.get("id", ""))))]
    if not runs:
        raise SystemExit("STOP: no current label run in data_versions.yaml")
    return max(runs)[2]


def record_objects(manifest: dict) -> list[tuple[str, str, str]]:
    """(run, file, sha256) of every extraction record file the label run was built from, as its manifest lists them."""
    return [(run, name, sha) for run, files in sorted(manifest["extraction_inputs"].items()) for name, sha in sorted(files.items())]


def inputs(labels_run: str, dest: Path, cp=None) -> dict:
    """Download the label run's inputs into dest (labels/, processed/, extractions/<run>/) and check each file's sha256."""
    cp = cp or (lambda src, dst: _gcloud("cp", src, str(dst)))
    lab = dest / "labels"
    lab.mkdir(parents=True, exist_ok=True)
    cp(f"{BUCKET}/labels/{labels_run}/manifest.json", lab / "manifest.json")
    cp(f"{BUCKET}/labels/{labels_run}/labels.parquet", lab / "labels.parquet")
    manifest = json.loads((lab / "manifest.json").read_text())
    want = {lab / "labels.parquet": manifest["outputs"]["labels.parquet"]}
    proc = dest / "processed"
    proc.mkdir(exist_ok=True)
    for name in PROCESSED_FILES:
        cp(f"{BUCKET}/processed/{manifest['processed_run']}/{name}", proc / name)
        if name in manifest.get("processed_inputs", {}):
            want[proc / name] = manifest["processed_inputs"][name]
    for run, name, sha in record_objects(manifest):
        d = dest / "extractions" / run
        d.mkdir(parents=True, exist_ok=True)
        shard = name.split(".")[0]                                   # shard_1.records.jsonl -> extractions/<run>/shard_1/
        cp(f"{BUCKET}/extractions/{run}/{shard}/{name}", d / name)
        want[d / name] = sha
    bad = [str(p) for p, sha in want.items() if _sha256(p) != sha]
    if bad:
        raise SystemExit(f"STOP: sha256 differs from the label manifest for {bad}")
    return {"labels_run": labels_run, "processed_run": manifest["processed_run"], "files_checked": len(want),
            "records": [str(dest / "extractions" / r / n) for r, n, _ in record_objects(manifest)]}


def newest_pointer(listing: str) -> str | None:
    names = sorted(line.strip() for line in listing.splitlines() if line.strip().endswith(".json"))
    return names[-1] if names else None


def current(dest: Path, ls=None, cat=None, cp=None) -> dict:
    """The model the newest pointer names: its pointer record, and its run.json and metrics.json downloaded into dest."""
    ls, cat = ls or _ls, cat or (lambda url: _gcloud("cat", url))
    cp = cp or (lambda src, dst: _gcloud("cp", src, str(dst)))
    ptr = newest_pointer(ls(POINTERS))
    if ptr is None:
        raise SystemExit(f"STOP: no pointer under {POINTERS} (write the first one with steps promote --first)")
    record = json.loads(cat(ptr))
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("run.json", "metrics.json"):
        cp(f"{BUCKET}/models/{record['run_id']}/{name}", dest / name)
    return record


def should_retrain(labels_sha256: str, pointer: dict) -> bool:
    """A retrain is due when the newest label file is not the one the current model was trained on."""
    return labels_sha256 != pointer.get("labels_sha256")


def runs_in_window(listing: str, now: dt.datetime, days: int = 7) -> list[str]:
    """Pipeline job directories (from a recursive-enough listing of the pipeline root) that started in the last `days` days."""
    since = now - dt.timedelta(days=days)
    out = []
    for line in listing.splitlines():
        m = PIPELINE_RUN.search(line.strip())
        if m and dt.datetime.strptime(m.group(1), "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc) >= since:
            out.append(m.group(1))
    return sorted(set(out))


def budget(listing: str, now: dt.datetime, limits: Path = LIMITS) -> dict:
    cap = int(yaml.safe_load(limits.read_text())["max_pipeline_runs_per_7_days"])
    runs = runs_in_window(listing, now)
    return {"runs_last_7_days": len(runs), "cap": cap, "allowed": len(runs) < cap, "runs": runs}


def evaluate(inp: Path, cur: Path, out: Path, records: list[str]) -> int:
    """The candidate (this commit, the frozen A0's specification) --evaluate-only on the label run, then the promotion gate."""
    from src.predict import predictor, steps
    labels, proc = inp / "labels" / "labels.parquet", inp / "processed"
    cand = out / "candidate"
    cli = ["--labels", str(labels), "--processed-dir", str(proc), "--records", *records, "--candidate", "A0", "--seed", "20261104",
           "--withdrawn", "reported_value", "--evaluate-only", "--out", str(cand)]
    if predictor.main(cli) != 0:
        return 1
    try:
        r = steps.gate(cand, cur, labels, str(proc), records, out / "gate")
    except steps.GateError as err:
        print(f"gate: {err}", file=sys.stderr)
        return 1
    print(f"gate: passed, pinball difference {r['paired_pinball']['difference [mean, 95% low, high]']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.ci")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("newest-labels")
    i = sub.add_parser("inputs"); i.add_argument("--labels-run", required=True); i.add_argument("--dest", type=Path, required=True)
    c = sub.add_parser("current"); c.add_argument("--dest", type=Path, required=True)
    s = sub.add_parser("should-retrain"); s.add_argument("--labels-run", required=True)
    sub.add_parser("budget")
    e = sub.add_parser("evaluate")
    e.add_argument("--inputs", type=Path, required=True); e.add_argument("--current", type=Path, required=True)
    e.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.cmd == "newest-labels":
        print(newest_labels())
    elif a.cmd == "inputs":
        r = inputs(a.labels_run, a.dest)
        (a.dest / "inputs.json").write_text(json.dumps(r, indent=1) + "\n")
        print(json.dumps({k: r[k] for k in ("labels_run", "processed_run", "files_checked")}))
    elif a.cmd == "current":
        print(json.dumps(current(a.dest)))
    elif a.cmd == "should-retrain":
        sha = json.loads(_gcloud("cat", f"{BUCKET}/labels/{a.labels_run}/manifest.json"))["outputs"]["labels.parquet"]
        ptr = newest_pointer(_ls(POINTERS))
        print("retrain" if ptr is None or should_retrain(sha, json.loads(_gcloud("cat", ptr))) else "skip")
    elif a.cmd == "budget":
        listing = _ls(f"{PIPELINE_ROOT}*/")                      # <project number>/claimledger-predictor-train-<UTC time>/
        r = budget(listing, dt.datetime.now(dt.timezone.utc))
        print(json.dumps(r))
        return 0 if r["allowed"] else 1
    else:
        recs = json.loads((a.inputs / "inputs.json").read_text())["records"]
        return evaluate(a.inputs, a.current, a.out, recs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
