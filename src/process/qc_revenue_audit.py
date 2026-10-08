"""QC audit of revenue-concept selection (offline, deterministic). Not part of the pipeline: nothing here is written into a run directory.

    uv run --project src/process python -m src.process.qc_revenue_audit --step a1 [--run-id proc_20261002_r2]

Outputs go to ingest_outputs/qc/ (NOT <run>/qc/: `upload._targets` publishes every file below a run's qc/).

A1  for every non-derived fin_periods period: list all candidate revenue concepts of the same accession with the identical
    (start, end), USD, no dimension (companyfacts has none), and compare the pipeline's selected value with the largest candidate.
    Candidate set = REVENUE_CONCEPTS (the priority list) + every us-gaap concept whose name contains "Revenue" or "Sales",
    minus names containing Cost / Deferred / Remaining / Receivable / Expense / Percentage (case-sensitive CamelCase substrings).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import random
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import xbrl
from .common import LOCAL_ROOT, REPO

QC_DIR = REPO / "ingest_outputs" / "qc"
INCLUDE = ("Revenue", "Sales")
EXCLUDE = ("Cost", "Deferred", "Remaining", "Receivable", "Expense", "Percentage")
RATIO_LOW = 0.9
ADJ_LOW, ADJ_HIGH = 0.4, 2.5
MAX_GAP_DAYS = {"Q": 130, "FY": 400}  # adjacency is only checked between consecutive periods of the same type, without a hole
START_TOL, END_TOL = 7, 3             # same tolerances as xbrl.merge_equivalent_periods


def is_candidate(name: str) -> bool:
    """Definition of the candidate revenue concepts (written into the report)."""
    if name in xbrl.REVENUE_CONCEPTS:
        return True
    return any(s in name for s in INCLUDE) and not any(s in name for s in EXCLUDE)


def candidate_facts(cf: dict) -> pd.DataFrame:
    """All USD duration facts of candidate concepts, with duration class. One row per reported fact."""
    rows = []
    for concept, body in cf.get("facts", {}).get("us-gaap", {}).items():
        if not is_candidate(concept):
            continue
        for u in body.get("units", {}).get("USD", []):
            if "start" not in u:
                continue
            rows.append((concept, u["start"], u["end"], u["val"], u["accn"], u["filed"]))
    df = pd.DataFrame(rows, columns=["concept", "start", "end", "val", "accn", "filed"])
    if df.empty:
        return df
    df["start"] = pd.to_datetime(df["start"]).dt.date
    df["end"] = pd.to_datetime(df["end"]).dt.date
    df["filed"] = pd.to_datetime(df["filed"]).dt.date
    df["ptype"] = [xbrl.classify_duration(s, e) for s, e in zip(df.start, df.end)]
    return df[df.ptype.notna()].copy()


def period_candidates(cand: pd.DataFrame, accn: str, ptype: str, start: dt.date, end: dt.date, selected_concept: str | None):
    """Candidates of one accession for one period. The period's (start, end) in fin_periods may be the normalised pair of an earlier
    filing; find the raw (start, end) pair of this accession within the merge tolerances (the pair that holds the selected concept
    wins, then the closest) and return {concept: value} of the facts with exactly that pair, plus the pair."""
    g = cand[(cand.accn == accn) & (cand.ptype == ptype)]
    g = g[[abs((e - end).days) <= END_TOL and abs((s - start).days) <= START_TOL for s, e in zip(g.start, g.end)]]
    if g.empty:
        return {}, None
    pairs = sorted({(s, e) for s, e in zip(g.start, g.end)}, key=lambda p: (abs((p[1] - end).days) + abs((p[0] - start).days), p))
    pick = next((p for p in pairs if selected_concept and ((g.start == p[0]) & (g.end == p[1]) & (g.concept == selected_concept)).any()), pairs[0])
    h = g[(g.start == pick[0]) & (g.end == pick[1])].sort_values(["concept", "filed", "val"], kind="mergesort")
    out: dict[str, float] = {}
    for r in h.itertuples():
        out.setdefault(r.concept, float(r.val))
    return out, pick


def largest(cands: dict[str, float]) -> tuple[str, float]:
    """Largest candidate; ties go to the earlier entry of the priority list, then alphabetical."""
    order = {c: i for i, c in enumerate(xbrl.REVENUE_CONCEPTS)}
    best = sorted(cands.items(), key=lambda kv: (-kv[1], order.get(kv[0], 99), kv[0]))[0]
    return best[0], best[1]


def adjacency_flags(fin: pd.DataFrame) -> pd.DataFrame:
    """Adds adj_prev_period_end / adj_ratio_prev / flag_adjacent for ok periods of type Q (derived Q4 included, it is a real
    published quarter) and FY. A pair outside [ADJ_LOW, ADJ_HIGH] flags both members (the error may sit on either side)."""
    fin = fin.copy()
    fin["adj_prev_period_end"] = None
    fin["adj_ratio_prev"] = np.nan
    fin["flag_adjacent"] = False
    for (cik, pt), g in fin[(fin.period_status == "ok") & fin.period_type.isin(["Q", "FY"])].groupby(["cik", "period_type"]):
        g = g.sort_values("period_end")
        prev_i = prev_end = prev_val = None
        for i, end, val in zip(g.index, g.period_end, g.revenue_first_reported):
            if prev_i is not None and (end - prev_end).days <= MAX_GAP_DAYS[pt] and prev_val:
                ratio = val / prev_val
                fin.at[i, "adj_prev_period_end"], fin.at[i, "adj_ratio_prev"] = prev_end, ratio
                if not (ADJ_LOW <= ratio <= ADJ_HIGH):
                    fin.at[i, "flag_adjacent"] = True
                    fin.at[prev_i, "flag_adjacent"] = True
            prev_i, prev_end, prev_val = i, end, val
    return fin


def map_derived_to_inputs(fin: pd.DataFrame) -> set[tuple]:
    """A derived Q4 never gets a card: flagged derived rows are replaced by their FY and 9M-YTD input periods (same cik, fiscal year)."""
    out = set()
    ok = fin[fin.period_status == "ok"]
    for r in ok[ok.derived & ok.flag_adjacent].itertuples():
        for pt in ("FY", "M9_YTD"):
            m = ok[(ok.cik == r.cik) & (ok.fiscal_year == r.fiscal_year) & (ok.period_type == pt) & (~ok.derived)]
            for x in m.itertuples():
                out.add((x.cik, x.period_start, x.period_end, x.period_type))
    return out


def run_a1(run_id: str = "proc_20261002_r2", out_dir: Path = QC_DIR) -> dict:
    run = LOCAL_ROOT / run_id
    fin = pd.read_parquet(run / "fin_periods.parquet")
    dim = pd.read_parquet(run / "dim_company.parquet")
    ticker = dict(zip(dim.cik, dim.ticker_2015))
    fin = adjacency_flags(fin)
    rows = []
    n_skipped_ambiguous = int((fin.period_status != "ok").sum())
    for cik, g in fin.groupby("cik"):
        cand = candidate_facts(xbrl.load_companyfacts(cik))
        for r in g[g.period_status == "ok"].itertuples():
            base = {"cik": cik, "ticker": ticker.get(cik), "accession": r.revenue_first_accn, "period_start": r.period_start, "period_end": r.period_end,
                    "period_type": r.period_type, "fiscal_year": r.fiscal_year, "fiscal_quarter": r.fiscal_quarter, "derived": bool(r.derived),
                    "selected_concept": r.revenue_concept, "selected_value": r.revenue_first_reported,
                    "adj_prev_period_end": r.adj_prev_period_end, "adj_ratio_prev": r.adj_ratio_prev, "flag_adjacent": bool(r.flag_adjacent)}
            if r.derived:
                rows.append({**base, "max_concept": None, "max_value": np.nan, "ratio": np.nan, "n_candidates": 0, "candidates": "{}",
                             "raw_start": None, "raw_end": None, "selected_value_check": "derived"})
                continue
            cands, pair = period_candidates(cand, r.revenue_first_accn, r.period_type, r.period_start, r.period_end, r.revenue_concept)
            mc, mv = largest(cands) if cands else (None, np.nan)
            sel = cands.get(r.revenue_concept)
            check = "ok" if (sel is not None and math.isclose(sel, r.revenue_first_reported, rel_tol=1e-9)) else ("selected_concept_missing" if sel is None else "value_mismatch")
            rows.append({**base, "max_concept": mc, "max_value": mv, "ratio": (r.revenue_first_reported / mv) if (mv and mv > 0) else np.nan,
                         "n_candidates": len(cands), "candidates": json.dumps(dict(sorted(cands.items())), sort_keys=True),
                         "raw_start": pair[0] if pair else None, "raw_end": pair[1] if pair else None, "selected_value_check": check})
    df = pd.DataFrame(rows)
    df["flag_ratio"] = (df.ratio < RATIO_LOW) & ~df.derived
    inputs = map_derived_to_inputs(fin.assign(flag_adjacent=fin.flag_adjacent))
    df["flag_derived_input"] = [(c, s, e, t) in inputs for c, s, e, t in zip(df.cik, df.period_start, df.period_end, df.period_type)]
    reasons = []
    for r in df.itertuples():
        rs = []
        if r.flag_ratio: rs.append("ratio<0.9")
        if r.flag_adjacent and not r.derived: rs.append("adjacent_ratio_outside_[0.4,2.5]")
        if r.flag_derived_input: rs.append("input_of_flagged_derived_Q4")
        reasons.append("|".join(rs))
    df["flag_reason"] = reasons
    df["in_F"] = (df.flag_reason != "") & ~df.derived
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "revenue_concept_audit.csv", index=False)
    return {"rows": len(df), "n_skipped_ambiguous": n_skipped_ambiguous, "df": df}


def summarize_a1(df: pd.DataFrame) -> dict:
    d = df[~df.derived]
    F = d[d.in_F]
    return {
        "audited_periods_non_derived": int(len(d)), "derived_rows_not_carded": int(df.derived.sum()),
        "F_total": int(len(F)),
        "F_by_reason": {k: int(v) for k, v in pd.Series([x for rs in F.flag_reason for x in rs.split("|")]).value_counts().items()},
        "F_ratio_only_vs_adjacent_only_vs_both": {
            "ratio_only": int(((F.flag_ratio) & ~F.flag_adjacent & ~F.flag_derived_input).sum()),
            "adjacent_only": int((~F.flag_ratio & F.flag_adjacent).sum()),
            "derived_input_only": int((~F.flag_ratio & ~F.flag_adjacent & F.flag_derived_input).sum()),
            "ratio_and_adjacent": int((F.flag_ratio & F.flag_adjacent).sum())},
        "F_by_company": {k: int(v) for k, v in F.groupby("ticker").size().sort_values(ascending=False).items()},
        "F_by_year_of_period_end": {int(k): int(v) for k, v in F.groupby(pd.to_datetime(F.period_end).dt.year).size().items()},
        "selected_value_check": {k: int(v) for k, v in d.selected_value_check.value_counts().items()},
        "no_candidates": int((d.n_candidates == 0).sum()),
    }


# ---------------------------------------------------------------------------------------------------------- A2: evidence cards
CARD_SEED = 20261008          # fixed seed for the control sample and the card order (written to the manifest)
CARD_BATCH = 25
EVIDENCE_BUDGET = 2000        # chars of text evidence per card (approximate)
LINE_CAP = 200
LABELS = [
    (3, re.compile(r"^(?:total\s+)?(?:net\s+)?(?:operating\s+)?(?:revenues?|sales)(?:\s*,\s*net)?(?:\s+and\s+(?:other\s+)?(?:operating\s+)?(?:revenues?|income|sales))?$", re.I)),
    (2, re.compile(r"^(?:total\s+)?(?:net\s+)?(?:operating\s+)?(?:revenues?|sales)\b[^|]{0,40}$", re.I)),
]
PERIOD_WORDS = re.compile(r"(?:three|six|nine|twelve|\d+)\s+months?\s+ended|(?:fiscal\s+)?years?\s+ended|quarters?\s+ended|weeks?\s+ended|months?\s+ended|fiscal\s+\d{4}|\bquarter\b", re.I)
PERIOD_BY_TYPE = {"Q": re.compile(r"three\s+months|quarter|13\s+weeks|12\s+weeks|14\s+weeks", re.I), "H1_YTD": re.compile(r"six\s+months|26\s+weeks|24\s+weeks", re.I),
                  "M9_YTD": re.compile(r"nine\s+months|39\s+weeks|36\s+weeks", re.I), "FY": re.compile(r"year|twelve\s+months|52\s+weeks|53\s+weeks|fiscal", re.I)}
UNIT_RE = re.compile(r"(?:\(|\b)(?:\$\s*)?(?:dollars?|amounts?|figures?|in|expressed\s+in)?\s*(?:in\s+)?(millions|thousands|billions)\b", re.I)
STATEMENT_RE = re.compile(r"statements?\s+of\s+(?:consolidated\s+)?(?:income|operations|earnings|comprehensive)|selected\s+(?:consolidated\s+)?financial", re.I)
NUM_CELL = re.compile(r"\d[\d,]*(?:\.\d+)?")
YEAR_LINE = re.compile(r"^(?:[A-Za-z .,]*\b)?(?:19|20)\d\d\b")


def _cap(s: str) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= LINE_CAP else s[: LINE_CAP - 1] + "…"


def find_label_hits(lines: list[str]) -> list[int]:
    """Indexes of table-row lines whose first cell is a revenue label and that carry at least one number."""
    out = []
    for i, ln in enumerate(lines):
        if "|" not in ln:
            continue
        first = ln.split("|", 1)[0].strip().rstrip(":")
        if not first or len(first) > 70:
            continue
        if any(rx.match(first) for _, rx in LABELS) and NUM_CELL.search(ln.split("|", 1)[1]):
            out.append(i)
    return out


def _label_strength(line: str) -> int:
    first = line.split("|", 1)[0].strip().rstrip(":")
    for w, rx in LABELS:
        if rx.match(first):
            return w
    return 0


def score_hit(lines: list[str], i: int, period_type: str) -> tuple[float, dict]:
    hdr_i = next((j for j in range(i - 1, max(-1, i - 45), -1) if PERIOD_WORDS.search(lines[j])), None)
    unit_i = next((j for j in range(i - 1, max(-1, i - 140), -1) if UNIT_RE.search(lines[j]) and len(lines[j]) < 400), None)
    st_i = next((j for j in range(i - 1, max(-1, i - 40), -1) if STATEMENT_RE.search(lines[j]) and len(lines[j]) < 160), None)
    sc = _label_strength(lines[i])
    sc += 2 if (hdr_i is not None and PERIOD_BY_TYPE[period_type].search(lines[hdr_i])) else (1 if hdr_i is not None else 0)
    sc += 1 if unit_i is not None else 0
    sc += 2 if st_i is not None else 0
    sc += 1 if len(NUM_CELL.findall(lines[i])) >= 2 else 0
    return sc, {"hdr": hdr_i, "unit": unit_i}


def build_evidence(text: str, period_type: str, budget: int = EVIDENCE_BUDGET, max_hits: int = 5) -> list[dict]:
    """3-5 revenue-label hits: the row, one line of context each side, the nearest preceding period header (plus up to 2 column-header
    lines after it) and the unit note. Greedy by score, distinct tables, total about `budget` chars. The selected concept is never used."""
    lines = text.split("\n")
    hits = find_label_hits(lines)
    scored = sorted(((score_hit(lines, i, period_type), i) for i in hits), key=lambda t: (-t[0][0], t[1]))
    picked: list[dict] = []
    used = 0
    for (sc, meta), i in scored:
        if any(abs(i - p["line_no"]) <= 8 for p in picked):
            continue
        hdr = []
        if meta["hdr"] is not None:
            hdr = [_cap(lines[meta["hdr"]])]
            for j in range(meta["hdr"] + 1, min(meta["hdr"] + 3, i)):
                if YEAR_LINE.match(lines[j]) or re.search(r"\b(?:19|20)\d\d\b.*\|", lines[j]):
                    hdr.append(_cap(lines[j]))
        unit = _cap(lines[meta["unit"]]) if meta["unit"] is not None else None
        before = [_cap(lines[j]) for j in range(max(0, i - 1), i)]
        before = [b for b in before if b not in hdr]  # the line above is often the column-header row already shown
        after = [_cap(lines[j]) for j in range(i + 1, min(len(lines), i + 2))]
        row = _cap(lines[i])
        ev = {"line_no": i + 1, "score": sc, "unit_note": unit, "period_header": hdr, "before": before, "row": row, "after": after}
        size = len(row) + sum(len(x) for x in before + after) + sum(len(x) for x in hdr) + (len(unit) if unit else 0)
        if picked and used + size > budget:
            continue
        picked.append(ev)
        used += size
        if len(picked) >= max_hits:
            break
    return sorted(picked, key=lambda e: e["line_no"])


PERIOD_LABEL = {"Q": "single quarter (about 3 months)", "H1_YTD": "first half (about 6 months, year to date)",
                "M9_YTD": "first nine months (year to date)", "FY": "full fiscal year"}


def card_id(cik: str, accession: str, start, end, ptype: str) -> str:
    import hashlib
    return "rc_" + hashlib.sha256(f"{cik}|{accession}|{start}|{end}|{ptype}".encode()).hexdigest()[:10]


def build_cards(df: pd.DataFrame, run_id: str = "proc_20261002_r2", out_dir: Path = QC_DIR, seed: int = CARD_SEED) -> dict:
    """Cards for F plus a seeded control sample (2 per company among non-F periods that have cleaned text). The selected concept and
    value go only to key.jsonl. Cards with usable text evidence come first (shuffled together with controls so the reader cannot tell);
    cards without cleaned text for their accession (periods first reported before the 2016 window) come last and are adjudicated by rule."""
    run = LOCAL_ROOT / run_id
    dim = pd.read_parquet(run / "dim_company.parquet")
    name = dict(zip(dim.cik, dim.name_sec_now))
    fil = pd.read_parquet(run / "filings.parquet")
    form_of = dict(zip(fil.accession, fil.form))
    d = df[~df.derived].copy()
    d["cik"] = d.cik.astype(str).str.zfill(10)
    d["has_text"] = [(run / "text" / c / f"{a}.txt").exists() for c, a in zip(d.cik, d.accession)]
    F = d[d.in_F]
    rng = random.Random(seed)
    controls = []
    pool = d[~d.in_F & d.has_text]
    for cik in sorted(pool.cik.unique()):
        rows = pool[pool.cik == cik].sort_values(["period_end", "period_type"])
        idx = sorted(rng.sample(range(len(rows)), 2))
        controls += [rows.iloc[i] for i in idx]
    ctrl = pd.DataFrame(controls)
    allrows = pd.concat([F.assign(is_control=False), ctrl.assign(is_control=True)], ignore_index=True)
    cards, keys = [], []
    for r in allrows.itertuples():
        cid = card_id(r.cik, r.accession, r.period_start, r.period_end, r.period_type)
        text_path = run / "text" / r.cik / f"{r.accession}.txt"
        ev = build_evidence(text_path.read_text(), r.period_type) if r.has_text else []
        cands = json.loads(r.candidates)
        cards.append({"card_id": cid, "company": name.get(r.cik), "form": form_of.get(r.accession), "accession": r.accession,
                      "period": {"type": r.period_type, "description": PERIOD_LABEL[r.period_type], "start": str(r.period_start), "end": str(r.period_end)},
                      "candidates_usd": [{"concept": k, "value": v} for k, v in sorted(cands.items())],
                      "text_evidence": ev, "has_text": bool(r.has_text)})
        keys.append({"card_id": cid, "cik": r.cik, "accession": r.accession, "period_start": str(r.period_start), "period_end": str(r.period_end),
                     "period_type": r.period_type, "selected_concept": r.selected_concept, "selected_value": r.selected_value,
                     "max_concept": r.max_concept, "ratio": None if pd.isna(r.ratio) else float(r.ratio), "is_control": bool(r.is_control),
                     "flag_reason": r.flag_reason, "ticker": r.ticker})
    with_ev = [i for i, c in enumerate(cards) if c["text_evidence"]]
    without = [i for i, c in enumerate(cards) if not c["text_evidence"]]
    rng2 = random.Random(seed + 1)
    rng2.shuffle(with_ev)
    rng2.shuffle(without)
    order = with_ev + without
    cards = [cards[i] for i in order]
    keys = [keys[i] for i in order]
    cdir = out_dir / "revenue_cards"
    cdir.mkdir(parents=True, exist_ok=True)
    for old in cdir.glob("cards_batch_*.jsonl"):
        old.unlink()
    batches = []
    for b in range(0, len(cards), CARD_BATCH):
        chunk = cards[b:b + CARD_BATCH]
        (cdir / f"cards_batch_{b // CARD_BATCH + 1:03d}.jsonl").write_text("".join(json.dumps(c, sort_keys=True) + "\n" for c in chunk))
        batches.append([c["card_id"] for c in chunk])
    (cdir / "key.jsonl").write_text("".join(json.dumps(k, sort_keys=True) + "\n" for k in keys))
    manifest = {
        "seed": seed, "run_id": run_id, "n_cards": len(cards), "n_F": int(len(F)), "n_controls": int(len(ctrl)),
        "n_F_with_text_evidence": int(sum(1 for c, k in zip(cards, keys) if c["text_evidence"] and not k["is_control"])),
        "n_F_without_text": int(sum(1 for c, k in zip(cards, keys) if not c["text_evidence"] and not k["is_control"])),
        "n_controls_with_text_evidence": int(sum(1 for c, k in zip(cards, keys) if c["text_evidence"] and k["is_control"])),
        "control_rule": "2 random periods per company among non-derived, ok, non-F periods whose first accession has cleaned text; random.Random(seed)",
        "control_card_ids": [k["card_id"] for k in keys if k["is_control"]],
        "order_rule": "cards with text evidence (F and controls) shuffled together with random.Random(seed+1), then cards without text evidence; batches of 25",
        "candidate_set": {"include_substrings": list(INCLUDE), "exclude_substrings": list(EXCLUDE), "plus": "xbrl.REVENUE_CONCEPTS",
                          "facts": "us-gaap, USD, duration facts, same accession, identical start/end (companyfacts has no dimensional facts)"},
        "flag_rule": {"ratio_below": RATIO_LOW, "adjacent_ratio_outside": [ADJ_LOW, ADJ_HIGH], "adjacent_types": ["Q", "FY"],
                      "derived_Q4": "replaced by its FY and 9M-YTD input periods", "pair_members_flagged": "both"},
        "batches": {f"{i + 1:03d}": ids for i, ids in enumerate(batches)},
    }
    (cdir / "manifest.json").write_text(json.dumps(manifest, indent=1))
    return manifest


def render_card(c: dict) -> str:
    """Plain-text view of one card for the adjudicator (never shows the selected concept)."""
    p = c["period"]
    out = [f"=== {c['card_id']} | {c['company']} | {c['form']} {c['accession']} | {p['type']} {p['start']}..{p['end']} ({p['description']})",
           "CANDIDATES (USD, alphabetical): " + "; ".join(f"{x['concept']}={x['value']:,.0f}" for x in c["candidates_usd"])]
    if not c["text_evidence"]:
        out.append("EVIDENCE: none (no cleaned text for this accession)")
    for k, e in enumerate(c["text_evidence"], 1):
        out.append(f" [{k}] line {e['line_no']}" + (f" | UNIT: {e['unit_note']}" if e["unit_note"] else " | UNIT: (not found)"))
        for h in e["period_header"]:
            out.append(f"     HDR: {h}")
        out += ["     " + x for x in e["before"]] + ["  >> " + e["row"]] + ["     " + x for x in e["after"]]
    return "\n".join(out)


# ---------------------------------------------------------------------------------------------------------- A3: adjudication log
ADJ_COLS = ["card_id", "text_total_revenue_usd", "evidence_line", "correct_concept", "confidence", "note"]
MATCH_TOL = 0.005


def load_cards(card_dir: Path = QC_DIR / "revenue_cards") -> dict[str, dict]:
    out = {}
    for f in sorted(card_dir.glob("cards_batch_*.jsonl")):
        for line in f.read_text().splitlines():
            c = json.loads(line)
            out[c["card_id"]] = c
    return out


def match_candidates(total_usd: float, candidates: list[dict], tol: float = MATCH_TOL) -> str:
    """Concepts whose value is within `tol` (relative) of the revenue total read from the text; '|'-joined when several tie, else none_of_candidates."""
    hit = sorted(c["concept"] for c in candidates if total_usd and abs(c["value"] - total_usd) / abs(total_usd) <= tol)
    return "|".join(hit) if hit else "none_of_candidates"


def append_adjudications(rows: list[dict], card_dir: Path = QC_DIR / "revenue_cards", path: Path | None = None) -> int:
    """rows: card_id, text_total_revenue_usd (None when undeterminable), evidence_line (<= 20 words), confidence, note, cannot_determine (bool).
    The correct concept is computed from the candidates on the card and the total the adjudicator read from the text (never from concept names).
    Appends to revenue_adjudication.csv; rows already present are skipped (resumable)."""
    import csv
    path = path or (QC_DIR / "revenue_adjudication.csv")
    cards = load_cards(card_dir)
    done = set()
    if path.exists():
        with open(path, newline="") as f:
            done = {r["card_id"] for r in csv.DictReader(f)}
    new = []
    for r in rows:
        if r["card_id"] in done:
            continue
        if r["card_id"] not in cards:
            raise KeyError(r["card_id"])
        if len(str(r.get("evidence_line", "")).split()) > 20:
            raise ValueError(f"evidence_line longer than 20 words: {r['card_id']}")
        if r.get("cannot_determine") or r.get("text_total_revenue_usd") in (None, ""):
            cc, tot = "cannot_determine", ""
        else:
            tot = float(r["text_total_revenue_usd"])
            cc = match_candidates(tot, cards[r["card_id"]]["candidates_usd"])
        new.append({"card_id": r["card_id"], "text_total_revenue_usd": tot, "evidence_line": r.get("evidence_line", ""),
                    "correct_concept": cc, "confidence": r["confidence"], "note": r.get("note", "")})
    write_header = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=ADJ_COLS)
        if write_header:
            w.writeheader()
        w.writerows(new)
    return len(new)


# ---------------------------------------------------------------------------------------------------------- A4: reconciliation (reads key.jsonl)
STRICT_TOL = 0.001


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def run_a4(out_dir: Path = QC_DIR) -> dict:
    """Join the key with the adjudication AFTER all cards were adjudicated. 'wrong' = the selected concept's value is not within 0.5% of the total read from the text
    (high-confidence cards only); 'strict-wrong' uses 0.1%."""
    cdir = out_dir / "revenue_cards"
    key = pd.DataFrame([json.loads(l) for l in (cdir / "key.jsonl").read_text().splitlines()])
    adj = pd.read_csv(out_dir / "revenue_adjudication.csv")
    cards = load_cards(cdir)
    j = key.merge(adj, on="card_id", how="left", validate="1:1")
    j["n_candidates"] = [len(cards[c]["candidates_usd"]) for c in j.card_id]
    j["candidates_json"] = [json.dumps({x["concept"]: x["value"] for x in cards[c]["candidates_usd"]}, sort_keys=True) for c in j.card_id]
    hi = j.confidence.eq("high") & ~j.correct_concept.isin(["cannot_determine", "none_of_candidates"])
    rel = (j.selected_value - j.text_total_revenue_usd).abs() / j.text_total_revenue_usd.abs()
    j["judged"] = hi
    j["selected_ok_0p5pct"] = np.where(hi, rel <= MATCH_TOL, np.nan)
    j["selected_ok_strict"] = np.where(hi, rel <= STRICT_TOL, np.nan)
    j["selected_wrong"] = [bool(h) and not bool(o) for h, o in zip(hi, j.selected_ok_0p5pct.fillna(0).astype(bool))]
    j["selected_strict_wrong"] = [bool(h) and not bool(o) for h, o in zip(hi, j.selected_ok_strict.fillna(0).astype(bool))]
    j.to_csv(out_dir / "revenue_adjudication_joined.csv", index=False)
    F, C = j[~j.is_control], j[j.is_control]
    Fj, Cj = F[F.judged], C[C.judged]
    pair = (Fj[Fj.selected_wrong].assign(pair=lambda d: d.selected_concept + " -> " + d.correct_concept)
            .groupby("pair").size().sort_values(ascending=False))
    res = {
        "cards": int(len(j)), "F_cards": int(len(F)), "control_cards": int(len(C)),
        "F_judged_high": int(len(Fj)), "F_cannot_determine_or_low": int((~F.judged).sum()),
        "F_wrong_0p5": int(Fj.selected_wrong.sum()), "F_wrong_strict": int(Fj.selected_strict_wrong.sum()),
        "F_wrong_rate_0p5": float(Fj.selected_wrong.mean()) if len(Fj) else None,
        "F_wrong_by_company": {k: int(v) for k, v in Fj[Fj.selected_wrong].groupby("ticker").size().sort_values(ascending=False).items()},
        "F_judged_by_company": {k: int(v) for k, v in Fj.groupby("ticker").size().sort_values(ascending=False).items()},
        "F_wrong_pairs": {k: int(v) for k, v in pair.items()},
        "F_judged_by_reason": {k: {"n": int(len(g)), "wrong": int(g.selected_wrong.sum())} for k, g in Fj.groupby("flag_reason")},
        "control_judged_high": int(len(Cj)), "control_wrong_0p5": int(Cj.selected_wrong.sum()), "control_wrong_strict": int(Cj.selected_strict_wrong.sum()),
        "control_cannot_determine_or_low": int((~C.judged).sum()),
        "control_wrong_rate_wilson95": wilson(int(Cj.selected_wrong.sum()), int(len(Cj))),
        "control_strict_wrong_rate_wilson95": wilson(int(Cj.selected_strict_wrong.sum()), int(len(Cj))),
    }
    # miss rate of the F rule in the in-window population: share of ALL judged cards (F and controls) that are wrong yet were not in F
    res["wrong_not_in_F_among_controls"] = res["control_wrong_0p5"]
    review = j[~j.judged | j.confidence.eq("low")][["card_id", "ticker", "accession", "period_type", "period_start", "period_end", "selected_concept", "selected_value",
                                                        "max_concept", "ratio", "is_control", "flag_reason", "correct_concept", "confidence", "note"]]
    review.to_csv(out_dir / "revenue_manual_review.csv", index=False)
    wrong = j[j.selected_wrong | j.selected_strict_wrong][["card_id", "ticker", "accession", "period_type", "period_start", "period_end", "selected_concept", "selected_value",
                                                           "text_total_revenue_usd", "correct_concept", "max_concept", "ratio", "is_control", "flag_reason", "candidates_json", "note"]]
    wrong.to_csv(out_dir / "revenue_a4_wrong_cases.csv", index=False)
    (out_dir / "revenue_a4_summary.json").write_text(json.dumps(res, indent=1, default=str))
    return res


# ---------------------------------------------------------------------------------------------------------- A5: rule evaluation (simulation only)
from . import revenue_rules, stage_xbrl  # noqa: E402


def candidate_rules() -> dict[str, revenue_rules.RevenueRule]:
    """Rules compared in A5. None is wired into the pipeline. R4 is the table of company overrides derived from the adjudicated evidence."""
    prio = tuple(xbrl.REVENUE_CONCEPTS)
    revenues_first = ("Revenues",) + tuple(c for c in prio if c != "Revenues")
    return {
        "R0_baseline": revenue_rules.BASELINE,
        "R1_revenues_first": revenue_rules.RevenueRule(name="R1_revenues_first", priority=revenues_first),
        "R2_guard90_priority": revenue_rules.RevenueRule(name="R2_guard90_priority", guard_ratio=0.9),
        "R2b_guard90_all_candidates": revenue_rules.RevenueRule(name="R2b_guard90_all_candidates", guard_ratio=0.9, guard_concepts=("__ALL__",)),
        "R3_company_overrides": revenue_rules.RevenueRule(name="R3_company_overrides", cik_priority=(("0001091667", revenues_first),)),
    }


def _all_candidate_concepts(df_cands: pd.DataFrame) -> tuple[str, ...]:
    return tuple(sorted(df_cands.concept.unique()))


def simulate_rule(rule: revenue_rules.RevenueRule, run_id: str = "proc_20261002_r2") -> tuple[pd.DataFrame, dict]:
    """fin_periods of all 50 companies under `rule` (same code path as stage C, in memory). For the guard over all candidates the candidate
    facts are merged into the company's fact frame first."""
    dim = pd.read_parquet(LOCAL_ROOT / run_id / "dim_company.parquet")
    if rule.guard_concepts == ("__ALL__",):
        frames, diags = [], {}
        for r in dim.itertuples():
            cands = candidate_facts(xbrl.load_companyfacts(r.cik))
            rr = revenue_rules.RevenueRule(name=rule.name, priority=rule.priority, guard_ratio=rule.guard_ratio,
                                           guard_concepts=_all_candidate_concepts(cands), cik_priority=rule.cik_priority)
            fp, diag = _build_with_extra_pool(r.cik, None if pd.isna(r.fye_month) else int(r.fye_month), rr, cands)
            frames.append(fp)
        fin = pd.concat(frames, ignore_index=True)
    else:
        fin, _ = stage_xbrl.build_fin_periods(dim, revenue_rule=rule)
    fin = fin.sort_values(["cik", "period_end", "period_type", "period_start"]).reset_index(drop=True)
    return fin, {}


