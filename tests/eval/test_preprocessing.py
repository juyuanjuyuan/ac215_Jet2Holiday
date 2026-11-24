"""src/eval/preprocessing.py (M4-02.4): schema, provenance, quote grounding against the processed sentences, the verifier's outcome per
record and the call counts of the per-filing run logs, by period, run and source type. Offline: synthetic records, sentences and logs."""
import copy
import json

import pandas as pd
import pytest

from src.eval import preprocessing as PP
from src.extract import run as extract_run
from src.extract import schema

H64 = {k: k * 64 for k in "abcdef"}


def S(name: str) -> str:
    """A schema-valid sentence id (20 hex characters) for a short test name."""
    return name.encode().hex().rjust(20, "0")


def A(name: str) -> str:
    """A schema-valid accession for a short test name."""
    return f"0000000001-25-{int(name.encode().hex(), 16) % 10 ** 6:06d}"


VALID = {
    "schema_version": "v0", "proposition_id": S("s1") + "#1", "cik": "0000000001",
    "source": {"doc_type": "8-K", "accession": A("A1"), "sent_id": S("s1"), "t0_date": "2025-02-01", "section": "press_release_outlook",
               "char_start": 10, "char_end": 40},
    "raw_span": "revenue of $1.0 to $1.1 billion", "is_forward_looking": True,
    "metric": {"family": "revenue", "concept": None, "basis": "GAAP"}, "direction": "none",
    "target_period": {"label": "FY2025", "kind": "explicit", "quarters_ahead": None},
    "comparison": {"type": "level", "base_period": None},
    "magnitude": {"op": "between", "value": None, "low": 1.0e9, "high": 1.1e9, "unit": "usd", "source": "stated"},
    "conditionality": "unconditional", "hedge_strength": None, "resolvability_tier": 3, "unscorable_reason": None,
    "general_caveat": None, "reaffirmation": None,
    "extractor": {"name": "doc_llm_fewshot+verify", "version": "ext_x", "model_id": "m", "model_revision": None, "provider": "p",
                  "parameters": {"config_sha256": H64["c"], "verify_prompt_sha256": H64["d"], "origin": "kept"},
                  "prompt_sha256": H64["a"], "examples_id": "e", "examples_sha256": H64["e"], "schema_sha256": H64["f"],
                  "input_sha256": H64["b"]},
}


def rec(pid, acc="A1", sid="s1", t0="2025-02-01", span="revenue of $1.0 to $1.1 billion", c0=10, c1=40, origin="kept", **over):
    r = copy.deepcopy(VALID)
    s, n = pid.split("#")
    r["proposition_id"], r["raw_span"] = f"{S(s)}#{n}", span
    r["source"].update(accession=A(acc), sent_id=S(sid), t0_date=t0, char_start=c0, char_end=c1)
    r["extractor"]["parameters"]["origin"] = origin
    for k, v in over.items():
        r[k] = v
    return r


@pytest.fixture
def files(tmp_path):
    run = tmp_path / "ext_x"
    run.mkdir()
    bad_schema = rec("s1#3")
    bad_schema["direction"] = "sideways"
    other_prompt = rec("s1#4")
    other_prompt["extractor"]["prompt_sha256"] = H64["b"]
    recs = [
        rec("s1#1"),                                                                         # grounded, first sentence is its own
        rec("s1#2", span="revenue of  $1.0 to $1.1\nbillion", origin="added"),                  # whitespace differs
        bad_schema, other_prompt,
        rec("s2#1", sid="s2", span="we expect “growth” – strong", c0=50, c1=75, origin="fixed"),   # needs NORM
        rec("s3#1", sid="s3", span="not in the text at all", c0=80, c1=100),                 # not found
        rec("s9#1", acc="A9", sid="s9", span="anything", c0=0, c1=5),                       # no sentence for the filing
        rec("d1#1", acc="D1", sid="d1", t0="2019-03-01", span="sales of 5", c0=0, c1=10, origin="extracted"),   # development
    ]
    rec_path = run / "shard_1.records.jsonl"
    rec_path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    sent = pd.DataFrame({"accession": [A("A1"), A("A1"), A("A1"), A("D1")], "sent_id": [S("s1"), S("s2"), S("s3"), S("d1")],
                         "char_start": [0, 45, 78, 0], "char_end": [44, 77, 120, 12],
                         "text": ["We expect revenue of $1.0 to $1.1 billion this year.", "we expect \"growth\" - strong margins",
                                  "Something else entirely.", "sales of 5 units"]})
    sp = tmp_path / "sentences.parquet"
    sent.to_parquet(sp)
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "A1.json").write_text(json.dumps({
        "accession": A("A1"), "run_id": "ext_x", "meta": {"form": "8-K", "t0_date": "2025-02-01"}, "status": "ok",
        "chunks": [{"attempts": [{}], "verify_attempts": [{}, {}], "verified": True},
                   {"attempts": [{}, {}], "verify_attempts": [{}], "verified": True}],
        "records": [{}] * 6, "rejected": [{}], "review_totals": {"kept": 4, "added": 1, "fixed": 1, "dropped": 2}}))
    (logs / "D1.json").write_text(json.dumps({
        "accession": A("D1"), "run_id": "ext_x", "meta": {"form": "8-K", "t0_date": "2019-03-01"}, "status": "failed",
        "chunks": [{"attempts": [{}, {}, {}]}], "records": [], "rejected": []}))
    (logs / "manifest.json").write_text(json.dumps({"run_id": "ext_x"}))         # not a filing log: skipped
    return rec_path, sp, logs


