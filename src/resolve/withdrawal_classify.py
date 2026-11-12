"""Withdrawal classifier (plan task M3-01.5, ADR-0022). Calls an LLM; writes only local files.

Reads the candidates of `withdrawal_scan.py` and asks the frozen extraction model (`claude -p`, the teammate's own Claude Code login, as
the extraction runs do) whether each candidate sentence withdraws guidance the company had already issued, and with which metric and
period scope (prompt `prompts/withdrawal_classify_v1.md`, config `config/withdrawal_classify_v1.yaml`). Each call sees the candidate
sentence marked inside `context_sentences` sentences of the same document before and after it.

An answer is used only if it is valid against the output schema and its `evidence_quote` occurs in the text it was given (whitespace
and quote marks normalised); a `yes` whose quote is not found is retried, then recorded as `ungrounded` and not used. Every answer
records the model, the effort, and the sha256 of the config, the prompt and the output schema.

Outputs (in --out-dir, gitignored under ingest_outputs/):
  answers.jsonl   one line per candidate (appended as calls finish; a rerun skips candidates already answered, so a run stopped by a
                  usage limit is resumed by running it again)
  summary.json    counts by answer, scope and year; the input, config, prompt and schema sha256

    uv run --project src/resolve python -m src.resolve.withdrawal_classify \\
        --candidates ingest_outputs/withdrawal_scan/proc_20261104_r1/candidates.csv \\
        --processed-dir ingest_outputs/resolve_cache/proc_20261104_r1 --out-dir ingest_outputs/withdrawal_cls/withdrawal_cls_v1
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Callable

import pandas as pd
import pyarrow.parquet as pq
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "src/resolve/config/withdrawal_classify_v1.yaml"
METRICS = ["all", "revenue", "gross_margin", "capex", "eps", "net_income", "operating_income", "other"]
PERIOD_RE = r"^FY\d{4}(Q[1-4])?$"
OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["is_withdrawal", "metric_scope", "period_scope", "periods", "evidence_quote", "reason"],
    "properties": {
        "is_withdrawal": {"type": "string", "enum": ["yes", "no", "unsure"]},
        "metric_scope": {"type": "array", "items": {"type": "string", "enum": METRICS}},
        "period_scope": {"type": "string", "enum": ["all_open", "periods", "none"]},
        "periods": {"type": "array", "items": {"type": "string", "pattern": PERIOD_RE}},
        "evidence_quote": {"type": "string"},
        "reason": {"type": "string"},
    },
}
LIMIT_RE = re.compile(r"usage limit|rate limit|limit reached|hit your limit|session limit|weekly limit|5-hour limit|out of extra usage|"
                      r"limit will reset", re.I)
CTX_COLS = ["sent_id", "accession", "source_doc", "char_start", "text"]


class UsageLimit(Exception):
    """The Claude plan's usage window is used up: stop; rerunning later resumes where this stopped."""


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(Path(p).read_bytes())


def load_config(path: Path = DEFAULT_CONFIG) -> tuple[dict, dict]:
    """(config, provenance): provenance holds the run id, model, effort and the sha256 of the config, prompt and output schema."""
    cfg = yaml.safe_load(Path(path).read_text())
    prompt = (ROOT / cfg["prompt"]).read_text()
    prov = {"run_id": cfg["run_id"], "model": cfg["model"]["id"], "effort": cfg["model"]["effort"],
            "config_sha256": sha256_file(path), "prompt_sha256": sha256_bytes(prompt.encode()),
            "schema_sha256": sha256_bytes(json.dumps(OUTPUT_SCHEMA, sort_keys=True).encode())}
    cfg["_system"] = prompt
    return cfg, prov


