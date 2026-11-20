"""M4-13 pilot (ADR-0032 steps 3-4): GAAP non-numeric claims verified from the company's later SEC filings, then from official
sources outside SEC and from news. Exploratory, development claims only: writes local files and decides nothing about the label store.

    uv run --project src/resolve python -m src.resolve.non_numeric_pilot select \\
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \\
        --extraction 'ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl' \\
        --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 --out-dir ingest_outputs/non_numeric_pilot/v0
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot sec --processed-dir ... --out-dir ... [--limit N]
    SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/resolve python -m src.resolve.non_numeric_pilot web --out-dir ...
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot score --out-dir ... --evidence-dir docs/evidence/m4/non_numeric_pilot/v0
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot compare --a <scored run> --b <scored run> --out-dir ...
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot sec|web ... --shard i/K     # a full run split by company
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot merge --from <shard dirs> --out-dir ...
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot verify --first <scored run> --out-dir ...
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot cascade --first ... --verify-dir ... --second ... --out-dir ...

select  Claims: development rows of the label store (`split.read_split` only: no held-out row is loaded, no verdict is read), joined
        with their extraction records: resolvability tier 0, basis GAAP or unclear, forward-looking. A statement is the first issue
        (t0, then proposition id) of a company's sentence, compared after whitespace, quote and case normalisation. The feasibility
        count's claim key is not used: with no magnitude it merges different statements of one company, class and period. Stratum: the
        feasibility's event lexicon (first match, `other_event` when none), used only to draw the sample: per stratum, the
        `sample.per_stratum` statements with the smallest sha256(seed:proposition_id). Writes funnel.json, statements.parquet, sample.csv.
sec     One `claude -p` call per sampled claim, with no tools. It is shown the claim and the company's later sentences in `processed/`:
        8-K releases and 10-Q / 10-K MD&A, accepted after the claim's t0 and by the window end. They are ranked by BM25 against the
        claim's words; a sentence needs at least one claim word, and outcome words only add to its score. The top `sec.top_k` are
        shown by date. The answer says whether the claim is checkable, the event, its deadline, and a verdict: done, not done or not
        stated. A done or not-done verdict quotes one shown sentence exactly. An answer is kept only if it is schema-valid and, for done
        or not done, its quote occurs in the sentence it names; otherwise it is retried, then recorded. Appends sec_answers.jsonl; a
        rerun skips answered claims.
web     For checkable claims the SEC step left `not stated`: one `claude -p` call with web search only (WebSearch, WebFetch, a budget
        cap per call). It looks at official sources first (the company's own releases and pages, regulators' records), then news, and
        gives a URL, the source kind, the publication date and an exact quote. Our code then fetches the URL itself, keeps the page text
        locally (never in the repository) and records its sha256. It accepts the answer only if the quote occurs in that text. Appends
        web_answers.jsonl. Pages on sec.gov are fetched with $SEC_USER_AGENT (SEC fair access, ADR-0017 B2), others with the generic
        `web.user_agent`; with $SEC_USER_AGENT unset a sec.gov page is not fetched and its quote counts as not found. The User-Agent
        is never written to an output file. `--limit N` on sec or web asks at most N pending claims (a smoke test; a rerun resumes).
v1      (`answer_format: outcome`) The model no longer gives a verdict: it reports what its source states about the event (`outcome`:
        happened, short, cancelled, delayed, pending, revised or none), the date or period the source gives for it, and the quote.
        `decide` turns that into done / not done / not stated with the filing's acceptance date or the page's publication date and
        the deadline: `happened` is done when reported or dated by the deadline, not done when dated after it, else not stated;
        `short` (a final result below the claim, after the deadline), `cancelled` and `delayed` are not done; `pending` is not done
        after the deadline; `revised` and `none` are not stated; anything dated before the claim is not stated. A web answer's date
        must be checked by the code: a sec.gov filing is dated by its EDGAR acceptance (its filing index page), any other page by the
        stated publication date occurring on the fetched page; an unverified date is not used (`web_date_not_verified`).
        v2 also uses a web answer only from the source kinds in `web.source_kinds_used` (official sources and news, not `other`). The SEC step also sees
        the sentences just before the claim in its own filing (`sec.context_sentences`); the web step skips claims whose deadline is
        after `as_of` (`web.skip_open`). `sample.skip_per_stratum` draws a fresh sample after an earlier one with the same seed.
score   Final verdict per claim, SEC first, then web. `fulfilled` or `not_fulfilled` needs a grounded quote from a source dated after t0.
        Nothing stated by any source gives `indeterminate`: ADR-0032 decision 6 requires this for the web, and this pilot applies it to
        SEC text too. A deadline after `as_of` with nothing stated gives `open`. Writes verdicts.csv and summary.json, and copies both to
        --evidence-dir without third-party page text.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import html
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import pandas as pd
import pyarrow.dataset as ds
import yaml

from . import split as splitmod
from .nongaap_feasibility import EVENT_LEXICON, event_type
from .run import git_commit
from .withdrawal_classify import LIMIT_RE, UsageLimit, answer_of, norm

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "src/resolve/config/non_numeric_v0.yaml"
DEFAULT_VERIFY_CONFIG = ROOT / "src/resolve/config/non_numeric_verify_v1.yaml"
LABEL_COLUMNS = ["proposition_id", "cik", "t0_date", "metric_family", "extractor_tier", "label_run_id"]
BASES = ("GAAP", "unclear")
TIER = 0                                   # the statements' extractor resolvability tier (source_verdicts.py reuses BASES, TIER, norm)
EVENT_TYPES = [n for n, _ in EVENT_LEXICON] + ["other_event"]
NOT_CHECKABLE = ["none", "vague_or_no_observable_outcome", "ongoing_policy", "already_happened", "conditional", "other"]
DEADLINE_BASIS = ["stated_date", "stated_period", "target_period", "default_window", "none"]
SOURCE_KINDS = ["company", "regulator", "sec_filing", "exchange", "news", "other", "none"]
AUTH_RE = re.compile(r"claude auth login|not logged in|login reached its time limit|invalid api key", re.I)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LABEL_YEAR = re.compile(r"^FY(\d{4})")

TEST_PROPS = {
    "checkable": {"type": "boolean"},
    "not_checkable_reason": {"enum": NOT_CHECKABLE},
    "event_type": {"enum": EVENT_TYPES},
    "event": {"type": "string"},
    "deadline": {"type": "string"},
    "deadline_basis": {"enum": DEADLINE_BASIS},
}
SEC_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [*TEST_PROPS, "verdict", "evidence_number", "quote", "note"],
    "properties": {**TEST_PROPS,
                   "verdict": {"enum": ["done", "not_done", "not_stated"]},
                   "evidence_number": {"type": "integer"},
                   "quote": {"type": "string"},
                   "note": {"type": "string"}},
}
WEB_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "url", "source_kind", "publisher", "published_date", "quote", "fact", "queries", "note"],
    "properties": {"verdict": {"enum": ["done", "not_done", "not_stated"]},
                   "url": {"type": "string"},
                   "source_kind": {"enum": SOURCE_KINDS},
                   "publisher": {"type": "string"},
                   "published_date": {"type": "string"},
                   "quote": {"type": "string"},
                   "fact": {"type": "string"},
                   "queries": {"type": "array", "items": {"type": "string"}},
                   "note": {"type": "string"}},
}
# v1 (`answer_format: outcome`): the model reports what a source states (the outcome and its date); `decide` gives the verdict
NOT_CHECKABLE_V1 = ["none", "financial_metric", "vague_or_no_observable_outcome", "ongoing_policy", "already_happened", "conditional",
                    "other"]
OUTCOMES = ["happened", "short", "cancelled", "delayed", "pending", "revised", "none"]
OUTCOME_PROPS = {"outcome": {"enum": OUTCOMES}, "event_date_from": {"type": "string"}, "event_date_to": {"type": "string"}}
SEC_SCHEMA_V1 = {
    "type": "object",
    "additionalProperties": False,
    "required": [*TEST_PROPS, *OUTCOME_PROPS, "evidence_number", "quote", "note"],
    "properties": {**TEST_PROPS, "not_checkable_reason": {"enum": NOT_CHECKABLE_V1}, **OUTCOME_PROPS,
                   "evidence_number": {"type": "integer"},
                   "quote": {"type": "string"},
                   "note": {"type": "string"}},
}
WEB_SCHEMA_V1 = {
    "type": "object",
    "additionalProperties": False,
    "required": [*OUTCOME_PROPS, *[k for k in WEB_SCHEMA["required"] if k != "verdict"]],
    "properties": {**OUTCOME_PROPS, **{k: v for k, v in WEB_SCHEMA["properties"].items() if k != "verdict"}},
}
# v2 (`answer_format: outcome_v2`): `short` becomes `missed` (any final result that does not meet the claim), and the SEC step says
# whether the claim's event is one specific event or any occurrence of a recurring kind (`event_is_specific`)
OUTCOMES_V2 = ["happened", "missed", "cancelled", "delayed", "pending", "revised", "none"]
OUTCOME_PROPS_V2 = {**OUTCOME_PROPS, "outcome": {"enum": OUTCOMES_V2}}
SEC_SCHEMA_V2 = {
    "type": "object",
    "additionalProperties": False,
    "required": [*TEST_PROPS, "event_is_specific", *OUTCOME_PROPS_V2, "evidence_number", "quote", "note"],
    "properties": {**TEST_PROPS, "not_checkable_reason": {"enum": NOT_CHECKABLE_V1}, "event_is_specific": {"type": "boolean"},
                   **OUTCOME_PROPS_V2,
                   "evidence_number": {"type": "integer"},
                   "quote": {"type": "string"},
                   "note": {"type": "string"}},
}
WEB_SCHEMA_V2 = {**WEB_SCHEMA_V1, "properties": {**WEB_SCHEMA_V1["properties"], **OUTCOME_PROPS_V2}}
SCHEMAS = {"verdict": {"sec": SEC_SCHEMA, "web": WEB_SCHEMA}, "outcome": {"sec": SEC_SCHEMA_V1, "web": WEB_SCHEMA_V1},
           "outcome_v2": {"sec": SEC_SCHEMA_V2, "web": WEB_SCHEMA_V2}}
OUTCOME_FORMATS = ("outcome", "outcome_v2")
SENT_COLUMNS = ["cik", "accession", "form", "section", "source_doc", "char_start", "sent_id", "t0_date", "text"]
COMPANY_COLUMNS = ["cik", "name_universe", "name_sec_now", "ticker_2015", "fye_month", "former_names"]

TOKEN = re.compile(r"[a-z][a-z0-9]+(?:-[a-z0-9]+)*")
STOP = frozenset("""
a about after also an and anticipate anticipated anticipates any approximately are as at be been before being believe believes both by
can company companies continue continued continues could current currently during each end expect expected expects first fiscal for
four fourth from full further half has have its in including into intend intends is it later may more new next not of on or other our
over plan planned plans quarter quarters remain second should such than that the their these third this those three through to two
under until up us was we well were which while will with within would year years
""".split())
OUTCOME_TERMS = ("completed", "complete", "completion", "closed", "closing", "launched", "launch", "opened", "approved", "approval",
                 "received", "terminated", "termination", "cancelled", "canceled", "delayed", "postponed", "abandoned", "withdrawn",
                 "finalized", "began", "commenced", "introduced", "achieved")
SUFFIXES = ("ings", "ing", "ions", "ion", "ed", "es", "s", "al", "e")   # a light stemmer: complete / completed / completion match


# ---------------------------------------------------------------- config and provenance

def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def schema_sha256(schema: dict) -> str:
    return hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()


def load_config(path: Path = DEFAULT_CONFIG) -> tuple[dict, dict]:
    cfg = yaml.safe_load(Path(path).read_text())
    cfg["_system"] = {k: (ROOT / v).read_text() for k, v in cfg["prompts"].items()}
    cfg["_schemas"] = SCHEMAS[cfg.get("answer_format", "verdict")]
    prov = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"],
            "config_sha256": sha256_file(Path(path)),
            "prompt_sha256": {k: sha256_file(ROOT / v) for k, v in cfg["prompts"].items()},
            "schema_sha256": {k: schema_sha256(v) for k, v in cfg["_schemas"].items()},
            "code_commit": git_commit()}
    return cfg, prov


# ---------------------------------------------------------------- select

def load_records(patterns: list[str]) -> pd.DataFrame:
    """The fields of every extraction record that the pilot needs."""
    files = sorted({Path(p) for pat in patterns for p in glob.glob(pat)})
    if not files:
        raise SystemExit(f"STOP: no record files match {patterns}")
    rows = []
    for f in files:
        with open(f) as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                m, src = r.get("metric") or {}, r.get("source") or {}
                rows.append({"proposition_id": r["proposition_id"], "accession": src.get("accession") or "",
                             "doc_type": src.get("doc_type") or "", "family": m.get("family"),
                             "basis": m.get("basis") or "null", "target": (r.get("target_period") or {}).get("label") or "",
                             "forward_looking": bool(r.get("is_forward_looking")),
                             "conditionality": r.get("conditionality") or "", "sentence": r.get("raw_span") or ""})
    return pd.DataFrame(rows)


def statements(labels: Path, recs: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Development GAAP non-numeric statements: the first issue of each (cik, normalised sentence)."""
    lab = splitmod.read_split(labels, "development", columns=LABEL_COLUMNS)
    d = lab.merge(recs, on="proposition_id", how="left", validate="one_to_one")
    missing = int(d["family"].isna().sum())
    if missing:
        raise SystemExit(f"STOP: {missing} development rows have no extraction record")
    funnel: dict = {"development_rows": len(d)}
    d = d[pd.to_numeric(d["extractor_tier"], errors="coerce") == TIER]
    funnel["tier0_rows"] = len(d)
    d = d[d["basis"].isin(BASES)]
    funnel["gaap_or_unclear_rows"] = len(d)
    d = d[d["forward_looking"]]
    funnel["forward_looking_rows"] = len(d)
    d = d.assign(sent_norm=d["sentence"].map(norm))
    d = d[d["sent_norm"] != ""].sort_values(["t0_date", "proposition_id"], kind="mergesort")
    rows = d.groupby(["cik", "sent_norm"]).size()
    st = d.drop_duplicates(["cik", "sent_norm"]).copy()
    st["n_rows"] = [int(rows[(c, s)]) for c, s in zip(st["cik"], st["sent_norm"])]
    st["stratum"] = st["sentence"].map(event_type)
    st["t0_date"] = pd.to_datetime(st["t0_date"]).dt.strftime("%Y-%m-%d")
    funnel["statements"] = len(st)
    funnel["statements_by_stratum"] = {k: int(v) for k, v in st["stratum"].value_counts().sort_index().items()}
    keep = ["proposition_id", "cik", "t0_date", "accession", "doc_type", "family", "basis", "target", "conditionality",
            "sentence", "n_rows", "stratum", "label_run_id"]
    return st[keep].reset_index(drop=True), funnel


