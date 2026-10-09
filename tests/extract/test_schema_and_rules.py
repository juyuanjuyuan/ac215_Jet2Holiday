"""Schema v0 and the B0 rule parser (M2-05.2, M2-05.3)."""
import copy
import json

import pytest

from src.extract import schema
from src.extract.baselines import rules
from src.extract.common import dumps


def row(**kw):
    base = {"sent_id": "0" * 20, "cik": "0000320193", "accession": "0000320193-24-000001", "form": "8-K", "t0_date": "2024-02-01",
            "section": "press_release_outlook", "char_start": 10, "char_end": 90, "text": "Revenue is expected to grow 5% year-over-year in fiscal 2024.",
            "is_candidate_fls": True, "future_time_cue": ["fiscal 2024", "horizon:explicit"], "metric_candidates": [{"family": "revenue", "hits": ["revenue"]}],
            "in_scope_metric": "revenue_growth", "direction_cue": "increase",
            "numbers": [{"text": "5%", "value": 5.0, "unit": "pct", "is_range": False, "low": None, "high": None, "is_band": False}],
            "horizon_kind": "explicit", "horizon_quarters_heuristic": 4.0, "hedge_proxy": 0.25, "is_conditional_heuristic": False,
            "pre_tier": 3, "level_guidance_flag": False}
    base.update(kw)
    return base


def test_schema_file_is_valid_json_schema():
    schema.validator()  # check_schema raises if the schema itself is malformed


def test_every_fixture_row_parses_to_a_valid_record(seed_rows):
    for r in seed_rows:
        rec = rules.parse(r)
        assert schema.errors(rec) == [], (r["sent_id"], schema.errors(rec))
        assert rec["raw_span"] == r["text"] and rec["source"]["sent_id"] == r["sent_id"]
        assert rec["resolvability_tier"] == (r["pre_tier"] if r["is_candidate_fls"] else 0)


def test_b0_is_deterministic(seed_rows):
    assert [dumps(rules.parse(r)) for r in seed_rows] == [dumps(rules.parse(copy.deepcopy(r))) for r in seed_rows]


@pytest.mark.parametrize("mutate,needle", [
    (lambda r: r.update(cik="320193"), "cik"),
    (lambda r: r.update(resolvability_tier=4), "resolvability_tier"),
    (lambda r: r.update(extra_field=1), "<root>"),
    (lambda r: r["metric"].update(family="eps"), "metric/family"),
    (lambda r: r["source"].update(char_end=5), "char_end"),
    (lambda r: r["target_period"].update(label="2024"), "target_period/label"),
    (lambda r: r["source"].update(t0_date="2024-13-45"), "source/t0_date"),
])
def test_schema_rejects_bad_records(mutate, needle):
    rec = rules.parse(row())
    assert schema.errors(rec) == []
    mutate(rec)
    errs = schema.errors(rec)
    assert errs and any(needle in e for e in errs), errs


def test_b0_field_mapping_on_a_tier3_revenue_sentence():
    rec = rules.parse(row())
    assert rec["metric"] == {"family": "revenue", "concept": None, "basis": "unclear"}
    assert rec["direction"] == "increase"
    assert rec["target_period"] == {"label": "FY2024", "kind": "explicit", "quarters_ahead": 4.0}
    assert rec["comparison"] == {"type": "yoy", "base_period": None}
    assert rec["magnitude"] == {"op": "=", "value": 5.0, "low": None, "high": None, "unit": "pct", "source": "stated"}
    assert rec["conditionality"] == "unconditional" and rec["hedge_strength"] == 0.25 and rec["resolvability_tier"] == 3
    assert rec["proposition_id"] == "0" * 20 + "#0" and rec["extractor"]["name"] == "b0_rules"


@pytest.mark.parametrize("kw,family", [
    ({"in_scope_metric": "gross_margin"}, "gross_margin"),
    ({"in_scope_metric": "none", "metric_candidates": [{"family": "opex", "hits": []}, {"family": "capex", "hits": []}]}, "capex"),
    ({"in_scope_metric": "none", "metric_candidates": [{"family": "revenue", "hits": []}]}, "revenue"),
    ({"in_scope_metric": "none", "metric_candidates": [{"family": "eps", "hits": []}]}, "other"),
    ({"in_scope_metric": "none", "metric_candidates": []}, "none"),
])
def test_metric_family_priority(kw, family):
    assert rules.metric_family(row(**kw)) == family


@pytest.mark.parametrize("text,basis", [
    ("Non-GAAP gross margin is expected to be 60%.", "non_GAAP"),
    ("Adjusted revenue will grow.", "non_GAAP"),
    ("GAAP revenue is expected to grow.", "GAAP"),
    ("Revenue is expected to grow.", "unclear"),
])
def test_basis(text, basis):
    assert rules.basis(text) == basis


@pytest.mark.parametrize("text,level,ctype", [
    ("Revenue to grow 5% year over year.", False, "yoy"),
    ("Revenue to grow sequentially.", False, "qoq"),
    ("Revenue compared to the prior year will rise.", False, "yoy"),
    ("Revenue of $1.3 to $1.4 billion in Q2.", True, "level"),
    ("Revenue will rise.", False, "unspecified"),
])
def test_comparison_type(text, level, ctype):
    assert rules.comparison_type(row(text=text, level_guidance_flag=level)) == ctype


@pytest.mark.parametrize("cues,label", [
    (["fiscal 2018"], "FY2018"), (["year:2021", "horizon:explicit"], "FY2021"), (["fiscal 2018", "year:2019"], None),
    (["full year"], None), ([], None),
])
def test_target_label_only_for_one_named_year(cues, label):
    assert rules.target_label(row(future_time_cue=cues)) == label


def test_magnitude_ops_and_sources():
    rng = {"text": "$1.3-1.4 billion", "value": 1.35e9, "unit": "usd", "is_range": True, "low": 1.3e9, "high": 1.4e9, "is_band": False}
    band = {"text": "mid-single-digit", "value": 5.0, "unit": "pct", "is_range": True, "low": 4.0, "high": 6.0, "is_band": True}
    count = {"text": "3 stores", "value": 3.0, "unit": "count", "is_range": False, "low": None, "high": None, "is_band": False}
    pct = {"text": "5%", "value": 5.0, "unit": "pct", "is_range": False, "low": None, "high": None, "is_band": False}
    assert rules.magnitude(row(numbers=[rng]))["op"] == "between"
    assert rules.magnitude(row(numbers=[band])) == {"op": "between", "value": 5.0, "low": 4.0, "high": 6.0, "unit": "pct", "source": "imputed"}
    assert rules.magnitude(row(numbers=[count]))["source"] == "none"
    assert rules.magnitude(row(numbers=[pct], text="grow at least 5%"))["op"] == ">="
    assert rules.magnitude(row(numbers=[pct], text="grow up to 5%"))["op"] == "<="
    assert rules.magnitude(row(numbers=[count, pct]))["value"] == 5.0  # counts are skipped, the first quantified number wins


def test_not_forward_looking_means_tier_zero():
    rec = rules.parse(row(), is_forward_looking=False)
    assert rec["is_forward_looking"] is False and rec["resolvability_tier"] == 0


def test_negative_or_missing_horizon_becomes_null():
    assert rules.parse(row(horizon_quarters_heuristic=None))["target_period"]["quarters_ahead"] is None
    assert rules.parse(row(horizon_quarters_heuristic=-1.0))["target_period"]["quarters_ahead"] is None


def test_record_is_json_serialisable(seed_rows):
    for r in seed_rows:
        json.loads(dumps(rules.parse(r)))
