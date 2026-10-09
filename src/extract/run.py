"""Run extraction baselines on the annotation seed sentences and record the run (M2-05.5).

    uv run --project src/extract --extra finbert python -m src.extract.run --run-id ext_20261009_r1 --baselines b0,b1
    uv run --project src/extract python -m src.extract.run --run-id ext_20261009_b0 --baselines b0          # no torch needed
    uv run --project src/extract python -m src.extract.run --compare ext_20261009_r1 ext_20261009_r2        # determinism check

Writes ingest_outputs/extract_runs/<run_id>/ (gitignored, create-only: an existing run id is refused):
  predictions_<baseline>.jsonl   one schema-v0 record per sentence, seed-file order
  metrics.json                   run record (config, seed, input hashes, code commit, environment, model ids) + counts,
                                 schema validity, B0-vs-B1 agreement, and scores against gold if any labels exist
Nothing is written to GCS.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

from . import evaluate, schema
from .baselines import finbert_fls, rules
from .common import CACHE_ROOT, CONFIG, RUNS_ROOT, code_record, dumps, environment_record, load_config, sha256_file
from .data import load_seed, read_jsonl

BASELINES = ("b0", "b1")


def summarize(records: list[dict]) -> dict:
    return {"n": len(records), "n_forward_looking": sum(r["is_forward_looking"] for r in records),
            "metric_family": dict(sorted(Counter(r["metric"]["family"] for r in records).items())),
            "direction": dict(sorted(Counter(r["direction"] for r in records).items())),
            "resolvability_tier": {str(k): v for k, v in sorted(Counter(r["resolvability_tier"] for r in records).items())},
            "basis": dict(sorted(Counter(r["metric"]["basis"] for r in records).items())),
            "comparison": dict(sorted(Counter(r["comparison"]["type"] for r in records).items())),
            "magnitude_source": dict(sorted(Counter(r["magnitude"]["source"] for r in records).items())),
            "fls_specificity": dict(sorted(Counter(str(r.get("fls_specificity")) for r in records).items()))}


def agreement(a: list[dict], b: list[dict], rows: list[dict]) -> dict:
    """B0 vs B1 on the forward-looking decision, overall and by section (B1 only changes that field)."""
    pairs = Counter((x["is_forward_looking"], y["is_forward_looking"]) for x, y in zip(a, b))
    by_section: dict = {}
    for x, y, r in zip(a, b, rows):
        s = by_section.setdefault(r["section"], {"n": 0, "agree": 0, "b1_not_fls": 0})
        s["n"] += 1
        s["agree"] += int(x["is_forward_looking"] == y["is_forward_looking"])
        s["b1_not_fls"] += int(not y["is_forward_looking"])
    n = sum(pairs.values())
    return {"n": n, "agree": pairs[(True, True)] + pairs[(False, False)],
            "rate": (pairs[(True, True)] + pairs[(False, False)]) / n if n else None,
            "table_b0_b1": {f"b0={k[0]}|b1={k[1]}": v for k, v in sorted(pairs.items())}, "by_section": dict(sorted(by_section.items()))}


def write_jsonl(path: Path, records: list[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(dumps(r) + "\n")


def run(args, cfg: dict) -> int:
    run_dir = Path(args.processed_dir) if args.processed_dir else CACHE_ROOT / cfg["processed_run"]
    out = Path(args.out_root) / args.run_id
    if out.exists():
        print(f"refused: {out} exists (runs are create-only; pick a new run id)", file=sys.stderr)
        return 2
    inputs = {"sentences": run_dir / "sentences.parquet", "manifest": run_dir / "manifest.json",
              "seed_strata": run_dir / "qc" / "seed_strata.json", "seed_file": run_dir / cfg["seed_file"]}
    missing = [str(p) for p in inputs.values() if not p.exists()]
    if missing:
        print("missing inputs (see src/extract/README.md, 'Inputs'):\n  " + "\n  ".join(missing), file=sys.stderr)
        return 2
    manifest_run = json.loads(inputs["manifest"].read_text()).get("run_id")
    if manifest_run != cfg["processed_run"]:
        print(f"refused: local manifest is run {manifest_run!r}, config expects {cfg['processed_run']!r}", file=sys.stderr)
        return 2
    baselines = [b.strip() for b in args.baselines.split(",") if b.strip()]
    unknown = sorted(set(baselines) - set(BASELINES))
    if unknown:
        print(f"unknown baselines {unknown}; available: {BASELINES}", file=sys.stderr)
        return 2

    t_start = time.time()
    rows = load_seed(run_dir, cfg["seed_file"])
    if args.limit:
        rows = rows[:args.limit]
    gold_rows = rows
    if args.gold:
        by_id = {g["sent_id"]: g for g in read_jsonl(Path(args.gold))}
        gold_rows = [{**r, "annotation": (by_id.get(r["sent_id"]) or {}).get("annotation")} for r in rows]
    weights = evaluate.weights_from_strata(json.loads(inputs["seed_strata"].read_text()))

    out.mkdir(parents=True)
    record: dict = {"run_id": args.run_id, "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                    "config": cfg, "config_sha256": sha256_file(Path(args.config)), "seed": cfg["seed"], "limit": args.limit,
                    "data_versions": {"processed_run": cfg["processed_run"], "annotation_export": cfg["seed_file"],
                                      "gold_file": args.gold, **{f"{k}_sha256": sha256_file(p) for k, p in inputs.items()}},
                    "code": code_record(), "environment": environment_record(), "baselines": {}}
    preds: dict[str, list[dict]] = {}
    for b in baselines:
        t0 = time.time()
        info: dict = {}
        if b == "b0":
            recs = [rules.parse(r) for r in rows]
            info["model"] = None
        else:
            fc = cfg["finbert_fls"]
            clf = finbert_fls.FinbertFls(fc["model_id"], fc["revision"], fc["labels"], fc["batch_size"], fc["max_length"], cfg["seed"])
            recs = finbert_fls.parse_batch(rows, clf)
            info["model"] = {"model_id": fc["model_id"], "revision": fc["revision"], "license_note": fc["license_note"],
                             "max_length": fc["max_length"], "n_truncated": clf.n_truncated}
        invalid = {r["proposition_id"]: errs for r in recs if (errs := schema.errors(r))}
        write_jsonl(out / f"predictions_{b}.jsonl", recs)
        preds[b] = recs
        info.update({"wall_seconds": round(time.time() - t0, 2), "schema_valid": len(recs) - len(invalid), "schema_invalid": len(invalid),
                     "schema_validity_rate": (len(recs) - len(invalid)) / len(recs) if recs else None,
                     "invalid_examples": dict(list(sorted(invalid.items()))[:10]), "summary": summarize(recs),
                     "scores": evaluate.score({r["source"]["sent_id"]: r for r in recs}, gold_rows, weights,
                                              cfg["evaluation"]["bootstrap_samples"], cfg["seed"], cfg["evaluation"]["ci"])})
        record["baselines"][b] = info
        print(f"{b}: n={len(recs)} valid={info['schema_valid']} fls={info['summary']['n_forward_looking']} "
              f"labelled={info['scores']['n_labelled']} {info['wall_seconds']}s")
    if "b0" in preds and "b1" in preds:
        record["agreement_b0_b1_forward_looking"] = agreement(preds["b0"], preds["b1"], rows)
        a = record["agreement_b0_b1_forward_looking"]
        print(f"b0 vs b1 forward-looking agreement: {a['agree']}/{a['n']} = {a['rate']:.3f}")
    record["wall_seconds_total"] = round(time.time() - t_start, 2)
    (out / "metrics.json").write_text(json.dumps(record, indent=2, sort_keys=True, default=str) + "\n")
    print(f"run {args.run_id} -> {out}")
    return 0 if all(v["schema_invalid"] == 0 for v in record["baselines"].values()) else 1


def _same(a, b, tol: float) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and math.isclose(a, b, rel_tol=0, abs_tol=tol)
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k], tol) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y, tol) for x, y in zip(a, b))
    return a == b


def compare(root: Path, run_a: str, run_b: str, tol: float) -> int:
    """Per baseline: byte-identical files, or equal within tol on every float; prints what differs."""
    rc = 0
    for f in sorted((root / run_a).glob("predictions_*.jsonl")):
        g = root / run_b / f.name
        if not g.exists():
            print(f"{f.name}: missing in {run_b}")
            rc = 1
            continue
        if f.read_bytes() == g.read_bytes():
            print(f"{f.name}: byte-identical")
            continue
        a, b = read_jsonl(f), read_jsonl(g)
        bad = [x["proposition_id"] for x, y in zip(a, b) if not _same(x, y, tol)] + (["<length differs>"] if len(a) != len(b) else [])
        print(f"{f.name}: {'equal within ' + str(tol) if not bad else f'{len(bad)} records differ, e.g. {bad[:3]}'}")
        rc |= int(bool(bad))
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Claim Ledger extract: baselines on the annotation seed sentences (M2-05)")
    ap.add_argument("--run-id", help="new run id, e.g. ext_20261009_r1")
    ap.add_argument("--baselines", default="b0,b1", help=f"comma list of {BASELINES}")
    ap.add_argument("--config", default=str(CONFIG))
    ap.add_argument("--processed-dir", help="local copy of processed/<run_id>/ (default ingest_outputs/extract_cache/<processed_run>/)")
    ap.add_argument("--gold", help="jsonl with sent_id + annotation (seed-file format) to score against; default: the seed file's own annotations")
    ap.add_argument("--limit", type=int, help="first N seed sentences only (smoke test)")
    ap.add_argument("--out-root", default=str(RUNS_ROOT))
    ap.add_argument("--compare", nargs=2, metavar=("RUN_A", "RUN_B"), help="compare the predictions of two existing runs")
    ap.add_argument("--tol", type=float, default=1e-6)
    args = ap.parse_args(argv)
    if args.compare:
        return compare(Path(args.out_root), *args.compare, args.tol)
    if not args.run_id:
        ap.error("--run-id is required unless --compare is given")
    return run(args, load_config(Path(args.config)))


if __name__ == "__main__":
    sys.exit(main())
