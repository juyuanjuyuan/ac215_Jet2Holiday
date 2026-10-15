"""Team extraction runner (M2-05.4, ADR-0006). Runbook for teammates and their agents: docs/extraction/shard_runbook.md.

    uv run --project src/extract python -m src.extract.run shards              # coordinator, once: data/extraction/shards_v1.json
    uv run --project src/extract python -m src.extract.run preflight           # claude CLI, model, inputs, isolation
    uv run --project src/extract python -m src.extract.run run --shard 3       # resumable; --limit N, --pilot
    uv run --project src/extract python -m src.extract.run status --shard 3
    uv run --project src/extract python -m src.extract.run pack --shard 3      # one records file + manifest for the shard
    uv run --project src/extract python -m src.extract.run upload --shard 3    # create-only; refuses until upload.approved_by is set

Every filing (8-K: the whole release; 10-K/10-Q: the text processed/ keeps, in chunks) is sent to `claude -p` with the same
system prompt (src/extract/prompts/doc_extract_v1.md plus the configured examples), the same model and the same output JSON
schema. The agent that starts this script never labels anything itself. Each quote is matched exactly in the text, mapped to
sentence ids, and turned into a schema-v0 record carrying the extractor provenance (model, prompt/example/schema/input sha256).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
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
    import pyarrow.parquet as pq
    cache = ROOT / cfg["cache_dir"]
    f = pq.read_table(cache / "filings.parquet", columns=["accession", "cik", "form", "t0_date", "fiscal_year", "fiscal_quarter", "in_scope"]).to_pandas()
    d = pq.read_table(cache / "dim_company.parquet", columns=["cik", "ticker_2015", "fye_month"]).to_pandas().set_index("cik")
    out = {}
    for r in f[f.in_scope].itertuples():
        q = f"Q{int(r.fiscal_quarter)}" if r.form != "10-K" and r.fiscal_quarter == r.fiscal_quarter else ""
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

def example_answer(p: dict) -> dict:
    keys = ["quote", "context_used", "metric_text", "metric_family", "basis", "direction", "target_period", "target_period_kind", "comparison",
            "base_period", "magnitude", "conditionality", "general_caveat"]
    return {**{k: p.get(k) for k in keys}, "reaffirmation_refers_to": (p.get("reaffirmation") or {}).get("refers_to"),
            "unscorable_reason": p.get("unscorable_reason")}


def build_system_prompt(cfg: dict) -> tuple[str, str]:
    """(system prompt, sha256 of the examples block)."""
    base = (ROOT / cfg["prompt"]).read_text()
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
    ex = "\n".join(blocks)
    return base.rstrip("\n") + "\n\n" + ex, sha(ex)


def user_message(meta: dict, text: str, i: int, n: int) -> str:
    part = f" This is chunk {i} of {n} of the filing text; label only this chunk." if n > 1 else ""
    return (f"Company {meta['ticker']} (CIK {meta['cik']}), form {meta['form']}, filing date {meta['t0_date']}, the filing reports {meta['filing_reports']}, "
            f"fiscal year ends in month {meta['fye_month']}.{part}\nText:\n<<<\n{text}\n>>>\n")


# ---------------------------------------------------------------- runner

def claude_cli_runner(cfg: dict, system: str) -> Callable[[str], dict]:
    def call(user: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="claimledger-extract-") as tmp:  # empty cwd: no project CLAUDE.md is loaded
            sp = Path(tmp) / "system.md"
            sp.write_text(system)
            cmd = ["claude", "-p", "--model", cfg["model"]["id"], "--effort", cfg["model"]["effort"], *cfg["runner"]["flags"],
                   "--system-prompt-file", str(sp), "--json-schema", json.dumps(OUTPUT_SCHEMA)]
            r = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=tmp, timeout=cfg["runner"]["timeout_s"])
        if r.returncode != 0:
            return {"is_error": True, "error": (r.stderr or r.stdout)[-2000:]}
        try:
            return json.loads(r.stdout)
        except json.JSONDecodeError:
            return {"is_error": True, "error": "stdout is not JSON: " + r.stdout[-500:]}
    return call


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


def ground(ctx: Ctx, props: list[dict], doc: dict, a: int, b: int, user: str, n_by_sent: Counter, seen: set) -> tuple[list, list]:
    text = doc["text"][a:b]
    norm = text.translate(NORM)
    meta = ctx.meta
    records, rejected = [], []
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
        if key in seen:  # the same proposition found again in the overlap of two chunks
            continue
        seen.add(key)
        over = [s for s in doc["sentences"] if s["start"] < s1 and s["end"] > s0]
        first = over[0]
        n_by_sent[first["sent_id"]] += 1
        off = first["char_start"] + max(s0 - first["start"], 0)
        labels = {"is_forward_looking": "yes", "direction": p["direction"], "comparison": p["comparison"], "magnitude_source": p["magnitude"]["source"],
                  "target_period_kind": p["target_period_kind"], "target_period": p["target_period"]}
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
            "extractor": {**ctx.provenance, "input_sha256": sha(user)},
        }
        errs = schema.errors(rec)
        if errs:
            rejected.append({"reason": "schema: " + "; ".join(errs), "proposition": p})
            n_by_sent[first["sent_id"]] -= 1
            continue
        records.append(rec)
    return records, rejected


def process(ctx: Ctx, accession: str) -> dict:
    cfg, meta = ctx.cfg, ctx.meta[accession]
    doc = ctx.load_doc(accession)
    t_start = time.time()
    out = {"accession": accession, "meta": meta, "run_id": cfg["run_id"], "config_sha256": ctx.cfg_sha, "code_commit": ctx.code_commit,
           "prompt_sha256": ctx.provenance["prompt_sha256"], "examples_sha256": ctx.examples_sha, "model": cfg["model"]["id"],
           "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "chunks": [], "records": [], "rejected": [], "status": "ok"}
    windows = chunks(doc["text"], cfg["input"]["chunk_chars"], cfg["input"]["overlap_chars"])
    n_by_sent, seen = Counter(), set()
    ctx_one = Ctx(**{**ctx.__dict__, "meta": meta})
    for i, (a, b) in enumerate(windows, 1):
        user = user_message(meta, doc["text"][a:b], i, len(windows))
        attempts, last = [], None
        for k in range(cfg["runner"]["max_attempts"]):
            res = ctx.runner(user)
            usage = {x: res.get(x) for x in ("total_cost_usd", "usage", "duration_ms", "num_turns", "session_id")}
            used = list((res.get("modelUsage") or {}).keys())
            if res.get("is_error") or "structured_output" not in res:
                attempts.append({"error": res.get("error") or res.get("result") or "no structured_output", **usage})
                continue
            if used and cfg["model"]["id"] not in used:
                attempts.append({"error": f"model mismatch: {used}", **usage})
                continue
            props = (res["structured_output"] or {}).get("propositions") or []
            recs, rej = ground(ctx_one, props, doc, a, b, user, Counter(n_by_sent), set(seen))
            attempts.append({"n_returned": len(props), "n_grounded": len(recs), "n_rejected": len(rej), "models": used, **usage})
            last = (props, recs, rej, user)
            if props and not recs:
                continue  # nothing grounded: retry
            break
        out["chunks"].append({"start": a, "end": b, "attempts": attempts})
        if last is None:
            out["status"] = "failed"
            continue
        props, _, _, user = last
        recs, rej = ground(ctx_one, props, doc, a, b, user, n_by_sent, seen)
        out["records"] += recs
        out["rejected"] += rej
    out["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    out["seconds"] = round(time.time() - t_start, 1)
    out["cost_usd"] = round(sum((x.get("total_cost_usd") or 0) for c in out["chunks"] for x in c["attempts"]), 6)
    return out


# ---------------------------------------------------------------- commands

def shard_list(cfg: dict, k: int) -> list[str]:
    s = json.loads((ROOT / cfg["shards"]["file"]).read_text())
    return s["shards"][str(k)]


def out_dir(cfg: dict, k: int, pilot: bool) -> Path:
    return ROOT / cfg["out_dir"] / (cfg["run_id"] + ("-pilot" if pilot else "")) / f"shard_{k}"


def git_commit() -> str:
    r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT)
    return r.stdout.strip()


def make_ctx(cfg: dict, cfg_sha: str, out: Path, runner=None, meta=None, doc_loader=None, system=None) -> Ctx:
    if system is None:
        system, ex_sha = build_system_prompt(cfg)
    else:
        system, ex_sha = system, sha(system)
    prov = {"name": "doc_llm_fewshot", "version": cfg["run_id"], "model_id": cfg["model"]["id"], "model_revision": None,
            "provider": "anthropic (claude-cli, " + cfg["runner"]["kind"] + ")", "parameters": {"effort": cfg["model"]["effort"],
            "chunk_chars": cfg["input"]["chunk_chars"], "overlap_chars": cfg["input"]["overlap_chars"], "config_sha256": cfg_sha},
            "prompt_sha256": sha(system), "examples_id": Path(cfg["examples"]["file"]).stem, "examples_sha256": ex_sha,
            "schema_sha256": schema.schema_sha256()}
    return Ctx(cfg=cfg, cfg_sha=cfg_sha, system=system, examples_sha=ex_sha, runner=runner or claude_cli_runner(cfg, system),
               meta=meta or filing_meta(cfg), load_doc=doc_loader or (lambda a: load_doc(cfg, a)), out=out, code_commit=git_commit(), provenance=prov)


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


def cmd_run(cfg: dict, cfg_sha: str, k: int, limit: int | None, pilot: bool, ctx: Ctx | None = None) -> int:
    if not pilot and (cfg["status"] != "frozen" or cfg["examples"]["status"] != "frozen"):
        sys.exit("config or examples are still `draft`: only `run --pilot` is allowed (docs/extraction/shard_runbook.md)")
    out = out_dir(cfg, k, pilot)
    out.mkdir(parents=True, exist_ok=True)
    ctx = ctx or make_ctx(cfg, cfg_sha, out)
    todo = []
    for a in shard_list(cfg, k):
        p = out / f"{a}.json"
        if p.exists():
            prev = json.loads(p.read_text())
            if prev["config_sha256"] != cfg_sha or prev["prompt_sha256"] != ctx.provenance["prompt_sha256"]:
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
        return (f"{a} {m['ticker']:<5} {m['form']:<4} {res['status']:<6} chunks={len(res['chunks'])} records={len(res['records'])} "
                f"rejected={len(res['rejected'])} {res['seconds']}s ${res['cost_usd']}")

    with cf.ThreadPoolExecutor(max_workers=ctx.cfg["runner"]["workers"]) as pool:
        for i, line in enumerate(pool.map(one, todo), 1):
            print(f"[{i}/{len(todo)}] {line}", flush=True)
    return 0


def shard_summary(cfg: dict, k: int, pilot: bool) -> dict:
    out = out_dir(cfg, k, pilot)
    files = {p.stem: json.loads(p.read_text()) for p in sorted(out.glob("*.json"))} if out.exists() else {}
    assigned = shard_list(cfg, k)
    st = Counter(v["status"] for v in files.values())
    return {"shard": k, "assigned": len(assigned), "done_ok": st["ok"], "failed": st["failed"], "pending": len([a for a in assigned if a not in files]),
            "records": sum(len(v["records"]) for v in files.values()), "rejected": sum(len(v["rejected"]) for v in files.values()),
            "cost_usd": round(sum(v["cost_usd"] for v in files.values()), 2), "files": files, "out": out}


def cmd_status(cfg: dict, k: int, pilot: bool) -> int:
    s = shard_summary(cfg, k, pilot)
    print(json.dumps({x: s[x] for x in s if x not in ("files", "out")}, indent=1))
    return 0


def cmd_pack(cfg: dict, cfg_sha: str, k: int, pilot: bool) -> int:
    s = shard_summary(cfg, k, pilot)
    files = s["files"]
    if not pilot and (s["pending"] or s["failed"]):
        sys.exit(f"shard {k}: {s['pending']} pending and {s['failed']} failed filings; rerun `run --shard {k}` first")
    for key in ("config_sha256", "prompt_sha256", "examples_sha256", "model"):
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
           "prompt_sha256": v0.get("prompt_sha256"), "examples_sha256": v0.get("examples_sha256"), "model": cfg["model"]["id"],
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
    a = ap.parse_args(argv)
    cfg, cfg_sha = load_config(Path(a.config))
    if getattr(a, "shard", None) is not None and not 1 <= a.shard <= cfg["shards"]["n"]:
        sys.exit(f"--shard must be 1..{cfg['shards']['n']}")
    if a.cmd == "shards":
        return cmd_shards(cfg, a.force)
    if a.cmd == "preflight":
        return cmd_preflight(cfg, a.allow_user_claude_md, not a.no_call)
    if a.cmd == "run":
        return cmd_run(cfg, cfg_sha, a.shard, a.limit, a.pilot)
    if a.cmd == "status":
        return cmd_status(cfg, a.shard, a.pilot)
    if a.cmd == "pack":
        return cmd_pack(cfg, cfg_sha, a.shard, a.pilot)
    return cmd_upload(cfg, a.shard)


if __name__ == "__main__":
    sys.exit(main())
