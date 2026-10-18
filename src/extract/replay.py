"""Sample replay of the frozen extraction run (M2-01.3): what the `extract` container does in `make run`.

    uv run --project src/extract python -m src.extract.replay --records data/sample/extractions/ext_doc_v1.records.jsonl \
        --manifest data/sample/extractions/EXTRACTIONS.json --out-dir out/extract

No LLM call, no network, no credentials. `ext_doc_v1` itself was produced on the team's hosts by `src.extract.run` through the
Claude Code CLI (M2-05); this step only checks the committed sample of it before the resolver reads it. Exit 0 only if the records file
hashes to the manifest's `output_sha256`, holds `records` lines, every record passes schema v0 (`src.extract.schema.errors`), proposition
ids are unique and every record names the manifest's `source_run` as `extractor.version`. Writes `stage_status.json` (read by the api's
`/version`) and `replay_summary.json`. These checks are automated checks, not accuracy: no person verified the records (ADR-0010 rejected).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from src.extract import schema


def check(records_path: Path, manifest_path: Path) -> dict:
    """Summary of the checks; `ok` is true only if every hard check passed."""
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw = records_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    recs = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    invalid = {}
    for r in recs:
        errs = schema.errors(r)
        if errs:
            invalid[r.get("proposition_id", "<no id>")] = errs[:3]
    ids = Counter(r.get("proposition_id") for r in recs)
    dup = sorted(i for i, n in ids.items() if n > 1)
    run = man.get("source_run")
    other_run = sum((r.get("extractor") or {}).get("version") != run for r in recs)
    problems = []
    if sha != man.get("output_sha256"):
        problems.append(f"records sha256 {sha[:12]} != manifest output_sha256 {str(man.get('output_sha256'))[:12]}")
    if len(recs) != man.get("records"):
        problems.append(f"{len(recs)} records != manifest records {man.get('records')}")
    if invalid:
        problems.append(f"{len(invalid)} records fail schema {schema.SCHEMA_VERSION}")
    if dup:
        problems.append(f"{len(dup)} duplicate proposition ids")
    if other_run:
        problems.append(f"{other_run} records are not from {run}")
    cur = schema.schema_sha256()
    return {
        "ok": not problems,
        "problems": problems,
        "source_run": run,
        "records": len(recs),
        "records_sha256": sha,
        "schema_version": schema.SCHEMA_VERSION,
        "schema_sha256": cur,
        "records_with_current_schema_sha256": sum((r.get("extractor") or {}).get("schema_sha256") == cur for r in recs),
        "invalid_examples": dict(list(invalid.items())[:5]),
        "duplicate_ids": dup[:5],
        "companies": len({r.get("cik") for r in recs}),
        "by_family": dict(Counter((r.get("metric") or {}).get("family") for r in recs).most_common()),
        "scorable": sum(r.get("unscorable_reason") is None for r in recs),
        "by_tier": {str(k): v for k, v in sorted(Counter(r.get("resolvability_tier") for r in recs).items(), key=lambda kv: str(kv[0]))},
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--records", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    s = check(a.records, a.manifest)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    (a.out_dir / "replay_summary.json").write_text(json.dumps(s, indent=2, sort_keys=True) + "\n")
    status = {"stage": "extract", "implemented": True, "mode": "replay", "source_run": s["source_run"], "records": s["records"],
              "records_sha256": s["records_sha256"], "ok": s["ok"],
              "note": f"replay of the committed {s['source_run']} sample (no LLM call); the run itself was made on the team's hosts (M2-05)"}
    (a.out_dir / "stage_status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
    if not s["ok"]:
        print("extract replay FAILED: " + "; ".join(s["problems"]), file=sys.stderr)
        return 1
    print(f"extract replay: {s['records']} {s['source_run']} records, {s['companies']} companies, sha256 {s['records_sha256'][:12]} = manifest, "
          f"schema {s['schema_version']} valid, ids unique; {s['scorable']} scorable; by family {s['by_family']} -> {a.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
