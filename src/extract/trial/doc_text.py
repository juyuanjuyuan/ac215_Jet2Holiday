"""Build the plain text of one filing from sentences.parquet, in reading order, and keep the offset of every sentence.

Paragraph sentences are joined by spaces, table rows and headings get their own line. The offsets map a quote found in this
text back to sent_id(s), so a whole-document extraction stays anchored to sentences.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pyarrow.parquet as pq

CACHE = Path("ingest_outputs/extract_cache/proc_20261002_r2")
COLS = ["sent_id", "cik", "accession", "form", "t0_date", "char_start", "para_id", "sent_idx", "block_type", "section", "is_heading", "text", "is_candidate_fls", "pre_tier"]


def build(accession: str, cache: Path = CACHE) -> dict:
    t = pq.read_table(cache / "sentences.parquet", columns=COLS, filters=[("accession", "=", accession)]).to_pandas()
    t = t.sort_values(["para_id", "sent_idx"], kind="stable")
    parts, spans, prev_para = [], [], None
    pos = 0
    for r in t.itertuples():
        sep = "" if not parts else (" " if (r.para_id == prev_para and r.block_type == "para" and not r.is_heading) else "\n")
        pos += len(sep)
        parts.append(sep + r.text)
        spans.append({"sent_id": r.sent_id, "start": pos, "end": pos + len(r.text), "section": r.section, "block_type": r.block_type,
                      "cik": r.cik, "form": r.form, "t0_date": str(r.t0_date), "char_start": int(r.char_start),
                      "is_candidate_fls": bool(r.is_candidate_fls), "pre_tier": None if r.pre_tier is None else int(r.pre_tier)})
        pos += len(r.text)
        prev_para = r.para_id
    return {"accession": accession, "text": "".join(parts), "sentences": spans}


if __name__ == "__main__":
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    d = build(sys.argv[1])
    (out / f"{sys.argv[1]}.txt").write_text(d["text"])
    (out / f"{sys.argv[1]}.spans.json").write_text(json.dumps(d["sentences"]))
    print(sys.argv[1], len(d["sentences"]), "sentences", len(d["text"]), "chars")
