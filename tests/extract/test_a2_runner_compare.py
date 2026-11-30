"""scripts/a2_runner_compare.py, offline: two runs equal to the reference pass; a run that loses propositions the other run and the
reference share fails; another prompt or a failed filing fails. Uses the committed sample records (5 ext_doc_v1 records of one filing)."""
import importlib.util
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("a2_runner_compare", REPO / "scripts" / "a2_runner_compare.py")
a2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a2)

ACC = "0001193125-16-438421"
SAMPLE = REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"


def _records():
    return [json.loads(line) for line in SAMPLE.read_text().splitlines() if ACC in line]


def _setup(tmp_path):
    recs = _records()
    e = recs[0]["extractor"]
    ref = tmp_path / "shard_1.records.jsonl"
    ref.write_text("".join(json.dumps(r) + "\n" for r in recs))
    manifest = {"prompt_sha256": e["prompt_sha256"], "verify_prompt_sha256": e["parameters"]["verify_prompt_sha256"],
                "model": "claude-sonnet-5-5"}
    (tmp_path / "shard_1.manifest.json").write_text(json.dumps(manifest))
    shards = tmp_path / "shards.json"
    shards.write_text(json.dumps({"shards": {"1": [ACC]}}))
    return ref, shards, manifest


def _run(tmp_path, name, records, manifest, **over):
    d = tmp_path / name
    d.mkdir()
    out = {"accession": ACC, "status": "ok", "records": records, "cost_usd": 0.25, **manifest, **over}
    (d / f"{ACC}.json").write_text(json.dumps(out))
    return d


def test_runs_equal_to_the_reference_pass(tmp_path):
    ref, shards, m = _setup(tmp_path)
    out = a2.compare(ref, shards, [_run(tmp_path, "r1", _records(), m), _run(tmp_path, "r2", list(reversed(_records())), m)])
    assert out["passed"] and out["pairs"]["r1_vs_reference"]["dice"] == 1.0 and out["cost_usd"] == {"r1": 0.25, "r2": 0.25}


def test_a_run_far_from_the_reference_fails(tmp_path):
    ref, shards, m = _setup(tmp_path)
    # r1 and r2 agree with each other (both keep the first 2 records); each agrees with the reference only 2 x 2 / (2 + 5) = 0.571
    out = a2.compare(ref, shards, [_run(tmp_path, "r1", _records()[:2], m), _run(tmp_path, "r2", _records()[:2], m)])
    assert not out["passed"] and out["pairs"]["r1_vs_r2"]["dice"] == 1.0 and out["pairs"]["r2_vs_reference"]["dice"] == 0.5714


def test_runs_that_differ_as_much_from_each_other_pass(tmp_path):
    ref, shards, m = _setup(tmp_path)
    # r1 drops record 0, r2 drops record 1: run-to-run 2 x 3 / 8 = 0.75; each vs the reference 2 x 4 / 9 = 0.889 >= 0.75 - 0.05
    out = a2.compare(ref, shards, [_run(tmp_path, "r1", _records()[1:], m), _run(tmp_path, "r2", _records()[:1] + _records()[2:], m)])
    assert out["passed"] and out["pairs"]["r1_vs_r2"]["dice"] == 0.75


def test_other_prompt_or_failed_filing_fails(tmp_path):
    ref, shards, m = _setup(tmp_path)
    out = a2.compare(ref, shards, [_run(tmp_path, "r1", _records(), m, prompt_sha256="x"),
                                   _run(tmp_path, "r2", _records(), m, status="failed")])
    assert not out["passed"] and any("prompt_sha256" in p for p in out["problems"]) and any("status failed" in p for p in out["problems"])
