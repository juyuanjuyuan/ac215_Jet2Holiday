"""M4-13 pilot (ADR-0032 steps 3-4): GAAP non-numeric claims verified from the company's later SEC filings, then from official
sources outside SEC and from news. Exploratory, development claims only: writes local files and decides nothing about the label store.

    uv run --project src/resolve python -m src.resolve.non_numeric_pilot select \\
        --labels ingest_outputs/labels/labels_20261106_r1/labels.parquet \\
        --extraction 'ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl' \\
        --processed-dir ingest_outputs/processed_gcs/proc_20261104_r1 --out-dir ingest_outputs/non_numeric_pilot/v0
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot sec --processed-dir ... --out-dir ... [--limit N]
    SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/resolve python -m src.resolve.non_numeric_pilot web --out-dir ...
    uv run --project src/resolve python -m src.resolve.non_numeric_pilot score --out-dir ... --evidence-dir docs/evidence/ms4/m4_13_pilot/v0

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
LABEL_COLUMNS = ["proposition_id", "cik", "t0_date", "metric_family", "extractor_tier", "label_run_id"]
BASES = ("GAAP", "unclear")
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
    prov = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"],
            "config_sha256": sha256_file(Path(path)),
            "prompt_sha256": {k: sha256_file(ROOT / v) for k, v in cfg["prompts"].items()},
            "schema_sha256": {"sec": schema_sha256(SEC_SCHEMA), "web": schema_sha256(WEB_SCHEMA)},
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
    d = d[pd.to_numeric(d["extractor_tier"], errors="coerce") == 0]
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


def hash_rank(seed: int, pid: str) -> str:
    return hashlib.sha256(f"{seed}:{pid}".encode()).hexdigest()


def draw(st: pd.DataFrame, per_stratum: int, seed: int) -> pd.DataFrame:
    """Per stratum, the statements with the smallest sha256(seed:proposition_id): stable when other statements are added."""
    h = st.assign(_h=[hash_rank(seed, p) for p in st["proposition_id"]])
    out = h.sort_values(["stratum", "_h"], kind="mergesort").groupby("stratum", sort=True).head(per_stratum)
    return out.drop(columns="_h").reset_index(drop=True)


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
    sample = draw(st, int(cfg["sample"]["per_stratum"]), int(cfg["sample"]["seed"]))
    sample = sample.merge(companies(processed_dir, sorted(sample["cik"].unique())), on="cik", how="left")
    st.to_parquet(out_dir / "statements.parquet", index=False)
    sample.to_csv(out_dir / "sample.csv", index=False)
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


def sec_message(c: pd.Series, cands: pd.DataFrame, default_deadline: str) -> str:
    lines = [f"Company: {c.get('name_universe') or c.get('name_sec_now') or ''} (CIK {c['cik']}; ticker in 2015: "
             f"{c.get('ticker_2015') or 'unknown'}; fiscal year ends in month {c.get('fye_month') or 'unknown'})",
             f"Claim made in a {c['doc_type']} filing accepted on {c['t0_date']} (accession {c['accession']}):",
             f"\"{c['sentence']}\"",
             f"Target period given by the extractor: {c['target'] or 'none'}",
             f"If the claim states no date or period, its deadline is {default_deadline} (one year after the claim).",
             "",
             "Sentences from the company's later SEC filings (accepted after the claim), numbered:"]
    if len(cands):
        for i, s in enumerate(cands.itertuples(index=False), start=1):
            lines.append(f"[{i}] ({s.form}, accepted {s.t0_date}, accession {s.accession}) {s.text}")
    else:
        lines.append("(none found)")
    return "\n".join(lines)


def sec_valid(a: dict, n_cands: int) -> str | None:
    missing = [k for k in SEC_SCHEMA["required"] if k not in a]
    if missing:
        return f"missing {missing}"
    if a["checkable"] and not DATE_RE.match(a["deadline"] or ""):
        return "checkable without a YYYY-MM-DD deadline"
    if a["verdict"] != "not_stated":
        if not a["checkable"]:
            return "verdict on a claim marked not checkable"
        if not (1 <= int(a["evidence_number"]) <= n_cands) or not a["quote"].strip():
            return "done / not done without a shown sentence and a quote"
    return None


def sec_ground(a: dict, cands: pd.DataFrame) -> bool:
    if a["verdict"] == "not_stated":
        return False
    return norm(a["quote"]) in norm(cands.iloc[int(a["evidence_number"]) - 1]["text"])


def ask_sec(call: Callable[[str], dict], user: str, cands: pd.DataFrame, attempts: int, model: str) -> dict:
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
        why = sec_valid(a, len(cands))
        if why:
            last = {"status": "invalid", "answer": a, "grounded": False, "error": why}
            continue
        g = sec_ground(a, cands)
        last = {"status": "ok" if (g or a["verdict"] == "not_stated") else "ungrounded", "answer": a, "grounded": g, "error": None}
        if last["status"] == "ok":
            return {**last, "attempts": n, "cost_usd": round(cost, 4)}
    return {**last, "attempts": attempts, "cost_usd": round(cost, 4)}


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


def run_sec(processed_dir: Path, out_dir: Path, config: Path = DEFAULT_CONFIG, call: Callable[[str], dict] | None = None,
            limit: int | None = None) -> dict:
    cfg, prov = load_config(config)
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False)
    ans_p = out_dir / "sec_answers.jsonl"
    done = set(load_answers(ans_p))
    todo = sample[~sample["proposition_id"].isin(done)]
    if limit is not None:
        todo = todo.head(limit)
    call = call or claude_cli_runner(cfg, "sec", SEC_SCHEMA)
    jobs = []
    for cik, g in todo.groupby("cik", sort=True):
        sents = company_sentences(processed_dir, cik, cfg["sec"]["sections"])
        toks = [tokens(t) for t in sents["text"]]
        for _, c in g.iterrows():
            cands = sec_candidates(c, sents, toks, cfg)
            jobs.append((c, cands))

    def one(c: pd.Series, cands: pd.DataFrame) -> dict:
        user = sec_message(c, cands, default_deadline(c["t0_date"], cfg))
        out = ask_sec(call, user, cands, int(cfg["runner"]["max_attempts"]), cfg["model"]["id"])
        ev = {}
        if out["grounded"]:
            s = cands.iloc[int(out["answer"]["evidence_number"]) - 1]
            ev = {"evidence_accession": s["accession"], "evidence_form": s["form"], "evidence_date": str(s["t0_date"]),
                  "evidence_sent_id": s["sent_id"], "evidence_text": s["text"]}
        return {"proposition_id": c["proposition_id"], "n_candidates": len(cands),
                "window_end": cands["window_end"].iloc[0] if len(cands) else "", **out, **ev, **prov}

    n_new = 0
    with ThreadPoolExecutor(max_workers=int(cfg["runner"]["workers"])) as pool, open(ans_p, "a") as f:
        futs = [pool.submit(one, c, cands) for c, cands in jobs]
        for fut in as_completed(futs):
            f.write(json.dumps(fut.result(), ensure_ascii=False, default=str) + "\n")
            f.flush()
            n_new += 1
    return {"answered_now": n_new, "answered_before": len(done), **prov}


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
    text = html_text(body) if ("html" in ctype.lower() or body.lstrip()[:1] == "<") else body
    return {**out, "fetch_status": "ok", "text": text}


def date_in_text(d: str, text: str) -> bool:
    """Whether the stated publication date appears in the page text in a common format."""
    try:
        x = date.fromisoformat(d)
    except ValueError:
        return False
    m = MONTHS[x.month - 1]
    forms = [x.isoformat(), f"{m} {x.day}, {x.year}", f"{m[:3]} {x.day}, {x.year}", f"{m[:3]}. {x.day}, {x.year}",
             f"{x.day} {m} {x.year}", f"{x.month:02d}/{x.day:02d}/{x.year}", f"{x.month}/{x.day}/{x.year}"]
    t = norm(text)
    return any(norm(f) in t for f in forms)


def web_message(c: pd.Series, a: dict) -> str:
    return "\n".join([
        f"Company: {c.get('name_universe') or c.get('name_sec_now') or ''} (CIK {c['cik']}; ticker in 2015: "
        f"{c.get('ticker_2015') or 'unknown'}; current SEC name: {c.get('name_sec_now') or 'unknown'}; former names: "
        f"{c.get('former_names') or 'none'})",
        f"Claim made in a {c['doc_type']} filing accepted on {c['t0_date']}:",
        f"\"{c['sentence']}\"",
        f"Event to check: {a['event']}",
        f"Deadline: {a['deadline']} ({a['deadline_basis']})",
        "The company's later earnings releases and 10-Q / 10-K MD&A that we hold do not state the outcome."])


def web_valid(a: dict) -> str | None:
    missing = [k for k in WEB_SCHEMA["required"] if k not in a]
    if missing:
        return f"missing {missing}"
    if a["verdict"] != "not_stated":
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
        why = web_valid(a)
        if why:
            last = {"status": "invalid", "answer": a, "grounded": False, "error": why}
            continue
        if a["verdict"] == "not_stated":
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
            fetcher: Callable[[str], dict] | None = None, limit: int | None = None) -> dict:
    cfg, prov = load_config(config)
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False).set_index("proposition_id", drop=False)
    sec = load_answers(out_dir / "sec_answers.jsonl")
    ans_p, pages = out_dir / "web_answers.jsonl", out_dir / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    done = set(load_answers(ans_p))
    # checkable claims the SEC step could not settle: nothing stated, or a done / not-done answer whose quote never matched
    todo = [pid for pid, r in sec.items() if r.get("answer") and r["answer"]["checkable"] and pid not in done and pid in sample.index
            and ((r["status"] == "ok" and r["answer"]["verdict"] == "not_stated") or r["status"] == "ungrounded")]
    if limit is not None:
        todo = todo[:limit]
    call = call or claude_cli_runner(cfg, "web", WEB_SCHEMA)
    fetcher = fetcher or (lambda u: fetch(u, cfg))

    def one(pid: str) -> dict:
        c = sample.loc[pid]
        out, page = ask_web(call, web_message(c, sec[pid]["answer"]), fetcher, cfg)
        rec = {"proposition_id": pid, **out, **prov}
        if page is not None:
            text = page.pop("text", None)
            if text is not None and page.get("content_sha256"):
                (pages / f"{page['content_sha256']}.txt").write_text(text)
            if out["answer"] and text is not None:
                page["date_in_page"] = date_in_text(out["answer"]["published_date"], text)
            rec["fetch"] = page
        return rec

    n_new = 0
    with ThreadPoolExecutor(max_workers=int(cfg["runner"]["web_workers"])) as pool, open(ans_p, "a") as f:
        futs = [pool.submit(one, pid) for pid in todo]
        for fut in as_completed(futs):
            f.write(json.dumps(fut.result(), ensure_ascii=False, default=str) + "\n")
            f.flush()
            n_new += 1
    return {"asked_now": n_new, "asked_before": len(done), **prov}


# ---------------------------------------------------------------- score

def final_verdict(c: pd.Series, sec: dict | None, web: dict | None, cfg: dict) -> dict:
    """One claim's verdict, source and evidence from its SEC and web answers."""
    first_test = cfg["split"]["first_test_issue_date"]
    out = {"proposition_id": c["proposition_id"], "cik": c["cik"], "t0_date": c["t0_date"], "stratum": c["stratum"],
           "sentence": c["sentence"], "checkable": "", "not_checkable_reason": "", "event_type": "", "event": "", "deadline": "",
           "deadline_basis": "", "verdict": "indeterminate", "verdict_source": "", "source_kind": "", "evidence_accession": "",
           "evidence_url": "", "publisher": "", "resolved_at": "", "retrieved_at": "", "content_sha256": "", "date_in_page": "",
           "fact": "", "sec_quote": "", "purged": False, "reason": ""}
    if not sec or sec.get("status") not in ("ok", "ungrounded", "invalid") or not sec.get("answer"):
        return {**out, "reason": "sec_step_error"}
    a = sec["answer"]
    out.update({"checkable": bool(a["checkable"]), "event_type": a["event_type"], "event": a["event"],
                "deadline": a["deadline"], "deadline_basis": a["deadline_basis"]})
    if sec["status"] == "invalid":
        return {**out, "reason": "sec_answer_invalid"}
    if not a["checkable"]:
        return {**out, "verdict": "unscorable", "not_checkable_reason": a["not_checkable_reason"], "reason": "not_checkable"}
    t0 = c["t0_date"]
    if sec["status"] == "ok" and sec.get("grounded") and sec.get("evidence_date", "") > t0:
        out.update({"verdict": "fulfilled" if a["verdict"] == "done" else "not_fulfilled", "verdict_source": "sec_filing_text",
                    "source_kind": "sec_filing", "evidence_accession": sec["evidence_accession"],
                    "resolved_at": sec["evidence_date"], "sec_quote": sec.get("evidence_text", ""), "reason": "sec"})
    elif web and web.get("status") == "ok" and web.get("grounded") and web["answer"]["published_date"] > t0:
        w, f = web["answer"], web.get("fetch") or {}
        out.update({"verdict": "fulfilled" if w["verdict"] == "done" else "not_fulfilled",
                    "verdict_source": "sec_filing_text" if w["source_kind"] == "sec_filing" else "web",
                    "source_kind": w["source_kind"], "evidence_url": f.get("final_url") or w["url"], "publisher": w["publisher"],
                    "resolved_at": w["published_date"], "retrieved_at": f.get("retrieved_at", ""),
                    "content_sha256": f.get("content_sha256", ""), "date_in_page": f.get("date_in_page", ""), "fact": w["fact"],
                    "reason": "web"})
    else:
        if web is None:
            why = "sec_ungrounded_web_not_run" if sec["status"] == "ungrounded" else "web_not_run"
        elif web.get("status") == "ok" and web["answer"]["verdict"] == "not_stated":
            why = "no_source_states_outcome"
        elif web.get("status") == "ok":
            why = "web_source_not_after_t0"
        else:
            why = f"web_{web.get('status')}"
        if why == "no_source_states_outcome" and a["deadline"] > cfg["as_of"]:
            return {**out, "verdict": "open", "reason": "deadline_after_as_of"}
        return {**out, "reason": why}
    out["purged"] = out["resolved_at"] >= first_test     # the outcome is public only from the held-out period: purged (AGENTS.md 5)
    return out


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
        fun = out_dir / "funnel.json"
        if fun.exists():
            (evidence_dir / "funnel.json").write_text(fun.read_text())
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
    w = sub.add_parser("web")
    w.add_argument("--out-dir", type=Path, required=True)
    w.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    w.add_argument("--limit", type=int, help="ask at most N pending claims")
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
            res = run_sec(a.processed_dir, a.out_dir, a.config, limit=a.limit)
        elif a.cmd == "web":
            res = run_web(a.out_dir, a.config, limit=a.limit)
        else:
            res = score(a.out_dir, a.evidence_dir, a.config)
    except UsageLimit as e:
        print(f"STOP (usage limit or sign-in; rerun later to resume): {e}", file=sys.stderr)
        return 2
    print(json.dumps({**res, "seconds": round(time.time() - t, 1)}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
