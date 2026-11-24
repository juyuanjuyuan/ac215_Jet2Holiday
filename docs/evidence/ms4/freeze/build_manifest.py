"""M4-01.6: the freeze manifest of the M4-01 candidates for M4-02 (A0, B2p, B2), with every input's hash.

    PYTHONPATH=. src/predict/.venv/bin/python docs/evidence/ms4/freeze/build_manifest.py \\
        --a0 ingest_outputs/predict_m401/m401_A0_frozen_20261121_r1 --b2p ingest_outputs/predict_local/m401_B2p_frozen_20261121_r1 \\
        --b2 ingest_outputs/predict_local/m401w_freeze_B2 --out docs/evidence/ms4/freeze/freeze_manifest.json

The re-freeze on labels_20261123_r2 (2026-11-23) adds `--protocol` (the D-1 change) and names its own directories:
    ... --a0 ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1 --b2p ingest_outputs/predict_local/m401_B2p_frozen_20261123_r1 \\
        --b2 ingest_outputs/predict_local/m401r2_freeze_B2 --protocol '<text>' --out docs/evidence/ms4/freeze_20261123/freeze_manifest.json

Reads the three run directories, the first line of each extraction record file (its `extractor` block) and the LLM outcome baseline's
configuration. It reads no label row. It stops if the candidates were built from different label or record files.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.predict import predictor

LLM_FILES = ["src/predict/config/llm.yaml", "src/predict/llm.py"]


def load(p: Path) -> dict:
    return json.loads(p.read_text())


def files(d: Path, names: list[str]) -> dict:
    return {n: {"sha256": predictor.sha256(d / n), "bytes": (d / n).stat().st_size} for n in names}


def extractors(record_files: list[str]) -> list[dict]:
    """The distinct extractor configurations of the record files (the per-chunk `input_sha256` and `origin` left out)."""
    out: list[dict] = []
    for f in record_files:
        with open(f) as fh:
            ex = json.loads(fh.readline())["extractor"]
        ex = {k: v for k, v in ex.items() if k != "input_sha256"}
        ex["parameters"] = {k: v for k, v in ex["parameters"].items() if k != "origin"}
        hit = next((o for o in out if o["extractor"] == ex), None)
        if hit is None:
            out.append(hit := {"extractor": ex, "record_files": []})
        hit["record_files"].append(f)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a0", type=Path, required=True)
    ap.add_argument("--b2p", type=Path, required=True)
    ap.add_argument("--b2", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--protocol", default="docs/experiments/ms4-predictor-protocol.md (sections 4 and 6; D-2 as changed on 2026-11-21)")
    a = ap.parse_args(argv)
    before = predictor.heldout_log_lines()
    a0, a0m = load(a.a0 / "run.json"), load(a.a0 / "manifest.json")
    b2p, b2pm, b2 = load(a.b2p / "run.json"), load(a.b2p / "manifest.json"), load(a.b2 / "run.json")
    labels = {a0["inputs"]["labels_sha256"], b2p["inputs_sha256"]["labels"], b2["inputs_sha256"]["labels"]}
    records = [dict(a0["inputs"]["records_sha256"]), dict(b2p["inputs_sha256"]["records"]), dict(b2["inputs_sha256"]["records"])]
    if len(labels) != 1 or not records[0] == records[1] == records[2]:
        raise AssertionError("the candidates were built from different label or record files")
    bundle = load(a.b2p / "bundle.json")
    out = {
        "stage": "M4-01.6 freeze of the M4-01 candidates (development only)",
        "protocol": a.protocol,
        "candidates": {
            "A0": {"role": "group A, the t0 value model (ADR-0028); section 6 kept A0 in the rerun",
                   "run_id": a0m["run_id"], "model_version": a0["model_version"], "location": a0m["destination"],
                   "manifest_sha256": predictor.sha256(a.a0 / "manifest.json"), "files": a0m["files"], "seed": a0["seed"],
                   "withdrawn": a0["withdrawn"]["handling"], "final_model": a0["final_model"], "code_commit": a0["code_commit"]},
            "B2p": {"role": "group B, the dynamic probability without licensed data (M4-11)", "run_id": b2pm["run_id"],
                    "model": b2p["model"], "location": b2pm["destination"], "manifest_sha256": predictor.sha256(a.b2p / "manifest.json"),
                    "files": b2pm["files"], "seed": bundle["seed"], "stable": bundle["stable"], "years": bundle["years"],
                    "points": bundle["points"], "withdrawn": b2p["withdrawn"], "tabpfn": b2p["tabpfn"], "code_commit": b2p["code_commit"]},
            "B2": {"role": "group B, the declared B2 with price and consensus features (M4-11)", "model": b2["model"],
                   "location": f"local only, {a.b2.as_posix()}/ on longtimenos' machine: its context is built "
                               "from I/B/E/S and CRSP (licensed), so it is never uploaded",
                   "files": files(a.b2, ["bundle.json", "context.parquet", "run.json"]), "crsp_last_date": b2["crsp_last_date"],
                   "ibes_statpers_max": b2["ibes_statpers_max"], "withdrawn": b2["withdrawn"], "tabpfn": b2["tabpfn"],
                   "code_commit": b2["code_commit"]},
        },
        "data": {
            "labels": {"label_run_id": a0["inputs"]["label_run_id"], "rule_version": a0["inputs"].get("rule_version"),
                       "sha256": labels.pop(), "location": f"gs://claimledger/labels/{a0['inputs']['label_run_id']}/"},
            "processed": {"run": a0["inputs"]["processed_run"], "sha256": a0["inputs"]["processed_sha256"]},
            "extraction_runs": a0["inputs"]["extraction_runs"], "records_sha256": records[0],
            "extractors": extractors(sorted(records[0])),
        },
        "llm_outcome_baseline": {"files": {f: predictor.sha256(f) for f in LLM_FILES},
                                 "note": "gpt-oss-120b (ADR-0013, ADR-0015), fixed before any held-out access (M2-09); scored once in "
                                         "M4-02 (M4-02.8). Recorded here unchanged."},
        **predictor.git_state(),
    }
    after = predictor.heldout_log_lines()
    if after != before:
        raise AssertionError("the held-out access log changed")
    out["heldout_access_log_lines"] = {"before": before, "after": after}
    a.out.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: v.get("location") for k, v in out["candidates"].items()}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
