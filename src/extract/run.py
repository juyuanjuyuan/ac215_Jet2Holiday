"""Team extraction runner (M2-05.4, ADR-0006). Runbook for teammates and their agents: docs/extraction/shard_runbook.md.

    uv run --project src/extract python -m src.extract.run shards              # coordinator, once: data/extraction/shards_v1.json
    uv run --project src/extract python -m src.extract.run preflight           # claude CLI, model, inputs, isolation
    uv run --project src/extract python -m src.extract.run run --shard 3       # resumable; --limit N, --pilot
    uv run --project src/extract python -m src.extract.run status --shard 3
    uv run --project src/extract python -m src.extract.run pack --shard 3      # one records file + manifest for the shard
    uv run --project src/extract python -m src.extract.run upload --shard 3    # create-only; refuses until upload.approved_by is set

Every filing (8-K: the whole release; 10-K/10-Q: the text processed/ keeps, in chunks) is sent to `claude -p` with the same
system prompt (src/extract/prompts/extract_task_v1.md + rules_v1.md + the configured examples), the same model and the same output JSON
schema; then a second call (the verifier: same rules and examples, src/extract/prompts/verify_task_v1.md) reviews the chunk's
propositions (keep / fix / drop) and adds missed ones. The agent that starts this script never labels anything itself. Each quote is matched exactly in the text, mapped to
sentence ids, and turned into a schema-v0 record carrying the extractor provenance (model, prompt/example/schema/input sha256).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import yaml

from src.extract import schema
from src.extract.annotate.fields import tier

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "src/extract/config/extraction.yaml"

FAMILIES = ["revenue", "gross_margin", "capex", "other", "none"]
NULL_STR = {"type": ["string", "null"]}
OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["propositions"],
    "properties": {"propositions": {"type": "array", "items": {
        "type": "object",
        "required": ["quote", "context_used", "metric_text", "metric_family", "basis", "direction", "target_period", "target_period_kind",
                     "comparison", "base_period", "magnitude", "conditionality", "general_caveat", "reaffirmation_refers_to", "unscorable_reason"],
        "properties": {
            "quote": {"type": "string"}, "context_used": NULL_STR, "metric_text": {"type": "string"},
            "metric_family": {"enum": FAMILIES}, "basis": {"enum": ["GAAP", "non_GAAP", "unclear"]},
            "direction": {"enum": ["increase", "decrease", "flat", "none"]}, "target_period": NULL_STR,
            "target_period_kind": {"enum": ["explicit", "relative", "vague", "none"]},
            "comparison": {"enum": ["yoy", "qoq", "sequential", "level", "unspecified"]}, "base_period": NULL_STR,
            "magnitude": {"type": "object", "required": ["op", "value", "low", "high", "unit", "source"], "properties": {
                "op": {"enum": ["=", ">=", "<=", "between", None]}, "value": {"type": ["number", "null"]},
                "low": {"type": ["number", "null"]}, "high": {"type": ["number", "null"]},
                "unit": {"enum": ["pct", "usd", "bps", "x", "count", "ratio_delta", None]}, "source": {"enum": ["stated", "imputed", "none"]}}},
            "conditionality": {"enum": ["unconditional", "conditional", "unclear"]}, "general_caveat": NULL_STR,
            "reaffirmation_refers_to": NULL_STR,
            "unscorable_reason": {"enum": [None, "out_of_scope_metric", "non_gaap_basis", "no_target_period", "no_direction_or_magnitude",
                                           "no_comparison_base", "other"]}}}}},
}
# length-preserving normalisation for the quote fallback (positions stay valid)
NORM = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', " ": " ", "–": "-", "—": "-"})


def sha(data: str | bytes) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def load_config(path: Path = CONFIG) -> tuple[dict, str]:
    raw = path.read_bytes()
    return yaml.safe_load(raw), sha(raw)


# ---------------------------------------------------------------- inputs

def filing_meta(cfg: dict) -> dict[str, dict]:
    import pandas as pd
    import pyarrow.parquet as pq
    cache = ROOT / cfg["cache_dir"]
    f = pq.read_table(cache / "filings.parquet", columns=["accession", "cik", "form", "t0_date", "fiscal_year", "fiscal_quarter", "in_scope"]).to_pandas()
    d = pq.read_table(cache / "dim_company.parquet", columns=["cik", "ticker_2015", "fye_month"]).to_pandas().set_index("cik")
    out = {}
    # A filing without a fiscal year (e.g. a fiscal-year transition period; none in proc_20261002_r2) cannot get the prompt's
    # "the filing reports FY..." line, so it is left out (D25, 2026-10-30; scripts/d25_shards.py lists them). Same output otherwise.
    for r in f[f.in_scope & f.fiscal_year.notna()].itertuples():
        q = f"Q{int(r.fiscal_quarter)}" if r.form != "10-K" and not pd.isna(r.fiscal_quarter) else ""
        out[r.accession] = {"accession": r.accession, "cik": r.cik, "ticker": d.loc[r.cik, "ticker_2015"], "fye_month": int(d.loc[r.cik, "fye_month"]),
                            "form": r.form, "t0_date": str(r.t0_date), "filing_reports": f"FY{int(r.fiscal_year)}{q}"}
    return out


def load_doc(cfg: dict, accession: str) -> dict:
    from src.extract.trial.doc_text import build
    return build(accession, ROOT / cfg["cache_dir"])


def chunks(text: str, size: int, overlap: int) -> list[tuple[int, int]]:
    """Line-aligned windows of at most `size` characters; each next window starts at a line start about `overlap` characters
    before the previous end, so a proposition cut by a boundary is seen whole in one of the two windows."""
    n = len(text)
    if n <= size:
        return [(0, n)]
    out, a = [], 0
    while True:
        b = min(a + size, n)
        if b < n:
            nl = text.rfind("\n", a + 1, b)
            if nl > a:
                b = nl
        out.append((a, b))
        if b >= n:
            return out
        nl = text.rfind("\n", a + 1, max(b - overlap, a + 1))
        a = nl + 1 if nl > a else b


# ---------------------------------------------------------------- prompt

PROP = OUTPUT_SCHEMA["properties"]["propositions"]["items"]
VERIFY_SCHEMA = {
    "type": "object",
    "required": ["reviews", "missed"],
    "properties": {
        "reviews": {"type": "array", "items": {"type": "object", "required": ["index", "verdict", "reason", "fixed"], "properties": {
            "index": {"type": "integer"}, "verdict": {"enum": ["keep", "fix", "drop"]}, "reason": {"type": "string"},
            "fixed": {"anyOf": [PROP, {"type": "null"}]}}}},
        "missed": {"type": "array", "items": PROP},
    },
}


def example_answer(p: dict) -> dict:
    keys = ["quote", "context_used", "metric_text", "metric_family", "basis", "direction", "target_period", "target_period_kind", "comparison",
            "base_period", "magnitude", "conditionality", "general_caveat"]
    return {**{k: p.get(k) for k in keys}, "reaffirmation_refers_to": (p.get("reaffirmation") or {}).get("refers_to"),
            "unscorable_reason": p.get("unscorable_reason")}


def examples_block(cfg: dict) -> str:
    """The few-shot examples, rebuilt from processed/ and checked against each excerpt's sha256."""
    rows = {json.loads(line)["example_id"]: json.loads(line) for line in (ROOT / cfg["examples"]["file"]).read_text().splitlines()}
    blocks = []
    for eid in cfg["examples"]["ids"]:
        e = rows[eid]
        text = load_doc(cfg, e["accession"])["text"][e["excerpt_start"]:e["excerpt_end"]]
        if sha(text) != e["excerpt_sha256"]:
            raise SystemExit(f"example {eid}: excerpt does not match processed/ (sha256); wrong cache_dir?")
        blocks.append(f"### Example {eid}\nCompany {e['ticker']}, form {e['form']}, filing date {e['t0_date']}, the filing reports {e['filing_reports']}, "
                      f"fiscal year ends in month {e['fye_month']}.\nText:\n<<<\n{text}\n>>>\nAnswer:\n"
                      + json.dumps({"propositions": [example_answer(p) for p in e["propositions"]]}, ensure_ascii=False)
                      + f"\nWhy: {e['rationale']}\n")
    header = (ROOT / cfg["prompt"]["examples_header"]).read_text().rstrip("\n")
    return header + "\n\n" + "\n".join(blocks)


