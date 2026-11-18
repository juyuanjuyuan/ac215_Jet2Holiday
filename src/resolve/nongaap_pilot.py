"""M4-12 pilot (ADR-0032 steps 1-2): non-GAAP guidance verified from the company's own earnings release. Exploratory; writes only local
files and decides nothing about the label store.

    uv run --project src/resolve python -m src.resolve.nongaap_pilot select \\
        --records ingest_outputs/extractions/ext_doc_v1_d25/shard_4.records.jsonl \\
        --processed-dir ingest_outputs/extract_cache/proc_20261030_r2 --out-dir ingest_outputs/nongaap_pilot/v1
    uv run --project src/resolve python -m src.resolve.nongaap_pilot read  --processed-dir ... --out-dir ingest_outputs/nongaap_pilot/v1
    uv run --project src/resolve python -m src.resolve.nongaap_pilot score --out-dir ingest_outputs/nongaap_pilot/v1 \\
        --evidence-dir docs/evidence/m4/nongaap_pilot/v1

The full run (every claim of all 11 shards; `sample.n: null`):

    uv run --project src/resolve python -m src.resolve.nongaap_pilot select --config src/resolve/config/nongaap_actual_v1_full.yaml \\
        --records ingest_outputs/resolve_cache/ext_doc_v1*/shard_*.records.jsonl \\
        --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/nongaap_full/v1

`--config` picks the run (default v1, `config/nongaap_actual_v1.yaml`). The v0 run was made with `config/nongaap_actual_v0.yaml` and the
code of commit d977f20; the v1 options (`sample.method`, `release.choose`, `verdict.computed_for`) default to v0's behaviour when absent.

select  Claims: extraction records with basis `non_GAAP`, resolvability tier 3, forward-looking, unscorable only for the basis or the
        out-of-scope family (UNSCORABLE_OK), an explicit `FYyyyy` / `FYyyyyQn` target, a quantity the reader handles (`level` usd,
        `level` pct, `yoy` pct; ops `between`, `=`, `>=`, `<=`), a measure where more is better (MEASURES, from the claim sentence; the order
        decides; an operating expense is not read) and no segment hint. Restated guidance is one claim: the first issue of each (cik,
        target, measure, quantity, op, bounds). Development only: claims issued before `split.first_test_issue_date`. Release: the
        company's 8-K press-release sentences of the processed run for the target's fiscal year and quarter (a full year: the fourth
        quarter's) accepted after the claim; of several, the first (v0) or the longest (v1). A claim whose release is accepted on or after
        the first test issue date is purged (AGENTS.md section 5). A seeded sample of `sample.n` claims is drawn from the rest, with or
        without a release. Writes `funnel.json`, `claims.csv`, `sample.csv`.
read    One `claude -p` call per sampled claim that has a release (the config's prompt): the reported actual, its period, basis
        and an exact quote. An answer is used only if it is schema-valid and, when `found`, its quote occurs in the release text shown
        (whitespace and quote marks normalised); otherwise it is retried, then recorded. Appends to `answers.jsonl`; a rerun skips answered
        claims (a usage-limit stop is resumed by running again).
score   Verdicts with resolver v0's signed bounds and predicate (ADR-0012; point tolerance 1 % of an amount, 0.5 point of a rate).
        `indeterminate` with a reason when there is no release, no grounded actual, another period or a GAAP figure. Writes
        `verdicts.csv` and `summary.json` (and copies both to --evidence-dir).

Step 2 (`claims: direction` in the config, `config/nongaap_direction_v1.yaml`): non-GAAP claims that state a direction and no magnitude
(tier 2), with an explicit target, a stated `increase` / `decrease` / `flat`, comparison `yoy` (base the prior year or unstated), a
measure the reader handles, no segment hint, not second-order (`tiers.SECOND_ORDER`, ADR-0027) and not about a margin (a change in
points, which the v1 prompt does not ask for); the extractor may mark them
unscorable for the basis, the family or the missing magnitude. Tier 1 (no target period) and `qoq` claims are left out. The reader is
asked for the `yoy_pct` actual (computing it from two quoted values is allowed); `score` applies ADR-0027's directional predicate
(`tiers.predicate`: increase > 0, decrease < 0, flat within 2 points). Restated guidance is one claim: the first issue of each (cik,
target, measure, direction). The rows carry `op = direction` and empty bounds.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import yaml

from . import rule
from . import tiers
from .other_counts import SEGMENT_RX
from .run import git_commit
from .withdrawal_classify import LIMIT_RE, UsageLimit, answer_of, norm

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "src/resolve/config/nongaap_actual_v1.yaml"

# measure -> pattern on the claim sentence; the first match decides (EPS before revenue: "adjusted EPS on sales growth of ...")
MEASURES: list[tuple[str, re.Pattern]] = [
    ("eps", re.compile(r"\bEPS\b|earnings per (?:diluted |basic )?(?:common )?share|per diluted (?:common )?share", re.I)),
    ("ebitda", re.compile(r"\bEBITDA\b", re.I)),
    ("free_cash_flow", re.compile(r"free cash flow", re.I)),
    ("ffo", re.compile(r"\bA?FFO\b|funds from operations", re.I)),
    ("operating_income", re.compile(r"(?<!other )operating (?:income|profit|margin)s?\b|income from operations|earnings from operations",
                                    re.I)),
    ("revenue", re.compile(r"revenue|\bsales\b", re.I)),
]
EXPENSE_RX = re.compile(r"\bexpenses?\b", re.I)   # "operating expense ... excluding other operating income": less is better, not read
QUANTITY = {("level", "usd"): "level", ("level", "pct"): "level_pct", ("yoy", "pct"): "yoy_pct"}
OPS = ("between", "=", ">=", "<=")
# the extractor marks a non-GAAP claim unscorable for its basis, or (most non-GAAP measures: EPS, EBITDA, ...) for the metric family that
# resolver v0 does not score; both are what this reader is for. Any other reason (no period, no magnitude, ...) leaves the claim out.
UNSCORABLE_OK = (None, "non_gaap_basis", "out_of_scope_metric")
# step 2: a tier-2 claim lacks a magnitude by definition (ADR-0027 item 1)
UNSCORABLE_OK_DIRECTION = UNSCORABLE_OK + ("no_direction_or_magnitude",)
DIRECTIONS = ("increase", "decrease", "flat")
# a margin's direction is a change in percentage points, not the measure's growth; the v1 prompt has no such quantity, so step 2 leaves
# margin claims out ("EBITDA margin flat": the reader returned EBITDA's growth; 41 of the first run's 285 claims)
MARGIN_RX = re.compile(r"\bmargins?\b", re.I)
OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["found", "value", "computed", "period", "basis", "quote", "note"],
    "properties": {
        "found": {"type": "boolean"},
        "value": {"type": ["number", "null"]},
        "computed": {"type": "boolean"},
        "period": {"type": "string"},
        "basis": {"enum": ["non_GAAP", "GAAP", "unclear"]},
        "quote": {"type": "string"},
        "note": {"type": "string"},
    },
}
SENT_COLUMNS = ["cik", "accession", "form", "section", "source_doc", "char_start", "sent_id", "t0_date", "fiscal_year", "fiscal_quarter",
                "text"]
NUM_RX = re.compile(r"\d[\d,]*\.?\d*")
AUTH_RE = re.compile(r"claude auth login|not logged in|login reached its time limit|invalid api key", re.I)


# ---------------------------------------------------------------- selection

def measure_of(rec: dict) -> str | None:
    if (rec.get("metric") or {}).get("family") == "revenue":
        return "revenue"
    s = rec.get("raw_span") or ""
    for name, rx in MEASURES:
        if rx.search(s):
            return None if name == "operating_income" and EXPENSE_RX.search(s) else name
    return None


def claim_row(rec: dict) -> tuple[dict | None, str]:
    """(row, 'ok') for a claim the pilot reads, else (None, the first reason it is left out)."""
    m, mag, cmp_ = rec.get("metric") or {}, rec.get("magnitude") or {}, rec.get("comparison") or {}
    if m.get("basis") != "non_GAAP":
        return None, "not_non_gaap"
    if rec.get("resolvability_tier") != 3 or not rec.get("is_forward_looking"):
        return None, "not_tier3_fls"
    if rec.get("unscorable_reason") not in UNSCORABLE_OK:
        return None, "unscorable_by_extractor"
    status, t = rule.parse_label((rec.get("target_period") or {}).get("label"))
    if status != "ok":
        return None, "no_explicit_target"
    q = QUANTITY.get((cmp_.get("type"), mag.get("unit")))
    if q is None:
        return None, "quantity_not_read"
    if q == "yoy_pct" and cmp_.get("base_period") not in (None, rule.label_of(rule.prior_year(t))):
        return None, "quantity_not_read"
    need = ("low", "high") if mag.get("op") == "between" else ("value",)
    if mag.get("op") not in OPS or any(mag.get(k) is None for k in need):
        return None, "no_magnitude"
    meas = measure_of(rec)
    if meas is None:
        return None, "measure_not_read"
    if SEGMENT_RX.search(rec.get("raw_span") or ""):
        return None, "segment_hint"
    op, lo, hi = rule.signed_bounds(rec, "level" if q == "level_pct" else q)
    return {"proposition_id": rec["proposition_id"], "cik": rec["cik"], "t0_date": rec["source"]["t0_date"],
            "accession": rec["source"]["accession"], "doc_type": rec["source"]["doc_type"], "target": rule.label_of(t),
            "fy": t.fiscal_year, "fq": t.fiscal_quarter if t.period_type == "Q" else 4, "period_type": t.period_type,
            "measure": meas, "quantity": q, "op": op, "low": lo, "high": hi, "direction": rec.get("direction"),
            "raw_span": rec.get("raw_span")}, "ok"


def direction_row(rec: dict) -> tuple[dict | None, str]:
    """Step 2: (row, 'ok') for a direction-only claim the reader reads, else (None, the first reason it is left out)."""
    m, cmp_ = rec.get("metric") or {}, rec.get("comparison") or {}
    if m.get("basis") != "non_GAAP":
        return None, "not_non_gaap"
    if rec.get("resolvability_tier") != 2 or not rec.get("is_forward_looking"):
        return None, "not_tier2_fls"
    if rec.get("unscorable_reason") not in UNSCORABLE_OK_DIRECTION:
        return None, "unscorable_by_extractor"
    status, t = rule.parse_label((rec.get("target_period") or {}).get("label"))
    if status != "ok":
        return None, "no_explicit_target"
    if rec.get("direction") not in DIRECTIONS:
        return None, "no_direction"
    if cmp_.get("type") != "yoy":
        return None, "comparison_not_read" if cmp_.get("type") in ("qoq", "sequential") else "comparison_not_directional"
    if cmp_.get("base_period") not in (None, rule.label_of(rule.prior_year(t))):
        return None, "comparison_not_read"
    meas = measure_of(rec)
    if meas is None:
        return None, "measure_not_read"
    span = rec.get("raw_span") or ""
    if SEGMENT_RX.search(span):
        return None, "segment_hint"
    if tiers.SECOND_ORDER.search(span):
        return None, "second_order_claim"
    if MARGIN_RX.search(span):
        return None, "margin_not_read"
    return {"proposition_id": rec["proposition_id"], "cik": rec["cik"], "t0_date": rec["source"]["t0_date"],
            "accession": rec["source"]["accession"], "doc_type": rec["source"]["doc_type"], "target": rule.label_of(t),
            "fy": t.fiscal_year, "fq": t.fiscal_quarter if t.period_type == "Q" else 4, "period_type": t.period_type,
            "measure": meas, "quantity": "yoy_pct", "op": "direction", "low": None, "high": None, "direction": rec["direction"],
            "raw_span": span}, "ok"


def select_claims(records: list[dict], first_test: str, kind: str = "magnitude") -> tuple[pd.DataFrame, dict]:
    """`kind`: `magnitude` (step 1, tier 3) or `direction` (step 2, tier 2)."""
    row_of = {"magnitude": claim_row, "direction": direction_row}[kind]
    reasons: dict[str, int] = {}
    rows = []
    for rec in records:
        if rec["source"]["t0_date"] >= first_test:   # held-out or later: not read further
            continue
        row, why = row_of(rec)
        reasons[why] = reasons.get(why, 0) + 1
        if row:
            rows.append(row)
    c = pd.DataFrame(rows)
    funnel = {"development_records": sum(reasons.values()), "left_out": {k: v for k, v in sorted(reasons.items()) if k != "ok"},
              "eligible_rows": len(c)}
    if c.empty:
        return c, {**funnel, "claims": 0}
    key = ["cik", "target", "measure", "quantity", "op", "low", "high"] if kind == "magnitude" else ["cik", "target", "measure", "direction"]
    c = c.sort_values(["t0_date", "proposition_id"], kind="mergesort").drop_duplicates(key, keep="first").reset_index(drop=True)
    funnel["claims"] = len(c)
    return c, funnel


def release_sentences(processed_dir: Path, ciks: list[str], sections: list[str]) -> pd.DataFrame:
    filt = (ds.field("form") == "8-K") & ds.field("section").isin(sections) & ds.field("cik").isin(ciks)
    s = ds.dataset(processed_dir / "sentences.parquet").to_table(columns=SENT_COLUMNS, filter=filt).to_pandas()
    s["t0_date"] = pd.to_datetime(s["t0_date"]).dt.strftime("%Y-%m-%d")
    return s


def match_releases(c: pd.DataFrame, sents: pd.DataFrame, choose: str = "first") -> pd.DataFrame:
    """Adds `release_accession`, `release_t0` (empty when none) and `n_releases`: of the releases for the target period accepted after the
    claim, the first (`choose: first`, v0) or the one with the most text (`longest`, v1; ties by acceptance)."""
    rel = sents.assign(n=sents["text"].str.len()).groupby(["cik", "fiscal_year", "fiscal_quarter", "accession"], as_index=False).agg(
        t0_date=("t0_date", "min"), chars=("n", "sum"))
    by = {k: g.sort_values(["t0_date", "accession"]) for k, g in rel.groupby(["cik", "fiscal_year", "fiscal_quarter"])}
    acc, t0, n = [], [], []
    for r in c.itertuples():
        g = by.get((r.cik, r.fy, r.fq))
        g = g[g["t0_date"] > r.t0_date] if g is not None else None
        if g is None or g.empty:
            acc.append(""), t0.append(""), n.append(0)
            continue
        pick = g.iloc[0] if choose == "first" else g.sort_values("chars", ascending=False, kind="mergesort").iloc[0]
        acc.append(pick["accession"]), t0.append(pick["t0_date"]), n.append(len(g))
    return c.assign(release_accession=acc, release_t0=t0, n_releases=n)


def release_text(sents: pd.DataFrame, accession: str, max_chars: int) -> tuple[str, bool]:
    g = sents[sents["accession"] == accession].sort_values(["source_doc", "char_start", "sent_id"], kind="mergesort")
    out, n = [], 0
    for t in g["text"]:
        if n + len(t) + 1 > max_chars:
            return "\n".join(out), True
        out.append(t)
        n += len(t) + 1
    return "\n".join(out), False


def draw(c: pd.DataFrame, n: int | None, seed: int, method: str = "choice") -> pd.DataFrame:
    """`choice` (v0): numpy's seeded choice over the claims sorted by id. `hash` (v1): the n claims with the smallest
    sha256("<seed>:<proposition_id>"), so a claim's membership does not depend on which other claims are eligible. `n` None (the full
    run): every claim, sorted by id."""
    c = c.sort_values("proposition_id", kind="mergesort").reset_index(drop=True)
    if n is None:
        return c
    if method == "hash":
        h = c["proposition_id"].map(lambda p: hashlib.sha256(f"{seed}:{p}".encode()).hexdigest())
        return c.loc[h.sort_values(kind="mergesort").index[:n]].sort_values("proposition_id", kind="mergesort").reset_index(drop=True)
    idx = np.sort(np.random.default_rng(seed).choice(len(c), size=min(n, len(c)), replace=False))
    return c.iloc[idx].reset_index(drop=True)


# ---------------------------------------------------------------- the reader

def load_config(path: Path = DEFAULT_CONFIG) -> tuple[dict, dict]:
    cfg = yaml.safe_load(path.read_text())
    prompt_p = ROOT / cfg["prompt"]
    cfg["_system"] = prompt_p.read_text()
    prov = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"],
            "config_sha256": sha256_file(path), "prompt_sha256": sha256_file(prompt_p),
            "schema_sha256": hashlib.sha256(json.dumps(OUTPUT_SCHEMA, sort_keys=True).encode()).hexdigest()}
    return cfg, prov


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def user_message(r: pd.Series, text: str, cut: bool) -> str:
    if r["op"] == "direction":
        guidance = f"direction {r['direction']}, no magnitude stated (report the yoy_pct actual)"
    else:
        guidance = f"{r['op']} " + (f"{r['low']}" if r["op"] != "between" else f"{r['low']} to {r['high']}")
    return (f"Claim (issued {r['t0_date']} in a {r['doc_type']}): \"{r['raw_span']}\"\n"
            f"Measure: {r['measure']}. Target period: {r['target']} ({'full fiscal year' if r['period_type'] == 'FY' else 'fiscal quarter'}). "
            f"Quantity: {r['quantity']} (comparison and unit as in the rules). Guidance: {guidance}.\n"
            f"Earnings release {r['release_accession']}, accepted {r['release_t0']}"
            f"{' (cut at the length limit)' if cut else ''}:\n<<<\n{text}\n>>>\n")


def valid(ans: dict) -> str | None:
    if not isinstance(ans, dict) or set(ans) != set(OUTPUT_SCHEMA["required"]):
        return "keys"
    if ans["basis"] not in ("non_GAAP", "GAAP", "unclear") or not isinstance(ans["found"], bool):
        return "enum"
    if ans["found"] and (not isinstance(ans["value"], (int, float)) or not ans["quote"].strip()):
        return "found without value or quote"
    return None


def claude_cli_runner(cfg: dict) -> Callable[[str], dict]:
    """The extraction runner's call (src/extract/run.py): `claude -p` in an empty directory, so no project CLAUDE.md is loaded."""
    def call(user: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="claimledger-nongaap-") as tmp:
            sp = Path(tmp) / "system.md"
            sp.write_text(cfg["_system"])
            cmd = ["claude", "-p", "--model", cfg["model"]["id"], "--effort", cfg["model"]["effort"], *cfg["runner"]["flags"],
                   "--system-prompt-file", str(sp), "--json-schema", json.dumps(OUTPUT_SCHEMA)]
            r = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=tmp, timeout=cfg["runner"]["timeout_s"])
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


