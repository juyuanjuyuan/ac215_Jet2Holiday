"""Compare a reproduction run of the extraction (config/extraction_sample.yaml, run in src/extract/Dockerfile.run) with the ext_doc_v1
records of the same filings (data/sample/extractions/ext_doc_v1.records.jsonl).

    python -m src.extract.repro_compare [--run-dir ingest_outputs/extractions/ext_doc_v1_sample-pilot/shard_1]

Per filing it checks that the run used ext_doc_v1's exact prompts (prompt and verifier-prompt sha256 equal to the reference records'),
that every new record passes schema v0 (`src.extract.schema.errors`), and that the new and the reference propositions are the same set,
matched on what the resolver scores: metric family and basis, target period, comparison, direction and magnitude (op, value, low,
high, unit). An LLM run is not byte-identical, so ids, order and wording (`raw_span`, offsets) are not compared. Exit 0 when every
filing matches, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from src.extract import schema

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / "data/sample/extractions/ext_doc_v1.records.jsonl"
RUN_DIR = ROOT / "ingest_outputs/extractions/ext_doc_v1_sample-pilot/shard_1"


def key(r: dict) -> tuple:
    m, mag, tp, cmp = r.get("metric") or {}, r.get("magnitude") or {}, r.get("target_period") or {}, r.get("comparison") or {}
    return (m.get("family"), m.get("basis"), tp.get("label"), cmp.get("type"), cmp.get("base_period"), r.get("direction"),
            mag.get("op"), mag.get("value"), mag.get("low"), mag.get("high"), mag.get("unit"))


def compare(run_dir: Path, reference: Path = REFERENCE) -> tuple[bool, list[str]]:
    ref: dict[str, list[dict]] = {}
    for line in reference.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            ref.setdefault(r["source"]["accession"], []).append(r)
    lines, ok = [], True
    outputs = sorted(p for p in run_dir.glob("*.json") if not p.name.startswith("."))
    if not outputs:
        return False, [f"no filing outputs in {run_dir}"]
    for p in outputs:
        out = json.loads(p.read_text())
        acc, new, old = out["accession"], out["records"], ref.get(out["accession"], [])
        problems = []
        if out["status"] != "ok":
            problems.append(f"status {out['status']}")
        # ext_doc_v1 records: extractor.prompt_sha256 and extractor.parameters.verify_prompt_sha256
        ref_prompts = {(r["extractor"].get("prompt_sha256"), (r["extractor"].get("parameters") or {}).get("verify_prompt_sha256")) for r in old}
        if ref_prompts and (out["prompt_sha256"], out["verify_prompt_sha256"]) not in ref_prompts:
            problems.append("prompts differ from ext_doc_v1's")
        invalid = [r["proposition_id"] for r in new if schema.errors(r)]
        if invalid:
            problems.append(f"{len(invalid)} records fail schema {schema.SCHEMA_VERSION}")
        a, b = Counter(map(key, new)), Counter(map(key, old))
        only_new, only_old = a - b, b - a
        if not old:
            problems.append("no ext_doc_v1 reference records for this filing")
        if only_new or only_old:
            problems.append(f"{sum(only_new.values())} propositions only in this run, {sum(only_old.values())} only in ext_doc_v1")
        ok &= not problems
        lines.append(f"{acc} {out['meta']['ticker']} {out['meta']['form']}: {len(new)} records vs {len(old)} in ext_doc_v1, "
                     f"{sum((a & b).values())} matched; {out['model']}, ${out['cost_usd']}: " + ("MATCH" if not problems else "; ".join(problems)))
        for k in sorted(only_new, key=str):
            lines.append(f"  only in this run:   {k}")
        for k in sorted(only_old, key=str):
            lines.append(f"  only in ext_doc_v1: {k}")
    return ok, lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", type=Path, default=RUN_DIR)
    ap.add_argument("--reference", type=Path, default=REFERENCE)
    a = ap.parse_args(argv)
    ok, lines = compare(a.run_dir, a.reference)
    print("\n".join(lines))
    print("reproduction: " + ("every filing matches ext_doc_v1" if ok else "differences above"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