def build_system_prompt(cfg: dict, task: str, examples: str) -> str:
    """task (extract or verify) + the shared rules + the examples: both agents read the same rules and examples."""
    return ((ROOT / task).read_text().rstrip("\n") + "\n\n" + (ROOT / cfg["prompt"]["rules"]).read_text().rstrip("\n") + "\n\n" + examples)


def user_message(meta: dict, text: str, i: int, n: int) -> str:
    part = f" This is chunk {i} of {n} of the filing text; label only this chunk." if n > 1 else ""
    return (f"Company {meta['ticker']} (CIK {meta['cik']}), form {meta['form']}, filing date {meta['t0_date']}, the filing reports {meta['filing_reports']}, "
            f"fiscal year ends in month {meta['fye_month']}.{part}\nText:\n<<<\n{text}\n>>>\n")


def verify_message(meta: dict, text: str, i: int, n: int, props: list[dict]) -> str:
    listed = "\n".join(json.dumps({"index": j, **p}, ensure_ascii=False) for j, p in enumerate(props))
    return user_message(meta, text, i, n) + "\nPropositions listed by the first model (one JSON object per line):\n" + (listed or "(none)") + "\n"


# ---------------------------------------------------------------- runner

def claude_cli_runner(cfg: dict, system: str, model: str | None = None, out_schema: dict | None = None) -> Callable[[str], dict]:
    model, out_schema = model or cfg["model"]["id"], out_schema or OUTPUT_SCHEMA

    def call(user: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="claimledger-extract-") as tmp:  # empty cwd: no project CLAUDE.md is loaded
            sp = Path(tmp) / "system.md"
            sp.write_text(system)
            cmd = ["claude", "-p", "--model", model, "--effort", cfg["model"]["effort"], *cfg["runner"]["flags"],
                   "--system-prompt-file", str(sp), "--json-schema", json.dumps(out_schema)]
            r = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=tmp, timeout=cfg["runner"]["timeout_s"])
        raw = (r.stdout or "") + "\n" + (r.stderr or "")
        try:
            res = json.loads(r.stdout)
        except json.JSONDecodeError:
            res = {"is_error": True, "error": "stdout is not JSON: " + raw[-1500:]}
        if r.returncode != 0 or res.get("is_error"):
            limited, reset_at = limit_info(res, raw)
            if limited:
                return {"is_error": True, "limit": True, "reset_at": reset_at, "error": raw[-500:]}
            res["is_error"] = True
            res.setdefault("error", raw[-2000:])
        return res
    return call