def _build_with_extra_pool(cik: str, fye_m, rule, cands: pd.DataFrame):
    """Variant of xbrl.build_company whose fact frame also contains every candidate revenue concept (only used by the guard-over-all simulation)."""
    orig = xbrl.prepare_facts

    def patched(c):
        df = orig(c)
        extra = cands[~cands.concept.isin(df.concept.unique())].copy()
        if extra.empty:
            return df
        extra["form"] = None
        extra = extra[["concept", "start", "end", "val", "accn", "filed", "form", "ptype"]]
        return xbrl.merge_equivalent_periods(pd.concat([df, extra], ignore_index=True))

    xbrl.prepare_facts = patched
    try:
        fp, diag = xbrl.build_company(cik, fye_m, None, rule)
        if not fp.empty:
            fp = xbrl.add_derived_measures(fp)
            fp = xbrl.classify_gm(fp, diag)
        return fp, diag
    finally:
        xbrl.prepare_facts = orig


def labelled_periods(out_dir: Path = QC_DIR) -> pd.DataFrame:
    """High-confidence labels joined with the key (after A4 they may be read freely)."""
    j = pd.read_csv(out_dir / "revenue_adjudication_joined.csv", dtype={"cik": str})
    j = j[j.judged.astype(bool)].copy()
    j["period_start"] = pd.to_datetime(j.period_start).dt.date
    j["period_end"] = pd.to_datetime(j.period_end).dt.date
    return j


