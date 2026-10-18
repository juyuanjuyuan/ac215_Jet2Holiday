"""Proposition schema v0 (ADR-0004): offline tests of the schema file and src/extract/schema.py."""
import copy
import json
from pathlib import Path

import pytest

from src.extract import schema

FIX = Path(__file__).parent / "fixtures" / "pr14_records.jsonl"
SID = "0123456789abcdef0123"


def record(**over):
    r = {
        "schema_version": "v0", "proposition_id": f"{SID}#1", "cik": "0000320193",
        "source": {"doc_type": "8-K", "accession": "0000320193-18-000007", "sent_id": SID, "t0_date": "2018-02-01",
                   "section": "press_release_outlook", "char_start": 100, "char_end": 180},
        "raw_span": "revenue between $84 billion and $88 billion", "is_forward_looking": True,
        "metric": {"family": "revenue", "concept": None, "basis": "GAAP"}, "direction": "none",
        "target_period": {"label": "FY2018Q2", "kind": "explicit", "quarters_ahead": 1},
        "comparison": {"type": "level", "base_period": None},
        "magnitude": {"op": "between", "value": 86e9, "low": 84e9, "high": 88e9, "unit": "usd", "source": "stated"},
        "conditionality": "unconditional", "hedge_strength": None, "resolvability_tier": 3, "unscorable_reason": None,
        "extractor": {"name": "llm_few_shot", "version": "0.1", "model_id": "some-model", "model_revision": None,
                      "provider": "some-provider", "parameters": {"temperature": 0}, "prompt_sha256": "a" * 64,
                      "examples_id": "examples_v1", "examples_sha256": "b" * 64, "schema_sha256": schema.schema_sha256(),
                      "input_sha256": "c" * 64},
    }
    r.update(over)
    return r


def test_schema_file_is_valid_json_schema():
    schema.validator()  # check_schema raises on an invalid schema


def test_full_llm_record_is_valid():
    assert schema.errors(record()) == []


def test_pr14_rule_and_finbert_records_stay_valid():
    """Records written by the B0/B1 baselines of PR 14 (ext_20261009_r2) predate the ADR-0005 fields and must still validate."""
    rows = [json.loads(line) for line in FIX.read_text().splitlines()]
    assert {r["extractor"]["name"] for r in rows} == {"b0_rules", "b1_finbert_fls"}
    for r in rows:
        assert schema.errors(r) == [], r["proposition_id"]


def test_optional_fields_may_be_absent():
    r = record()
    del r["unscorable_reason"]
    for k in ("provider", "parameters", "prompt_sha256", "examples_id", "examples_sha256", "schema_sha256", "input_sha256"):
        del r["extractor"][k]
    assert schema.errors(r) == []


@pytest.mark.parametrize("path, value, expect", [
    (("metric", "family"), "eps", "metric/family"),
    (("direction",), "up", "direction"),
    (("target_period", "label"), "2018Q2", "target_period/label"),
    (("comparison", "type"), "mom", "comparison/type"),
    (("magnitude", "unit"), "eur", "magnitude/unit"),
    (("unscorable_reason",), "too_hard", "unscorable_reason"),
    (("extractor", "prompt_sha256"), "ABC", "extractor/prompt_sha256"),
    (("source", "accession"), "123", "source/accession"),
    (("cik",), "320193", "cik"),
])
def test_enum_and_pattern_violations(path, value, expect):
    r = record()
    d = r
    for k in path[:-1]:
        d = d[k]
    d[path[-1]] = value
    assert any(e.startswith(expect) for e in schema.errors(r)), schema.errors(r)


def test_extra_field_rejected():
    r = record(confidence=0.9)
    assert any("Additional properties" in e for e in schema.errors(r))


@pytest.mark.parametrize("mutate, expect", [
    (lambda r: r["source"].update(char_end=100), "char_end must be greater"),
    (lambda r: r["magnitude"].update(low=None), "needs low and high"),
    (lambda r: r["magnitude"].update(low=90e9), "low must not exceed high"),
    (lambda r: r["magnitude"].update(source="none"), "source 'none' needs"),
    (lambda r: r.update(proposition_id="ffffffffffffffffffff#1"), "must start with source.sent_id"),
    (lambda r: r.update(reaffirmation={"refers_to": "the guidance of the Q4 report"}), "empty shell"),
    (lambda r: r.update(duplicate_of=r["proposition_id"]), "must point to another record"),
])
def test_cross_field_checks(mutate, expect):
    r = copy.deepcopy(record())
    mutate(r)
    assert any(expect in e for e in schema.errors(r)), schema.errors(r)


def test_schema_sha256_is_stable():
    assert schema.schema_sha256() == schema.schema_sha256() and len(schema.schema_sha256()) == 64


def test_adr0006_fields_valid():
    """general_caveat, reaffirmation and duplicate_of (ADR-0006) are optional and validate when set."""
    r = copy.deepcopy(record())
    r["general_caveat"] = "does not include the potential impact of any business combinations"
    r["duplicate_of"] = r["source"]["sent_id"] + "#9"
    assert schema.errors(r) == []
    r["magnitude"] = {"op": None, "value": None, "low": None, "high": None, "unit": None, "source": "none"}
    r["reaffirmation"] = {"refers_to": "what was provided with the Q4 report", "linked_proposition_ids": None}
    assert schema.errors(r) == []
    r["reaffirmation"] = {"refers_to": "x", "extra": 1}
    assert any("reaffirmation" in e for e in schema.errors(r))