def shard_of(cik: str, n_shards: int) -> int:
    """A company's shard: all of a company's claims go to one shard, the same on every machine."""
    return int(hashlib.sha256(str(cik).encode()).hexdigest(), 16) % n_shards


def parse_shard(text: str | None) -> tuple[int, int] | None:
    """'i/K' (shard i of K, from 0) -> (i, K)."""
    if not text:
        return None
    i, k = (int(x) for x in text.split("/"))
    if not 0 <= i < k:
        raise SystemExit(f"STOP: shard {text} is not i/K with 0 <= i < K")
    return i, k


def hash_rank(seed: int, pid: str) -> str:
    return hashlib.sha256(f"{seed}:{pid}".encode()).hexdigest()


def draw(st: pd.DataFrame, per_stratum: int, seed: int, skip: int = 0) -> pd.DataFrame:
    """Per stratum, the statements ranked skip+1 .. skip+per_stratum by sha256(seed:proposition_id): stable when other statements
    are added; `skip` draws a fresh sample after an earlier one with the same seed."""
    h = st.assign(_h=[hash_rank(seed, p) for p in st["proposition_id"]]).sort_values(["stratum", "_h"], kind="mergesort")
    r = h.groupby("stratum", sort=True).cumcount()
    return h[(r >= skip) & (r < skip + per_stratum)].drop(columns="_h").reset_index(drop=True)


def companies(processed_dir: Path, ciks: list[str]) -> pd.DataFrame:
    c = pd.read_parquet(Path(processed_dir) / "dim_company.parquet", columns=COMPANY_COLUMNS)
    c = c[c["cik"].isin(ciks)].copy()
    c["former_names"] = c["former_names"].map(_names)
    return c