def test_the_quote_normalisation_is_the_extractors():
    assert PP.NORM is extract_run.NORM
    assert PP.norm("a ’b’  — c\n") == "a 'b' - c"


def test_records_are_checked_and_summarised_by_period_run_and_source(files, tmp_path):
    rec_path, sp, logs = files
    assert PP.main(["--records", str(rec_path), "--sentences", str(sp), "--run-logs", str(logs / "*.json"), "--out", str(tmp_path / "o")]) == 0
    tab = pd.read_csv(tmp_path / "o" / "checks_by_group.csv").set_index(["period", "run", "doc_type"])
    h = tab.loc[("heldout_period", "ext_x", "8-K")]
    assert h.records == 7 and h.filings_with_records == 2
    assert h.schema_ok == 6 and h.provenance_ok == 6
    assert (h.grounded, h.not_found, h.sentence_missing) == (5, 1, 1)
    assert h.sent_id_first == 6                                         # every record whose range has a sentence starts in its own
    assert (h.origin_kept, h.origin_added, h.origin_fixed, h.origin_extracted) == (5, 1, 1, 0)
    assert (h.log_filings_logged, h.log_chunks, h.log_extract_calls, h.log_verify_calls, h.log_verified_chunks) == (1, 2, 3, 3, 2)
    assert (h.log_kept, h.log_added, h.log_fixed, h.log_dropped, h.log_rejected, h.log_failed) == (4, 1, 1, 2, 1, 0)
    d = tab.loc[("development", "ext_x", "8-K")]
    assert d.records == 1 and d.grounded == 1 and d.log_failed == 1 and d.log_verify_calls == 0
    assert tab.loc[("heldout_period", "all", "all")].records == 7
    s = json.loads((tmp_path / "o" / "checks.json").read_text())
    assert s["inputs"]["records_lines"][str(rec_path)] == 8 and s["inputs"]["run_logs"] == 2
    assert s["provenance_values"]["ext_x"]["prompt_sha256"] == {H64["a"]: 7, H64["b"]: 1}
    assert s["schema_sha256"] == schema.schema_sha256()
    cov = s["run_log_coverage"]          # A9 has records but no log; D1's log says 0 records where the records file has 1
    assert cov["heldout_period"] == {"filings_with_records": 2, "filings_logged": 1, "filings_with_records_without_log": 1,
                                     "logs_with_zero_records": 0, "logs_whose_record_count_differs": 0, "records": 7, "records_in_logs": 6}
    assert cov["development"] == {"filings_with_records": 1, "filings_logged": 1, "filings_with_records_without_log": 0,
                                  "logs_with_zero_records": 1, "logs_whose_record_count_differs": 1, "records": 1, "records_in_logs": 0}
    bad = pd.read_csv(tmp_path / "o" / "records_not_passing.csv").set_index("proposition_id")
    assert set(bad.index) == {S("s1") + "#3", S("s1") + "#4", S("s3") + "#1", S("s9") + "#1"}
    assert bad.loc[S("s1") + "#3", "schema_error"] == "direction" and bad.loc[S("s9") + "#1", "ground"] == "sentence_missing"


def test_sentences_are_read_in_batches_with_the_same_result(files):
    rec_path, sp, _ = files
    r = PP.read_records([rec_path])
    assert PP.grounding(r, sp, batch=1).equals(PP.grounding(r, sp, batch=100))


def test_no_run_logs_gives_record_checks_only(files, tmp_path):
    rec_path, sp, _ = files
    assert PP.main(["--records", str(rec_path), "--sentences", str(sp), "--out", str(tmp_path / "o")]) == 0
    tab = pd.read_csv(tmp_path / "o" / "checks_by_group.csv")
    assert not any(c.startswith("log_") for c in tab.columns) and tab.records.sum() == 2 * 8
    assert json.loads((tmp_path / "o" / "checks.json").read_text())["run_log_coverage"] is None


def test_no_records_file_is_an_error(tmp_path):
    with pytest.raises(SystemExit):
        PP.main(["--records", str(tmp_path / "none*.jsonl"), "--sentences", "x", "--out", str(tmp_path / "o")])
