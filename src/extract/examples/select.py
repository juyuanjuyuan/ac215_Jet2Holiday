"""Candidate anchors for the few-shot examples: one fixed query per coverage cell, a fixed seed, a fixed pool.

    python -m src.extract.examples.select [--out data/annotation/examples_v1_candidates.json]

Pool (docs/annotation/examples.md section 4): filings with t0_date before 2025-01-01 whose accession is not in the seed set
(annotations/seed_v0, so not in any M2-04 role), one candidate per filing, at most MAX_PER_COMPANY candidates per company.
Within a cell the matching sentences are sorted by sent_id and shuffled with Random(f"{SEED}:{cell}"); the first K that
respect the caps are kept. The output holds ids and line numbers only; the text comes from processed/ through doc_text.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import warnings
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

from src.extract.trial.doc_text import CACHE, build

warnings.filterwarnings("ignore", message="This pattern is interpreted as a regular expression")

SEED = 20261013
K = 3
MAX_PER_COMPANY = 3
HELDOUT_START = "2025-01-01"
WINDOW = (8, 6)  # lines before / after the anchor offered to the drafter

EXP = r"(expect|anticipat|outlook|guidance|forecast|project|estimate|target|plan)"
# id, kind, what it teaches, filter on (form, section, block_type), regex on the sentence (case-insensitive), extra filter
CELLS = [
    ("P01", "positive", "outlook table: period and GAAP/non-GAAP in the header rows, 'Approximately'", ("8-K", "press_release_outlook", "table_row"),
     r"^(total )?(net )?(revenue|revenues|net sales|sales)\s*\|.*\$\s?[\d.,]+\s*(billion|million)?.*\|", "doc_has_nongaap_header"),
    ("P02", "positive", "outlook table: scale only in a header '(in millions)'", ("8-K", "press_release_outlook", "table_row"),
     r"^(total )?(net )?(revenue|revenues|net sales|capital expenditures|gross margin)[^|]*\|\s*\$?\s?[\d,]+(\.\d+)?\s*(-|to|–)?\s*\$?[\d,.]*\s*(\||$)", "doc_has_in_millions"),
    ("P03", "positive", "prose guidance: range, growth, named fiscal year", ("8-K", None, "para"),
     r"(revenue|net sales).{0,80}(grow|growth|increase).{0,40}\d+(\.\d+)?\s?%\s*(to|-|–|and)\s*\d+(\.\d+)?\s?%.{0,60}(fiscal|full[- ]year|20\d\d)", None),
    ("P04", "positive", "relative period computed from filing_reports", ("8-K", None, "para"),
     EXP + r".{0,80}(next quarter|second half|current quarter|coming quarter|first half).{0,80}(revenue|net sales|gross margin|capital expenditures)", None),
    ("P05", "positive", "fiscal year not ending in December", ("8-K", None, None),
     EXP + r".{0,100}fiscal (20\d\d|year).{0,80}(revenue|net sales|gross margin|capital expenditures).{0,80}\d", "fye_not_december"),
    ("P06", "positive", "gross margin guidance (level % or change in bps; GAAP or non-GAAP)", ("8-K", None, None),
     r"gross margin.{0,80}" + EXP + r"|" + EXP + r".{0,80}gross margin.{0,60}(\d+(\.\d+)?\s?%|basis points|bps)", None),
    ("P07", "positive", "capital expenditures guidance", (None, None, None),
     r"(capital expenditures|capital spending|capex).{0,80}" + EXP + r".{0,80}\$\s?[\d.,]+|" + EXP + r".{0,60}(capital expenditures|capital spending|capex).{0,60}\$\s?[\d.,]+", None),
    ("P08", "positive", "band words (mid-single-digit, low-teens, double-digit)", (None, None, None),
     EXP + r".{0,100}((low|mid|high)[- ]single[- ]digit|(low|mid|high)[- ](teens|double[- ]digit)|double[- ]digit)", None),
    ("P09", "positive", "decline, or a range crossing zero", ("8-K", None, None),
     EXP + r".{0,80}(revenue|net sales|gross margin).{0,60}(decline|decrease|down)\s.{0,30}\d+(\.\d+)?\s?%", None),
    ("P10", "positive", "assumption stated with the guidance ('assuming current exchange rates')", ("8-K", None, None),
     r"(assum(es|ing)|based on current (foreign )?(exchange|currency)).{0,120}(revenue|gross margin|net sales)|(revenue|gross margin|net sales).{0,120}assum(es|ing)", None),
    ("P11", "positive", "several metrics in one sentence (revenue and EPS)", ("8-K", None, "para"),
     EXP + r".{0,60}(revenue|net sales).{0,120}(earnings per share|EPS)", None),
    ("P12", "positive", "organic / constant currency growth guidance (non-GAAP)", (None, None, None),
     EXP + r".{0,80}(organic|constant[- ]currency).{0,60}(revenue|sales|growth)", None),
    ("P13", "positive", "vague horizon ('long term', 'over time')", (None, None, None),
     EXP + r".{0,80}(revenue|net sales|gross margin).{0,80}(long[- ]term|over time|coming years)", None),
    ("P14", "positive", "10-K/10-Q MD&A guidance wording", ("10-K|10-Q", "mdna", "para"),
     r"we (expect|anticipate).{0,80}(capital expenditures|gross margin|revenue|net sales).{0,100}(fiscal|20\d\d)", None),
    ("P15", "positive", "reaffirmed / unchanged guidance without values (rule 1)", ("8-K", None, None),
     r"(reaffirm|reiterat|unchanged|maintain(s|ing)? (its|our)).{0,60}(guidance|outlook)|(guidance|outlook).{0,60}(reaffirm|reiterat|unchanged)", None),
    ("P16", "positive", "outlook-wide caveat stated once (rule 4)", ("8-K", None, None),
     r"(outlook|guidance) (does not|do not|excludes?|doesn't) (include|reflect|contemplate).{0,120}(acquisition|divestiture|business combination|transaction)", None),
    ("P17", "positive", "non-financial plan (rule 3): launches, openings, completions", ("8-K", None, "para"),
     r"(expect|plan)s? to (open|launch|ship|introduce|complete|close).{0,80}(stores|products|restaurants|facilit|acquisition|in (fiscal )?20\d\d)", None),
    ("N01", "negative", "safe-harbor / risk list", (None, None, None), r".", "is_safe_harbor"),
    ("N02", "negative", "past results with expectation words", ("8-K", None, None),
     r"(exceeded|above|in line with|ahead of|below|consistent with) (the high end of )?(our |its )?(prior )?(guidance|expectations|outlook)", None),
    ("N03", "negative", "non-GAAP outlook disclaimer or definition", ("8-K", None, None),
     r"(unable|not able) to (reconcile|provide a reconciliation)|without unreasonable effort", None),
    ("N04", "negative", "webcast / call / release logistics", ("8-K", None, None),
     r"(webcast|conference call).{0,80}(will|available)", None),
    ("N05", "negative", "accounting estimates and policies", ("10-K|10-Q", "mdna", "para"),
     r"(estimates and assumptions|critical accounting (policies|estimates)).{0,120}(future|projected|forecast)", None),
    ("M01", "mixed", "actual results next to the outlook (only the outlook is output)", ("8-K", "press_release_outlook", None),
     r"^(business |financial |fiscal \d{4} |full[- ]year |\w+ quarter )?(outlook|guidance)\b.{0,40}$", None),
]


def pool_filings(cache: Path = CACHE) -> tuple[dict, set[str], dict]:
    f = pq.read_table(cache / "filings.parquet", columns=["accession", "cik", "form", "t0_date", "fiscal_year", "fiscal_quarter"]).to_pandas()
    d = pq.read_table(cache / "dim_company.parquet", columns=["cik", "ticker_2015", "fye_month"]).to_pandas().set_index("cik")
    seed = {json.loads(line)["accession"] for line in (cache / "annotations/seed_v0/seed_candidates.jsonl").read_text().splitlines()}
    f = f[(f.t0_date.astype(str) < HELDOUT_START) & ~f.accession.isin(seed)]
    meta = {r.accession: {"cik": r.cik, "ticker": d.loc[r.cik, "ticker_2015"], "fye_month": int(d.loc[r.cik, "fye_month"]), "form": r.form,
                          "t0_date": str(r.t0_date), "filing_reports": f"FY{int(r.fiscal_year)}" + (f"Q{int(r.fiscal_quarter)}" if r.fiscal_quarter == r.fiscal_quarter and r.form != "10-K" else "")}
            for r in f.itertuples()}
    return meta, seed, d


def select(cache: Path = CACHE, k: int = K) -> dict:
    meta, _, _ = pool_filings(cache)
    cols = ["sent_id", "accession", "form", "section", "block_type", "text", "is_safe_harbor"]
    s = pq.read_table(cache / "sentences.parquet", columns=cols).to_pandas()
    s = s[s.accession.isin(meta)]
    by_acc_text = s.groupby("accession")["text"]
    nongaap = set(s[s.section.eq("press_release_outlook") & s.text.str.contains(r"non-gaap", case=False)].accession)
    millions = set(s[s.section.eq("press_release_outlook") & s.text.str.contains(r"in millions|in billions", case=False)].accession)
    used_acc, per_company, out = set(), Counter(), []
    for cid, kind, what, (form, section, btype), rx, extra in CELLS:
        m = s
        if form:
            m = m[m.form.str.fullmatch(form)]
        if section:
            m = m[m.section.eq(section)]
        if btype:
            m = m[m.block_type.eq(btype)]
        if extra == "is_safe_harbor":
            m = m[m.is_safe_harbor]
        if extra == "doc_has_nongaap_header":
            m = m[m.accession.isin(nongaap)]
        if extra == "doc_has_in_millions":
            m = m[m.accession.isin(millions)]
        if extra == "fye_not_december":
            m = m[m.accession.map(lambda a: meta[a]["fye_month"] != 12)]
        m = m[m.text.str.contains(rx, case=False, regex=True)].sort_values("sent_id")
        ids = list(zip(m.sent_id, m.accession))
        random.Random(f"{SEED}:{cid}").shuffle(ids)
        picked = []
        for sid, acc in ids:
            if acc in used_acc or per_company[meta[acc]["cik"]] >= MAX_PER_COMPANY:
                continue
            doc = build(acc, cache)
            lines = doc["text"].split("\n")
            starts = [0]
            for ln in lines[:-1]:
                starts.append(starts[-1] + len(ln) + 1)
            sp = next(x for x in doc["sentences"] if x["sent_id"] == sid)
            line = max(i for i, st in enumerate(starts) if st <= sp["start"])
            picked.append({"cell": cid, "anchor_sent_id": sid, "accession": acc, **meta[acc], "anchor_line": line + 1,
                           "window_lines": [max(1, line + 1 - WINDOW[0]), min(len(lines), line + 1 + WINDOW[1])], "n_matches": len(ids)})
            used_acc.add(acc)
            per_company[meta[acc]["cik"]] += 1
            if len(picked) == k:
                break
        out += picked
    return {"seed": SEED, "k": k, "max_per_company": MAX_PER_COMPANY, "pool": {"filings": len(meta), "rule": f"t0_date < {HELDOUT_START}, accession not in annotations/seed_v0"},
            "cells": [{"cell": c[0], "kind": c[1], "teaches": c[2], "filter": list(c[3]), "regex": c[4], "extra": c[5]} for c in CELLS],
            "candidates": out}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/annotation/examples_v1_candidates.json")
    a = ap.parse_args()
    res = select()
    Path(a.out).write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(f"{len(res['candidates'])} candidates from {res['pool']['filings']} pool filings -> {a.out}")
    print(Counter(c["cell"] for c in res["candidates"]))
