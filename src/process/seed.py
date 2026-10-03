"""Annotation seed set v0: <= 500 candidate-FLS sentences, stratified, fixed seed, labels left empty.

Strata: (form, section, in_scope_metric, pre_tier). Quota per stratum is equal (so rare strata are visible), capped by
availability, with the surplus redistributed; inside a stratum the draw is spread round-robin over years.
Each record carries the sentence, the previous and next sentence of the same filing (as stored in sentences.parquet)
and EMPTY annotation fields. `sampling` records why the sentence was drawn; it is not a label.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from .common import SEED, RunDir


def build_seed(run: RunDir, max_n: int = 500) -> dict:
    cols = ["sent_id", "cik", "accession", "form", "section", "t0_date", "block_type", "heading_text", "char_start", "char_end", "text",
            "in_scope_metric", "pre_tier", "is_candidate_fls"]
    t = pq.read_table(run.table("sentences"), columns=cols).to_pandas().reset_index(drop=True)
    t["year"] = [x.year for x in t.t0_date]
    cand = t[t.is_candidate_fls].copy()
    strata_cols = ["form", "section", "in_scope_metric", "pre_tier"]
    groups = {k: g for k, g in cand.groupby(strata_cols, sort=True)}
    keys = sorted(groups)
    avail = {k: len(groups[k]) for k in keys}
    quota = {k: 0 for k in keys}
    remaining = max_n
    open_keys = list(keys)
    while remaining > 0 and open_keys:
        share = max(1, remaining // len(open_keys))
        nxt = []
        for k in open_keys:
            take = min(share, avail[k] - quota[k], remaining)
            quota[k] += take
            remaining -= take
            if quota[k] < avail[k]:
                nxt.append(k)
            if remaining == 0:
                break
        if nxt == open_keys and share == 0:
            break
        open_keys = nxt
    rng = np.random.RandomState(SEED)
    chosen_idx = []
    for k in keys:
        q = quota[k]
        if q == 0:
            continue
        g = groups[k]
        by_year = {y: gg.index.to_numpy().copy() for y, gg in g.groupby("year")}
        for y in by_year:
            rng.shuffle(by_year[y])
        years = sorted(by_year)
        picked, i = [], 0
        while len(picked) < q:
            y = years[i % len(years)]
            if len(by_year[y]):
                picked.append(by_year[y][0])
                by_year[y] = by_year[y][1:]
            i += 1
            if i > 10 * (q + len(years)):
                break
        chosen_idx += picked
    chosen_idx = sorted(set(chosen_idx))
    out_dir = run.root / "annotations" / "seed_v0"
    out_dir.mkdir(parents=True, exist_ok=True)
    acc = t.accession.to_numpy()
    n_written = 0
    with open(out_dir / "seed_candidates.jsonl", "w", encoding="utf-8") as fh:
        for i in chosen_idx:
            r = t.loc[i]
            prev_t = t.at[i - 1, "text"] if i > 0 and acc[i - 1] == acc[i] else None
            next_t = t.at[i + 1, "text"] if i + 1 < len(t) and acc[i + 1] == acc[i] else None
            rec = {
                "sent_id": r.sent_id, "cik": r.cik, "accession": r.accession, "form": r.form, "section": r.section, "t0_date": str(r.t0_date),
                "block_type": r.block_type, "heading_text": r.heading_text, "char_start": int(r.char_start), "char_end": int(r.char_end),
                "text": r.text, "prev_sentence": prev_t, "next_sentence": next_t,
                "sampling": {"form": r.form, "section": r.section, "in_scope_metric": r.in_scope_metric, "pre_tier": int(r.pre_tier), "year": int(r.year),
                             "seed": SEED, "note": "stratum of the rule-based estimate; not a label"},
                "annotation": {"is_forward_looking": None, "tier": None, "metric": None, "direction": None, "horizon": None, "magnitude": None,
                               "hedge": None, "conditional": None, "notes": None, "annotator": None, "annotated_at": None},
            }
            fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
            n_written += 1
    strata = {"|".join(map(str, k)): {"available": avail[k], "quota": quota[k]} for k in keys}
    (out_dir / "seed_strata.json").write_text(json.dumps({"seed": SEED, "max_n": max_n, "n_written": n_written, "strata": strata}, indent=1, sort_keys=True))
    return {"n_written": n_written, "n_strata": len(keys), "n_strata_sampled": sum(1 for k in keys if quota[k] > 0), "path": str(out_dir / "seed_candidates.jsonl")}