def _names(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    if isinstance(v, str):
        return v
    try:
        return "; ".join(str(x.get("name", x)) if isinstance(x, dict) else str(x) for x in v)
    except TypeError:
        return str(v)


def select(labels: Path, patterns: list[str], processed_dir: Path, out_dir: Path, config: Path = DEFAULT_CONFIG) -> dict:
    cfg, prov = load_config(config)
    out_dir.mkdir(parents=True, exist_ok=True)
    st, funnel = statements(labels, load_records(patterns))
    if cfg["sample"].get("all"):          # a full run: every statement
        sample = st.copy()
    else:
        sample = draw(st, int(cfg["sample"]["per_stratum"]), int(cfg["sample"]["seed"]), int(cfg["sample"].get("skip_per_stratum", 0)))
    sample = sample.merge(companies(processed_dir, sorted(sample["cik"].unique())), on="cik", how="left")
    st.to_parquet(out_dir / "statements.parquet", index=False)
    sample.to_csv(out_dir / "sample.csv", index=False, lineterminator="\n")     # the same bytes on every OS (shards compare it)
    funnel.update({"sample": len(sample), "sample_by_stratum": {k: int(v) for k, v in sample["stratum"].value_counts().sort_index().items()},
                   "labels": str(labels), "split": "development (split.read_split)", **prov})
    (out_dir / "funnel.json").write_text(json.dumps(funnel, indent=2) + "\n")
    return funnel


# ---------------------------------------------------------------- sec: retrieval

def window_end(target: str, t0: date, years_after_target: int, days_no_target: int) -> date:
    """Last acceptance date of the later filings shown: the end of the year after the target's fiscal year, else t0 plus a fixed span."""
    m = LABEL_YEAR.match(target or "")
    if m:
        return max(date(int(m.group(1)) + years_after_target, 12, 31), t0 + timedelta(days=120))
    return t0 + timedelta(days=days_no_target)


def stem(t: str) -> str:
    for suf in SUFFIXES:
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            return t[: -len(suf)]
    return t


def tokens(s: str) -> list[str]:
    """Stemmed content words (stop words dropped)."""
    return [stem(t) for t in TOKEN.findall(norm(s)) if t not in STOP]


OUTCOME_STEMS = tuple(dict.fromkeys(stem(t) for t in OUTCOME_TERMS))


def bm25_rank(query: str, docs: list[list[str]], k: int, outcome_weight: float, k1: float = 1.2, b: float = 0.75) -> list[int]:
    """Indices of the top k documents by BM25. Claim words are the query's content words other than outcome words; a document needs
    at least one claim word, and outcome words (completed, closed, launched, ...) add `outcome_weight` times their BM25 score."""
    q = [t for t in dict.fromkeys(tokens(query)) if t not in OUTCOME_STEMS]
    n = len(docs)
    if not n or not q:
        return []
    avgdl = (sum(len(d) for d in docs) / n) or 1.0
    df = Counter(t for d in docs for t in set(d))
    extra = list(OUTCOME_STEMS)

    def part(tf: Counter, dl: int, terms: list[str]) -> float:
        s = 0.0
        for t in terms:
            f = tf.get(t, 0)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
        return s

    scored = []
    for i, d in enumerate(docs):
        tf = Counter(d)
        s_claim = part(tf, len(d), q)
        if s_claim > 0:
            scored.append((s_claim + outcome_weight * part(tf, len(d), extra), i))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [i for _, i in scored[:k]]


def company_sentences(processed_dir: Path, cik: str, sections: list[str]) -> pd.DataFrame:
    dset = ds.dataset(Path(processed_dir) / "sentences.parquet")
    filt = (ds.field("cik") == cik) & ds.field("section").isin(sections)
    s = dset.to_table(columns=SENT_COLUMNS, filter=filt).to_pandas()
    s["t0_date"] = pd.to_datetime(s["t0_date"]).dt.date
    return s.sort_values(["t0_date", "accession", "source_doc", "char_start", "sent_id"], kind="mergesort").reset_index(drop=True)


def claim_context(c: pd.Series, sents: pd.DataFrame, n: int) -> list[str]:
    """Up to n sentences just before the claim in its own filing (same document, by position); empty when the claim is not found."""
    own = sents[sents["accession"] == c["accession"]] if n > 0 else sents.iloc[0:0]
    key = norm(c["sentence"])
    hit = next((i for i, t in zip(own.index, own["text"]) if key and (key in norm(t) or (len(norm(t)) > 40 and norm(t) in key))), None)
    if hit is None:
        return []
    doc = own[own["source_doc"] == own.at[hit, "source_doc"]].sort_values(["char_start", "sent_id"], kind="mergesort")
    pos = list(doc.index).index(hit)
    return [str(t) for t in doc["text"].iloc[max(0, pos - n):pos]]


def sec_candidates(claim: pd.Series, sents: pd.DataFrame, toks: list[list[str]], cfg: dict) -> pd.DataFrame:
    """The company's sentences accepted after the claim's t0 and by the window end, the top k by BM25, in date order."""
    t0 = date.fromisoformat(claim["t0_date"])
    end = window_end(claim["target"], t0, int(cfg["sec"]["window_years_after_target"]), int(cfg["sec"]["window_days_no_target"]))
    idx = [i for i, d in enumerate(sents["t0_date"]) if t0 < d <= end]
    top = bm25_rank(claim["sentence"], [toks[i] for i in idx], int(cfg["sec"]["top_k"]), float(cfg["sec"]["outcome_weight"]))
    c = sents.iloc[[idx[i] for i in top]]
    c = c.sort_values(["t0_date", "accession", "source_doc", "char_start", "sent_id"], kind="mergesort").reset_index(drop=True)
    return c.assign(window_end=end.isoformat())


# ---------------------------------------------------------------- the LLM calls

def claude_cli_runner(cfg: dict, step: str, schema: dict) -> Callable[[str], dict]:
    """`claude -p` in an empty directory (no project CLAUDE.md is loaded), as the extraction runner and the M4-12 pilot call it."""
    flags = cfg["runner"][f"{step}_flags"]
    timeout = cfg["runner"][f"{step}_timeout_s"]
    budget = ["--max-budget-usd", str(cfg["web"]["max_budget_usd"])] if step == "web" else []

    def call(user: str) -> dict:
        with tempfile.TemporaryDirectory(prefix=f"claimledger-m413-{step}-") as tmp:
            sp = Path(tmp) / "system.md"
            sp.write_text(cfg["_system"][step])
            cmd = ["claude", "-p", "--model", cfg["model"]["id"], "--effort", cfg["model"]["effort"], *flags, *budget,
                   "--system-prompt-file", str(sp), "--json-schema", json.dumps(schema)]
            r = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=tmp, timeout=timeout)
        raw = (r.stdout or "") + "\n" + (r.stderr or "")
        try:
            res = json.loads(r.stdout)
        except json.JSONDecodeError:
            res = {"is_error": True, "error": raw[-1500:]}
        if r.returncode != 0 or res.get("is_error"):
            if res.get("api_error_status") == 429 or LIMIT_RE.search(raw):
                raise UsageLimit(raw[-500:])
            if AUTH_RE.search(raw):
                raise UsageLimit("not signed in: " + raw[-300:])
            res["is_error"] = True
            res.setdefault("error", raw[-1500:])
        return res
    return call


def _meta(res: dict) -> tuple[float, list[str]]:
    return float(res.get("total_cost_usd") or 0), sorted((res.get("modelUsage") or {}).keys())


def context_lines(context: list[str]) -> list[str]:
    return ["Context, the sentences just before the claim in the same filing:", *[f"  {t}" for t in context]] if context else []


def sec_message(c: pd.Series, cands: pd.DataFrame, default_deadline: str, context: list[str] = (), span: str = "one year") -> str:
    lines = [f"Company: {c.get('name_universe') or c.get('name_sec_now') or ''} (CIK {c['cik']}; ticker in 2015: "
             f"{c.get('ticker_2015') or 'unknown'}; fiscal year ends in month {c.get('fye_month') or 'unknown'})",
             f"Claim made in a {c['doc_type']} filing accepted on {c['t0_date']} (accession {c['accession']}):",
             f"\"{c['sentence']}\"",
             *context_lines(list(context)),
             f"Target period given by the extractor: {c['target'] or 'none'}",
             f"If the claim states no date or period, its deadline is {default_deadline} ({span} after the claim).",
             "",
             "Sentences from the company's later SEC filings (accepted after the claim), numbered:"]
    if len(cands):
        for i, s in enumerate(cands.itertuples(index=False), start=1):
            lines.append(f"[{i}] ({s.form}, accepted {s.t0_date}, accession {s.accession}) {s.text}")
    else:
        lines.append("(none found)")
    return "\n".join(lines)


def stated(a: dict) -> bool:
    """Whether the answer says its source states something: v1 an outcome other than none, v0 a done / not done verdict."""
    return a["outcome"] != "none" if "outcome" in a else a["verdict"] != "not_stated"


def _iso(d: str) -> bool:
    try:
        return bool(DATE_RE.match(d)) and date.fromisoformat(d) is not None
    except ValueError:
        return False


def dates_valid(a: dict) -> str | None:
    if "outcome" not in a:
        return None
    f, t = a["event_date_from"], a["event_date_to"]
    if bool(f) != bool(t):
        return "event dates: both or neither"
    if f and not (_iso(f) and _iso(t) and f <= t):
        return "event dates are not two YYYY-MM-DD dates in order"
    return None


def sec_valid(a: dict, n_cands: int, required: list[str] = tuple(SEC_SCHEMA["required"])) -> str | None:
    missing = [k for k in required if k not in a]
    if missing:
        return f"missing {missing}"
    if a["checkable"] and not DATE_RE.match(a["deadline"] or ""):
        return "checkable without a YYYY-MM-DD deadline"
    why = dates_valid(a)
    if why:
        return why
    if stated(a):
        if not a["checkable"]:
            return "an outcome on a claim marked not checkable"
        if not (1 <= int(a["evidence_number"]) <= n_cands) or not a["quote"].strip():
            return "an outcome without a shown sentence and a quote"
    return None


def sec_ground(a: dict, cands: pd.DataFrame) -> bool:
    if not stated(a):
        return False
    return norm(a["quote"]) in norm(cands.iloc[int(a["evidence_number"]) - 1]["text"])


def ask_sec(call: Callable[[str], dict], user: str, cands: pd.DataFrame, attempts: int, model: str,
            required: list[str] = tuple(SEC_SCHEMA["required"])) -> dict:
    """{'status': 'ok' | 'ungrounded' | 'invalid' | 'error', 'answer', 'grounded', 'attempts', 'cost_usd', 'error'}."""
    last: dict = {"status": "error", "answer": None, "grounded": False, "error": None}
    cost = 0.0
    for n in range(1, attempts + 1):
        res = call(user)
        c, used = _meta(res)
        cost += c
        if used and model not in used:
            last = {"status": "error", "answer": None, "grounded": False, "error": f"model mismatch: {used}"}
            continue
        a = answer_of(res)
        if a is None:
            last = {"status": "error", "answer": None, "grounded": False, "error": str(res.get("error", ""))[-300:]}
            continue
        why = sec_valid(a, len(cands), required)
        if why:
            last = {"status": "invalid", "answer": a, "grounded": False, "error": why}
            continue
        g = sec_ground(a, cands)
        last = {"status": "ok" if (g or not stated(a)) else "ungrounded", "answer": a, "grounded": g, "error": None}
        if last["status"] == "ok":
            return {**last, "attempts": n, "cost_usd": round(cost, 4)}
    return {**last, "attempts": attempts, "cost_usd": round(cost, 4)}


def write_as_done(futs: list, f) -> int:
    """Write each answer as its call finishes. When a call raises (a usage limit, a signed-out CLI) or the run is interrupted, the calls
    still queued are cancelled before the error propagates, so the pool waits only for the calls already running."""
    n = 0
    try:
        for fut in as_completed(futs):
            f.write(json.dumps(fut.result(), ensure_ascii=False, default=str) + "\n")
            f.flush()
            n += 1
    except BaseException:
        for x in futs:
            x.cancel()
        raise
    return n


def load_answers(path: Path) -> dict[str, dict]:
    """proposition_id -> the last usable answer line (an `error` line is asked again on the next run)."""
    out: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("status") != "error":
                    out[r["proposition_id"]] = r
    return out


def default_deadline(t0: str, cfg: dict) -> str:
    return (date.fromisoformat(t0) + timedelta(days=int(cfg["deadline"]["default_window_days"]))).isoformat()


def default_span(cfg: dict) -> str:
    d = int(cfg["deadline"]["default_window_days"])
    return {365: "one year", 730: "two years"}.get(d, f"{d} days")