def read_one(call: Callable[[str], dict], user: str, text: str, attempts: int, model: str) -> dict:
    """{'status': 'ok' | 'ungrounded' | 'invalid' | 'error', 'answer', 'grounded', 'attempts', 'model_used', 'cost_usd', 'error'}."""
    last: dict = {"status": "error", "answer": None, "grounded": False, "error": None}
    cost = 0.0
    for n in range(1, attempts + 1):
        res = call(user)
        cost += float(res.get("total_cost_usd") or 0)
        used = sorted((res.get("modelUsage") or {}).keys())
        if used and model not in used:
            last = {"status": "error", "answer": None, "grounded": False, "error": f"model mismatch: {used}"}
            continue
        ans = answer_of(res)
        if ans is None:
            last = {"status": "error", "answer": None, "grounded": False, "error": str(res.get("error", ""))[-300:]}
            continue
        why = valid(ans)
        if why:
            last = {"status": "invalid", "answer": ans, "grounded": False, "error": why}
            continue
        grounded = ans["found"] and norm(ans["quote"]) in norm(text)
        last = {"status": "ok" if (grounded or not ans["found"]) else "ungrounded", "answer": ans, "grounded": bool(grounded), "error": None}
        if last["status"] == "ok":
            return {**last, "attempts": n, "model_used": ",".join(used) or None, "cost_usd": round(cost, 4)}
    return {**last, "attempts": attempts, "model_used": None, "cost_usd": round(cost, 4)}


