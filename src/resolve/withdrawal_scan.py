"""Withdrawal candidate scan (plan task M3-01.5, ADR-0022 proposed). Read-only.

Finds sentences of a processed run in which a company may withdraw, suspend or rescind guidance, using the versioned phrase list
`config/withdrawal_lexicon_v2.yaml` (v1 is kept for the record). It decides nothing: a candidate is not a withdrawal until a person who did not write the phrase list
confirms it (ADR-0022 item 7), and no resolver output changes.

Outputs (in --out-dir, gitignored under ingest_outputs/):
  candidates.csv     one row per candidate sentence, with the match class and the matched words
  checker_sheet.csv  the same sentences for the independent checker: no match class, blank judgement columns, a link to the filing
  counts.json        counts by class, year, form and section; candidate companies; input and phrase-list sha256; processed run id
  summary.md         the counts as tables

    uv run --project src/resolve python -m src.resolve.withdrawal_scan \\
        --processed-dir ingest_outputs/extract_cache/proc_20261030_r2 --out-dir ingest_outputs/withdrawal_scan/v1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_LEXICON = HERE / "config" / "withdrawal_lexicon_v2.yaml"
SENT_COLS = ["sent_id", "cik", "accession", "form", "t0_date", "section", "source_doc", "char_start", "char_end", "text"]
CHECKER_COLS = ["candidate_id", "cik", "ticker", "accession", "form", "t0_date", "filing_url", "text",
                "is_withdrawal", "period_scope", "metric_scope", "checker", "note"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Lexicon:
    """Compiled phrase list. `classify(text)` returns (class, matched words) for the first candidate class that matches, else for the
    first count-only class that matches, else (None, None)."""

    def __init__(self, path: Path):
        self.path = path
        self.sha256 = sha256_file(path)
        cfg = yaml.safe_load(path.read_text())
        self.version = cfg["version"]
        k = int(cfg["max_words_between"])
        obj = "(?:" + "|".join(re.escape(o).replace(r"\ ", r"\s+") for o in cfg["objects"]) + ")"
        gap = rf"(?:\W+\w+){{0,{k}}}?\W+"

        def near(verb: str) -> re.Pattern:
            v = f"(?:{verb})"
            return re.compile(rf"\b{v}\b{gap}\b{obj}\b|\b{obj}\b{gap}\b{v}\b", re.I)

        self.candidate = [(cls, near("|".join(pats))) for cls, pats in cfg["candidate_verbs"].items()]
        self.count_only = [(cls, near("|".join(pats))) for cls, pats in cfg["count_only"].items()]
        self.prefilter = re.compile(rf"\b{obj}\b", re.I)
        terms = cfg.get("exclude_terms") or []
        self.exclude = re.compile(r"\b(?:" + "|".join(terms) + r")\b", re.I) if terms else None

    def classify(self, text: str) -> tuple[str | None, str | None, bool]:
        """(class, matched words, is_candidate)."""
        if not isinstance(text, str) or not self.prefilter.search(text):
            return None, None, False
        if self.exclude is not None:
            text = self.exclude.sub(" ", text)
        for cls, rx in self.candidate:
            m = rx.search(text)
            if m:
                return cls, m.group(0), True
        for cls, rx in self.count_only:
            m = rx.search(text)
            if m:
                return cls, m.group(0), False
        return None, None, False


def filing_url(cik: str, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{accession}-index.htm"


def scan(sentences: pd.DataFrame, filings: pd.DataFrame, lex: Lexicon) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Returns (candidates, count_only_matches), both sorted by (t0_date, cik, accession, char_start, sent_id)."""
    hit = sentences[sentences["text"].str.contains(lex.prefilter, na=False)].copy()
    res = [lex.classify(t) for t in hit["text"]]
    hit["match_class"] = [r[0] for r in res]
    hit["matched_text"] = [r[1] for r in res]
    hit["is_candidate"] = [r[2] for r in res]
    hit = hit[hit["match_class"].notna()]
    tick = filings.drop_duplicates("accession").set_index("accession")["ticker_2015"] if "ticker_2015" in filings else pd.Series(dtype=str)
    hit["ticker"] = hit["accession"].map(tick).fillna("")
    hit["year"] = pd.to_datetime(hit["t0_date"]).dt.year
    hit = hit.sort_values(["t0_date", "cik", "accession", "char_start", "sent_id"], kind="mergesort").reset_index(drop=True)
    return hit[hit["is_candidate"]].reset_index(drop=True), hit[~hit["is_candidate"]].reset_index(drop=True)


def checker_sheet(cand: pd.DataFrame) -> pd.DataFrame:
    """The independent checker's sheet: no match class or matched words (so the list's guess does not steer the check), blank judgement
    columns. `candidate_id` is stable for the same input and phrase list."""
    out = pd.DataFrame({
        "candidate_id": [f"w{i + 1:05d}" for i in range(len(cand))],
        "cik": cand["cik"], "ticker": cand["ticker"], "accession": cand["accession"], "form": cand["form"],
        "t0_date": cand["t0_date"].astype(str),
        "filing_url": [filing_url(c, a) for c, a in zip(cand["cik"], cand["accession"])],
        "text": cand["text"],
    })
    for col in CHECKER_COLS[8:]:
        out[col] = ""
    return out[CHECKER_COLS]