def run_sec(processed_dir: Path, out_dir: Path, config: Path = DEFAULT_CONFIG, call: Callable[[str], dict] | None = None,
            limit: int | None = None, shard: tuple[int, int] | None = None) -> dict:
    cfg, prov = load_config(config)
    check_sample(cfg, out_dir)
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False)
    if shard:
        sample = sample[[shard_of(c, shard[1]) == shard[0] for c in sample["cik"]]]
    ans_p = out_dir / "sec_answers.jsonl"
    done = set(load_answers(ans_p))
    todo = sample[~sample["proposition_id"].isin(done)]
    if limit is not None:
        todo = todo.head(limit)
    call = call or claude_cli_runner(cfg, "sec", cfg["_schemas"]["sec"])
    n_ctx = int(cfg["sec"].get("context_sentences", 0))
    jobs = []
    for cik, g in todo.groupby("cik", sort=True):
        sents = company_sentences(processed_dir, cik, cfg["sec"]["sections"])
        toks = [tokens(t) for t in sents["text"]]
        for _, c in g.iterrows():
            jobs.append((c, sec_candidates(c, sents, toks, cfg), claim_context(c, sents, n_ctx)))

    def one(c: pd.Series, cands: pd.DataFrame, ctx: list[str]) -> dict:
        user = sec_message(c, cands, default_deadline(c["t0_date"], cfg), ctx, default_span(cfg))
        out = ask_sec(call, user, cands, int(cfg["runner"]["max_attempts"]), cfg["model"]["id"], cfg["_schemas"]["sec"]["required"])
        ev = {}
        if out["grounded"]:
            s = cands.iloc[int(out["answer"]["evidence_number"]) - 1]
            ev = {"evidence_accession": s["accession"], "evidence_form": s["form"], "evidence_date": str(s["t0_date"]),
                  "evidence_sent_id": s["sent_id"], "evidence_text": s["text"]}
        return {"proposition_id": c["proposition_id"], "n_candidates": len(cands), "context": ctx,
                "window_end": cands["window_end"].iloc[0] if len(cands) else "", **out, **ev, **prov}

    with ThreadPoolExecutor(max_workers=int(cfg["runner"]["workers"])) as pool, open(ans_p, "a") as f:
        n_new = write_as_done([pool.submit(one, *job) for job in jobs], f)
    return {"answered_now": n_new, "answered_before": len(done), "shard": f"{shard[0]}/{shard[1]}" if shard else "all", **prov}


# ---------------------------------------------------------------- web: search, then our own fetch and quote check

SCRIPT_RE = re.compile(r"<(script|style|noscript|svg|template)\b.*?</\1\s*>", re.I | re.S)
BLOCK_RE = re.compile(r"<\s*(?:br|/p|/div|/li|/h[1-6]|/tr|/td|/th|/section|/article|/header|/footer)\b[^>]*>", re.I)
TAG_RE = re.compile(r"<[^>]+>")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def html_text(s: str) -> str:
    s = SCRIPT_RE.sub(" ", s)
    s = BLOCK_RE.sub("\n", s)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    return re.sub(r"[ \t\r\f\v]+", " ", s)


SEC_HOST_RE = re.compile(r"(^|\.)sec\.gov$", re.I)
EDGAR_ACC_RE = re.compile(r"/Archives/edgar/data/(\d+)/(\d{10})(\d{2})(\d{6})(?:/|$)", re.I)
ACCEPTED_RE = re.compile(r"\bAccepted\s+(\d{4}-\d{2}-\d{2})\b")
ISO_DATE_RE = re.compile(r"(?<!\d)((?:19|20)\d{2}-\d{2}-\d{2})(?!\d)")


