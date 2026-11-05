"""LLM classification of withdrawal candidates (plan task M3-01.5; ADR-0022; team decision of 2026-11-04).

Reads the candidate sentences of `withdrawal_scan` and asks a frozen model, through the extract runner (`claude -p`, empty cwd, JSON schema,
usage-limit waits; `src/extract/run.py`), whether each states a withdrawal of guidance already issued. An answer is accepted only if its
`evidence` quote occurs in the text the model was given. One JSON per candidate (resumable), then `results.csv` and `summary.json`.
This decides nothing on its own: a teammate who did not write the phrase list checks a blind sample (ADR-0022 item 7) before any
result reaches the resolver.

    uv run --project src/resolve python -m src.resolve.withdrawal_classify preflight
    uv run --project src/resolve python -m src.resolve.withdrawal_classify run [--limit N]
    uv run --project src/resolve python -m src.resolve.withdrawal_classify status
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import pandas as pd
import yaml

from src.extract.run import LimitGate, call_model, claude_cli_runner

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "src/resolve/config/withdrawal_classify_v1.yaml"
LABELS = ("yes", "no", "unsure")
NULL_STR = {"type": ["string", "null"]}
OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["is_withdrawal", "period_scope", "metric_scope", "evidence", "reason"],
    "properties": {
        "is_withdrawal": {"type": "string", "enum": list(LABELS)},
        "period_scope": NULL_STR,
        "metric_scope": NULL_STR,
        "evidence": {"type": "string"},
        "reason": {"type": "string"},
    },
}
NORM = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', " ": " ", "–": "-", "—": "-"})


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_config(path: Path = CONFIG) -> tuple[dict, str]:
    raw = path.read_bytes()
    return yaml.safe_load(raw), sha256_bytes(raw)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").translate(NORM)).strip().lower()


def load_candidates(candidates_dir: Path) -> pd.DataFrame:
    """`candidates.csv` with the ids of `checker_sheet.csv` (row order; both files must list the same sentences in the same order)."""
    cand = pd.read_csv(candidates_dir / "candidates.csv", dtype=str, keep_default_na=False)
    sheet = pd.read_csv(candidates_dir / "checker_sheet.csv", dtype=str, keep_default_na=False)
    if len(cand) != len(sheet) or (cand["accession"].values != sheet["accession"].values).any() or (cand["text"].values != sheet["text"].values).any():
        raise SystemExit("STOP: candidates.csv and checker_sheet.csv do not list the same sentences in the same order")
    cand.insert(0, "candidate_id", sheet["candidate_id"].values)
    return cand


def add_context(cand: pd.DataFrame, sentences: pd.DataFrame, k: int) -> pd.DataFrame:
    """Up to k sentences before and after each candidate: same accession and source document, ordered by char_start."""
    cand = cand.copy()
    sent = sentences[sentences["accession"].isin(set(cand["accession"]))].copy()
    sent = sent.sort_values(["accession", "source_doc", "char_start", "sent_id"], kind="mergesort")
    before, after = {}, {}
    for (acc, doc), g in sent.groupby(["accession", "source_doc"], sort=False):
        ids, texts = list(g["sent_id"]), list(g["text"])
        pos = {sid: i for i, sid in enumerate(ids)}
        for sid in set(cand["sent_id"]) & set(pos):
            i = pos[sid]
            before[sid] = " ".join(texts[max(0, i - k):i])
            after[sid] = " ".join(texts[i + 1:i + 1 + k])
    cand["context_before"] = cand["sent_id"].map(before).fillna("")
    cand["context_after"] = cand["sent_id"].map(after).fillna("")
    return cand


def user_message(row: pd.Series) -> str:
    return (f"Company: {row['ticker'] or row['cik']} (CIK {row['cik']})\nFiling: {row['form']}, accepted {row['t0_date']}, section "
            f"{row['section']}\n\nCONTEXT BEFORE:\n<<<\n{row['context_before']}\n>>>\n\nSENTENCE:\n<<<\n{row['text']}\n>>>\n\n"
            f"CONTEXT AFTER:\n<<<\n{row['context_after']}\n>>>\n")


def grounded(answer: dict, row: pd.Series) -> bool:
    ev = norm(answer.get("evidence", ""))
    hay = norm(" ".join([row["context_before"], row["text"], row["context_after"]]))
    return answer.get("is_withdrawal") in LABELS and bool(ev) and ev in hay


def classify_one(row: pd.Series, runner: Callable[[str], dict], cfg: dict, gate: LimitGate | None) -> dict:
    user = user_message(row)
    ans, log = call_model(runner, user, cfg["model"]["id"], int(cfg["runner"]["max_attempts"]),
                          accept=lambda o: grounded(o, row), gate=gate)
    ok = ans is not None and grounded(ans, row)
    cost = sum((a.get("total_cost_usd") or 0) for a in log if isinstance(a, dict))
    return {"candidate_id": row["candidate_id"], "status": "ok" if ok else "failed", "answer": ans if ok else None,
            "last_answer": None if ok else ans, "attempts": log, "cost_usd": round(cost, 6), "user_sha256": sha256_bytes(user.encode())}


def out_dir(cfg: dict) -> Path:
    return ROOT / cfg["out_dir"] / cfg["run_id"]


def cmd_run(cfg: dict, cfg_sha: str, limit: int | None = None, runner=None, sentences: pd.DataFrame | None = None,
            gate: LimitGate | None = None, log=print) -> dict:
    prompt_path = ROOT / cfg["prompt"]
    system = prompt_path.read_text()
    provenance = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"], "config_sha256": cfg_sha,
                  "prompt_sha256": sha256_bytes(system.encode())}
    cand = load_candidates(ROOT / cfg["candidates_dir"])
    if sentences is None:
        sentences = pd.read_parquet(ROOT / cfg["processed_dir"] / "sentences.parquet",
                                    columns=["sent_id", "accession", "source_doc", "char_start", "text"])
    cand = add_context(cand, sentences, int(cfg["context_sentences"]))
    out = out_dir(cfg)
    out.mkdir(parents=True, exist_ok=True)
    if runner is None:
        runner = claude_cli_runner(cfg, system, out_schema=OUTPUT_SCHEMA)
        gate = LimitGate(cfg, probe=lambda: runner_probe(cfg), log_path=out / "limit_events.jsonl")
    todo = []
    for _, row in cand.iterrows():
        p = out / f"{row['candidate_id']}.json"
        if p.exists():
            prev = json.loads(p.read_text())
            if prev.get("status") == "ok" and prev.get("provenance") == provenance:
                continue
        todo.append(row)
    if limit is not None:
        todo = todo[:limit]
    log(f"{len(cand)} candidates, {len(todo)} to classify ({cfg['run_id']}, {cfg['model']['id']})")
    for i, row in enumerate(todo, 1):
        rec = classify_one(row, runner, cfg, gate)
        rec.update({"provenance": provenance, "at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
        (out / f"{row['candidate_id']}.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
        if i % 10 == 0 or i == len(todo):
            log(f"  {i}/{len(todo)} classified")
    return write_results(cfg, cand, provenance)


def write_results(cfg: dict, cand: pd.DataFrame, provenance: dict) -> dict:
    out = out_dir(cfg)
    rows, n_status, n_label, cost = [], {"ok": 0, "failed": 0, "pending": 0}, {k: 0 for k in LABELS}, 0.0
    for _, row in cand.iterrows():
        p = out / f"{row['candidate_id']}.json"
        rec = json.loads(p.read_text()) if p.exists() else {"status": "pending"}
        if rec.get("status") == "ok" and rec.get("provenance") != provenance:
            rec = {"status": "pending"}                     # made under another model, prompt or config: not counted
        n_status[rec["status"]] += 1
        cost += rec.get("cost_usd") or 0
        a = rec.get("answer") or {}
        if rec["status"] == "ok":
            n_label[a["is_withdrawal"]] += 1
        rows.append({"candidate_id": row["candidate_id"], "cik": row["cik"], "ticker": row["ticker"], "accession": row["accession"],
                     "form": row["form"], "t0_date": row["t0_date"], "status": rec["status"], "is_withdrawal": a.get("is_withdrawal", ""),
                     "period_scope": a.get("period_scope") or "", "metric_scope": a.get("metric_scope") or "",
                     "evidence": a.get("evidence", ""), "reason": a.get("reason", "")})
    pd.DataFrame(rows).to_csv(out / "results.csv", index=False, lineterminator="\n")
    summary = {**provenance, "candidates": len(cand), "status": n_status, "labels": n_label, "cost_usd": round(cost, 4)}
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    return summary


def runner_probe(cfg: dict) -> dict:
    return claude_cli_runner(cfg, "Answer with the JSON the schema asks for.", out_schema=OUTPUT_SCHEMA)(
        "SENTENCE:\n<<<\nRevenue grew.\n>>>\nAnswer no; evidence: Revenue grew.")


def cmd_preflight(cfg: dict, call: bool = True) -> int:
    probs = []
    if not shutil.which("claude"):
        probs.append("`claude` (Claude Code CLI) is not on PATH")
    if (Path.home() / ".claude/CLAUDE.md").exists():
        probs.append("~/.claude/CLAUDE.md exists: it would be added to every call. Rename it while the run is going.")
    for p in (ROOT / cfg["candidates_dir"] / "candidates.csv", ROOT / cfg["candidates_dir"] / "checker_sheet.csv",
              ROOT / cfg["processed_dir"] / "sentences.parquet"):
        if not p.exists():
            probs.append(f"missing input {p}")
    if probs:
        print("preflight FAILED:", *probs, sep="\n  ")
        return 1
    v = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    if call:
        res = runner_probe(cfg)
        used = list((res.get("modelUsage") or {}).keys())
        if res.get("is_error") or cfg["model"]["id"] not in used:
            print(f"preflight FAILED: test call did not run on {cfg['model']['id']}: {res.get('error') or used}")
            return 1
    print(f"preflight ok: claude {v}, model {cfg['model']['id']}, inputs present, config status {cfg['status']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", type=Path, default=CONFIG)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight")
    r = sub.add_parser("run")
    r.add_argument("--limit", type=int, help="classify at most N candidates (a pilot)")
    sub.add_parser("status")
    a = ap.parse_args(argv)
    cfg, cfg_sha = load_config(a.config)
    if a.cmd == "preflight":
        return cmd_preflight(cfg)
    if a.cmd == "run":
        print(json.dumps(cmd_run(cfg, cfg_sha, a.limit), indent=1))
        return 0
    system = (ROOT / cfg["prompt"]).read_text()
    prov = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"], "config_sha256": cfg_sha,
            "prompt_sha256": sha256_bytes(system.encode())}
    cand = load_candidates(ROOT / cfg["candidates_dir"])
    print(json.dumps(write_results(cfg, cand, prov), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