def read_sample(out_dir: Path) -> pd.DataFrame:
    """`sample.csv` with float bounds (empty for direction claims -> NaN)."""
    sample = pd.read_csv(out_dir / "sample.csv", dtype=str, keep_default_na=False)
    for col in ("low", "high"):
        sample[col] = sample[col].replace("", np.nan).astype(float)
    return sample


def read(processed_dir: Path, out_dir: Path, config: Path = DEFAULT_CONFIG, call: Callable[[str], dict] | None = None) -> dict:
    cfg, prov = load_config(config)
    sample = read_sample(out_dir)
    todo = sample[sample["release_accession"] != ""]
    ans_p = out_dir / "answers.jsonl"
    done = set(load_answers(ans_p)) if ans_p.exists() else set()   # a claim whose last answer is a CLI error is asked again
    todo = todo[~todo["proposition_id"].isin(done)]
    sents = release_sentences(processed_dir, sorted(todo["cik"].unique()), cfg["release"]["sections"]) if len(todo) else None
    # one release's sentences per accession, so a claim does not scan the whole table (the full run reads thousands of claims)
    by_acc = {a: g for a, g in sents.groupby("accession", sort=False)} if sents is not None else {}
    call = call or claude_cli_runner(cfg)

    def one(r: pd.Series) -> dict:
        text, cut = release_text(by_acc[r["release_accession"]], r["release_accession"], cfg["release"]["max_chars"])
        out = read_one(call, user_message(r, text, cut), text, cfg["runner"]["max_attempts"], cfg["model"]["id"])
        return {"proposition_id": r["proposition_id"], "release_accession": r["release_accession"], "release_cut": cut, **out, **prov}

    n_new = 0
    with ThreadPoolExecutor(max_workers=cfg["runner"].get("workers", 1)) as pool, open(ans_p, "a") as f:
        futs = [pool.submit(one, r) for _, r in todo.iterrows()]
        try:
            for fut in as_completed(futs):
                f.write(json.dumps(fut.result(), ensure_ascii=False) + "\n")
                f.flush()
                n_new += 1
        except UsageLimit:
            # stop at the first limit: queued claims are cancelled instead of each making a CLI call that is refused
            pool.shutdown(wait=True, cancel_futures=True)
            raise
    return {"answered_now": n_new, "answered_before": len(done), **prov}


