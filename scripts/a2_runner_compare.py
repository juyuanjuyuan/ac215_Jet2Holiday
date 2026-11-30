"""ADR-0017 A2 comparison of a new extraction runner (M5-04.9, amendment of 2026-11-27: the refresh image's Claude Code CLI with
longtimenos' Claude Code token, `claude setup-token`, instead of a person's interactive login).

    uv run --project src/extract python scripts/a2_runner_compare.py \
        --reference ingest_outputs/extractions_gcs/ext_doc_v1_inc20261123/shard_1.records.jsonl \
        --shards data/extraction/shards_a2_token.json \
        --run-dir <out>/ext_doc_v1_a2token_r1-pilot/shard_1 --run-dir <out>/ext_doc_v1_a2token_r2-pilot/shard_1

The new runner extracts the same filings twice (r1, r2). An LLM run is not repeatable, so the two runs of the new runner already
differ; that difference is the yardstick. Propositions are matched as in `src.extract.repro_compare` (what the resolver scores:
metric family and basis, target period, comparison, direction, magnitude), and a pair of runs agrees by the Dice share
2 x matched / (propositions in A + propositions in B), summed over the filings.

The runner passes when every filing of both runs is `ok`, every record passes the schema, both runs used the reference's prompt,
verifier-prompt and examples sha256 and model, and each run agrees with the reference at least as well as the two runs agree with each
other, minus `--margin` (0.05). Exit 0 on pass, 1 otherwise. Prints one JSON object.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # run as a file from the repo root, as scripts/d25_shards.py
from src.extract import schema  # noqa: E402
from src.extract.repro_compare import key  # noqa: E402


def load_reference(path: Path) -> tuple[dict[str, list[dict]], dict]:
    by: dict[str, list[dict]] = {}
    for line in path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            by.setdefault(r["source"]["accession"], []).append(r)
    manifest = path.with_name(path.name.replace(".records.jsonl", ".manifest.json"))
    return by, (json.loads(manifest.read_text()) if manifest.exists() else {})


def load_run(run_dir: Path) -> dict[str, dict]:
    return {o["accession"]: o for o in (json.loads(p.read_text()) for p in sorted(run_dir.glob("*.json")) if not p.name.startswith("."))}


def agreement(a: dict[str, list[dict]], b: dict[str, list[dict]], accessions: list[str]) -> dict:
    matched = n_a = n_b = 0
    for acc in accessions:
        ca, cb = Counter(map(key, a.get(acc, []))), Counter(map(key, b.get(acc, [])))
        matched += sum((ca & cb).values()); n_a += sum(ca.values()); n_b += sum(cb.values())
    return {"matched": matched, "n_a": n_a, "n_b": n_b, "dice": round(2 * matched / (n_a + n_b), 4) if n_a + n_b else 1.0}


def compare(reference: Path, shards: Path, run_dirs: list[Path], margin: float = 0.05) -> dict:
    ref, manifest = load_reference(reference)
    accessions = sorted(json.loads(shards.read_text())["shards"]["1"])
    runs = [load_run(d) for d in run_dirs]
    expect = {k: manifest.get(k) for k in ("prompt_sha256", "verify_prompt_sha256", "examples_sha256", "model")}
    problems: list[str] = []
    for name, run in zip(("r1", "r2"), runs):
        missing = [a for a in accessions if a not in run]
        if missing:
            problems.append(f"{name}: {len(missing)} filings without output")
        for acc, o in run.items():
            if o["status"] != "ok":
                problems.append(f"{name} {acc}: status {o['status']}")
            got = {k: o.get(k) for k in expect}
            bad = [k for k in expect if expect[k] and got[k] != expect[k]]
            if bad:
                problems.append(f"{name} {acc}: {', '.join(bad)} differ from the reference run")
            invalid = [r["proposition_id"] for r in o["records"] if schema.errors(r)]
            if invalid:
                problems.append(f"{name} {acc}: {len(invalid)} records fail schema {schema.SCHEMA_VERSION}")
    recs = [{a: o["records"] for a, o in run.items()} for run in runs]
    pairs = {"r1_vs_reference": agreement(recs[0], ref, accessions), "r2_vs_reference": agreement(recs[1], ref, accessions),
             "r1_vs_r2": agreement(recs[0], recs[1], accessions)}
    floor = round(pairs["r1_vs_r2"]["dice"] - margin, 4)
    for p in ("r1_vs_reference", "r2_vs_reference"):
        if pairs[p]["dice"] < floor:
            problems.append(f"{p}: Dice {pairs[p]['dice']} below r1_vs_r2 {pairs['r1_vs_r2']['dice']} minus {margin}")
    per_filing = [{"accession": a, "reference": len(ref.get(a, [])), "r1": len(recs[0].get(a, [])), "r2": len(recs[1].get(a, []))}
                  for a in accessions]
    cost = [round(sum(float(o.get("cost_usd") or 0) for o in run.values()), 2) for run in runs]
    return {"filings": len(accessions), "pairs": pairs, "margin": margin, "floor": floor, "cost_usd": {"r1": cost[0], "r2": cost[1]},
            "per_filing": per_filing, "problems": problems, "passed": not problems}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--reference", type=Path, required=True)
    ap.add_argument("--shards", type=Path, required=True)
    ap.add_argument("--run-dir", type=Path, action="append", required=True)
    ap.add_argument("--margin", type=float, default=0.05)
    a = ap.parse_args(argv)
    if len(a.run_dir) != 2:
        ap.error("give --run-dir twice (r1 and r2)")
    out = compare(a.reference, a.shards, a.run_dir, a.margin)
    print(json.dumps(out, indent=1))
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