# ---------------------------------------------------------------- usage limits (Claude plan windows, e.g. 5 hours)

LIMIT_RE = re.compile(r"usage limit|rate limit|limit reached|hit your limit|session limit|weekly limit|5-hour limit|out of extra usage|limit will reset", re.I)


def limit_info(res: dict, raw: str = "", now: datetime | None = None) -> tuple[bool, float | None]:
    """Is this answer a usage-limit stop, and when does the window reset (epoch seconds, if the message says)?"""
    text = " ".join(str(x) for x in (res.get("result"), res.get("error"), raw) if x)
    if not (res.get("api_error_status") == 429 or LIMIT_RE.search(text)):
        return False, None
    m = re.search(r"\|\s*(\d{10})\b", text)
    if m:
        return True, float(m.group(1))
    m = re.search(r"resets?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)", text, re.I)
    if m:
        now = now or datetime.now().astimezone()
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
        t = now.replace(hour=h, minute=int(m.group(2) or 0), second=0, microsecond=0)
        if t <= now:
            t += timedelta(days=1)
        return True, t.timestamp()
    return True, None


class LimitExhausted(Exception):
    pass


class LimitGate:
    """Shared by all workers: on a usage-limit answer one thread waits (until the announced reset, then tiny probe calls every
    poll_minutes) while the others queue; then everybody retries the same call. Waiting never uses up an attempt."""

    def __init__(self, cfg: dict, probe: Callable[[], dict], log_path: Path | None = None, sleep=time.sleep, clock=time.time):
        self.cfg, self.probe, self.log_path, self.sleep, self.clock = cfg.get("limits") or {}, probe, log_path, sleep, clock
        self.lock = threading.Lock()

    def _log(self, **kw) -> None:
        kw["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"[limit] {kw}", flush=True)
        if self.log_path:
            with open(self.log_path, "a") as f:
                f.write(json.dumps(kw) + "\n")

    def wait(self, reset_at: float | None) -> None:
        if not self.cfg.get("auto_resume", True):
            raise LimitExhausted("usage limit reached and limits.auto_resume is off")
        with self.lock:
            start = self.clock()
            deadline = start + float(self.cfg.get("max_wait_hours", 30)) * 3600
            poll = float(self.cfg.get("poll_minutes", 15)) * 60
            self._log(event="limit", reset_at=datetime.fromtimestamp(reset_at, timezone.utc).isoformat() if reset_at else None)
            if reset_at and reset_at > self.clock():
                target = reset_at + float(self.cfg.get("margin_minutes", 3)) * 60
                while self.clock() < target:
                    if self.clock() > deadline:
                        raise LimitExhausted("waited max_wait_hours")
                    self.sleep(min(300.0, target - self.clock()))
            while True:
                r = self.probe()
                if not r.get("is_error"):
                    self._log(event="resumed", waited_minutes=round((self.clock() - start) / 60, 1))
                    return
                if self.clock() + poll > deadline:
                    self._log(event="gave_up", waited_minutes=round((self.clock() - start) / 60, 1))
                    raise LimitExhausted("still limited after max_wait_hours (weekly limit?); rerun the same command later")
                self.sleep(poll)


@dataclass
class Ctx:
    cfg: dict
    cfg_sha: str
    system: str
    examples_sha: str
    runner: Callable[[str], dict]
    meta: dict
    load_doc: Callable[[str], dict]
    out: Path
    code_commit: str = ""
    provenance: dict = field(default_factory=dict)
    verifier: Callable[[str], dict] | None = None
    verify_sha: str | None = None
    gate: LimitGate | None = None


def ground(ctx: Ctx, props: list[dict], doc: dict, a: int, b: int, user: str, n_by_sent: Counter, seen: set) -> tuple[list, list, list]:
    """Model propositions -> (schema-v0 records, rejected, accepted propositions). `_origin` on a proposition is copied into
    extractor.parameters.origin (extracted / kept / fixed / added)."""
    text = doc["text"][a:b]
    norm = text.translate(NORM)
    meta = ctx.meta
    records, rejected, accepted = [], [], []
    for p in props:
        q = p.get("quote") or ""
        pos = text.find(q) if q else -1
        if pos < 0 and q:
            pos = norm.find(q.translate(NORM))
        if pos < 0:
            rejected.append({"reason": "quote not in text", "proposition": p})
            continue
        s0, s1 = a + pos, a + pos + len(q)
        key = (s0, p.get("metric_text"), p.get("basis"), p.get("target_period"), json.dumps(p.get("magnitude"), sort_keys=True))
        if key in seen:  # the same proposition again (overlap of two chunks, or listed twice)
            continue
        over = [s for s in doc["sentences"] if s["start"] < s1 and s["end"] > s0]
        first = over[0]
        n_by_sent[first["sent_id"]] += 1
        off = first["char_start"] + max(s0 - first["start"], 0)
        labels = {"is_forward_looking": "yes", "direction": p["direction"], "comparison": p["comparison"], "magnitude_source": p["magnitude"]["source"],
                  "target_period_kind": p["target_period_kind"], "target_period": p["target_period"]}
        prov = {**ctx.provenance, "parameters": {**(ctx.provenance.get("parameters") or {}), "origin": p.get("_origin", "extracted")},
                "input_sha256": sha(user)}
        rec = {
            "schema_version": "v0", "proposition_id": f"{first['sent_id']}#{n_by_sent[first['sent_id']]}", "cik": meta["cik"],
            "source": {"doc_type": meta["form"], "accession": meta["accession"], "sent_id": first["sent_id"], "t0_date": meta["t0_date"],
                       "section": first["section"], "char_start": off, "char_end": off + len(q)},
            "raw_span": doc["text"][s0:s1], "is_forward_looking": True,
            "metric": {"family": p["metric_family"], "concept": None, "basis": p["basis"]}, "direction": p["direction"],
            "target_period": {"label": p["target_period"], "kind": p["target_period_kind"], "quarters_ahead": None},
            "comparison": {"type": p["comparison"], "base_period": p["base_period"]}, "magnitude": p["magnitude"],
            "conditionality": p["conditionality"], "hedge_strength": None, "resolvability_tier": tier(labels),
            "unscorable_reason": p["unscorable_reason"], "general_caveat": p.get("general_caveat"),
            "reaffirmation": {"refers_to": p["reaffirmation_refers_to"], "linked_proposition_ids": None} if p.get("reaffirmation_refers_to") else None,
            "extractor": prov,
        }
        errs = schema.errors(rec)
        if errs:
            rejected.append({"reason": "schema: " + "; ".join(errs), "proposition": p})
            n_by_sent[first["sent_id"]] -= 1
            continue
        seen.add(key)
        records.append(rec)
        accepted.append(p)
    return records, rejected, accepted


def call_model(runner: Callable[[str], dict], user: str, model: str, attempts: int, accept: Callable[[dict], bool] = lambda o: True,
               gate: LimitGate | None = None) -> tuple[dict | None, list]:
    """Up to `attempts` calls; returns (structured_output of the first acceptable answer or the last parsed one, attempt log).
    A usage-limit answer waits at the gate and retries the same call without using up an attempt."""
    log, last, n = [], None, 0
    while n < attempts:
        res = runner(user)
        if res.get("limit") and gate is not None:
            log.append({"limit": True, "reset_at": res.get("reset_at")})
            gate.wait(res.get("reset_at"))
            continue
        n += 1
        usage = {x: res.get(x) for x in ("total_cost_usd", "usage", "duration_ms", "num_turns", "session_id")}
        used = list((res.get("modelUsage") or {}).keys())
        if res.get("is_error") or "structured_output" not in res:
            log.append({"error": res.get("error") or res.get("result") or "no structured_output", **usage})
            continue
        if used and model not in used:
            log.append({"error": f"model mismatch: {used}", **usage})
            continue
        last = res["structured_output"] or {}
        ok = accept(last)
        log.append({"accepted": ok, "models": used, **usage})
        if ok:
            break
    return last, log


def apply_review(ctx: Ctx, listed: list[dict], review: dict, doc: dict, a: int, b: int, user: str, n_by_sent: Counter, seen: set) -> tuple[list, dict, list]:
    """The verifier's verdicts on the listed propositions plus its additions -> (final propositions, review log, rejected)."""
    by_idx = {r.get("index"): r for r in review.get("reviews") or []}
    final, stats, changes, rejected = [], Counter(), [], []

    def grounds(p: dict) -> tuple[bool, str]:
        _, rej, acc = ground(ctx, [p], doc, a, b, user, Counter(n_by_sent), set(seen))
        return bool(acc), (rej[0]["reason"] if rej else "duplicate")

    for j, p in enumerate(listed):
        r = by_idx.get(j)
        if r is None:
            final.append({**p, "_origin": "unreviewed"}); stats["unreviewed"] += 1
        elif r["verdict"] == "keep":
            final.append({**p, "_origin": "kept"}); stats["kept"] += 1
        elif r["verdict"] == "drop":
            stats["dropped"] += 1
            changes.append({"index": j, "verdict": "drop", "reason": r.get("reason"), "before": p})
        else:
            f = r.get("fixed")
            ok, why = grounds(f) if f else (False, "no fixed proposition")
            if ok:
                final.append({**f, "_origin": "fixed"}); stats["fixed"] += 1
                changes.append({"index": j, "verdict": "fix", "reason": r.get("reason"), "fields": sorted(k for k in f if f.get(k) != p.get(k)),
                                "before": p, "after": f})
            else:
                final.append({**p, "_origin": "kept_fix_rejected"}); stats["fix_rejected"] += 1
                rejected.append({"reason": f"verifier fix rejected: {why}", "proposition": f})
    for m in review.get("missed") or []:
        ok, why = grounds(m)
        if ok:
            final.append({**m, "_origin": "added"}); stats["added"] += 1
            changes.append({"verdict": "add", "after": m})
        else:
            stats["add_rejected"] += 1
            rejected.append({"reason": f"verifier addition rejected: {why}", "proposition": m})
    return final, {"stats": dict(stats), "changes": changes}, rejected


def process(ctx: Ctx, accession: str) -> dict:
    cfg, meta = ctx.cfg, ctx.meta[accession]
    doc = ctx.load_doc(accession)
    t_start = time.time()
    out = {"accession": accession, "meta": meta, "run_id": cfg["run_id"], "config_sha256": ctx.cfg_sha, "code_commit": ctx.code_commit,
           "prompt_sha256": ctx.provenance["prompt_sha256"], "verify_prompt_sha256": ctx.verify_sha, "examples_sha256": ctx.examples_sha,
           "model": cfg["model"]["id"], "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "chunks": [], "records": [], "rejected": [], "review_totals": {}, "status": "ok"}
    windows = chunks(doc["text"], cfg["input"]["chunk_chars"], cfg["input"]["overlap_chars"])
    n_by_sent, seen, totals = Counter(), set(), Counter()
    one = Ctx(**{**ctx.__dict__, "meta": meta})
    tries = cfg["runner"]["max_attempts"]
    for i, (a, b) in enumerate(windows, 1):
        text = doc["text"][a:b]
        user = user_message(meta, text, i, len(windows))

        def grounded_some(o: dict) -> bool:
            props = o.get("propositions") or []
            return not props or bool(ground(one, props, doc, a, b, user, Counter(n_by_sent), set(seen))[2])

        got, log = call_model(ctx.runner, user, cfg["model"]["id"], tries, grounded_some, ctx.gate)
        chunk = {"start": a, "end": b, "attempts": log}
        out["chunks"].append(chunk)
        if got is None:
            out["status"] = "failed"
            continue
        _, rej, listed = ground(one, got.get("propositions") or [], doc, a, b, user, Counter(n_by_sent), set(seen))
        out["rejected"] += rej
        final = [{**p, "_origin": "extracted"} for p in listed]
        if ctx.verifier is not None:
            vuser = verify_message(meta, text, i, len(windows), listed)
            review, vlog = call_model(ctx.verifier, vuser, cfg["verify"]["model"], tries,
                                      lambda o: isinstance(o.get("reviews"), list) and isinstance(o.get("missed"), list), ctx.gate)
            chunk["verify_attempts"] = vlog
            if review is None or not isinstance(review.get("reviews"), list):
                chunk["verified"] = False
                if cfg["verify"].get("required", True):
                    out["status"] = "failed"
            else:
                final, rlog, vrej = apply_review(one, listed, review, doc, a, b, user, n_by_sent, seen)
                chunk["verified"], chunk["review"] = True, rlog
                totals.update(rlog["stats"])
                out["rejected"] += vrej
        recs, rej2, _ = ground(one, final, doc, a, b, user, n_by_sent, seen)
        out["records"] += recs
        out["rejected"] += rej2
    out["review_totals"] = dict(totals)
    out["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out["seconds"] = round(time.time() - t_start, 1)
    out["cost_usd"] = round(sum((x.get("total_cost_usd") or 0) for c in out["chunks"] for x in c["attempts"] + c.get("verify_attempts", [])), 6)
    return out


# ---------------------------------------------------------------- commands

def shard_list(cfg: dict, k: int) -> list[str]:
    s = json.loads((ROOT / cfg["shards"]["file"]).read_text())
    return s["shards"][str(k)]


def out_dir(cfg: dict, k: int, pilot: bool) -> Path:
    return ROOT / cfg["out_dir"] / (cfg["run_id"] + ("-pilot" if pilot else "")) / f"shard_{k}"


def git_commit() -> str:
    """The checkout's commit; in the extraction image (no git, no .git) the GIT_COMMIT build argument (src/extract/Dockerfile.run)."""
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT)
        commit = r.stdout.strip()
    except FileNotFoundError:
        commit = ""
    return commit or os.environ.get("GIT_COMMIT", "")


def make_ctx(cfg: dict, cfg_sha: str, out: Path, runner=None, meta=None, doc_loader=None, system=None, verifier=None, verify_system=None) -> Ctx:
    if system is None:
        ex = examples_block(cfg)
        system = build_system_prompt(cfg, cfg["prompt"]["task"], ex)
        verify_system = build_system_prompt(cfg, cfg["verify"]["task"], ex)
        ex_sha = sha(ex)
    else:
        ex_sha, verify_system = sha(system), verify_system or "VERIFY " + system
    v_on = bool(cfg.get("verify", {}).get("enabled"))
    v_sha = sha(verify_system) if v_on else None
    prov = {"name": "doc_llm_fewshot" + ("+verify" if v_on else ""), "version": cfg["run_id"], "model_id": cfg["model"]["id"], "model_revision": None,
            "provider": "anthropic (claude-cli, " + cfg["runner"]["kind"] + ")",
            "parameters": {"effort": cfg["model"]["effort"], "chunk_chars": cfg["input"]["chunk_chars"], "overlap_chars": cfg["input"]["overlap_chars"],
                           "config_sha256": cfg_sha, "verify_model": cfg["verify"]["model"] if v_on else None, "verify_prompt_sha256": v_sha},
            "prompt_sha256": sha(system), "examples_id": Path(cfg["examples"]["file"]).stem, "examples_sha256": ex_sha,
            "schema_sha256": schema.schema_sha256()}
    if v_on and verifier is None:
        verifier = claude_cli_runner(cfg, verify_system, cfg["verify"]["model"], VERIFY_SCHEMA)
    probe_runner = claude_cli_runner(cfg, "Reply with the JSON the schema asks for: an empty propositions list.")
    gate = LimitGate(cfg, lambda: probe_runner("Text:\n<<<\nNo statements.\n>>>"), out / "limit_events.jsonl")
    return Ctx(cfg=cfg, cfg_sha=cfg_sha, system=system, examples_sha=ex_sha, runner=runner or claude_cli_runner(cfg, system),
               meta=meta or filing_meta(cfg), load_doc=doc_loader or (lambda a: load_doc(cfg, a)), out=out, code_commit=git_commit(),
               provenance=prov, verifier=verifier if v_on else None, verify_sha=v_sha, gate=gate)


def cmd_shards(cfg: dict, force: bool = False) -> int:
    meta = filing_meta(cfg)
    accs = sorted(meta)
    random.Random(cfg["shards"]["seed"]).shuffle(accs)
    n = cfg["shards"]["n"]
    shards = {str(k): sorted(accs[k - 1::n]) for k in range(1, n + 1)}
    res = {"processed_run": cfg["processed_run"], "seed": cfg["shards"]["seed"], "n": n, "filings": len(accs), "rule": "in_scope filings, shuffled, round-robin",
           "counts": {k: dict(Counter(meta[a]["form"] for a in v)) for k, v in shards.items()}, "shards": shards}
    p = ROOT / cfg["shards"]["file"]
    if p.exists() and not force and json.loads(p.read_text())["shards"] != shards:
        sys.exit(f"{p} exists with a different assignment; refusing to change it")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, indent=1) + "\n")
    lists = p.with_suffix("")
    lists.mkdir(exist_ok=True)
    for k, v in shards.items():
        rows = sorted((meta[a] for a in v), key=lambda m: (m["t0_date"], m["accession"]))
        with open(lists / f"shard_{k}.csv", "w") as f:
            f.write("accession,ticker,form,t0_date,filing_reports\n")
            for m in rows:
                f.write(f"{m['accession']},{m['ticker']},{m['form']},{m['t0_date']},{m['filing_reports']}\n")
    print(f"{len(accs)} filings -> {n} shards: " + ", ".join(f"{k}: {len(v)}" for k, v in shards.items()) + f" -> {p}")
    return 0