# ---------------------------------------------------------------- verdicts

def value_in_quote(value: float, quote: str) -> bool:
    """Is the value (or its amount in thousands, millions or billions) written in the quote? Percent and per-share values as written."""
    nums = [float(x.replace(",", "")) for x in NUM_RX.findall(quote) if x.replace(",", "").replace(".", "")]
    for n in nums:
        for scale in (1, 1e3, 1e6, 1e9):
            if abs(n * scale - abs(value)) <= 0.005 * max(abs(value), 1e-9) + 1e-9:
                return True
    return False


def verdict_of(r: pd.Series, ans: dict | None, computed_for: list[str] | None = None) -> dict:
    """`computed_for`: the quantities whose actual may be computed by the reader from two quoted values (v1: growth only); None: any (v0)."""
    base = {"verdict": "indeterminate", "reason": None, "realized": None, "within_range": None}
    if not r["release_accession"]:
        return {**base, "reason": "no_release_for_target_period"}
    if ans is None or ans.get("status") != "ok":
        return {**base, "reason": "reader_" + (ans or {}).get("status", "missing")}
    a = ans["answer"]
    if not a["found"]:
        return {**base, "reason": "actual_not_stated"}
    if a["period"] != r["target"]:
        return {**base, "reason": "period_mismatch"}
    if a["basis"] == "GAAP":
        return {**base, "reason": "gaap_figure_only"}
    if a["computed"] and computed_for is not None and r["quantity"] not in computed_for:
        return {**base, "reason": "computed_not_allowed"}
    if not a["computed"] and not value_in_quote(a["value"], a["quote"]):
        return {**base, "reason": "value_not_in_quote"}
    realized = float(a["value"])
    if r["op"] == "direction":   # step 2: ADR-0027's directional predicate on the reported yoy change
        return {"verdict": tiers.predicate(r["direction"], realized), "reason": None, "realized": realized, "within_range": None}
    tol = rule.point_tolerance(r["op"], r["quantity"], float(r["low"]))
    p = rule.predicate(r["op"], float(r["low"]), float(r["high"]), realized, tol)
    return {"verdict": p["verdict"], "reason": None, "realized": realized, "within_range": p["within_range"]}