def norm(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def contexts(cand: pd.DataFrame, sentences: pd.DataFrame, k: int) -> dict[str, str]:
    """candidate_id -> the text shown to the model: up to k sentences of the same document before and after, the candidate marked."""
    out = {}
    sents = sentences.sort_values(["accession", "source_doc", "char_start", "sent_id"], kind="mergesort")
    groups = {key: g.reset_index(drop=True) for key, g in sents.groupby(["accession", "source_doc"], sort=False)}
    for r in cand.itertuples():
        g = groups.get((r.accession, r.source_doc))
        idx = g.index[g["sent_id"] == r.sent_id] if g is not None else []
        if len(idx) == 0:
            out[r.candidate_id] = f">>> {r.text} <<<"
            continue
        i = int(idx[0])
        parts = [(f">>> {t} <<<" if j == i else t) for j, t in enumerate(g["text"]) if i - k <= j <= i + k]
        out[r.candidate_id] = "\n".join(parts)
    return out


def user_message(meta: dict, text: str) -> str:
    return (f"Company {meta['ticker']} (CIK {meta['cik']}), form {meta['form']}, filing date {meta['t0_date']}, the filing reports "
            f"{meta['filing_reports']}, fiscal year ends in month {meta['fye_month']}. The candidate sentence is marked >>> <<<.\n"
            f"Text:\n<<<\n{text}\n>>>\n")


def valid(ans: dict) -> str | None:
    """None if the answer fits the schema and is consistent, else why not."""
    if not isinstance(ans, dict) or set(ans) != set(OUTPUT_SCHEMA["required"]):
        return "keys"
    if ans["is_withdrawal"] not in ("yes", "no", "unsure") or ans["period_scope"] not in ("all_open", "periods", "none"):
        return "enum"
    if not isinstance(ans["metric_scope"], list) or any(m not in METRICS for m in ans["metric_scope"]):
        return "metric_scope"
    if not isinstance(ans["periods"], list) or any(not re.match(PERIOD_RE, str(p)) for p in ans["periods"]):
        return "periods"
    if ans["is_withdrawal"] == "yes":
        if not ans["metric_scope"] or ("all" in ans["metric_scope"] and len(ans["metric_scope"]) > 1):
            return "metric_scope for yes"
        if ans["period_scope"] == "none" or (ans["period_scope"] == "periods") != bool(ans["periods"]):
            return "period_scope for yes"
    return None


def claude_cli_runner(cfg: dict) -> Callable[[str], dict]:
    """The extraction runner's call (src/extract/run.py): `claude -p` in an empty directory, so no project CLAUDE.md is loaded."""
    def call(user: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="claimledger-withdrawal-") as tmp:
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
            res["is_error"] = True
            res.setdefault("error", raw[-1500:])
        return res
    return call


def answer_of(res: dict) -> dict | None:
    """The structured answer of a `claude -p --output-format json` result, or None."""
    if res.get("is_error"):
        return None
    for key in ("structured_output",):
        v = res.get(key)
        if isinstance(v, dict):
            return v
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                continue
    return None


def classify_one(call: Callable[[str], dict], user: str, text: str, attempts: int, model: str) -> dict:
    """{'status': 'ok' | 'ungrounded' | 'invalid' | 'error', 'answer', 'grounded', 'attempts', 'model_used', 'error'}."""
    last = {"status": "error", "answer": None, "grounded": False, "error": None}
    for n in range(1, attempts + 1):
        res = call(user)
        ans = answer_of(res)
        used = sorted((res.get("modelUsage") or {}).keys())
        model_used = ",".join(used) or None
        if used and model not in used:
            last = {"status": "error", "answer": None, "grounded": False, "error": f"model mismatch: {used}"}
            continue
        if ans is None:
            last = {"status": "error", "answer": None, "grounded": False, "error": str(res.get("error", ""))[-300:]}
            continue
        why = valid(ans)
        if why:
            last = {"status": "invalid", "answer": ans, "grounded": False, "error": why}
            continue
        grounded = bool(ans["evidence_quote"].strip()) and norm(ans["evidence_quote"]) in norm(text)
        last = {"status": "ok" if grounded else "ungrounded", "answer": ans, "grounded": grounded, "error": None}
        if grounded or ans["is_withdrawal"] != "yes":
            return {**last, "attempts": n, "model_used": model_used}
    return {**last, "attempts": attempts, "model_used": None}


def meta_tables(processed_dir: Path, accessions: set[str]) -> dict[str, dict]:
    f = pq.read_table(processed_dir / "filings.parquet", columns=["accession", "cik", "form", "t0_date", "fiscal_year", "fiscal_quarter"],
                      filters=[("accession", "in", sorted(accessions))]).to_pandas()
    d = pq.read_table(processed_dir / "dim_company.parquet", columns=["cik", "ticker_2015", "fye_month"]).to_pandas().set_index("cik")
    out = {}
    for r in f.drop_duplicates("accession").itertuples():
        fy = "" if pd.isna(r.fiscal_year) else f"FY{int(r.fiscal_year)}"
        q = f"Q{int(r.fiscal_quarter)}" if fy and r.form != "10-K" and not pd.isna(r.fiscal_quarter) else ""
        fye = d["fye_month"].get(r.cik)
        out[r.accession] = {"cik": r.cik, "ticker": d["ticker_2015"].get(r.cik, ""), "form": r.form,
                            "t0_date": pd.Timestamp(r.t0_date).date().isoformat(), "filing_reports": (fy + q) or "unknown",
                            "fye_month": "unknown" if fye is None or pd.isna(fye) else int(fye)}
    return out


def run(candidates: Path, processed_dir: Path, out_dir: Path, config: Path = DEFAULT_CONFIG, call: Callable[[str], dict] | None = None,
        limit: int | None = None, log=print) -> dict:
    cfg, prov = load_config(config)
    cand = pd.read_csv(candidates, dtype=str, keep_default_na=False)
    for col in ("candidate_id", "sent_id", "cik", "accession", "source_doc", "t0_date", "text"):
        if col not in cand:
            raise SystemExit(f"STOP: {candidates} has no column {col!r} (make it with withdrawal_scan.py)")
    cand["char_start"] = pd.to_numeric(cand.get("char_start"), errors="coerce")
    acc = set(cand["accession"])
    sents = pq.read_table(processed_dir / "sentences.parquet", columns=CTX_COLS, filters=[("accession", "in", sorted(acc))]).to_pandas()
    ctx = contexts(cand, sents, int(cfg["context_sentences"]))
    meta = meta_tables(processed_dir, acc)
    out_dir.mkdir(parents=True, exist_ok=True)
    ans_p = out_dir / "answers.jsonl"
    done = set()
    if ans_p.is_file():
        for line in ans_p.read_text().splitlines():
            a = json.loads(line)
            if a["run_id"] != prov["run_id"] or a["prompt_sha256"] != prov["prompt_sha256"] or a["config_sha256"] != prov["config_sha256"]:
                raise SystemExit(f"STOP: {ans_p} holds answers of another config or prompt; use a new --out-dir")
            done.add(a["candidate_id"])
    call = call or claude_cli_runner(cfg)
    todo = [r for r in cand.itertuples() if r.candidate_id not in done][: limit if limit else None]
    log(f"{len(cand)} candidates, {len(done)} answered before, {len(todo)} to classify")
    with open(ans_p, "a") as fh:
        for i, r in enumerate(todo, 1):
            m = meta.get(r.accession) or {"cik": r.cik, "ticker": r.ticker if hasattr(r, "ticker") else "", "form": r.form,
                                          "t0_date": r.t0_date, "filing_reports": "unknown", "fye_month": "unknown"}
            text = ctx[r.candidate_id]
            user = user_message(m, text)
            t = time.time()
            res = classify_one(call, user, text, int(cfg["runner"]["max_attempts"]), cfg["model"]["id"])
            row = {"candidate_id": r.candidate_id, "sent_id": r.sent_id, "cik": r.cik, "accession": r.accession, "t0_date": r.t0_date,
                   **res, "user_sha256": sha256_bytes(user.encode()), **prov, "seconds": round(time.time() - t, 1)}
            fh.write(json.dumps(row, sort_keys=True) + "\n")
            fh.flush()
            a = res["answer"] or {}
            log(f"[{i}/{len(todo)}] {r.candidate_id} {res['status']} {a.get('is_withdrawal')} {a.get('metric_scope')} {a.get('period_scope')}")
    s = summarize(ans_p, prov, candidates)
    (out_dir / "summary.json").write_text(json.dumps(s, indent=1, sort_keys=True) + "\n")
    return s


def load_answers(path: Path) -> pd.DataFrame:
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    return pd.DataFrame(rows)


def summarize(ans_p: Path, prov: dict, candidates: Path) -> dict:
    a = load_answers(ans_p)
    ok = a[a["status"] == "ok"]
    iw = ok["answer"].map(lambda x: x["is_withdrawal"])
    yes = ok[iw == "yes"]
    return {**prov, "candidates_sha256": sha256_file(candidates), "answers": int(len(a)),
            "by_status": dict(Counter(a["status"])), "ok_by_answer": dict(Counter(iw)),
            "yes_by_metric_scope": dict(Counter(",".join(x["metric_scope"]) for x in yes["answer"])),
            "yes_by_period_scope": dict(Counter(x["period_scope"] for x in yes["answer"])),
            "yes_by_year": dict(Counter(str(t)[:4] for t in yes["t0_date"])),
            "yes_companies": int(yes["cik"].nunique()) if len(yes) else 0,
            "ungrounded_yes": int(((a["status"] == "ungrounded")).sum())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--candidates", type=Path, required=True, help="candidates.csv of withdrawal_scan.py")
    ap.add_argument("--processed-dir", type=Path, required=True, help="the processed run the scan read (sentences, filings, dim_company)")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--limit", type=int, default=None, help="classify at most this many (a smoke run)")
    a = ap.parse_args(argv)
    try:
        s = run(a.candidates, a.processed_dir, a.out_dir, a.config, limit=a.limit, log=lambda m: print(m, file=sys.stderr))
    except UsageLimit as e:
        print(f"STOPPED: usage limit ({str(e)[-200:]}). Answers so far are kept; run the same command again later to resume.", file=sys.stderr)
        return 3
    print(json.dumps(s, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