def cmd_preflight(cfg: dict, allow_user_claude_md: bool = False, call: bool = True) -> int:
    probs = []
    if not shutil.which("claude"):
        probs.append("`claude` (Claude Code CLI) is not on PATH")
    cache = ROOT / cfg["cache_dir"]
    for f in ("sentences.parquet", "filings.parquet", "dim_company.parquet"):
        if not (cache / f).exists():
            probs.append(f"missing input {cache / f} (copy it read-only, see the runbook)")
    if (Path.home() / ".claude/CLAUDE.md").exists() and not allow_user_claude_md:
        probs.append("~/.claude/CLAUDE.md exists: it would be added to every extraction call. Rename it while the run is going.")
    if not (ROOT / cfg["shards"]["file"]).exists():
        probs.append(f"missing shard file {cfg['shards']['file']} (git pull)")
    if probs:
        print("preflight FAILED:", *probs, sep="\n  ")
        return 1
    v = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    if call:
        res = claude_cli_runner(cfg, "Reply with the JSON the schema asks for: an empty propositions list.")("Text:\n<<<\nNo statements.\n>>>")
        used = list((res.get("modelUsage") or {}).keys())
        if res.get("is_error") or cfg["model"]["id"] not in used:
            print(f"preflight FAILED: test call did not run on {cfg['model']['id']}: {res.get('error') or used}")
            return 1
    print(f"preflight ok: claude {v}, model {cfg['model']['id']}, inputs present, config status {cfg['status']}, examples {cfg['examples']['status']}")
    return 0