def load_answers(path: Path) -> dict[str, dict]:
    """proposition_id -> its last answer that is not a CLI error (an error is retried by the next `read`)."""
    out = {}
    for line in path.read_text().splitlines():
        a = json.loads(line)
        if a["status"] != "error":
            out[a["proposition_id"]] = a
    return out


def score(out_dir: Path, evidence_dir: Path | None = None, config: Path = DEFAULT_CONFIG) -> dict:
    cfg, _ = load_config(config)
    computed_for = (cfg.get("verdict") or {}).get("computed_for")
    sample = read_sample(out_dir)
    ans_p = out_dir / "answers.jsonl"
    answers = load_answers(ans_p) if ans_p.exists() else {}
    # step 1's table is unchanged; step 2's also names the stated direction
    cols = ("proposition_id", "cik", "t0_date", "target", "measure", "quantity", "op", "low", "high",
            *(("direction",) if cfg.get("claims") == "direction" else ()), "release_accession", "release_t0", "raw_span")
    rows = []
    for _, r in sample.iterrows():
        a = answers.get(r["proposition_id"])
        v = verdict_of(r, a, computed_for)
        ans = (a or {}).get("answer") or {}
        rows.append({**{k: r[k] for k in cols},
                     **v, "actual_period": ans.get("period"), "actual_basis": ans.get("basis"), "computed": ans.get("computed"),
                     "quote": ans.get("quote"), "note": ans.get("note")})
    v = pd.DataFrame(rows)
    funnel = json.loads((out_dir / "funnel.json").read_text())
    with_rel = v[v["release_accession"] != ""]
    summary = {
        "funnel": funnel,
        "sample": len(v),
        "release_found": int((v["release_accession"] != "").sum()),
        "actual_grounded": int(v["realized"].notna().sum()),
        "verdicts": v["verdict"].value_counts().to_dict(),
        "indeterminate_reasons": v["reason"].value_counts().to_dict(),
        "by_measure": {m: g["verdict"].value_counts().to_dict() for m, g in v.groupby("measure")},
        "share_fulfilled_of_decided": round(float((v["verdict"] == "fulfilled").sum() / max(1, v["verdict"].isin(["fulfilled", "not_fulfilled"]).sum())), 3),
        "max_claim_t0": v["t0_date"].max(), "max_release_t0": with_rel["release_t0"].max() if len(with_rel) else None,
        "reader": {k: next(iter(answers.values()))[k] for k in ("run_id", "model", "effort", "config_sha256", "prompt_sha256", "schema_sha256")}
        if answers else None,
        "reader_cost_usd": round(sum(a.get("cost_usd") or 0 for a in answers.values()), 2),
    }
    v.to_csv(out_dir / "verdicts.csv", index=False)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True, default=str) + "\n")
    if evidence_dir:
        evidence_dir.mkdir(parents=True, exist_ok=True)
        v.to_csv(evidence_dir / "verdicts.csv", index=False)
        (evidence_dir / "summary.json").write_text(json.dumps(summary, indent=1, sort_keys=True, default=str) + "\n")
    return summary


