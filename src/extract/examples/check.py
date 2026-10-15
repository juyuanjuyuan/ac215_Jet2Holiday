"""Check and enrich drafted examples (docs/annotation/examples.md section 5).

    python -m src.extract.examples.check <drafts.jsonl> [--out data/annotation/examples_v1_drafts.jsonl]

For every draft: the filing is in the pool (pre-2025, not in the seed set); the excerpt is the document text between its lines;
every quote is a substring of the excerpt; every proposition converts to a valid schema-v0 record. Adds the filing metadata,
excerpt offsets, sent_ids, sha256 and the review fields. Writes nothing if any check fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from src.extract import schema
from src.extract.annotate.fields import tier
from src.extract.examples.select import pool_filings
from src.extract.trial.doc_text import CACHE, build

PROCESSED_RUN = "proc_20261002_r2"
DRAFTED_BY = "claude-opus-5-5 (coding agent, in session), docs/worklog/longtimenos/1013.md"


def to_record(e: dict, p: dict, doc: dict, start: int, n_by_sent: Counter) -> dict:
    end = start + len(p["quote"])
    over = [s for s in doc["sentences"] if s["start"] < end and s["end"] > start]
    first = over[0]
    n_by_sent[first["sent_id"]] += 1
    labels = {"is_forward_looking": "yes", "direction": p["direction"], "comparison": p["comparison"], "magnitude_source": p["magnitude"]["source"],
              "target_period_kind": p["target_period_kind"], "target_period": p["target_period"]}
    off = first["char_start"] + max(start - first["start"], 0)
    return {
        "schema_version": "v0", "proposition_id": f"{first['sent_id']}#{n_by_sent[first['sent_id']]}", "cik": first["cik"],
        "source": {"doc_type": first["form"], "accession": e["accession"], "sent_id": first["sent_id"], "t0_date": first["t0_date"],
                   "section": first["section"], "char_start": off, "char_end": off + len(p["quote"])},
        "raw_span": p["quote"], "is_forward_looking": True,
        "metric": {"family": p["metric_family"], "concept": None, "basis": p["basis"]}, "direction": p["direction"],
        "target_period": {"label": p["target_period"], "kind": p["target_period_kind"], "quarters_ahead": None},
        "comparison": {"type": p["comparison"], "base_period": p["base_period"]}, "magnitude": p["magnitude"],
        "conditionality": p["conditionality"], "hedge_strength": None, "resolvability_tier": tier(labels),
        "unscorable_reason": p["unscorable_reason"], "general_caveat": p.get("general_caveat"), "reaffirmation": p.get("reaffirmation"),
        "extractor": {"name": "examples_v1_draft", "version": e["example_id"]},
    }


def check(drafts: list[dict], cache: Path = CACHE) -> tuple[list[dict], list[str]]:
    meta, _, _ = pool_filings(cache)
    errs, out, per_company = [], [], Counter()
    for e in drafts:
        w = e["example_id"]
        if e["accession"] not in meta:
            errs.append(f"{w}: {e['accession']} is not in the pool (held-out period or seed set)")
            continue
        doc = build(e["accession"], cache)
        lines = doc["text"].split("\n")
        a, b = e["excerpt_lines"]
        starts = [0]
        for ln in lines[:-1]:
            starts.append(starts[-1] + len(ln) + 1)
        x0 = starts[a - 1]
        excerpt = "\n".join(lines[a - 1:b])
        x1 = x0 + len(excerpt)
        assert doc["text"][x0:x1] == excerpt
        n_by_sent, records = Counter(), []
        for i, p in enumerate(e["propositions"], 1):
            pos = excerpt.find(p["quote"])
            if pos < 0:
                errs.append(f"{w} proposition {i}: quote not in the excerpt: {p['quote'][:60]!r}")
                continue
            rec = to_record(e, p, doc, x0 + pos, n_by_sent)
            errs += [f"{w} proposition {i}: {m}" for m in schema.errors(rec)]
            records.append(rec)
        m = meta[e["accession"]]
        per_company[m["ticker"]] += 1
        out.append({
            "example_id": w, "set_version": "examples_v1", "cell": e["cell"], "case_tags": e["case_tags"],
            "accession": e["accession"], "cik": m["cik"], "ticker": m["ticker"], "form": m["form"], "t0_date": m["t0_date"],
            "filing_reports": m["filing_reports"], "fye_month": m["fye_month"], "processed_run": PROCESSED_RUN,
            "excerpt_lines": [a, b], "excerpt_start": x0, "excerpt_end": x1,
            "excerpt_sha256": hashlib.sha256(excerpt.encode()).hexdigest(),
            "sent_ids": [s["sent_id"] for s in doc["sentences"] if s["start"] < x1 and s["end"] > x0],
            "propositions": e["propositions"], "rationale": e["rationale"],
            "drafted_by": DRAFTED_BY, "reviewed_by": None, "review_status": None, "edits": None, "guideline_version": 1,
            "schema_records": records,
        })
    over = [t for t, n in per_company.items() if n > 2]
    if over:
        errs.append(f"more than two examples for {over}")
    return out, errs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("drafts")
    ap.add_argument("--out", default="data/annotation/examples_v1_drafts.jsonl")
    a = ap.parse_args()
    drafts = [json.loads(line) for line in Path(a.drafts).read_text().splitlines()]
    out, errs = check(drafts)
    if errs:
        print(f"{len(errs)} problem(s); nothing written:", *errs, sep="\n  ")
        sys.exit(1)
    with open(a.out, "w") as f:
        for e in out:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    n = sum(len(e["propositions"]) for e in out)
    print(f"{len(out)} examples, {n} propositions, all quotes found, all schema-v0 valid -> {a.out}")
    print("tickers:", dict(Counter(e["ticker"] for e in out)))
    print("families:", dict(Counter(p["metric_family"] for e in out for p in e["propositions"])),
          "scorable:", sum(p["unscorable_reason"] is None for e in out for p in e["propositions"]))
