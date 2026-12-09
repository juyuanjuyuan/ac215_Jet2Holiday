"""M5-04.9: the decisions of the weekly refresh (deploy/refresh/refresh.sh runs the steps; this module decides and records).

ADR-0017 amendment of 2026-11-24. The weekly run carries new SEC filings to the served predictions: ingest, audit, processed run,
extraction of the new filings, withdrawal readers, label run, rescoring (A0, B2p, the unified TabPFN 3.5 families model), a create-only
serving run, and a Cloud Run release that takes traffic only when its checks pass. Every decision a person made by hand on
2026-11-23/24 (docs/runbooks/incremental-update.md) is a function here, so it is tested offline:

  plan         the run ids of this run from the date and the ids already in the bucket (create-only: never reuse an id)
  extraction   whether to extract the new filings: the USD cap (A4 as amended), the Claude Code token, the A2 comparison
  withdrawals  the withdrawal candidates that no earlier answer covers (matched by accession and sent_id, not candidate_id)
  label-args   the label_store build arguments: every earlier extraction run plus this run's, the fixed evidence inputs
  model-a0     the value model to serve: the run the newest promotion pointer names (ADR-0047 item 6), else the state's a0
  gate         the release decision: held-out access log unchanged, sha256 checks, row counts, smoke test
  next-state   the state the next run starts from (written to gs://claimledger/runs/refresh/<run id>/state.json)

Every subcommand prints one JSON object on stdout. No bucket access here: refresh.sh passes listings and files in.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import yaml

KINDS = {"refresh": "refresh", "audit": "audit", "processed": "proc", "labels": "labels", "serving": "serving"}
EXT_PREFIX = "ext_doc_v1_vx"            # A2: a runner switch is a new run id; the Vertex AI runner's weekly runs share this prefix
ROW_DROP_LIMIT = 0.5                    # gate: a table may not shrink below half of the serving run's row count


def run_id(prefix: str, day: dt.date, existing: set[str]) -> str:
    """`<prefix>_<YYYYMMDD>_r<n>` with the smallest n not in `existing` (ids are never reused: create-only)."""
    n = 1
    while f"{prefix}_{day:%Y%m%d}_r{n}" in existing:
        n += 1
    return f"{prefix}_{day:%Y%m%d}_r{n}"


def plan(day: dt.date, existing: set[str]) -> dict:
    ids = {k: run_id(p, day, existing) for k, p in KINDS.items()}
    n = 1
    while f"{EXT_PREFIX}{day:%Y%m%d}_r{n}" in existing:
        n += 1
    ids["extraction"] = f"{EXT_PREFIX}{day:%Y%m%d}_r{n}"
    return ids


def extraction(n_filings: int, usd_per_filing: float, cap_usd: float, token_present: bool, comparison_passed: bool) -> dict:
    """Whether this run extracts its new filings. Extraction is skipped (and the run goes on with the earlier extractions, so the label
    run still resolves the open claims the new filings report) when there is nothing new, the Claude Code token is missing (ADR-0017
    amendment of 2026-11-27), or the A2
    comparison has not passed; the run stops and waits for a person when the estimate exceeds the cap."""
    est = round(n_filings * usd_per_filing, 2)
    out = {"filings": n_filings, "estimate_usd": est, "cap_usd": cap_usd}
    if n_filings == 0:
        return {**out, "action": "skip", "reason": "no new in-scope filing"}
    if not token_present:
        return {**out, "action": "skip", "reason": "no Claude Code token (Secret Manager claude-code-oauth-token)"}
    if not comparison_passed:
        return {**out, "action": "skip", "reason": "the ADR-0017 A2 comparison of the token runner has not passed"}
    if est > cap_usd:
        return {**out, "action": "stop", "reason": f"estimate USD {est} exceeds the cap of USD {cap_usd}: a person decides"}
    return {**out, "action": "extract", "reason": "within the cap"}


def withdrawals(scan_rows: list[dict], answers: list[dict], prefix: str) -> list[dict]:
    """Scan rows no earlier answer covers, by (accession, sent_id): `candidate_id` is a running number and shifts between scans. The new
    rows get the ids `<prefix>_w<nnnnn>`, numbered after the answers, as on 2026-11-24 (`inc20261123_w00354`)."""
    seen = {(a["accession"], a["sent_id"]) for a in answers}
    new = [dict(r) for r in scan_rows if (r["accession"], r["sent_id"]) not in seen]
    for k, r in enumerate(new, start=len(answers) + 1):
        r["candidate_id"] = f"{prefix}_w{k:05d}"
    return new


def label_args(state: dict, processed_dir: str, label_run: str, ext_dirs: dict[str, str], withdrawals_path: str, out_dir: str) -> list[str]:
    """`label_store build` arguments: schema v5 with the capex rule (rule resolve_v5), one --extraction per run (every earlier run of
    the state plus this run's, each a local directory of shard_*.records.jsonl), the withdrawal answers and the fixed evidence inputs."""
    runs = list(state["extraction_runs"]) + [r for r in ext_dirs if r not in state["extraction_runs"]]
    missing = [r for r in runs if r not in ext_dirs]
    if missing:
        raise SystemExit(f"STOP: no local records for extraction runs {missing}")
    args = ["build", "--schema", "label_store_v5", "--capex-rule", "--label-run-id", label_run, "--processed-dir", processed_dir,
            "--withdrawals", withdrawals_path]
    for d in state["company_release"]:
        args += ["--company-release", d]
    for d in state["non_numeric"]:
        args += ["--non-numeric", d]
    for r in runs:
        args += ["--extraction", f"{r}={ext_dirs[r].rstrip('/')}/*.records.jsonl"]
    return args + ["--out-dir", out_dir]


def model_a0(state: dict, pointer_names: list[str], pointer: dict | None) -> dict:
    """The value model this run serves (M5-03.6). ADR-0047 item 6: the newest pointer under models/_pointers/predictor/ names the model
    in service, and a rollback is a newer pointer naming an earlier run. Pointer names start with their UTC time, so the newest is the
    largest name. `pointer` is that newest pointer's JSON. With no pointer the state's a0 is served (the frozen A0, as before)."""
    names = sorted(n.rstrip("/").rsplit("/", 1)[-1] for n in pointer_names if n.strip().endswith(".json"))
    if not names:
        return {"a0": state["models"]["a0"], "source": "state", "pointer": None}
    if pointer is None:
        raise SystemExit(f"STOP: the newest pointer {names[-1]} was listed but not read")
    run = str(pointer.get("run_id") or "")
    if not run or not names[-1].endswith(f"_{run}.json"):
        raise SystemExit(f"STOP: pointer {names[-1]} names run {run!r}, which its file name does not end with")
    return {"a0": run, "source": "pointer", "pointer": names[-1], "model_version": pointer.get("model_version"),
            "promoted_at": pointer.get("promoted_at"), "labels_sha256": pointer.get("labels_sha256")}


def gate(checks: dict, previous_rows: dict[str, int]) -> dict:
    """The release decision. `checks`: heldout_lines_before/after, sha256_ok, smoke_failed, smoke_total, rows {table: n}.
    Traffic moves only if every check passes; otherwise the serving revision keeps all traffic."""
    fail = []
    if checks.get("heldout_lines_before") != checks.get("heldout_lines_after"):
        fail.append("the held-out access log changed")
    if not checks.get("sha256_ok"):
        fail.append("an input's sha256 does not match its manifest")
    if checks.get("smoke_total", 0) == 0 or checks.get("smoke_failed", 1) != 0:
        fail.append(f"smoke test: {checks.get('smoke_failed')} of {checks.get('smoke_total')} checks failed")
    for t, n in checks.get("rows", {}).items():
        prev = previous_rows.get(t)
        if n <= 0:
            fail.append(f"{t}: no rows")
        elif prev and n < ROW_DROP_LIMIT * prev:
            fail.append(f"{t}: {n} rows, under half of the serving run's {prev}")
    return {"release": not fail, "failures": fail}


def next_state(state: dict, ids: dict, outcome: dict) -> dict:
    """The state the next run starts from: the new run ids of the steps that ran, the new extraction run and shard file if any, the
    new withdrawal answers, and the new serving run if it was released."""
    new = dict(state)
    new["run_id"] = ids["refresh"]
    new["ingest_since"] = outcome["ingest_started"]
    for k in ("audit_run", "processed_run", "label_run"):
        if outcome.get(k):
            new[k] = outcome[k]
    if outcome.get("extraction_run"):
        new["extraction_runs"] = list(state["extraction_runs"]) + [outcome["extraction_run"]]
        new["shard_files"] = list(state["shard_files"]) + [outcome["shard_file"]]
    if outcome.get("withdrawal_answers"):
        new["withdrawal_answers"] = outcome["withdrawal_answers"]
    if outcome.get("released"):
        new["serving_run"], new["serving_manifest_sha256"] = outcome["serving_run"], outcome["serving_manifest_sha256"]
    return new


def _read_csv(p: str) -> list[dict]:
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


def _read_jsonl(p: str) -> list[dict]:
    return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="weekly_refresh", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--date", required=True, help="YYYY-MM-DD (UTC) of the run")
    p.add_argument("--existing", required=True, help="file with one existing run id per line (bucket listings)")
    e = sub.add_parser("extraction")
    e.add_argument("--shard-csv", required=True, help="the new-filings shard of scripts/d25_shards.py --new (may be empty)")
    e.add_argument("--state", required=True)
    e.add_argument("--token-present", choices=["yes", "no"], required=True)
    e.add_argument("--comparison-passed", choices=["yes", "no"], required=True)
    w = sub.add_parser("withdrawals")
    w.add_argument("--scan", required=True, help="candidates.csv of withdrawal_scan.py on the new processed run")
    w.add_argument("--answers", required=True, help="the state's answers.jsonl")
    w.add_argument("--prefix", required=True, help="e.g. inc20261201")
    w.add_argument("--out", required=True, help="where the new candidates are written (CSV, the scan's columns)")
    la = sub.add_parser("label-args")
    la.add_argument("--state", required=True)
    la.add_argument("--processed-dir", required=True)
    la.add_argument("--label-run", required=True)
    la.add_argument("--ext-dir", action="append", required=True, help="RUN=DIR (local copy of the run's records)")
    la.add_argument("--withdrawals", required=True)
    la.add_argument("--out-dir", required=True)
    m = sub.add_parser("model-a0")
    m.add_argument("--state", required=True)
    m.add_argument("--pointers", required=True, help="file: the listing of gs://claimledger/models/_pointers/predictor/ (may be empty)")
    m.add_argument("--pointer", default=None, help="file: the newest pointer's JSON (required when the listing is not empty)")
    g = sub.add_parser("gate")
    g.add_argument("--checks", required=True, help="JSON file of the release checks")
    g.add_argument("--previous-rows", required=True, help="JSON file {table: rows} of the serving run")
    n = sub.add_parser("next-state")
    n.add_argument("--state", required=True)
    n.add_argument("--ids", required=True)
    n.add_argument("--outcome", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "plan":
        day = dt.date.fromisoformat(a.date)
        existing = {x.strip() for x in Path(a.existing).read_text().splitlines() if x.strip()}
        out = plan(day, existing)
    elif a.cmd == "extraction":
        st = yaml.safe_load(Path(a.state).read_text())
        rows = _read_csv(a.shard_csv) if Path(a.shard_csv).exists() and Path(a.shard_csv).stat().st_size else []
        out = extraction(len(rows), float(st["usd_per_filing"]), float(st["extraction_cap_usd"]), a.token_present == "yes",
                         a.comparison_passed == "yes")
    elif a.cmd == "withdrawals":
        scan = _read_csv(a.scan)
        new = withdrawals(scan, _read_jsonl(a.answers), a.prefix)
        cols = list(scan[0].keys()) if scan else ["candidate_id", "sent_id", "accession"]
        with open(a.out, "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=cols)
            wr.writeheader()
            wr.writerows(new)
        out = {"scan": len(scan), "new": len(new), "out": a.out}
    elif a.cmd == "label-args":
        st = yaml.safe_load(Path(a.state).read_text())
        dirs = dict(x.split("=", 1) for x in a.ext_dir)
        out = {"args": label_args(st, a.processed_dir, a.label_run, dirs, a.withdrawals, a.out_dir)}
    elif a.cmd == "model-a0":
        ptr = json.loads(Path(a.pointer).read_text()) if a.pointer and Path(a.pointer).stat().st_size else None
        out = model_a0(yaml.safe_load(Path(a.state).read_text()), Path(a.pointers).read_text().splitlines(), ptr)
    elif a.cmd == "gate":
        out = gate(json.loads(Path(a.checks).read_text()), json.loads(Path(a.previous_rows).read_text()))
    else:
        st = yaml.safe_load(Path(a.state).read_text())
        out = next_state(st, json.loads(Path(a.ids).read_text()), json.loads(Path(a.outcome).read_text()))
    json.dump(out, sys.stdout, indent=1)
    print()
    return 0 if a.cmd != "gate" or out["release"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