def cmd_run(cfg: dict, cfg_sha: str, k: int, limit: int | None, pilot: bool, ctx: Ctx | None = None, handle: str | None = None,
            start: int = 1) -> int:
    if not pilot:
        assignees = cfg["shards"].get("assignees") or {}
        who = assignees.get(k) or assignees.get(str(k))
        if not who:
            sys.exit(f"shard {k} has no assignee in the config: claim it in a PR first, so no shard is run twice")
        if handle != who:
            sys.exit(f"shard {k} is assigned to {who}; pass --handle {who} only if that is you")
        if cfg["status"] != "frozen" or cfg["examples"]["status"] != "frozen":
            sys.exit("config or examples are still `draft`: only `run --pilot` is allowed (docs/extraction/shard_runbook.md)")
    out = out_dir(cfg, k, pilot)
    out.mkdir(parents=True, exist_ok=True)
    ctx = ctx or make_ctx(cfg, cfg_sha, out)
    if start < 1:
        sys.exit("--start is 1-based")
    todo = []
    for a in shard_list(cfg, k)[start - 1:]:  # --start N: skip the first N-1 filings (someone else runs them)
        p = out / f"{a}.json"
        if p.exists():
            prev = json.loads(p.read_text())
            if (prev["config_sha256"] != cfg_sha or prev["prompt_sha256"] != ctx.provenance["prompt_sha256"]
                    or prev.get("verify_prompt_sha256") != ctx.verify_sha):
                sys.exit(f"{p} was made under a different config or prompt; use a new run_id or remove the shard's outputs")
            if prev["status"] == "ok":
                continue
        todo.append(a)
    if limit is not None:
        todo = todo[:limit]
    print(f"shard {k}: {len(todo)} filing(s) to do -> {out}")

    def one(a: str) -> str:
        res = process(ctx, a)
        tmp = out / f".{a}.json.tmp"
        tmp.write_text(json.dumps(res, ensure_ascii=False))
        tmp.replace(out / f"{a}.json")
        m = res["meta"]
        rv = res.get("review_totals") or {}
        return (f"{a} {m['ticker']:<5} {m['form']:<4} {res['status']:<6} chunks={len(res['chunks'])} records={len(res['records'])} "
                f"rejected={len(res['rejected'])} review(kept/fixed/dropped/added)={rv.get('kept', 0)}/{rv.get('fixed', 0)}/{rv.get('dropped', 0)}/"
                f"{rv.get('added', 0)} {res['seconds']}s ${res['cost_usd']}")

    try:
        with cf.ThreadPoolExecutor(max_workers=ctx.cfg["runner"]["workers"]) as pool:
            for i, line in enumerate(pool.map(one, todo), 1):
                print(f"[{i}/{len(todo)}] {line}", flush=True)
    except LimitExhausted as e:
        print(f"stopped: {e}. Finished filings are saved; run the same command again later to continue.")
        return 3
    return 0


