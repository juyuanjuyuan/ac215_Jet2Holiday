"""Offline test of the whole-document trial grounding (src/extract/trial/ground.py) on a two-line synthetic document."""
import json

from src.extract.trial.ground import ground


def test_ground_maps_quotes_to_sentences_and_validates(tmp_path):
    text = "Business Outlook\nRevenue | $19.2 billion"
    common = {"cik": "0000000001", "form": "8-K", "t0_date": "2019-10-24", "section": "press_release_outlook", "pre_tier": 0}
    spans = [{**common, "sent_id": "a" * 20, "start": 0, "end": 16, "block_type": "para", "is_candidate_fls": True, "char_start": 100},
             {**common, "sent_id": "b" * 20, "start": 17, "end": 40, "block_type": "table_row", "is_candidate_fls": False, "char_start": 200}]
    mag = {"op": "=", "value": 19.2e9, "low": None, "high": None, "unit": "usd", "source": "stated"}
    prop = {"quote": "Revenue | $19.2 billion", "context_used": "Business Outlook", "metric_text": "Revenue", "metric_family": "revenue",
            "basis": "GAAP", "direction": "none", "target_period": "FY2019Q4", "target_period_kind": "explicit", "comparison": "level",
            "base_period": None, "magnitude": mag, "conditionality": "unconditional", "unscorable_reason": None}
    missing = {**prop, "quote": "not in the text"}
    (tmp_path / "0000000001-19-000001.txt").write_text(text)
    (tmp_path / "0000000001-19-000001.spans.json").write_text(json.dumps(spans))
    (tmp_path / "0000000001-19-000001.extraction.json").write_text(json.dumps([prop, missing]))
    s = ground(tmp_path, "0000000001-19-000001")
    assert (s["propositions"], s["quotes_found"], s["schema_valid"], s["scorable"]) == (2, 1, 1, 1)
    assert (s["sentences_with_propositions"], s["of_which_rule_candidates"], s["in_table_rows"]) == (1, 0, 1)
    rec = json.loads((tmp_path / "0000000001-19-000001.records.jsonl").read_text().splitlines()[0])
    assert rec["proposition_id"] == "b" * 20 + "#1" and rec["source"]["char_start"] == 200 and rec["source"]["char_end"] == 223
    assert rec["resolvability_tier"] == 3
