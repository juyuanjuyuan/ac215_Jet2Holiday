"""Spreadsheet export for annotators (xlsx with dropdowns) and reading a filled sheet back (xlsx or csv).

The sheet shows only what an annotator may use: the sentence, its neighbours, company, form, section, acceptance date and the
fiscal context. Rule features and model outputs are never written. Row order is a fixed shuffle, so the role of a row is not visible.
"""
from __future__ import annotations

import csv
import hashlib
from pathlib import Path

from .fields import LABEL_COLUMNS, LABEL_NAMES

CONTEXT_COLUMNS = [
    ("item_id", 22, "do not edit; copy it to extra rows of the same sentence"),
    ("company", 22, ""),
    ("form", 7, ""),
    ("section", 14, "mdna = MD&A of a 10-K/10-Q; press_release(_outlook) = earnings release exhibit of an 8-K"),
    ("t0_date", 11, "EDGAR acceptance date: the claim is made on this day"),
    ("filing_reports", 28, "the fiscal period this filing reports"),
    ("fye_month", 10, "month the company's fiscal year ends; FY is named by the calendar year it ends in"),
    ("prev_sentence", 40, ""),
    ("sentence", 70, "label this sentence"),
    ("next_sentence", 40, ""),
]
CONTEXT_NAMES = [c for c, _, _ in CONTEXT_COLUMNS]
HEADER = CONTEXT_NAMES + LABEL_NAMES
EXTRA_ROWS = 150  # dropdowns also cover rows added for second propositions


def order_for(items: dict[str, dict], annotator: str, seed: int) -> list[dict]:
    mine = [it for it in items.values() if annotator in it["readings"]]
    return sorted(mine, key=lambda it: hashlib.sha256(f"{seed}|{annotator}|{it['sent_id']}".encode()).hexdigest())


def write_xlsx(path: Path, rows: list[dict], annotator: str, sheet_set_id: str, manifest_sha256: str) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "labels"
    noted = any(it.get("note") for it in rows)
    ws.append(HEADER + (["compare_note"] if noted else []))
    n_lines = 0
    for it in rows:
        context = [it["sent_id"], it["company"], it["form"], it["section"], it["t0_date"], it["filing_reports"], it["fye_month"],
                   it["prev_sentence"], it["text"], it["next_sentence"]]
        # an adjudication sheet is prefilled with one reading's propositions and a note on what the other reading says
        for p in it.get("props") or [{"prop_n": 1}]:
            ws.append(context + [p.get(c) for c in LABEL_NAMES] + ([it.get("note")] if noted else []))
            n_lines += 1
    bold, grey, yellow = Font(bold=True), PatternFill("solid", fgColor="EEEEEE"), PatternFill("solid", fgColor="FFF6D5")
    widths = {c: w for c, w, _ in CONTEXT_COLUMNS}
    for j, name in enumerate(HEADER, start=1):
        col = get_column_letter(j)
        ws[f"{col}1"].font = bold
        ws[f"{col}1"].fill = grey if name in CONTEXT_NAMES else yellow
        ws.column_dimensions[col].width = widths.get(name, 16)
    wrap = Alignment(wrap_text=True, vertical="top")
    for row in ws.iter_rows(min_row=2, max_row=n_lines + 1):
        for cell in row:
            cell.alignment = wrap
    last = n_lines + 1 + EXTRA_ROWS
    for name, allowed, _help in LABEL_COLUMNS:
        if not allowed:
            continue
        col = get_column_letter(HEADER.index(name) + 1)
        dv = DataValidation(type="list", formula1='"' + ",".join(allowed) + '"', allow_blank=True, showErrorMessage=True,
                            errorTitle=name, error=f"choose one of: {', '.join(allowed)}")
        dv.add(f"{col}2:{col}{last}")
        ws.add_data_validation(dv)
    ws.freeze_panes = "K2"

    info = wb.create_sheet("README")
    info.append(["Claim Ledger M2-04 annotation sheet"])
    info.append(["annotator code", annotator])
    info.append(["sheet set", sheet_set_id])
    info.append(["manifest sha256", manifest_sha256])
    info.append(["sentences", len(rows)])
    info.append(["guideline", "docs/annotation/guideline.md (read it first; label without looking anything up beyond the row)"])
    info.append(["do not", "change item_id or the grey columns; do not reorder; add a row (same item_id, prop_n 2, ...) for each extra proposition"])
    info.append([])
    info.append(["column", "help"])
    for name, w, h in CONTEXT_COLUMNS:
        info.append([name, h])
    for name, allowed, h in LABEL_COLUMNS:
        info.append([name, h + (f"  [{' / '.join(allowed)}]" if allowed else "")])
    info.column_dimensions["A"].width = 22
    info.column_dimensions["B"].width = 120
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def _cell(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = str(v).strip()
    return s or None


def read_rows(path: Path) -> list[dict]:
    """A filled sheet (xlsx 'labels' sheet or csv with the same header) -> list of {column: str|None, '_row': sheet row number}."""
    if path.suffix.lower() == ".csv":
        with open(path, newline="", encoding="utf-8-sig") as f:
            raw = list(csv.reader(f))
    else:
        from openpyxl import load_workbook

        ws = load_workbook(path, read_only=True, data_only=True)["labels"]
        raw = [list(r) for r in ws.iter_rows(values_only=True)]
    header = [str(h).strip() if h is not None else "" for h in raw[0]]
    missing = [h for h in ["item_id"] + LABEL_NAMES if h not in header]
    if missing:
        raise ValueError(f"{path.name}: missing columns {missing}")
    out = []
    for i, r in enumerate(raw[1:], start=2):
        d = {h: _cell(r[j]) if j < len(r) else None for j, h in enumerate(header) if h}
        if d.get("item_id"):
            d["_row"] = i
            out.append(d)
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    """The same sheet as csv (for tools that cannot open xlsx); no dropdowns."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for it in rows:
            w.writerow([it["sent_id"], it["company"], it["form"], it["section"], it["t0_date"], it["filing_reports"], it["fye_month"],
                        it["prev_sentence"], it["text"], it["next_sentence"], 1] + [""] * (len(LABEL_NAMES) - 1))
