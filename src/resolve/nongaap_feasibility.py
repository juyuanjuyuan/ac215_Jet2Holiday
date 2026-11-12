"""Feasibility count: could non-GAAP and non-numeric guidance be verified outside XBRL? Read-only, exploratory; decides nothing.

    uv run --project src/resolve python -m src.resolve.nongaap_feasibility count \
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \
        --extraction 'ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl' \
        --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 \
        --out-dir docs/evidence/ms3/nongaap_feasibility

AGENTS.md section 5 keeps non-GAAP claims unscored; this module only measures what a different scope would have to work with.

Claims: development rows of the label store through `split.read_split` (no held-out row is loaded, no verdict column is read), joined
with their extraction records. Groups (by the extractor's fields):
  nongaap_numeric     basis non_GAAP, tier 3 (direction or level with a magnitude and an explicit period)
  nongaap_direction   basis non_GAAP, tiers 1-2
  gaap_non_numeric    basis GAAP or unclear, tier 0 (no direction or magnitude a fact can test; events, plans, qualitative)
Metric class: revenue / gross_margin / capex by family; `other` by the lexicon of `other_counts`; `none` as is.

Release match (nongaap_numeric with an explicit FYyyyy or FYyyyyQn target only): the company's 8-K press-release sentences of the
processed run (`sentences.parquet`, form 8-K, section `press_release`, read with row filters) whose fiscal year and quarter are the
target's (a full year: the fourth-quarter release) and whose t0 is after the claim's. A **candidate actual** is such a sentence that
is not a forward-looking candidate, names the claim's metric class, carries a non-GAAP marker (non-GAAP, adjusted, excluding, core,
organic, constant currency, pro forma, comparable) and a number. A candidate is not a verified actual: `match_check.csv` pairs a seeded
sample of claims with their candidates for a person to read.
Non-numeric claims get an event type from `EVENT_LEXICON` (first match); no matching is attempted for them.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

from . import other_counts as oc
from . import split as splitmod
from .rule import parse_label
from .run import sha256

FAMILY_RX = {
    "revenue": re.compile(r"revenue|\bsales\b", re.I),
    "gross_margin": re.compile(r"gross (?:margin|profit)", re.I),
    "capex": re.compile(r"capital expenditure|\bcapex\b|purchases? of property", re.I),
}
NONGAAP_RX = re.compile(r"non-?GAAP|adjusted|excluding|\bcore\b|organic|constant[- ]currency|pro forma|comparable", re.I)
NUMBER_RX = re.compile(r"\d")
EVENT_LEXICON: list[tuple[str, str]] = [
    ("deal_closing", r"\b(?:close|closing|completion|complete)\b.*\b(?:acquisition|merger|transaction|deal|divestiture|sale of)\b|"
                     r"\b(?:acquisition|merger|transaction|divestiture)\b.*\b(?:close|closing|complete)\b"),
    ("spin_off_or_divestiture", r"spin[- ]?off|separation|divest"),
    ("launch_or_opening", r"\blaunch|\bopen(?:ing)?\b.*\b(?:stores?|restaurants?|locations?|facilit)|introduc|roll[- ]?out|availab"),
    ("regulatory_or_legal", r"approval|regulat|\bFDA\b|clearance|litigation|settlement|lawsuit"),
    ("financing", r"refinanc|\bdebt\b|credit facility|notes due|borrow|redeem|redemption|offering"),
    ("capital_return_policy", r"dividend|repurchase|buyback"),
    ("restructuring_or_cost_program", r"restructur|cost[- ]saving|savings|efficien|headcount|layoff"),
    ("investment_or_capacity", r"\binvest|capacity|expan|build|construct"),
    ("environmental_or_esg", r"emission|renewable|carbon|sustainab|net[- ]zero"),
]
_EVENT = [(n, re.compile(p, re.I)) for n, p in EVENT_LEXICON]
LABEL_COLUMNS = ["proposition_id", "cik", "t0_date", "metric_family", "extractor_tier", "label_run_id"]
SENT_COLUMNS = ["cik", "accession", "form", "section", "t0_date", "fiscal_year", "fiscal_quarter", "text", "is_candidate_fls"]
CHECK_N, CHECK_SEED = 40, 20261112


def event_type(sentence: str) -> str:
    for n, rx in _EVENT:
        if rx.search(sentence or ""):
            return n
    return "other_event"


def metric_matches(cls: str, text: str) -> bool:
    if cls in FAMILY_RX:
        return bool(FAMILY_RX[cls].search(text))
    rx = dict(oc._RX).get(cls)
    return bool(rx and rx.search(text))


def group_of(basis: str, tier: str) -> str | None:
    if basis == "non_GAAP":
        return "nongaap_numeric" if tier == "3" else ("nongaap_direction" if tier in ("1", "2") else "nongaap_tier0")
    if tier == "0":
        return "gaap_non_numeric"
    return None


def claims(labels_path: Path, patterns: list[str]) -> pd.DataFrame:
    d = oc.development_rows(labels_path, oc.load_records(patterns))
    d["group"] = [group_of(b, t) for b, t in zip(d["basis"], d["tier"])]
    d = d[d["group"].notna()].copy()
    d["first"] = ~d.sort_values(["t0_date", "proposition_id"]).duplicated("key_claim").reindex(d.index)
    return d


def target_of(label: str) -> tuple[int, int] | None:
    status, t = parse_label(label)
    if status != "ok":
        return None
    return t.fiscal_year, (t.fiscal_quarter if t.period_type == "Q" else 4)


def release_sentences(processed_dir: Path, ciks: list[str]) -> pd.DataFrame:
    dset = ds.dataset(processed_dir / "sentences.parquet")
    filt = (ds.field("form") == "8-K") & (ds.field("section") == "press_release") & ds.field("cik").isin(ciks)
    s = dset.to_table(columns=SENT_COLUMNS, filter=filt).to_pandas()
    s["t0_date"] = pd.to_datetime(s["t0_date"])
    return s


def match(num: pd.DataFrame, sents: pd.DataFrame) -> pd.DataFrame:
    """One row per first-issue non-GAAP numeric claim with an explicit target: release found, candidate count, first candidate."""
    tgt = num["target"].map(target_of)
    x = num[tgt.notna()].copy()
    x["fy"], x["fq"] = [t[0] for t in tgt[tgt.notna()]], [t[1] for t in tgt[tgt.notna()]]
    by = {k: g for k, g in sents.groupby(["cik", "fiscal_year", "fiscal_quarter"])}
    out = []
    for r in x.itertuples():
        g = by.get((r.cik, r.fy, r.fq))
        g = g[g["t0_date"] > pd.Timestamp(r.t0_date)] if g is not None else None
        found = g is not None and len(g) > 0
        cand = g[(~g["is_candidate_fls"].astype(bool)) & g["text"].str.contains(NONGAAP_RX) & g["text"].str.contains(NUMBER_RX)
                 & g["text"].map(lambda t, c=r.cls: metric_matches(c, t))] if found else None
        out.append({"proposition_id": r.proposition_id, "cik": r.cik, "cls": r.cls, "target": r.target, "release_found": found,
                    "n_candidates": 0 if cand is None else len(cand), "claim_sentence": r.sentence,
                    "first_candidate": "" if cand is None or not len(cand) else cand.sort_values("t0_date")["text"].iloc[0],
                    "release_accession": "" if not found else g.sort_values("t0_date")["accession"].iloc[0]})
    return pd.DataFrame(out)


def count(labels_path: Path, patterns: list[str], processed_dir: Path, out_dir: Path) -> dict:
    d = claims(labels_path, patterns)
    fi = d[d["first"]]
    out_dir.mkdir(parents=True, exist_ok=True)
    groups = fi.groupby(["group", "cls"]).agg(claims=("key_claim", "nunique"), companies=("cik", "nunique")).reset_index()
    groups.to_csv(out_dir / "groups.csv", index=False)
    num = fi[fi["group"] == "nongaap_numeric"]
    m = match(num, release_sentences(processed_dir, sorted(num["cik"].unique())))
    per = m.groupby("cls").agg(claims=("proposition_id", "size"), release_found=("release_found", "sum"),
                               with_candidate=("n_candidates", lambda v: int((v > 0).sum()))).reset_index()
    per = per.sort_values("claims", ascending=False, kind="mergesort")
    per.to_csv(out_dir / "nongaap_numeric_match.csv", index=False)
    pick = m[m["n_candidates"] > 0].sort_values("proposition_id")
    if len(pick):
        pick = pick.iloc[np.random.default_rng(CHECK_SEED).choice(len(pick), size=min(CHECK_N, len(pick)), replace=False)]
    pick[["cls", "proposition_id", "target", "release_accession", "claim_sentence", "first_candidate"]].to_csv(out_dir / "match_check.csv",
                                                                                                           index=False)
    nn = fi[fi["group"] == "gaap_non_numeric"].copy()
    nn["event_type"] = nn["sentence"].map(event_type)
    ev = nn.groupby(["cls", "event_type"]).agg(claims=("key_claim", "nunique"), companies=("cik", "nunique")).reset_index()
    ev.to_csv(out_dir / "non_numeric_events.csv", index=False)
    meta = {"label_run_id": str(d["label_run_id"].iloc[0]) if len(d) else None, "labels_sha256": sha256(labels_path),
            "sentences_sha256": sha256(processed_dir / "sentences.parquet"), "split": "development (split.read_split)",
            "first_issue_claims_by_group": fi.groupby("group")["key_claim"].nunique().to_dict(),
            "nongaap_numeric_with_explicit_target": len(m), "release_found": int(m["release_found"].sum()) if len(m) else 0,
            "with_candidate": int((m["n_candidates"] > 0).sum()) if len(m) else 0,
            "lexicon_sha256": oc.lexicon_sha256(), "match_check": {"n": CHECK_N, "seed": CHECK_SEED}}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    return meta


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--labels", type=Path, required=True)
    c.add_argument("--extraction", action="append", required=True)
    c.add_argument("--processed-dir", type=Path, required=True)
    c.add_argument("--out-dir", type=Path, required=True)
    a = ap.parse_args(argv)
    print(json.dumps(count(a.labels, a.extraction, a.processed_dir, a.out_dir), indent=1))
    print(pd.read_csv(a.out_dir / "nongaap_numeric_match.csv").head(15).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