def selected_value_for(rule, cik: str, accession: str, start, end, ptype: str, cache: dict):
    """The value the rule would use for (accession, period) of one company, or None."""
    if cik not in cache:
        df = xbrl.prepare_facts(cik)
        cache[cik] = df
    df = cache[cik]
    rev, _ = revenue_rules.select_revenue(df, rule, cik, xbrl.REVENUE_CONCEPTS)
    key = rev[(rev.accn == accession) & (rev.ptype == ptype) & ((rev.end - end).abs().map(lambda d: d.days) <= END_TOL)
              & ((rev.start - start).abs().map(lambda d: d.days) <= START_TOL)]
    if key.empty:
        return None, None
    r = key.sort_values(["filed", "val"], kind="mergesort").iloc[0]
    return float(r.val), r.concept


def evaluate_rules(run_id: str = "proc_20261002_r2", out_dir: Path = QC_DIR) -> dict:
    base_fin = pd.read_parquet(LOCAL_ROOT / run_id / "fin_periods.parquet")
    labels = labelled_periods(out_dir)
    rules = candidate_rules()
    cache: dict = {}
    base_adj = adjacency_flags(base_fin)
    def keyset(df, col):
        d = df[df[col] & (df.period_status == "ok")]
        return {(c, s, e, t, bool(dv)) for c, s, e, t, dv in zip(d.cik, d.period_start, d.period_end, d.period_type, d.derived)}
    base_adj_set = keyset(base_adj, "flag_adjacent")
    out = {}
    changed_rows = []
    for name, rule in rules.items():
        # (1) accuracy on the high-confidence labels
        ok = strict = n = 0
        for r in labels.itertuples():
            if rule.guard_concepts == ("__ALL__",):
                cands = candidate_facts(xbrl.load_companyfacts(r.cik))
                rr = revenue_rules.RevenueRule(name=rule.name, guard_ratio=rule.guard_ratio, guard_concepts=_all_candidate_concepts(cands))
                df = xbrl.prepare_facts(r.cik)
                extra = cands[~cands.concept.isin(df.concept.unique())].copy()
                if not extra.empty:
                    extra["form"] = None
                    df = xbrl.merge_equivalent_periods(pd.concat([df, extra[["concept", "start", "end", "val", "accn", "filed", "form", "ptype"]]], ignore_index=True))
                rev, _ = revenue_rules.select_revenue(df, rr, r.cik, xbrl.REVENUE_CONCEPTS)
                k = rev[(rev.accn == r.accession) & (rev.ptype == r.period_type) & ((rev.end - r.period_end).abs().map(lambda d: d.days) <= END_TOL)
                        & ((rev.start - r.period_start).abs().map(lambda d: d.days) <= START_TOL)]
                v = float(k.sort_values(["filed", "val"], kind="mergesort").iloc[0].val) if len(k) else None
            else:
                v, _c = selected_value_for(rule, r.cik, r.accession, r.period_start, r.period_end, r.period_type, cache)
            n += 1
            if v is not None:
                rel = abs(v - r.text_total_revenue_usd) / abs(r.text_total_revenue_usd)
                ok += rel <= MATCH_TOL
                strict += rel <= STRICT_TOL
        # (2) simulation on all of r2
        fin, _ = simulate_rule(rule, run_id)
        merged = base_fin.merge(fin, on=["cik", "period_start", "period_end", "period_type", "derived"], how="outer", suffixes=("_b", "_n"), indicator=True)
        both = merged[merged._merge == "both"]
        chg = both[(both.revenue_first_reported_b != both.revenue_first_reported_n) | (both.revenue_concept_b != both.revenue_concept_n)]
        for r in chg.itertuples():
            changed_rows.append({"rule": name, "cik": r.cik, "period_type": r.period_type, "period_end": r.period_end, "derived": r.derived,
                                 "concept_before": r.revenue_concept_b, "concept_after": r.revenue_concept_n,
                                 "value_before": r.revenue_first_reported_b, "value_after": r.revenue_first_reported_n})
        adj = adjacency_flags(fin)
        new_set = keyset(adj, "flag_adjacent")
        neg_b = int(((base_fin.derived) & (base_fin.revenue_first_reported < 0)).sum())
        neg_n = int(((fin.derived) & (fin.revenue_first_reported < 0)).sum())
        newly = new_set - base_adj_set
        out[name] = {
            "labels_scored": n, "labels_correct_0p5": int(ok), "labels_correct_strict": int(strict),
            "accuracy_0p5": ok / n if n else None, "accuracy_strict": strict / n if n else None,
            "periods_changed_vs_r2": int(len(chg)), "changed_by_company": {k: int(v) for k, v in chg.groupby("cik").size().items()},
            "negative_derived_q4_r2": neg_b, "negative_derived_q4_rule": neg_n,
            "adjacent_out_of_range_r2": len(base_adj_set), "adjacent_out_of_range_rule": len(new_set),
            "newly_out_of_range": len(newly), "resolved_out_of_range": len(base_adj_set - new_set),
            "newly_out_of_range_examples": sorted(map(str, newly))[:8],
            "revenue_concept_suspect_rule": int(fin.revenue_concept_suspect.sum()),
            "rows_only_in_one_side": int((merged._merge != "both").sum()),
        }
    pd.DataFrame(changed_rows).to_csv(out_dir / "revenue_rules_changed_periods.csv", index=False)
    (out_dir / "revenue_rules_evaluation.json").write_text(json.dumps(out, indent=1, default=str))
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m src.process.qc_revenue_audit")
    ap.add_argument("--step", required=True, choices=["a1", "a2", "show", "a4", "a5"])
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=25)
    ap.add_argument("--run-id", default="proc_20261002_r2")
    args = ap.parse_args(argv)
    if args.step == "a1":
        res = run_a1(args.run_id)
        s = summarize_a1(res["df"])
        s["ambiguous_periods_skipped"] = res["n_skipped_ambiguous"]
        (QC_DIR / "revenue_concept_audit_a1_summary.json").write_text(json.dumps(s, indent=1, default=str))
        print(json.dumps(s, indent=1, default=str))
    elif args.step == "a2":
        df = pd.read_csv(QC_DIR / "revenue_concept_audit.csv", dtype={"cik": str}, parse_dates=["period_start", "period_end"])
        df["period_start"], df["period_end"] = df.period_start.dt.date, df.period_end.dt.date
        df["flag_reason"] = df.flag_reason.fillna("")
        m = build_cards(df, args.run_id)
        print(json.dumps({k: v for k, v in m.items() if k not in ("control_card_ids", "batches")}, indent=1))
        print("batches:", {k: len(v) for k, v in m["batches"].items()})
    elif args.step == "a4":
        print(json.dumps(run_a4(), indent=1, default=str))
    elif args.step == "a5":
        print(json.dumps(evaluate_rules(args.run_id), indent=1, default=str))
    elif args.step == "show":
        f = QC_DIR / "revenue_cards" / f"cards_batch_{args.batch:03d}.jsonl"
        for line in f.read_text().splitlines()[args.start:args.end]:
            print(render_card(json.loads(line)))


if __name__ == "__main__":
    main()