def shard_summary(cfg: dict, k: int, pilot: bool) -> dict:
    out = out_dir(cfg, k, pilot)
    files = {p.stem: json.loads(p.read_text()) for p in sorted(out.glob("*.json"))} if out.exists() else {}
    assigned = shard_list(cfg, k)
    st = Counter(v["status"] for v in files.values())
    return {"shard": k, "assigned": len(assigned), "done_ok": st["ok"], "failed": st["failed"], "pending": len([a for a in assigned if a not in files]),
            "records": sum(len(v["records"]) for v in files.values()), "rejected": sum(len(v["rejected"]) for v in files.values()),
            "cost_usd": round(sum(v["cost_usd"] for v in files.values()), 2),
            "review_totals": dict(sum((Counter(v.get("review_totals") or {}) for v in files.values()), Counter())), "files": files, "out": out}


def cmd_status(cfg: dict, k: int, pilot: bool) -> int:
    s = shard_summary(cfg, k, pilot)
    print(json.dumps({x: s[x] for x in s if x not in ("files", "out")}, indent=1))
    return 0


def cmd_pack(cfg: dict, cfg_sha: str, k: int, pilot: bool) -> int:
    s = shard_summary(cfg, k, pilot)
    files = s["files"]
    if not pilot and (s["pending"] or s["failed"]):
        sys.exit(f"shard {k}: {s['pending']} pending and {s['failed']} failed filings; rerun `run --shard {k}` first")
    for key in ("config_sha256", "prompt_sha256", "verify_prompt_sha256", "examples_sha256", "model"):
        vals = {v[key] for v in files.values()}
        if len(vals) > 1:
            sys.exit(f"shard {k}: outputs disagree on {key}: {vals}")
    if files and next(iter(files.values()))["config_sha256"] != cfg_sha:
        sys.exit("outputs were made under a different config than the current one")
    rec_path = s["out"].parent / f"shard_{k}.records.jsonl"
    with open(rec_path, "w") as f:
        for a in sorted(files):
            for r in files[a]["records"]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    v0 = next(iter(files.values())) if files else {}
    man = {"run_id": cfg["run_id"] + ("-pilot" if pilot else ""), "shard": k, "assigned": s["assigned"], "filings_ok": s["done_ok"], "failed": s["failed"],
           "records": s["records"], "rejected": s["rejected"], "cost_usd_reported": s["cost_usd"], "config_sha256": cfg_sha,
           "prompt_sha256": v0.get("prompt_sha256"), "verify_prompt_sha256": v0.get("verify_prompt_sha256"), "examples_sha256": v0.get("examples_sha256"),
           "model": cfg["model"]["id"], "verify_model": cfg["verify"]["model"] if cfg["verify"]["enabled"] else None,
           "review_totals": dict(sum((Counter(v.get("review_totals") or {}) for v in files.values()), Counter())),
           "code_commits": sorted({v["code_commit"] for v in files.values()}), "records_file": rec_path.name, "records_sha256": sha(rec_path.read_bytes()),
           "packed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (s["out"].parent / f"shard_{k}.manifest.json").write_text(json.dumps(man, indent=1) + "\n")
    print(json.dumps(man, indent=1))
    return 0


def cmd_upload(cfg: dict, k: int) -> int:
    up = cfg["upload"]
    if not up.get("approved_by"):
        sys.exit("upload.approved_by is empty: the bucket owner approves the extractions prefix in a PR first (AGENTS.md section 6)")
    if cfg["status"] != "frozen":
        sys.exit("only a frozen run is uploaded; pilot outputs stay local")
    base = ROOT / cfg["out_dir"] / cfg["run_id"]
    man = base / f"shard_{k}.manifest.json"
    if not man.exists():
        sys.exit(f"run `pack --shard {k}` first")
    dest = f"gs://{up['bucket']}/{up['prefix']}shard_{k}/"
    for src in (base / f"shard_{k}.records.jsonl", man, base / f"shard_{k}"):
        cmd = ["gcloud", "storage", "cp", "--no-clobber"] + (["--recursive"] if src.is_dir() else []) + [str(src), dest]
        print(" ".join(cmd))
        if subprocess.run(cmd).returncode != 0:
            return 1
    print(f"uploaded shard {k} to {dest} (create-only)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=str(CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("shards"); s.add_argument("--force", action="store_true")
    s = sub.add_parser("preflight"); s.add_argument("--allow-user-claude-md", action="store_true"); s.add_argument("--no-call", action="store_true")
    for name in ("run", "status", "pack", "upload"):
        s = sub.add_parser(name)
        s.add_argument("--shard", type=int, required=True)
        if name != "upload":
            s.add_argument("--pilot", action="store_true")
        if name == "run":
            s.add_argument("--limit", type=int)
            s.add_argument("--start", type=int, default=1, help="1-based position in the shard list to start from (split a shard between two machines)")
            s.add_argument("--handle", help="your handle; must equal shards.assignees[K] in the config (not needed with --pilot)")
    a = ap.parse_args(argv)
    cfg, cfg_sha = load_config(Path(a.config))
    if getattr(a, "shard", None) is not None and not 1 <= a.shard <= cfg["shards"]["n"]:
        sys.exit(f"--shard must be 1..{cfg['shards']['n']}")
    if a.cmd == "shards":
        return cmd_shards(cfg, a.force)
    if a.cmd == "preflight":
        return cmd_preflight(cfg, a.allow_user_claude_md, not a.no_call)
    if a.cmd == "run":
        return cmd_run(cfg, cfg_sha, a.shard, a.limit, a.pilot, handle=a.handle, start=a.start)
    if a.cmd == "status":
        return cmd_status(cfg, a.shard, a.pilot)
    if a.cmd == "pack":
        return cmd_pack(cfg, cfg_sha, a.shard, a.pilot)
    return cmd_upload(cfg, a.shard)


if __name__ == "__main__":
    sys.exit(main())
