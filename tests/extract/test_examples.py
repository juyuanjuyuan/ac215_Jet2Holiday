"""Offline checks of the drafted few-shot examples (data/annotation/examples_v1_drafts.jsonl, docs/annotation/examples.md).

The excerpt text is not in git; the excerpt-vs-document check runs in `python -m src.extract.examples.check` against processed/.
"""
import json
from collections import Counter
from pathlib import Path

from src.extract import schema

DRAFTS = Path(__file__).resolve().parents[2] / "data/annotation/examples_v1_drafts.jsonl"
ROWS = [json.loads(line) for line in DRAFTS.read_text().splitlines()]


def test_ids_unique_and_pre_heldout():
    assert len({r["example_id"] for r in ROWS}) == len(ROWS)
    assert all(r["t0_date"] < "2025-01-01" for r in ROWS)
    assert max(Counter(r["ticker"] for r in ROWS).values()) <= 2


def test_every_proposition_has_a_valid_schema_record():
    for r in ROWS:
        assert len(r["schema_records"]) == len(r["propositions"]), r["example_id"]
        for rec, p in zip(r["schema_records"], r["propositions"]):
            assert schema.errors(rec) == [], (r["example_id"], schema.errors(rec))
            assert rec["raw_span"] == p["quote"]
            assert rec["source"]["char_end"] > rec["source"]["char_start"] >= 0


def test_adr0006_rules_are_taught():
    tags = Counter(t for r in ROWS for t in r["case_tags"])
    assert tags["reaffirmation_shell"] and tags["general_caveat"] and tags["non_financial_plans"] and tags["negative"] >= 5
    shells = [p for r in ROWS for p in r["propositions"] if p["reaffirmation"]]
    assert shells and all(p["magnitude"]["source"] == "none" and p["unscorable_reason"] == "other" for p in shells)
    # rule 4: an outlook-wide caveat alone does not make a proposition conditional
    only_caveat = [p for r in ROWS if "general_caveat" in r["case_tags"] and "condition_with_proposition" not in r["case_tags"]
                   for p in r["propositions"]]
    assert only_caveat and all(p["general_caveat"] and p["conditionality"] == "unconditional" for p in only_caveat)


def test_non_gaap_propositions_carry_a_reason():
    for r in ROWS:
        for p in r["propositions"]:
            if p["basis"] == "non_GAAP":
                assert p["unscorable_reason"] in ("out_of_scope_metric", "non_gaap_basis"), (r["example_id"], p["metric_text"])
            if p["metric_family"] in ("other", "none"):
                assert p["unscorable_reason"] in ("out_of_scope_metric", "other"), (r["example_id"], p["metric_text"])
