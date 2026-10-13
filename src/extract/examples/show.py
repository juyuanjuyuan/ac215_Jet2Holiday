"""Print the candidate windows for the drafter: python -m src.extract.examples.show [cell ...]."""
from __future__ import annotations

import json
import sys

from src.extract.trial.doc_text import build

if __name__ == "__main__":
    cands = json.load(open("data/annotation/examples_v1_candidates.json"))["candidates"]
    want = set(sys.argv[1:])
    for c in cands:
        if want and c["cell"] not in want:
            continue
        lines = build(c["accession"])["text"].split("\n")
        a, b = c["window_lines"]
        print(f"=== {c['cell']} {c['ticker']} {c['form']} {c['accession']} t0 {c['t0_date']} reports {c['filing_reports']} fye {c['fye_month']} anchor L{c['anchor_line']}")
        for i in range(a, b + 1):
            print(f"{'>' if i == c['anchor_line'] else ' '}{i:4d}| {lines[i - 1][:400]}")