def counts(cand: pd.DataFrame, only: pd.DataFrame, n_sentences: int, meta: dict) -> dict:
    def vc(s):
        return {str(k): int(v) for k, v in sorted(Counter(s).items())}

    distinct = cand.drop_duplicates(["cik", "text"]) if len(cand) else cand
    return {
        **meta,
        "sentences_read": n_sentences,
        "candidates": int(len(cand)),
        "candidates_distinct_text_per_company": int(len(distinct)),
        "candidate_companies": int(cand["cik"].nunique()) if len(cand) else 0,
        "candidate_filings": int(cand["accession"].nunique()) if len(cand) else 0,
        "candidates_by_class": vc(cand["match_class"]) if len(cand) else {},
        "candidates_by_year": vc(cand["year"]) if len(cand) else {},
        "candidates_by_form": vc(cand["form"]) if len(cand) else {},
        "candidates_by_section": vc(cand["section"]) if len(cand) else {},
        "count_only_by_class": vc(only["match_class"]) if len(only) else {},
        "count_only_by_year": vc(only["year"]) if len(only) else {},
    }


def summary_md(c: dict) -> str:
    def table(title, d):
        return [f"| {title} | n |", "|---|---|"] + [f"| {k} | {v} |" for k, v in d.items()] + [""]

    lines = [f"Withdrawal candidate scan, phrase list `{c['lexicon_version']}` (sha256 `{c['lexicon_sha256'][:12]}`), processed run "
             f"`{c['processed_run']}` (sentences sha256 `{c['sentences_sha256'][:12]}`). A candidate is not a withdrawal until checked (ADR-0022).", "",
             f"- sentences read: {c['sentences_read']:,}", f"- candidates: {c['candidates']:,} ({c['candidates_distinct_text_per_company']:,} distinct "
             f"sentence texts per company), in {c['candidate_filings']:,} filings of {c['candidate_companies']} companies",
             f"- count-only (declining to guide, never candidates): {sum(c['count_only_by_class'].values()):,}", ""]
    lines += table("candidates by class", c["candidates_by_class"]) + table("candidates by year (t0)", c["candidates_by_year"])
    lines += table("candidates by form", c["candidates_by_form"]) + table("candidates by section", c["candidates_by_section"])
    lines += table("count-only by year (t0)", c["count_only_by_year"])
    return "\n".join(lines)


def run(processed_dir: Path, out_dir: Path, lexicon_path: Path = DEFAULT_LEXICON) -> dict:
    sp, fp, mp = processed_dir / "sentences.parquet", processed_dir / "filings.parquet", processed_dir / "manifest.json"
    for p in (sp, fp):
        if not p.is_file():
            raise SystemExit(f"STOP: {p} is missing (copy it from gs://claimledger/processed/<run_id>/; read-only)")
    lex = Lexicon(lexicon_path)
    sentences = pd.read_parquet(sp, columns=SENT_COLS)
    filings = pd.read_parquet(fp, columns=[c for c in ["accession", "ticker_2015"] if c in pq.read_schema(fp).names])
    run_id = json.loads(mp.read_text()).get("run_id") if mp.is_file() else processed_dir.name
    cand, only = scan(sentences, filings, lex)
    meta = {"stage": "resolve", "task": "M3-01.5 withdrawal candidate scan", "processed_run": run_id,
            "sentences_sha256": sha256_file(sp), "lexicon_version": lex.version, "lexicon_sha256": lex.sha256}
    c = counts(cand, only, len(sentences), meta)
    out_dir.mkdir(parents=True, exist_ok=True)
    cand.drop(columns=["is_candidate"]).to_csv(out_dir / "candidates.csv", index=False, lineterminator="\n")
    checker_sheet(cand).to_csv(out_dir / "checker_sheet.csv", index=False, lineterminator="\n")
    (out_dir / "counts.json").write_text(json.dumps(c, indent=2, sort_keys=True) + "\n")
    (out_dir / "summary.md").write_text(summary_md(c))
    return c


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--processed-dir", type=Path, required=True, help="local copy of processed/<run_id>/ (sentences, filings, manifest)")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--lexicon", type=Path, default=DEFAULT_LEXICON)
    a = ap.parse_args(argv)
    c = run(a.processed_dir, a.out_dir, a.lexicon)
    print(f"{c['candidates']} candidates ({c['candidates_distinct_text_per_company']} distinct per company) in {c['candidate_companies']} "
          f"companies; count-only {sum(c['count_only_by_class'].values())}; by year {c['candidates_by_year']}; outputs in {a.out_dir}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
