"""Ground a whole-document extraction: find each quote in the document text, map it to sentence ids and filing offsets, build
schema-v0 records, validate them, and compare with the rule flags of the sentence pipeline (is_candidate_fls, pre_tier).

    python -m src.extract.trial.ground <work dir> <accession> [<accession> ...]

Reads <accession>.txt, .spans.json (from doc_text) and .extraction.json (the model output, doc_prompt_v0.md); writes
<accession>.records.jsonl and prints a summary as JSON.
"""
from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from src.extract import schema
from src.extract.annotate.fields import tier

PROMPT = Path(__file__).resolve().parent / "doc_prompt_v0.md"
EXTRACTOR = {"name": "doc_level_trial", "version": "v0", "model_id": "claude-opus-5-5 (coding agent in session, zero-shot)",
             "model_revision": None, "provider": None, "parameters": None, "examples_id": None, "examples_sha256": None}


def ground(work: Path, acc: str) -> dict:
    text = (work / f"{acc}.txt").read_text()
    spans = json.loads((work / f"{acc}.spans.json").read_text())
    props = json.loads((work / f"{acc}.extraction.json").read_text())
    ex = {**EXTRACTOR, "prompt_sha256": hashlib.sha256(PROMPT.read_bytes()).hexdigest(), "schema_sha256": schema.schema_sha256(),
          "input_sha256": hashlib.sha256(text.encode()).hexdigest()}
    records, rows, n_by_sent = [], [], Counter()
    for p in props:
        q = p["quote"]
        hits = [i for i in range(len(text)) if text.startswith(q, i)]
        row = {"quote": q[:60], "found": len(hits)}
        if not hits:
            rows.append(row)
            continue
        start = hits[0]
        end = start + len(q)
        over = [s for s in spans if s["start"] < end and s["end"] > start]
        first = over[0]
        n_by_sent[first["sent_id"]] += 1
        labels = {"is_forward_looking": "yes", "direction": p["direction"], "comparison": p["comparison"],
                  "magnitude_source": p["magnitude"]["source"], "target_period_kind": p["target_period_kind"], "target_period": p["target_period"]}
        rec = {
            "schema_version": "v0", "proposition_id": f"{first['sent_id']}#{n_by_sent[first['sent_id']]}", "cik": first["cik"],
            "source": {"doc_type": first["form"], "accession": acc, "sent_id": first["sent_id"], "t0_date": first["t0_date"],
                       "section": first["section"], "char_start": first["char_start"] + max(start - first["start"], 0),
                       "char_end": first["char_start"] + max(start - first["start"], 0) + len(q)},
            "raw_span": q, "is_forward_looking": True,
            "metric": {"family": p["metric_family"], "concept": None, "basis": p["basis"]},
            "direction": p["direction"],
            "target_period": {"label": p["target_period"], "kind": p["target_period_kind"], "quarters_ahead": None},
            "comparison": {"type": p["comparison"], "base_period": p["base_period"]},
            "magnitude": p["magnitude"], "conditionality": p["conditionality"], "hedge_strength": None,
            "resolvability_tier": tier(labels), "unscorable_reason": p["unscorable_reason"], "extractor": ex,
        }
        errs = schema.errors(rec)
        records.append(rec)
        row.update({"sentences": len(over), "block_type": first["block_type"], "section": first["section"],
                    "rule_candidate": any(s["is_candidate_fls"] for s in over), "pre_tier": first["pre_tier"],
                    "used_context": bool(p.get("context_used")), "family": p["metric_family"], "scorable": p["unscorable_reason"] is None,
                    "schema_errors": errs})
        rows.append(row)
    with open(work / f"{acc}.records.jsonl", "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    hit_sents = {r["source"]["sent_id"] for r in records}
    cand = [s for s in spans if s["is_candidate_fls"]]
    found = [r for r in rows if r["found"]]
    return {
        "accession": acc, "sentences": len(spans), "propositions": len(props), "quotes_found": len(found),
        "quotes_ambiguous": sum(r["found"] > 1 for r in rows), "schema_valid": sum(not r["schema_errors"] for r in found),
        "scorable": sum(r["scorable"] for r in found), "in_table_rows": sum(r["block_type"] == "table_row" for r in found),
        "used_context": sum(r["used_context"] for r in found), "spans_multiple_sentences": sum(r["sentences"] > 1 for r in found),
        "sentences_with_propositions": len(hit_sents),
        "of_which_rule_candidates": len([s for s in spans if s["sent_id"] in hit_sents and s["is_candidate_fls"]]),
        "rule_candidates_in_doc": len(cand),
        "rule_candidates_without_proposition": len([s for s in cand if s["sent_id"] not in hit_sents]),
        "pre_tier_of_proposition_sentences": dict(Counter(str(s["pre_tier"]) for s in spans if s["sent_id"] in hit_sents)),
        "rows": rows,
    }


if __name__ == "__main__":
    work = Path(sys.argv[1])
    out = [ground(work, a) for a in sys.argv[2:]]
    print(json.dumps(out, indent=1))