def fetch(url: str, cfg: dict) -> dict:
    """GET the page ourselves: its text (kept locally), sha256 of the bytes, retrieval time. No cookies, no JavaScript.
    sec.gov gets $SEC_USER_AGENT (a contact, SEC fair access) and is skipped without it; the User-Agent is never returned."""
    got = {"retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if not re.match(r"^https?://", url or ""):
        return {**got, "fetch_status": "no_url"}
    ua = cfg["web"]["user_agent"]
    if SEC_HOST_RE.search(urllib.parse.urlsplit(url).hostname or ""):
        ua = os.environ.get("SEC_USER_AGENT", "").strip()
        if not ua:
            return {**got, "fetch_status": "sec_no_user_agent"}
    req = urllib.request.Request(url, headers={"User-Agent": ua,
                                               "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=float(cfg["web"]["fetch_timeout_s"])) as r:
            raw = r.read(int(cfg["web"]["fetch_max_bytes"]) + 1)
            ctype = r.headers.get("Content-Type", "") or ""
            charset = r.headers.get_content_charset() or "utf-8"
            final = r.geturl()
    except Exception as e:  # noqa: BLE001 - every failure is recorded, none stops the run
        return {**got, "fetch_status": "error", "fetch_error": f"{type(e).__name__}: {e}"[:300]}
    out = {**got, "final_url": final, "content_type": ctype, "content_sha256": hashlib.sha256(raw).hexdigest(),
           "truncated": len(raw) > int(cfg["web"]["fetch_max_bytes"])}
    if "pdf" in ctype.lower():
        return {**out, "fetch_status": "pdf_not_read"}
    body = raw.decode(charset, errors="replace")
    is_html = "html" in ctype.lower() or body.lstrip()[:1] == "<"
    # ISO dates anywhere in the HTML (meta tags included), only to check a stated publication date; not kept in the answer file
    return {**out, "fetch_status": "ok", "text": html_text(body) if is_html else body,
            "html_dates": sorted(set(ISO_DATE_RE.findall(body)))[:500] if is_html else []}


def edgar_filing(url: str) -> tuple[str, str] | None:
    """(cik, accession) of a sec.gov EDGAR archive URL, else None."""
    u = urllib.parse.urlsplit(url or "")
    m = EDGAR_ACC_RE.search(u.path) if SEC_HOST_RE.search(u.hostname or "") else None
    return (str(int(m.group(1))), f"{m.group(2)}-{m.group(3)}-{m.group(4)}") if m else None


def edgar_accepted(url: str, fetcher: Callable[[str], dict], attempts: int = 3, pause_s: float = 1.0) -> str:
    """The acceptance date of the EDGAR filing a sec.gov URL belongs to, from its filing index page; '' when unknown. A failed fetch is
    retried with exponential backoff (SEC fair access)."""
    f = edgar_filing(url)
    if not f:
        return ""
    idx = f"https://www.sec.gov/Archives/edgar/data/{f[0]}/{f[1].replace('-', '')}/{f[1]}-index.htm"
    for n in range(attempts):
        page = fetcher(idx)
        m = ACCEPTED_RE.search(page.get("text", "")) if page.get("fetch_status") == "ok" else None
        if m:
            return m.group(1)
        if n + 1 < attempts:
            time.sleep(pause_s * 2 ** n)
    return ""


def date_in_text(d: str, text: str) -> bool:
    """Whether the stated publication date appears in the page text in a common format."""
    try:
        x = date.fromisoformat(d)
    except ValueError:
        return False
    m = MONTHS[x.month - 1]
    forms = [x.isoformat(), f"{m} {x.day}, {x.year}", f"{m[:3]} {x.day}, {x.year}", f"{m[:3]}. {x.day}, {x.year}",
             f"{m} {x.day:02d}, {x.year}", f"{m[:3]} {x.day:02d}, {x.year}", f"{x.day} {m} {x.year}", f"{x.day:02d} {m[:3]} {x.year}",
             f"{x.month:02d}/{x.day:02d}/{x.year}", f"{x.month}/{x.day}/{x.year}"]
    t = norm(text)
    return any(norm(f) in t for f in forms)


def web_message(c: pd.Series, a: dict, context: list[str] = ()) -> str:
    return "\n".join([
        f"Company: {c.get('name_universe') or c.get('name_sec_now') or ''} (CIK {c['cik']}; ticker in 2015: "
        f"{c.get('ticker_2015') or 'unknown'}; current SEC name: {c.get('name_sec_now') or 'unknown'}; former names: "
        f"{c.get('former_names') or 'none'})",
        f"Claim made in a {c['doc_type']} filing accepted on {c['t0_date']}:",
        f"\"{c['sentence']}\"",
        *context_lines(list(context)),
        f"Event to check: {a['event']}",
        f"Deadline: {a['deadline']} ({a['deadline_basis']})",
        "The company's later earnings releases and 10-Q / 10-K MD&A that we hold do not state the outcome."])


def web_valid(a: dict, required: list[str] = tuple(WEB_SCHEMA["required"])) -> str | None:
    missing = [k for k in required if k not in a]
    if missing:
        return f"missing {missing}"
    why = dates_valid(a)
    if why:
        return why
    if stated(a):
        if not re.match(r"^https?://", a["url"]) or not a["quote"].strip():
            return "done / not done without a URL and a quote"
        if not DATE_RE.match(a["published_date"] or ""):
            return "done / not done without a YYYY-MM-DD publication date"
    return None


def ask_web(call: Callable[[str], dict], user: str, fetcher: Callable[[str], dict], cfg: dict) -> tuple[dict, dict | None]:
    """The web answer and, for done / not done, our fetch of its URL. Retried when the answer is invalid or its quote is not found."""
    last: dict = {"status": "error", "answer": None, "grounded": False, "error": None}
    page = None
    cost, attempts = 0.0, int(cfg["runner"]["max_attempts"])
    for n in range(1, attempts + 1):
        res = call(user)
        c, used = _meta(res)
        cost += c
        if used and cfg["model"]["id"] not in used:
            last = {"status": "error", "answer": None, "grounded": False, "error": f"model mismatch: {used}"}
            continue
        a = answer_of(res)
        if a is None:
            last = {"status": "error", "answer": None, "grounded": False, "error": str(res.get("error", ""))[-300:]}
            continue
        why = web_valid(a, cfg["_schemas"]["web"]["required"])
        if why:
            last = {"status": "invalid", "answer": a, "grounded": False, "error": why}
            continue
        if not stated(a):
            return {"status": "ok", "answer": a, "grounded": False, "error": None, "attempts": n, "cost_usd": round(cost, 4)}, None
        page = fetcher(a["url"])
        q = norm(a["quote"])
        g = page.get("fetch_status") == "ok" and len(q) >= int(cfg["web"]["min_quote_chars"]) and q in norm(page.get("text", ""))
        last = {"status": "ok" if g else "ungrounded", "answer": a, "grounded": bool(g),
                "error": None if g else f"quote not found ({page.get('fetch_status')})"}
        if g:
            return {**last, "attempts": n, "cost_usd": round(cost, 4)}, page
    return {**last, "attempts": attempts, "cost_usd": round(cost, 4)}, page


def run_web(out_dir: Path, config: Path = DEFAULT_CONFIG, call: Callable[[str], dict] | None = None,
            fetcher: Callable[[str], dict] | None = None, limit: int | None = None, shard: tuple[int, int] | None = None) -> dict:
    cfg, prov = load_config(config)
    check_sample(cfg, out_dir)
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False).set_index("proposition_id", drop=False)
    sec = load_answers(out_dir / "sec_answers.jsonl")
    ans_p, pages = out_dir / "web_answers.jsonl", out_dir / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    done = set(load_answers(ans_p))
    # checkable claims the SEC step did not settle: nothing stated, an outcome not shown to be by the deadline, or a quote never matched;
    # with `web.skip_open`, not those whose deadline is after as_of (they are `open` unless SEC text settles them)
    # with `web.skip_strata`, not claims of those strata (v3: other_event stops at the SEC step); with a shard, only its companies
    skip_open, skip_strata = bool(cfg["web"].get("skip_open", False)), set(cfg["web"].get("skip_strata") or [])
    todo = [pid for pid, r in sec.items() if r.get("answer") and r["answer"]["checkable"] and pid not in done and pid in sample.index
            and r["status"] in ("ok", "ungrounded") and sec_result(r, sample.loc[pid, "t0_date"])[0] == "not_stated"
            and not (skip_open and r["answer"]["deadline"] > cfg["as_of"]) and sample.loc[pid, "stratum"] not in skip_strata
            and (shard is None or shard_of(sample.loc[pid, "cik"], shard[1]) == shard[0])]
    if limit is not None:
        todo = todo[:limit]
    call = call or claude_cli_runner(cfg, "web", cfg["_schemas"]["web"])
    v1 = cfg.get("answer_format") in OUTCOME_FORMATS
    fetcher = fetcher or (lambda u: fetch(u, cfg))

    def one(pid: str) -> dict:
        c = sample.loc[pid]
        out, page = ask_web(call, web_message(c, sec[pid]["answer"], sec[pid].get("context") or []), fetcher, cfg)
        rec = {"proposition_id": pid, **out, **prov}
        if page is not None:
            text, html_dates = page.pop("text", None), page.pop("html_dates", [])
            if text is not None and page.get("content_sha256"):
                (pages / f"{page['content_sha256']}.txt").write_text(text)
            if out["answer"] and text is not None:
                pub = out["answer"]["published_date"]
                page["date_in_page"] = date_in_text(pub, text) or pub in html_dates
            if v1 and out["grounded"]:          # a sec.gov filing is dated by its EDGAR acceptance, not by the model
                page["edgar_accepted"] = edgar_accepted(page.get("final_url") or out["answer"]["url"], fetcher)
            rec["fetch"] = page
        return rec

    with ThreadPoolExecutor(max_workers=int(cfg["runner"]["web_workers"])) as pool, open(ans_p, "a") as f:
        n_new = write_as_done([pool.submit(one, pid) for pid in todo], f)
    return {"asked_now": n_new, "asked_before": len(done), **prov}


# ---------------------------------------------------------------- score

def decide(a: dict, evidence_date: str, deadline: str, t0: str, claim: dict | None = None) -> tuple[str, str]:
    """done / not_done / not_stated from what a grounded source states, and the rule that gave it. `evidence_date`: the filing's
    acceptance date or the page's publication date. `claim`: the SEC answer (its deadline basis and, from v2, whether the event is
    specific). A v0 answer carries the model's own verdict.
    v2 only: an event date equal to the evidence's own date is treated as no date; a claim with no stated date or period
    (`default_window`) is not done only when cancelled or missed, never late; a late occurrence of a non-specific event (one of a
    recurring kind) does not show that the claimed one was late."""
    if "outcome" not in a:
        return a["verdict"], "model_verdict"
    o, f, t = a["outcome"], a.get("event_date_from") or "", a.get("event_date_to") or ""
    v2 = claim is not None and "event_is_specific" in claim
    if v2 and f and f == t == evidence_date:
        f = t = ""
    no_deadline = v2 and claim.get("deadline_basis") == "default_window"
    generic = v2 and not claim.get("event_is_specific", True)
    if t and t < t0:
        return "not_stated", "dated_before_claim"
    if o == "happened":
        if evidence_date <= deadline:
            return "done", "reported_by_deadline"
        if t and t <= deadline:
            return "done", "dated_by_deadline"
        if f and f > deadline:
            if no_deadline:
                return "not_stated", "after_default_window"
            if generic:
                return "not_stated", "late_occurrence_of_a_recurring_kind"
            return "not_done", "dated_after_deadline"
        return "not_stated", "not_shown_by_deadline"
    if o in ("short", "missed"):           # a final result that does not meet the claim: final once the deadline has passed, or
        if evidence_date > deadline or no_deadline:     # (v2) when the claim states no period for it to be an interim result of
            return "not_done", o
        return "not_stated", f"{o}_before_deadline"
    if o == "cancelled":
        return "not_done", o
    if o == "delayed":
        return ("not_stated", "no_stated_deadline") if no_deadline else ("not_done", o)
    if o == "pending":
        if evidence_date <= deadline:
            return "not_stated", "pending_by_deadline"
        return ("not_stated", "no_stated_deadline") if no_deadline else ("not_done", "pending_after_deadline")
    return "not_stated", o


def sec_result(r: dict, t0: str) -> tuple[str, str]:
    """The SEC step's done / not_done for a checkable claim (from a grounded answer only), else not_stated, and the rule."""
    if r.get("status") == "ok" and r.get("grounded") and str(r.get("evidence_date", "")) > t0:
        return decide(r["answer"], str(r["evidence_date"]), r["answer"]["deadline"], t0, r["answer"])
    return "not_stated", "sec_ungrounded" if r.get("status") == "ungrounded" else "sec_nothing_stated"


NOT_OPEN = ("web_ungrounded", "web_invalid", "web_error", "web_source_not_after_t0", "web_date_not_verified",
            "web_source_kind_not_used")


def web_date(web: dict, cfg: dict) -> tuple[str, str]:
    """The web evidence's date and how it was checked. v1: the EDGAR acceptance date for a sec.gov filing, else the stated
    publication date when it occurs on the fetched page (text or HTML), else `unverified` and not used. v0: the stated date."""
    w, f = web["answer"], web.get("fetch") or {}
    if cfg.get("answer_format") not in OUTCOME_FORMATS:
        return w["published_date"], "stated"
    if f.get("edgar_accepted"):
        return f["edgar_accepted"], "edgar_acceptance"
    return w["published_date"], "date_in_page" if f.get("date_in_page") else "unverified"
HAND_CHECK_COLUMNS = ["proposition_id", "stratum", "t0_date", "sentence", "event", "deadline", "deadline_basis", "verdict", "reason",
                      "rule", "verdict_source", "source_kind", "resolved_at", "evidence_accession", "sec_quote", "evidence_url",
                      "publisher", "fact"]


def final_verdict(c: pd.Series, sec: dict | None, web: dict | None, cfg: dict) -> dict:
    """One claim's verdict, source and evidence from its SEC and web answers."""
    first_test = cfg["split"]["first_test_issue_date"]
    out = {"proposition_id": c["proposition_id"], "cik": c["cik"], "t0_date": c["t0_date"], "stratum": c["stratum"],
           "sentence": c["sentence"], "checkable": "", "not_checkable_reason": "", "event_type": "", "event": "", "deadline": "",
           "deadline_basis": "", "verdict": "indeterminate", "verdict_source": "", "source_kind": "", "outcome": "", "rule": "",
           "evidence_accession": "", "evidence_url": "", "publisher": "", "resolved_at": "", "date_check": "", "retrieved_at": "",
           "content_sha256": "",
           "date_in_page": "", "fact": "", "sec_quote": "", "purged": False, "reason": ""}
    if not sec or sec.get("status") not in ("ok", "ungrounded", "invalid") or not sec.get("answer"):
        return {**out, "reason": "sec_step_error"}
    a = sec["answer"]
    out.update({"checkable": bool(a["checkable"]), "event_type": a["event_type"], "event": a["event"],
                "deadline": a["deadline"], "deadline_basis": a["deadline_basis"], "outcome": a.get("outcome", "")})
    if sec["status"] == "invalid":
        return {**out, "reason": "sec_answer_invalid"}
    if not a["checkable"]:
        return {**out, "verdict": "unscorable", "not_checkable_reason": a["not_checkable_reason"], "reason": "not_checkable"}
    t0 = c["t0_date"]
    sv, srule = sec_result(sec, t0)
    w = (web or {}).get("answer") or {}
    wv, wrule, wdate, wcheck = None, "", "", ""
    if web and web.get("status") == "ok" and web.get("grounded"):
        wdate, wcheck = web_date(web, cfg)
        if wcheck != "unverified" and wdate > t0 and w["source_kind"] in cfg["web"].get("source_kinds_used", SOURCE_KINDS):
            wv, wrule = decide(w, wdate, a["deadline"], t0, a)
    if sv in ("done", "not_done"):
        out.update({"verdict": "fulfilled" if sv == "done" else "not_fulfilled", "verdict_source": "sec_filing_text",
                    "source_kind": "sec_filing", "evidence_accession": sec["evidence_accession"], "rule": srule,
                    "resolved_at": sec["evidence_date"], "date_check": "acceptance_t0", "sec_quote": sec.get("evidence_text", ""),
                    "reason": "sec"})
    elif wv in ("done", "not_done"):
        f = web.get("fetch") or {}
        out.update({"verdict": "fulfilled" if wv == "done" else "not_fulfilled",
                    "verdict_source": "sec_filing_text" if w["source_kind"] == "sec_filing" else "web",
                    "source_kind": w["source_kind"], "outcome": w.get("outcome", ""), "rule": wrule,
                    "evidence_url": f.get("final_url") or w["url"], "publisher": w["publisher"],
                    "resolved_at": wdate, "date_check": wcheck, "retrieved_at": f.get("retrieved_at", ""),
                    "content_sha256": f.get("content_sha256", ""), "date_in_page": f.get("date_in_page", ""), "fact": w["fact"],
                    "reason": "web"})
    else:
        if web is None and c["stratum"] in set(cfg["web"].get("skip_strata") or []):
            why = "web_not_run_stratum"
        elif web is None:
            why = "sec_ungrounded_web_not_run" if sec["status"] == "ungrounded" else "web_not_run"
        elif web.get("status") == "ok" and not stated(w):
            why = "no_source_states_outcome"
        elif web.get("status") == "ok" and wcheck == "unverified":
            why = "web_date_not_verified"
        elif web.get("status") == "ok" and w["source_kind"] not in cfg["web"].get("source_kinds_used", SOURCE_KINDS):
            why = "web_source_kind_not_used"
        elif web.get("status") == "ok" and wv is None:
            why = "web_source_not_after_t0"
        elif web.get("status") == "ok":
            why = f"web_{wrule}"
        else:
            why = f"web_{web.get('status')}"
        out["rule"] = wrule or srule
        if a["deadline"] > cfg["as_of"] and why not in NOT_OPEN:
            return {**out, "verdict": "open", "reason": "deadline_after_as_of"}
        return {**out, "reason": why}
    out["purged"] = out["resolved_at"] >= first_test     # the outcome is public only from the held-out period: purged (AGENTS.md 5)
    return out


def stratum_weighted(v: pd.DataFrame, out_dir: Path) -> dict:
    """Shares over all development statements: the sample has the same number per stratum, so each stratum is weighted by its count."""
    p = out_dir / "statements.parquet"
    if not p.exists() or v.empty:
        return {}
    n = pd.read_parquet(p, columns=["stratum"])["stratum"].value_counts()
    w = n[n.index.isin(set(v["stratum"]))] / n[n.index.isin(set(v["stratum"]))].sum()

    def share(mask: pd.Series) -> float:
        return round(float(sum(w[s] * mask[v["stratum"] == s].mean() for s in w.index)), 3)
    return {"checkable": share(v["checkable"].map(lambda x: x is True)),
            "scored": share(v["verdict"].isin(["fulfilled", "not_fulfilled"])),
            "scored_by_sec_step": share(v["reason"] == "sec"), "scored_by_web_step": share(v["reason"] == "web"),
            "open": share(v["verdict"] == "open"), "indeterminate": share(v["verdict"] == "indeterminate"),
            "unscorable": share(v["verdict"] == "unscorable")}


def score(out_dir: Path, evidence_dir: Path | None = None, config: Path = DEFAULT_CONFIG) -> dict:
    cfg, prov = load_config(config)
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False)
    sec = load_answers(out_dir / "sec_answers.jsonl")
    web = load_answers(out_dir / "web_answers.jsonl")
    v = pd.DataFrame([final_verdict(c, sec.get(c["proposition_id"]), web.get(c["proposition_id"]), cfg)
                      for _, c in sample.iterrows()])
    v.to_csv(out_dir / "verdicts.csv", index=False)
    scored = v[v["verdict"].isin(["fulfilled", "not_fulfilled"])]
    summary = {
        "claims": len(v),
        "verdict": {k: int(n) for k, n in v["verdict"].value_counts().sort_index().items()},
        "reason": {k: int(n) for k, n in v["reason"].value_counts().sort_index().items()},
        "not_checkable_reason": {k: int(n) for k, n in v.loc[v["verdict"] == "unscorable", "not_checkable_reason"].value_counts().items()},
        "scored_by_source_kind": {f"{a}|{b}": int(n) for (a, b), n in scored.groupby(["source_kind", "verdict"]).size().items()},
        "scored_purged": int(scored["purged"].sum()),
        "scored_by_deadline_basis": {f"{a}|{b}": int(n) for (a, b), n in scored.groupby(["deadline_basis", "verdict"]).size().items()},
        "outcome": {k: int(n) for k, n in v.loc[v["outcome"] != "", "outcome"].value_counts().sort_index().items()},
        "rule": {k: int(n) for k, n in v.loc[v["rule"] != "", "rule"].value_counts().sort_index().items()},
        "weighted_by_stratum_size": stratum_weighted(v, out_dir),
        "by_stratum": {s: {k: int(n) for k, n in g["verdict"].value_counts().items()} for s, g in v.groupby("stratum")},
        "by_event_type": {s: {k: int(n) for k, n in g["verdict"].value_counts().items()} for s, g in v[v["event_type"] != ""].groupby("event_type")},
        "sec_status": dict(Counter(r["status"] for r in sec.values())),
        "web_status": dict(Counter(r["status"] for r in web.values())),
        "cost_usd": {"sec": round(sum(float(r.get("cost_usd") or 0) for r in sec.values()), 2),
                     "web": round(sum(float(r.get("cost_usd") or 0) for r in web.values()), 2)},
        **prov,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if evidence_dir:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        v.to_csv(evidence_dir / "verdicts.csv", index=False)          # SEC quotes are public filings; no web page text is copied
        (evidence_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        # a sheet for a person to check each verdict against its source: `check` correct / wrong / unsure, `check_note` why (M4-13.5)
        v[HAND_CHECK_COLUMNS].assign(check="", check_note="").to_csv(evidence_dir / "hand_check.csv", index=False)
        fun = out_dir / "funnel.json"
        if fun.exists():
            (evidence_dir / "funnel.json").write_text(fun.read_text())
    return summary


# ---------------------------------------------------------------- compare two runs on the same sample

COMPARE_KEEP = ["verdict", "reason", "rule", "checkable", "not_checkable_reason", "verdict_source", "source_kind", "resolved_at",
                "evidence_accession", "evidence_url"]


def compare(a_dir: Path, b_dir: Path, out_dir: Path) -> dict:
    """Claim-by-claim comparison of two scored runs on the same sample (for example two models): agreement, a confusion table of
    verdicts, and one row per claim. Reads each run's verdicts.csv and summary.json; writes compare.csv and compare_summary.json."""
    va, vb = (pd.read_csv(d / "verdicts.csv", dtype=str, keep_default_na=False) for d in (a_dir, b_dir))
    if set(va["proposition_id"]) != set(vb["proposition_id"]):
        raise SystemExit("STOP: the two runs are not on the same sample")
    m = va[["proposition_id", "stratum", "sentence", *COMPARE_KEEP]].merge(
        vb[["proposition_id", *COMPARE_KEEP]], on="proposition_id", suffixes=("_a", "_b"), validate="one_to_one")
    decided = {"fulfilled", "not_fulfilled"}
    both = m[m["verdict_a"].isin(decided) & m["verdict_b"].isin(decided)]
    sa, sb = (json.loads((d / "summary.json").read_text()) for d in (a_dir, b_dir))
    summary = {
        "a": {"run_id": sa.get("run_id"), "model": sa.get("model"), "cost_usd": sa.get("cost_usd")},
        "b": {"run_id": sb.get("run_id"), "model": sb.get("model"), "cost_usd": sb.get("cost_usd")},
        "claims": len(m),
        "same_verdict": int((m["verdict_a"] == m["verdict_b"]).sum()),
        "same_checkable": int((m["checkable_a"] == m["checkable_b"]).sum()),
        "decided_by_a": int(m["verdict_a"].isin(decided).sum()), "decided_by_b": int(m["verdict_b"].isin(decided).sum()),
        "decided_by_both": len(both), "decided_by_both_same": int((both["verdict_a"] == both["verdict_b"]).sum()),
        "verdict_pairs": {f"{x}|{y}": int(n) for (x, y), n in m.groupby(["verdict_a", "verdict_b"]).size().items()},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    m.assign(same=m["verdict_a"] == m["verdict_b"]).to_csv(out_dir / "compare.csv", index=False)
    (out_dir / "compare_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


CHECK_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok"], "properties": {"ok": {"type": "boolean"}}}


def check_sample(cfg: dict, out_dir: Path) -> None:
    """A run that names `expected_sample_sha256` (a split run) works only on that exact `select` output."""
    want = cfg.get("expected_sample_sha256")
    if want and sha256_file(out_dir / "sample.csv") != want:
        raise SystemExit("STOP: sample.csv is not this run's (expected_sample_sha256 in the config): run `preflight`, then `select` on the "
                         "checked inputs")


def check_shard(cfg: dict, shard: tuple[int, int] | None, handle: str | None) -> None:
    """A config with `shards` is a split run: every call names its shard, and only the assigned person runs it."""
    names = (cfg.get("shards") or {}).get("assignees")
    if not names:
        return
    if shard is None:
        raise SystemExit(f"STOP: {cfg['run_id']} is split into {len(names)} shards: pass --shard i/{len(names)} and --handle")
    if shard[1] != len(names):
        raise SystemExit(f"STOP: the config has {len(names)} shards, not {shard[1]}")
    if handle != names[shard[0]]:
        raise SystemExit(f"STOP: shard {shard[0]} is assigned to {names[shard[0]]} (shards.assignees); pass --handle {names[shard[0]]}"
                         " only if that is you")


def preflight(config: Path, labels: Path, patterns: list[str], processed_dir: Path, call: Callable[[str], dict] | None = None) -> dict:
    """Before a shard runs: the claude CLI, no personal CLAUDE.md, the inputs and their sha256, SEC_USER_AGENT, one test call."""
    cfg, prov = load_config(config)
    problems = []
    try:
        version = subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError) as e:
        version = ""
        problems.append(f"claude CLI: {e}")
    personal = Path.home() / ".claude" / "CLAUDE.md"
    if personal.exists():
        problems.append(f"{personal} exists: rename it while the run lasts, or it is added to every call")
    want = cfg.get("inputs") or {}
    files = {"labels": [Path(labels)], "processed": [Path(processed_dir) / n for n in ("sentences.parquet", "dim_company.parquet")],
             "extraction": sorted({Path(x) for pat in patterns for x in glob.glob(pat)})}
    for kind, paths in files.items():
        for f in paths:
            key = f"{f.parent.name}/{f.name}" if kind == "extraction" else f.name
            if not f.exists():
                problems.append(f"missing input {f}")
            elif (want.get(kind) or {}).get(key) and sha256_file(f) != want[kind][key]:
                problems.append(f"{f}: sha256 differs from inputs.{kind} in the config")
    if want.get("extraction") and len(files["extraction"]) != len(want["extraction"]):
        problems.append(f"{len(files['extraction'])} extraction files match, the config lists {len(want['extraction'])}")
    if not os.environ.get("SEC_USER_AGENT", "").strip():
        problems.append("SEC_USER_AGENT is not set (the web step fetches sec.gov pages with it)")
    if call is None:
        check_cfg = {**cfg, "_system": {**cfg["_system"], "check": "Return ok true."},
                     "runner": {**cfg["runner"], "check_flags": cfg["runner"]["sec_flags"], "check_timeout_s": 180}}
        call = claude_cli_runner(check_cfg, "check", CHECK_SCHEMA)
    res = call("Return the JSON object.")
    used = _meta(res)[1]
    if res.get("is_error") or cfg["model"]["id"] not in used:
        problems.append(f"the test call did not run on {cfg['model']['id']}: {used or str(res.get('error', ''))[-200:]}")
    return {"ok": not problems, "problems": problems, "claude_version": version, **prov}


def shard_manifest(out_dir: Path, shard: tuple[int, int], prov: dict) -> dict:
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False)
    mine = set(sample.loc[[shard_of(c, shard[1]) == shard[0] for c in sample["cik"]], "proposition_id"])
    sec, web = load_answers(out_dir / "sec_answers.jsonl"), load_answers(out_dir / "web_answers.jsonl")
    files = [f for f in ("sec_answers.jsonl", "web_answers.jsonl") if (out_dir / f).exists()]
    return {"shard": f"{shard[0]}/{shard[1]}", "claims_in_shard": len(mine), "sec_answered": len(mine & set(sec)),
            "sec_pending": len(mine - set(sec)), "outside_shard": len((set(sec) | set(web)) - mine),
            "sec_status": dict(Counter(r["status"] for r in sec.values())), "web_status": dict(Counter(r["status"] for r in web.values())),
            "cost_usd": {"sec": round(sum(float(r.get("cost_usd") or 0) for r in sec.values()), 2),
                         "web": round(sum(float(r.get("cost_usd") or 0) for r in web.values()), 2)},
            "sample_sha256": sha256_file(out_dir / "sample.csv"), "files_sha256": {f: sha256_file(out_dir / f) for f in files}, **prov}


def upload(out_dir: Path, shard: tuple[int, int], handle: str, config: Path) -> dict:
    """Create-only copy of one shard's answer files and manifest to `upload.prefix`/shard_<i>/ (page text stays local). Refuses
    until `upload.approved_by` names the bucket owner's approval, or while a claim of the shard has no SEC answer."""
    cfg, prov = load_config(config)
    check_shard(cfg, shard, handle)
    up = cfg.get("upload") or {}
    if not str(up.get("approved_by") or "").strip():
        raise SystemExit("STOP: upload.approved_by is empty: no upload before the bucket owner's approval (AGENTS.md section 6)")
    m = shard_manifest(out_dir, shard, prov)
    if m["sec_pending"] or m["outside_shard"]:
        raise SystemExit(f"STOP: {m['sec_pending']} claims of the shard have no SEC answer, {m['outside_shard']} answers are outside it")
    name = f"shard_{shard[0]}.manifest.json"
    (out_dir / name).write_text(json.dumps({**m, "uploaded_by": handle}, indent=2) + "\n")
    files = [str(out_dir / f) for f in (*m["files_sha256"], name)]
    dest = str(up["prefix"]).rstrip("/") + f"/shard_{shard[0]}/"
    r = subprocess.run(["gcloud", "storage", "cp", "--no-clobber", *files, dest], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"STOP: gcloud storage cp failed (no retry, no workaround): {(r.stderr or '')[-500:]}")
    return {"uploaded": [Path(f).name for f in files], "to": dest, **m}


def merge(shard_dirs: list[Path], out_dir: Path) -> dict:
    """The answer files of several shards of one run (each made by `sec` / `web --shard i/K` on the same `select` output) in one
    directory for `score`. Stops if the shards' samples differ or a claim is answered in two shards."""
    out_dir.mkdir(parents=True, exist_ok=True)
    first = shard_dirs[0]
    ref = (first / "sample.csv").read_bytes()
    if any((d / "sample.csv").read_bytes() != ref for d in shard_dirs[1:]):
        raise SystemExit("STOP: sample.csv differs between shards; every shard must use the same select output")
    for name in ("sample.csv", "funnel.json", "statements.parquet"):
        if (first / name).exists():
            (out_dir / name).write_bytes((first / name).read_bytes())
    counts, methods = {}, set()
    for f in ("sec_answers.jsonl", "web_answers.jsonl"):
        seen: dict[str, Path] = {}
        lines = []
        for d in shard_dirs:
            for pid, r in load_answers(d / f).items():
                if pid in seen:
                    raise SystemExit(f"STOP: {pid} is answered in {seen[pid]} and {d} ({f})")
                seen[pid] = d
                methods.add(json.dumps([r.get("config_sha256"), r.get("prompt_sha256"), r.get("schema_sha256"), r.get("model")],
                                       sort_keys=True))
                lines.append(json.dumps(r, ensure_ascii=False, default=str))
        (out_dir / f).write_text("".join(x + "\n" for x in lines))
        counts[f] = len(lines)
    if len(methods) > 1:
        raise SystemExit(f"STOP: the shards' answers were made under {len(methods)} different configs, prompts, schemas or models")
    return {"shards": [str(d) for d in shard_dirs], **counts}


# ---------------------------------------------------------------- verify and cascade: a second model checks one answer's evidence

VERIFY_PROBLEMS = ["none", "different_event", "not_an_outcome", "misread", "wrong_date", "other"]
VERIFY_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["confirm", "problem", "note"],
    "properties": {"confirm": {"type": "boolean"}, "problem": {"enum": VERIFY_PROBLEMS}, "note": {"type": "string"}},
}


def load_verify_config(path: Path = DEFAULT_VERIFY_CONFIG) -> tuple[dict, dict]:
    cfg = yaml.safe_load(Path(path).read_text())
    cfg["_system"] = {"verify": (ROOT / cfg["prompts"]["verify"]).read_text()}
    prov = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"],
            "config_sha256": sha256_file(Path(path)), "prompt_sha256": {"verify": sha256_file(ROOT / cfg["prompts"]["verify"])},
            "schema_sha256": {"verify": schema_sha256(VERIFY_SCHEMA)}, "code_commit": git_commit()}
    return cfg, prov


def page_window(text: str, quote: str, chars: int) -> str:
    """The page text around the quote, normalised as the quote check compares them; '' when the quote is not in it."""
    t, q = norm(text), norm(quote)
    i = t.find(q) if q else -1
    return t[max(0, i - chars): i + len(q) + chars] if i >= 0 else ""


def evidence_of(v: pd.Series, sec: dict, web: dict | None, run_dir: Path, chars: int) -> tuple[dict, str]:
    """The evidence behind one decided verdict of a run: the SEC sentence, or the web quote and the kept page text around it."""
    def dates(a: dict) -> str:
        return f"{a['event_date_from']} to {a['event_date_to']}" if a.get("event_date_from") else ""
    if v["reason"] == "sec":
        a = sec["answer"]
        return {"kind": "sec", "outcome": a.get("outcome", a.get("verdict", "")), "dates": dates(a), "quote": a["quote"],
                "form": sec.get("evidence_form", ""), "date": str(sec.get("evidence_date", "")),
                "accession": sec.get("evidence_accession", ""), "text": sec.get("evidence_text", "")}, ""
    a, f = web["answer"], web.get("fetch") or {}
    page = run_dir / "pages" / f"{f.get('content_sha256', '')}.txt"
    window = page_window(page.read_text(), a["quote"], chars) if f.get("content_sha256") and page.exists() else ""
    return {"kind": "web", "outcome": a.get("outcome", a.get("verdict", "")), "dates": dates(a), "quote": a["quote"],
            "publisher": a.get("publisher", ""), "source_kind": a.get("source_kind", ""), "url": f.get("final_url") or a.get("url", ""),
            "date": v["resolved_at"]}, window


def verify_message(c: pd.Series, sec: dict, src: dict, window: str) -> str:
    a = sec["answer"]
    lines = [f"Company: {c.get('name_universe') or c.get('name_sec_now') or ''} (CIK {c['cik']}; fiscal year ends in month "
             f"{c.get('fye_month') or 'unknown'})",
             f"Claim made in a {c['doc_type']} filing accepted on {c['t0_date']}:",
             f"\"{c['sentence']}\"",
             *context_lines(list(sec.get("context") or [])),
             f"Event the reader set: {a['event']}",
             f"Deadline: {a['deadline']} ({a['deadline_basis']})",
             f"The reader's answer: outcome `{src['outcome']}`; date or period of the event: {src['dates'] or 'none given'}."]
    if src["kind"] == "sec":
        lines += [f"Evidence: a sentence of the company's {src['form']} accepted on {src['date']} (accession {src['accession']}).",
                  f"Quoted: \"{src['quote']}\"", f"The whole sentence: \"{src['text']}\""]
    else:
        lines += [f"Evidence: a web page by {src['publisher'] or 'unknown'} ({src['source_kind']}), {src['url']}, dated {src['date']}.",
                  f"Quoted: \"{src['quote']}\"", f"The page text around the quote: \"... {window or '(not available)'} ...\""]
    return "\n".join(lines)


def ask_verify(call: Callable[[str], dict], user: str, attempts: int, model: str) -> dict:
    last: dict = {"status": "error", "answer": None, "error": None}
    cost = 0.0
    for n in range(1, attempts + 1):
        res = call(user)
        c, used = _meta(res)
        cost += c
        if used and model not in used:
            last = {"status": "error", "answer": None, "error": f"model mismatch: {used}"}
            continue
        a = answer_of(res)
        if a is None:
            last = {"status": "error", "answer": None, "error": str(res.get("error", ""))[-300:]}
            continue
        if any(k not in a for k in VERIFY_SCHEMA["required"]) or bool(a["confirm"]) != (a["problem"] == "none"):
            last = {"status": "invalid", "answer": a, "error": "confirm and problem disagree, or a field is missing"}
            continue
        return {"status": "ok", "answer": a, "error": None, "attempts": n, "cost_usd": round(cost, 4)}
    return {**last, "attempts": attempts, "cost_usd": round(cost, 4)}


def run_verify(first_dir: Path, out_dir: Path, config: Path = DEFAULT_VERIFY_CONFIG, call: Callable[[str], dict] | None = None,
               limit: int | None = None) -> dict:
    """One verifier call per decided verdict of a scored run (its `verdicts.csv`), on that verdict's evidence only."""
    cfg, prov = load_verify_config(config)
    out_dir.mkdir(parents=True, exist_ok=True)
    sample = pd.read_csv(first_dir / "sample.csv", dtype=str, keep_default_na=False).set_index("proposition_id", drop=False)
    verdicts = pd.read_csv(first_dir / "verdicts.csv", dtype=str, keep_default_na=False)
    sec = load_answers(first_dir / "sec_answers.jsonl")
    web = load_answers(first_dir / "web_answers.jsonl")
    ans_p = out_dir / "verify_answers.jsonl"
    done = set(load_answers(ans_p))
    todo = [r for _, r in verdicts.iterrows() if r["verdict"] in ("fulfilled", "not_fulfilled") and r["proposition_id"] not in done]
    if limit is not None:
        todo = todo[:limit]
    call = call or claude_cli_runner(cfg, "verify", VERIFY_SCHEMA)
    chars = int(cfg["verify"]["page_window_chars"])

    def one(v: pd.Series) -> dict:
        pid = v["proposition_id"]
        src, window = evidence_of(v, sec[pid], web.get(pid), first_dir, chars)
        out = ask_verify(call, verify_message(sample.loc[pid], sec[pid], src, window), int(cfg["runner"]["max_attempts"]),
                         cfg["model"]["id"])
        return {"proposition_id": pid, "first_verdict": v["verdict"], "first_reason": v["reason"], "evidence_kind": src["kind"],
                "page_window_found": bool(window) if src["kind"] == "web" else None, **out, **prov}

    with ThreadPoolExecutor(max_workers=int(cfg["runner"]["workers"])) as pool, open(ans_p, "a") as f:
        n_new = write_as_done([pool.submit(one, v) for v in todo], f)
    return {"verified_now": n_new, "verified_before": len(done), **prov}


def _cost_by_claim(run_dir: Path) -> dict[str, float]:
    out: dict[str, float] = {}
    for f in ("sec_answers.jsonl", "web_answers.jsonl"):
        for pid, r in load_answers(run_dir / f).items():
            out[pid] = out.get(pid, 0.0) + float(r.get("cost_usd") or 0)
    return out


def cascade(first_dir: Path, verify_dir: Path, second_dir: Path, out_dir: Path, evidence_dir: Path | None = None) -> dict:
    """A cheap first reader, a verifier of its decided verdicts and a second reader for the rest, on one sample. A verdict the
    verifier confirms stays; a rejected verdict, a failed verification and an `indeterminate` claim take the second reader's answer;
    `unscorable` and `open` stay with the first reader. The second reader's cost counts only for the claims routed to it."""
    f = pd.read_csv(first_dir / "verdicts.csv", dtype=str, keep_default_na=False).set_index("proposition_id", drop=False)
    s = pd.read_csv(second_dir / "verdicts.csv", dtype=str, keep_default_na=False).set_index("proposition_id", drop=False)
    ver = load_answers(verify_dir / "verify_answers.jsonl")
    rows = []
    for pid, fr in f.iterrows():
        v = ver.get(pid) or {}
        ok = v.get("status") == "ok"
        if fr["verdict"] in ("fulfilled", "not_fulfilled"):
            route = "first_confirmed" if ok and v["answer"]["confirm"] else ("second_after_reject" if ok else "second_verify_failed")
        else:
            route = "second_after_indeterminate" if fr["verdict"] == "indeterminate" else "first"
        src = fr if route.startswith("first") else s.loc[pid]
        rows.append({**src.to_dict(), "route": route, "first_verdict": fr["verdict"], "second_verdict": s.loc[pid, "verdict"],
                     "verify_problem": v["answer"]["problem"] if ok else ""})
    out = pd.DataFrame(rows)
    c1, c2 = _cost_by_claim(first_dir), _cost_by_claim(second_dir)
    routed = set(out.loc[out["route"].str.startswith("second"), "proposition_id"])
    cost = {"first": round(sum(c1.values()), 2), "verify": round(sum(float(r.get("cost_usd") or 0) for r in ver.values()), 2),
            "second_routed": round(sum(c2.get(p, 0.0) for p in routed), 2)}
    cost["total"] = round(sum(cost.values()), 2)
    sf, ss = (json.loads((d / "summary.json").read_text()) for d in (first_dir, second_dir))
    summary = {"run_id": f"cascade({sf.get('run_id')} -> verify -> {ss.get('run_id')})",
               "model": f"{sf.get('model')} + verify + {ss.get('model')}", "claims": len(out),
               "verdict": {k: int(n) for k, n in out["verdict"].value_counts().sort_index().items()},
               "route": {k: int(n) for k, n in out["route"].value_counts().sort_index().items()},
               "verify_problem": {k: int(n) for k, n in out.loc[out["verify_problem"] != "", "verify_problem"].value_counts().items()},
               "cost_usd": cost, "second_alone_cost_usd": round(sum(c2.values()), 2), "weighted_by_stratum_size": stratum_weighted(
                   out.assign(checkable=out["checkable"].map(lambda x: x == "True")), first_dir)}
    out_dir.mkdir(parents=True, exist_ok=True)
    out.to_csv(out_dir / "verdicts.csv", index=False)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if evidence_dir:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        out.to_csv(evidence_dir / "verdicts.csv", index=False)
        (evidence_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--labels", type=Path, required=True)
    s.add_argument("--extraction", nargs="+", required=True, help="record file glob(s)")
    s.add_argument("--processed-dir", type=Path, required=True)
    s.add_argument("--out-dir", type=Path, required=True)
    s.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    q = sub.add_parser("sec")
    q.add_argument("--processed-dir", type=Path, required=True)
    q.add_argument("--out-dir", type=Path, required=True)
    q.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    q.add_argument("--limit", type=int, help="ask at most N pending claims")
    q.add_argument("--shard", help="i/K: only the companies of shard i of K (from 0)")
    q.add_argument("--handle", help="your GitHub handle (a split run checks it against shards.assignees)")
    w = sub.add_parser("web")
    w.add_argument("--out-dir", type=Path, required=True)
    w.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    w.add_argument("--limit", type=int, help="ask at most N pending claims")
    w.add_argument("--shard", help="i/K: only the companies of shard i of K (from 0)")
    w.add_argument("--handle", help="your GitHub handle (a split run checks it against shards.assignees)")
    pf = sub.add_parser("preflight", help="checks before a shard runs")
    pf.add_argument("--config", type=Path, required=True)
    pf.add_argument("--labels", type=Path, required=True)
    pf.add_argument("--extraction", nargs="+", required=True)
    pf.add_argument("--processed-dir", type=Path, required=True)
    up = sub.add_parser("upload", help="create-only copy of one shard's answers to the bucket (after approval)")
    up.add_argument("--config", type=Path, required=True)
    up.add_argument("--out-dir", type=Path, required=True)
    up.add_argument("--shard", required=True)
    up.add_argument("--handle", required=True)
    mg = sub.add_parser("merge", help="the answer files of several shards in one directory, for score")
    mg.add_argument("--from", dest="shard_dirs", type=Path, nargs="+", required=True)
    mg.add_argument("--out-dir", type=Path, required=True)
    k = sub.add_parser("compare", help="claim-by-claim comparison of two scored runs on the same sample")
    k.add_argument("--a", type=Path, required=True)
    k.add_argument("--b", type=Path, required=True)
    k.add_argument("--out-dir", type=Path, required=True)
    vf = sub.add_parser("verify", help="a verifier reads the evidence of each decided verdict of a scored run")
    vf.add_argument("--first", type=Path, required=True)
    vf.add_argument("--out-dir", type=Path, required=True)
    vf.add_argument("--config", type=Path, default=DEFAULT_VERIFY_CONFIG)
    vf.add_argument("--limit", type=int)
    cs = sub.add_parser("cascade", help="first reader, verifier, second reader for the rest")
    cs.add_argument("--first", type=Path, required=True)
    cs.add_argument("--verify-dir", type=Path, required=True)
    cs.add_argument("--second", type=Path, required=True)
    cs.add_argument("--out-dir", type=Path, required=True)
    cs.add_argument("--evidence-dir", type=Path)
    c = sub.add_parser("score")
    c.add_argument("--out-dir", type=Path, required=True)
    c.add_argument("--evidence-dir", type=Path)
    c.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    a = ap.parse_args(argv)
    t = time.time()
    try:
        if a.cmd == "select":
            res = select(a.labels, a.extraction, a.processed_dir, a.out_dir, a.config)
        elif a.cmd == "sec":
            check_shard(load_config(a.config)[0], parse_shard(a.shard), a.handle)
            res = run_sec(a.processed_dir, a.out_dir, a.config, limit=a.limit, shard=parse_shard(a.shard))
        elif a.cmd == "web":
            check_shard(load_config(a.config)[0], parse_shard(a.shard), a.handle)
            res = run_web(a.out_dir, a.config, limit=a.limit, shard=parse_shard(a.shard))
        elif a.cmd == "merge":
            res = merge(a.shard_dirs, a.out_dir)
        elif a.cmd == "preflight":
            res = preflight(a.config, a.labels, a.extraction, a.processed_dir)
            print(json.dumps(res, indent=2, default=str))
            print("preflight ok" if res["ok"] else "preflight FAILED")
            return 0 if res["ok"] else 1
        elif a.cmd == "upload":
            res = upload(a.out_dir, parse_shard(a.shard), a.handle, a.config)
        elif a.cmd == "compare":
            res = compare(a.a, a.b, a.out_dir)
        elif a.cmd == "verify":
            res = run_verify(a.first, a.out_dir, a.config, limit=a.limit)
        elif a.cmd == "cascade":
            res = cascade(a.first, a.verify_dir, a.second, a.out_dir, a.evidence_dir)
        else:
            res = score(a.out_dir, a.evidence_dir, a.config)
    except UsageLimit as e:
        print(f"STOP (usage limit or sign-in; rerun later to resume): {e}", file=sys.stderr)
        return 2
    print(json.dumps({**res, "seconds": round(time.time() - t, 1)}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
