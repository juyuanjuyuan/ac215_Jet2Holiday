"""src/extract/repro_compare.py, offline: a run whose propositions equal the ext_doc_v1 reference (in another order, other ids and
wording) matches; a changed magnitude, a missing proposition or other prompts do not. Uses the committed sample records."""
import json

from src.extract import repro_compare as rc

ACC = "0001193125-16-438421"   # AAPL 8-K 2016-01-26, 5 ext_doc_v1 records in data/sample/extractions/


def _reference():
    return [json.loads(l) for l in rc.REFERENCE.read_text().splitlines() if ACC in l]


def _write_run(tmp_path, records, prompts=None):
    e = records[0]["extractor"]
    out = {"accession": ACC, "status": "ok", "records": records, "meta": {"ticker": "AAPL", "form": "8-K"}, "model": "claude-sonnet-5-5",
           "cost_usd": 0.0, "prompt_sha256": e["prompt_sha256"], "verify_prompt_sha256": e["parameters"]["verify_prompt_sha256"]}
    if prompts:
        out["prompt_sha256"] = prompts
    d = tmp_path / "run"
    d.mkdir(exist_ok=True)
    (d / f"{ACC}.json").write_text(json.dumps(out))
    return d


def test_same_propositions_in_another_order_match(tmp_path):
    recs = list(reversed(_reference()))
    for i, r in enumerate(recs):
        r["proposition_id"] = f"{r['source']['sent_id']}#{90 + i}"   # other ids (valid under schema v0) and other wording
        r["raw_span"] = r["raw_span"].upper()
    ok, lines = rc.compare(_write_run(tmp_path, recs))
    assert ok and lines[0].endswith("MATCH") and "5 matched" in lines[0]


def test_changed_magnitude_missing_record_or_other_prompts_fail(tmp_path):
    recs = _reference()
    recs[0]["magnitude"] = {**recs[0]["magnitude"], "op": "between", "low": 1, "high": 2}
    ok, lines = rc.compare(_write_run(tmp_path, recs))
    assert not ok and "only in this run" in "\n".join(lines)
    ok, _ = rc.compare(_write_run(tmp_path, _reference()[1:]))
    assert not ok
    ok, lines = rc.compare(_write_run(tmp_path, _reference(), prompts="0" * 64))
    assert not ok and "prompts differ" in lines[0]