# ---------------------------------------------------------------- main

def select(records: Path | list[Path], processed_dir: Path, out_dir: Path, config: Path = DEFAULT_CONFIG) -> dict:
    """`records`: one record file (the pilot) or several (the full run: every shard of every extraction run)."""
    cfg, _ = load_config(config)
    first_test = cfg["split"]["first_test_issue_date"]
    files = [records] if isinstance(records, Path) else list(records)
    recs = [json.loads(l) for p in files for l in p.read_text().splitlines() if l.strip()]
    kind = cfg.get("claims", "magnitude")
    c, funnel = select_claims(recs, first_test, kind)
    sents = release_sentences(processed_dir, sorted(c["cik"].unique()), cfg["release"]["sections"])
    c = match_releases(c, sents, cfg["release"].get("choose", "first"))
    purged = c["release_t0"].ne("") & (c["release_t0"] >= first_test)
    funnel.update(release_found=int(c["release_accession"].ne("").sum()), purged_release_after_split=int(purged.sum()))
    c = c[~purged].reset_index(drop=True)
    funnel["claims_after_purge"] = len(c)
    funnel["claims_by_measure"] = c["measure"].value_counts().to_dict()
    s = draw(c, cfg["sample"]["n"], cfg["sample"]["seed"], cfg["sample"].get("method", "choice"))
    assert (s["t0_date"] < first_test).all() and (s["release_t0"].eq("") | (s["release_t0"] < first_test)).all()
    funnel.update(run_id=cfg["run_id"], claims_kind=kind, code_commit=git_commit(), sample=len(s), sample_seed=cfg["sample"]["seed"],
                  sample_method=cfg["sample"].get("method", "choice"), release_choose=cfg["release"].get("choose", "first"),
                  sample_with_several_releases=int((s["n_releases"] > 1).sum()),
                  records_sha256=sha256_file(files[0]) if len(files) == 1 else {str(p): sha256_file(p) for p in files},
                  sentences_sha256=sha256_file(processed_dir / "sentences.parquet"), first_test_issue_date=first_test)
    out_dir.mkdir(parents=True, exist_ok=True)
    c.to_csv(out_dir / "claims.csv", index=False)
    s.to_csv(out_dir / "sample.csv", index=False)
    (out_dir / "funnel.json").write_text(json.dumps(funnel, indent=1, sort_keys=True) + "\n")
    return funnel


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("select")
    a1.add_argument("--records", type=Path, nargs="+", required=True)
    a1.add_argument("--processed-dir", type=Path, required=True)
    a1.add_argument("--out-dir", type=Path, required=True)
    a2 = sub.add_parser("read")
    a2.add_argument("--processed-dir", type=Path, required=True)
    a2.add_argument("--out-dir", type=Path, required=True)
    a3 = sub.add_parser("score")
    a3.add_argument("--out-dir", type=Path, required=True)
    a3.add_argument("--evidence-dir", type=Path)
    for p in (a1, a2, a3):
        p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    a = ap.parse_args(argv)
    if a.cmd == "select":
        out = select(a.records, a.processed_dir, a.out_dir, a.config)
    elif a.cmd == "read":
        try:
            out = read(a.processed_dir, a.out_dir, a.config)
        except UsageLimit as e:
            print(f"usage limit: run `read` again later to resume ({e})", file=sys.stderr)
            return 2
    else:
        out = score(a.out_dir, a.evidence_dir, a.config)
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
