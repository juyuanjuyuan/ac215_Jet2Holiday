"""Export the drafted examples for human review (xlsx), one row per proposition (one row for an example with no propositions).

    python -m src.extract.examples.review [--drafts data/annotation/examples_v1_drafts.jsonl]

Grey columns are the draft; the reviewer fills `verdict` (accept / edit / reject), corrected values in `fix_<field>` only
where the draft is wrong, and `note`. Missing propositions go in a new row with the same example_id and verdict `add`.
The sheet holds filing text, so it is written to ingest_outputs/annotation_work/ (gitignored).
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from src.extract.trial.doc_text import build

FIELDS = ["quote", "context_used", "metric_text", "metric_family", "basis", "direction", "target_period", "target_period_kind",
          "comparison", "base_period", "op", "value", "low", "high", "unit", "source", "conditionality", "unscorable_reason",
          "general_caveat", "reaffirmation_refers_to"]
HEAD = ["example_id", "cell", "case_tags", "ticker", "form", "t0_date", "filing_reports", "fye_month", "excerpt", "rationale", "prop_n"]
REVIEW = ["verdict", "note"] + [f"fix_{f}" for f in FIELDS if f not in ("quote",)]


def flat(p: dict) -> dict:
    m = p["magnitude"]
    return {**{k: p.get(k) for k in FIELDS if k in p}, "op": m["op"], "value": m["value"], "low": m["low"], "high": m["high"],
            "unit": m["unit"], "source": m["source"], "reaffirmation_refers_to": (p.get("reaffirmation") or {}).get("refers_to")}


def export(drafts: list[dict], out: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "review"
    cols = HEAD + FIELDS + REVIEW
    ws.append(cols)
    grey, yellow = PatternFill("solid", fgColor="EEEEEE"), PatternFill("solid", fgColor="FFF2CC")
    for i, c in enumerate(cols, 1):
        cell = ws.cell(1, i)
        cell.font = Font(bold=True)
        cell.fill = yellow if c in REVIEW else grey
    for e in drafts:
        text = build(e["accession"])["text"][e["excerpt_start"]:e["excerpt_end"]]
        base = [e["example_id"], e["cell"], ", ".join(e["case_tags"]), e["ticker"], e["form"], e["t0_date"], e["filing_reports"],
                e["fye_month"], text, e["rationale"]]
        props = e["propositions"] or [None]
        for n, p in enumerate(props, 1):
            f = flat(p) if p else {"quote": "(no proposition: output [])"}
            ws.append(base + [n if p else 0] + [f.get(k) for k in FIELDS])
    dv = DataValidation(type="list", formula1='"accept,edit,reject,add"', allow_blank=True)
    ws.add_data_validation(dv)
    v = get_column_letter(cols.index("verdict") + 1)
    dv.add(f"{v}2:{v}{ws.max_row}")
    for col, w in (("I", 70), ("J", 50), ("L", 40)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"
    help_ws = wb.create_sheet("README")
    for line in [
        "Review of examples_v1 drafts (docs/annotation/examples.md, ADR-0006). Grey = draft, yellow = yours.",
        "verdict: accept (all fields right) / edit (fill only the fix_ columns that are wrong) / reject (should not be a proposition) / add (a missing proposition: new row, same example_id, fill fix_ columns and the quote in note).",
        "For an example with no propositions (prop_n 0): accept if nothing in the excerpt is forward-looking, otherwise add rows.",
        "Rules: docs/annotation/guideline.md v1 plus ADR-0006 (reaffirmation shells, every occurrence extracted, non-financial plans kept, outlook-wide caveats in general_caveat).",
        "Values are already multiplied by the scale (usd in dollars); pct 5 = 5%.",
    ]:
        help_ws.append([line])
    wb.save(out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--drafts", default="data/annotation/examples_v1_drafts.jsonl")
    a = ap.parse_args()
    drafts = [json.loads(line) for line in Path(a.drafts).read_text().splitlines()]
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    d = Path("ingest_outputs/annotation_work")
    d.mkdir(parents=True, exist_ok=True)
    p = export(drafts, d / f"examples_v1_review_{stamp}.xlsx")
    print(f"wrote {p}: {sum(max(1, len(e['propositions'])) for e in drafts)} rows")
