"""Point-in-time retrieval for M4-10.2: BM25 over one company's processed sentences (D19, owner 2026-11-30: in-process BM25, no
embedding model).

The filter comes **before** ranking. A sentence can be retrieved for a claim only if:
- it belongs to the claim's company (`cik`);
- its filing was accepted on a day before the claim's `t0`, or it is in the claim's own filing.

Same-day filings are left out because `sentences.parquet` holds the acceptance day, not the time. Term statistics (document
frequency, average length) are computed on the filtered set only, so a later filing cannot change the ranking.

The claim's own sentence is cited separately and is never retrieved. Boilerplate is left out: headings, safe-harbor text,
`boilerplate_score` above the config's limit, and sentences outside the word-count range.

Nothing here reads licensed market data or the label store.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

COLUMNS = ["sent_id", "cik", "accession", "form", "t0_date", "text", "n_words", "is_heading", "is_safe_harbor", "boilerplate_score"]
STOP = set("""a an and are as at be been by for from has have in is it its of on or our that the their this to was we were will with
which would could may might should can than these those such also into over under per other more most less any all not no""".split())
TOKEN = re.compile(r"[a-z0-9][a-z0-9.%-]*")
K1, B = 1.2, 0.75


def tokenize(text: str) -> list[str]:
    out = []
    for t in TOKEN.findall(str(text).lower()):
        t = t.strip(".-")
        if len(t) > 1 and t not in STOP:
            out.append(t)
    return out


@dataclass
class Company:
    """The retrievable sentences of one company, with an inverted index over their tokens."""
    rows: pd.DataFrame
    day: np.ndarray                                      # acceptance day per sentence (datetime64[D])
    length: np.ndarray
    postings: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)   # token -> (rows, term frequencies)
    tokens: list[frozenset] = field(default_factory=list)                                # per row, for the near-duplicate check


def eligible(S: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """The sentences that may be retrieved at all (any claim): no headings, no safe harbor, no boilerplate, a sentence-sized text."""
    lo, hi = cfg.get("min_words", 6), cfg.get("max_words", 90)
    keep = (~S.is_heading.fillna(False).astype(bool) & ~S.is_safe_harbor.fillna(False).astype(bool)
            & (S.boilerplate_score.fillna(0) <= cfg.get("max_boilerplate", 0.5)) & S.n_words.between(lo, hi))
    return S[keep]


def build(S: pd.DataFrame) -> dict[str, Company]:
    """One `Company` per cik from eligible sentences."""
    out = {}
    for cik, g in S.groupby("cik", sort=True):
        g = g.reset_index(drop=True)
        post: dict[str, list[tuple[int, int]]] = defaultdict(list)
        lens = np.zeros(len(g), dtype=np.int32)
        for r, text in enumerate(g.text.to_numpy()):
            toks = tokenize(text)
            lens[r] = len(toks)
            for t, n in Counter(toks).items():
                post[t].append((r, n))
        arr = {t: (np.fromiter((r for r, _ in v), np.int32, len(v)), np.fromiter((n for _, n in v), np.float32, len(v)))
               for t, v in post.items()}
        toks = [frozenset(tokenize(x)) for x in g.text.to_numpy()]
        out[str(cik)] = Company(g, pd.to_datetime(g.t0_date).to_numpy().astype("datetime64[D]"), lens, arr, toks)
    return out


def allowed(c: Company, t0, own_accession: str | None, own_sent_id: str | None) -> np.ndarray:
    """The point-in-time mask: filings accepted on a day before t0, or the claim's own filing; never the claim's own sentence."""
    t0 = np.datetime64(pd.Timestamp(t0).date(), "D")
    m = c.day < t0
    if own_accession:
        m = m | (c.rows.accession.to_numpy() == own_accession)
    if own_sent_id:
        m = m & (c.rows.sent_id.to_numpy() != own_sent_id)
    return m


def retrieve(c: Company | None, query: str, t0, own_accession: str | None = None, own_sent_id: str | None = None,
             k: int = 5, max_jaccard: float = 0.7) -> list[dict]:
    """The k best sentences for `query` among those allowed at `t0` (BM25 on the allowed set; ties go to the later filing). Near
    duplicates (token Jaccard above `max_jaccard` with a kept sentence) are skipped."""
    if c is None:
        return []
    mask = allowed(c, t0, own_accession, own_sent_id)
    n = int(mask.sum())
    if n == 0:
        return []
    avg = float(c.length[mask].mean()) or 1.0
    scores = np.zeros(len(c.length), dtype=np.float64)
    hit = np.zeros(len(c.length), dtype=bool)
    for t in dict.fromkeys(tokenize(query)):
        if t not in c.postings:
            continue
        rows, tf = c.postings[t]
        keep = mask[rows]
        if not keep.any():
            continue
        rows, tf = rows[keep], tf[keep]
        idf = math.log(1 + (n - len(rows) + 0.5) / (len(rows) + 0.5))
        scores[rows] += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * c.length[rows] / avg))
        hit[rows] = True
    cand = np.flatnonzero(hit)
    if len(cand) == 0:
        return []
    # best score first; ties to the later filing, then the sentence id
    days = c.day[cand].astype("int64")
    ids = c.rows.sent_id.to_numpy()[cand].astype(str)
    order = cand[np.lexsort((ids, -days, -scores[cand]))]
    out, kept = [], []
    for r in order[: 20 * k]:
        toks = c.tokens[r]
        if any(len(toks & s) / max(1, len(toks | s)) > max_jaccard for s in kept):
            continue
        row = c.rows.iloc[r]
        out.append({"sent_id": str(row.sent_id), "accession": str(row.accession), "form": str(row.form),
                    "accepted_on": str(pd.Timestamp(row.t0_date).date()), "text": str(row.text), "score": round(scores[r], 4)})
        kept.append(toks)
        if len(out) == k:
            break
    return out


def query_for(f: dict) -> str:
    """The retrieval query of one claim: its sentence, its metric family and its target period."""
    fam = (f.get("metric_family") or "").replace("_", " ")
    return " ".join(x for x in (f.get("claim_text") or "", fam, f.get("target_period") or "") if x)
