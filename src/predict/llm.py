"""LLM outcome baseline (M2-09.3; protocol docs/experiments/ms2-outcome-baseline.md section 5; ADR-0013).

    uv run --project src/predict python -m src.predict.llm smoke --resolved <resolved_v0.parquet> --processed-dir <dir> \
        --model gpt-oss-20b --backend ollama --base-url http://localhost:11434 --out-dir <dir> [--execute]
    uv run --project src/predict python -m src.predict.llm report --out-dir <dir> --model gpt-oss-20b

Builds the prompt for a claim from information public at its t0 only: the structured claim, the company's quarterly revenue
known at t0 (`src.process.xbrl.as_of`) and its earlier claims whose outcome was public before t0. gpt-oss is asked in the
harmony format (`Reasoning: medium`, `Current date` = t0, no tools) for a JSON answer {"predicted_value", "p_fulfilled"}.
Every request and response is cached. `smoke` reads development rows only (t0 before 2025-01-01, filter applied by the
reader), picks at most 20 claims and is a dry run unless `--execute`. `report` checks format and units only; it never
reads or compares realized values of the claims it asked about. Scoring on the held-out test is M4-02 and is not here.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import yaml

from . import data

CONFIG = Path(__file__).resolve().parent / "config" / "llm.yaml"

# What the prompt may contain about the claim itself (never verdict, realized, resolved_at or fact accessions).
CLAIM_INPUT_COLS = ["proposition_id", "cik", "doc_type", "t0_date", "target_label", "period_type", "period_start", "period_end",
                    "quantity", "comparison_type", "unit", "op", "guided_low", "guided_high", "tolerance", "conditionality"]
READ_COLS = sorted(set(data.COLUMNS) | set(CLAIM_INPUT_COLS))
DATE_COLS = ("t0_date", "resolved_at", "period_start", "period_end")

QUANTITY_TEXT = {
    "level": ("revenue for the target period", "US dollars"),
    "yoy_pct": ("year-over-year revenue growth for the target period", "percent (5 means 5%)"),
    "yoy_usd": ("year-over-year revenue change for the target period", "US dollars"),
    "qoq_pct": ("quarter-over-quarter revenue growth for the target period", "percent (5 means 5%)"),
}

DEVELOPER = """You forecast whether a company's revenue guidance will be met.
Use only the information in the user message; it is everything that was public on {t0}. Treat {t0} as today and do not use any knowledge of later events.
Answer with one JSON object and nothing else:
{{"predicted_value": <number>, "p_fulfilled": <number from 0 to 1>}}
- predicted_value: your forecast of the realized {qdesc}, in {qunit}.
- p_fulfilled: your probability that the guidance is met. The guidance is met if {rule}."""

USER = """Information public on {t0}:
{payload}

Give the JSON answer."""

SYSTEM = """You are ChatGPT, a large language model trained by OpenAI.
Knowledge cutoff: {cutoff}
Current date: {current_date}

Reasoning: {reasoning}

# Valid channels: analysis, commentary, final. Channel must be included for every message."""


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def prompt_hash(cfg: dict) -> str:
    """Hash of everything that shapes a response: templates, history sizes, decoding and seed."""
    return sha256_text(json.dumps({"v": cfg["prompt_version"], "system": SYSTEM, "developer": DEVELOPER, "user": USER,
                                   "history": cfg["history"], "decoding": cfg["decoding"], "seed": cfg["seed"]},
                                  sort_keys=True))[:16]


# ---------- data (development only) ----------

def read_dev_rows(path: str | Path) -> pd.DataFrame:
    """Resolver v0 rows with t0 before 2025-01-01; the filter is applied while reading, so no held-out row is loaded."""
    df = pq.read_table(path, columns=READ_COLS, filters=[("t0_date", "<", data.DEV_END)]).to_pandas()
    for c in DATE_COLS:
        df[c] = pd.to_datetime(df[c])
    if len(df) and not (df["t0_date"] < pd.Timestamp(data.DEV_END)).all():
        raise AssertionError("a held-out row was read")
    return df


def dev_claims(rows: pd.DataFrame) -> pd.DataFrame:
    claims, _ = data.build_claims(rows[data.COLUMNS].copy())
    extra = rows[CLAIM_INPUT_COLS].drop_duplicates("proposition_id")
    keep = [c for c in CLAIM_INPUT_COLS if c not in claims.columns or c == "proposition_id"]
    return claims.merge(extra[keep], on="proposition_id", how="left")


def select_smoke(claims: pd.DataFrame, n: int, seed: int) -> pd.DataFrame:
    key = claims["proposition_id"].map(lambda p: sha256_text(f"{seed}:{p}"))
    return claims.assign(_k=key).sort_values("_k").head(n).drop(columns="_k").reset_index(drop=True)


def _num(x):
    if x is None or (isinstance(x, float) and math.isnan(x)) or pd.isna(x):
        return None
    return float(x)


def _day(x) -> str | None:
    return None if x is None or pd.isna(x) else pd.Timestamp(x).date().isoformat()


def earlier_claims(rows: pd.DataFrame, cik: str, t0: pd.Timestamp, k: int) -> list[dict]:
    """The company's claims whose outcome was public strictly before t0 (first issue of each), most recent k."""
    s = rows[(rows["cik"] == cik) & rows["verdict"].isin(data.SCORED) & (rows["resolved_at"] < t0)]
    s = s.sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort").drop_duplicates(data.CLAIM_KEY, keep="first")
    s = s.sort_values("resolved_at", kind="mergesort").tail(k)
    return [{"target_period": r.target_label, "quantity": r.quantity, "op": r.op, "guided_low": _num(r.guided_low),
             "guided_high": _num(r.guided_high), "issued_on": _day(r.t0_date), "result_public_on": _day(r.resolved_at),
             "realized": _num(r.realized), "met": r.verdict == "fulfilled"} for r in s.itertuples()]


def revenue_history(fin: pd.DataFrame, cik: str, t0: pd.Timestamp, k: int) -> list[dict]:
    """Quarterly revenue first reported on or before t0 (src.process.xbrl.as_of), most recent k quarters."""
    from src.process import xbrl
    g = xbrl.as_of(fin, cik, t0.date(), ("Q",)).tail(k)
    out = []
    for r in g.itertuples():
        yoy = _num(getattr(r, "revenue_yoy", None))
        out.append({"fiscal_year": int(r.fiscal_year) if not pd.isna(r.fiscal_year) else None,
                    "fiscal_quarter": int(r.fiscal_quarter) if not pd.isna(r.fiscal_quarter) else None,
                    "period_start": _day(r.period_start), "period_end": _day(r.period_end),
                    "revenue_usd": _num(r.revenue_first_reported), "yoy_growth_pct": None if yoy is None else round(yoy * 100, 3),
                    "public_on": _day(r.known_date_revenue)})
    return out


def fmt_value(x, quantity: str) -> str:
    if quantity in ("level", "yoy_usd"):
        return f"{x:,.0f} US dollars"
    return f"{x:g} percent"


def rule_text(op: str, low, high, tol, quantity: str) -> str:
    f = lambda x: fmt_value(x, quantity)
    if op == "between":
        return f"the realized value is at least the low end of the range, {f(low)} (the range is {f(low)} to {f(high)})"
    if op == "=":
        return f"the realized value is at least {f(low)} minus a tolerance of {f(tol or 0)}"
    if op == ">=":
        return f"the realized value is at least {f(low)}"
    if op == "<=":
        return f"the realized value is at most {f(high)}"
    raise ValueError(f"unknown op {op}")


def claim_payload(c, company: dict) -> dict:
    return {"company": company,
            "claim": {"issued_on": _day(c.t0_date), "source_document": c.doc_type, "target_period": c.target_label,
                      "period_type": c.period_type, "period_start": _day(c.period_start), "period_end": _day(c.period_end),
                      "quantity": c.quantity, "unit": QUANTITY_TEXT[c.quantity][1], "op": c.op,
                      "guided_low": _num(c.guided_low), "guided_high": _num(c.guided_high), "tolerance": _num(c.tolerance),
                      "conditionality": c.conditionality}}


def build_prompt(cfg: dict, c, rows: pd.DataFrame, fin: pd.DataFrame, dim: pd.DataFrame) -> dict:
    t0 = pd.Timestamp(c.t0_date)
    d = dim[dim["cik"] == c.cik]
    company = {"name": d["name_universe"].iloc[0] if len(d) else None, "ticker": d["ticker_2015"].iloc[0] if len(d) else None,
               "fiscal_year_end_mmdd": d["fiscal_year_end"].iloc[0] if len(d) else None}
    payload = claim_payload(c, company)
    payload["revenue_history"] = revenue_history(fin, c.cik, t0, cfg["history"]["revenue_quarters"])
    payload["earlier_claims"] = earlier_claims(rows, c.cik, t0, cfg["history"]["earlier_claims"])
    qdesc, qunit = QUANTITY_TEXT[c.quantity]
    t0s = t0.date().isoformat()
    developer = DEVELOPER.format(t0=t0s, qdesc=qdesc, qunit=qunit,
                                 rule=rule_text(c.op, _num(c.guided_low), _num(c.guided_high), _num(c.tolerance), c.quantity))
    user = USER.format(t0=t0s, payload=json.dumps(payload, indent=1, sort_keys=False))
    lo, hi = _num(c.guided_low), _num(c.guided_high)
    mid = None if lo is None or hi is None else (lo + hi) / 2
    return {"claim_id": c.proposition_id, "cik": c.cik, "t0": t0s, "quantity": c.quantity, "guidance_mid": mid,
            "developer": developer, "user": user}


# ---------- serving ----------

def harmony(cfg: dict, model: str, p: dict) -> str:
    system = SYSTEM.format(cutoff=cfg["models"][model]["documented_cutoff"], current_date=p["t0"],
                           reasoning=cfg["decoding"]["reasoning"])
    return (f"<|start|>system<|message|>{system}<|end|>"
            f"<|start|>developer<|message|># Instructions\n\n{p['developer']}<|end|>"
            f"<|start|>user<|message|>{p['user']}<|end|><|start|>assistant")


def final_text(raw: str) -> tuple[str, bool]:
    """The final-channel text of a harmony completion, and whether a final-channel marker was found."""
    m = re.search(r"<\|channel\|>final<\|message\|>(.*?)(?:<\|return\|>|<\|end\|>|$)", raw, re.S)
    if m:
        return m.group(1).strip(), True
    m = re.search(r"assistantfinal(.*)$", raw, re.S)  # special tokens stripped by the runtime
    if m:
        return m.group(1).strip(), True
    return raw.strip(), False


def parse_answer(text: str | None) -> tuple[dict | None, str | None]:
    if not text:
        return None, "empty"
    cands = [text] + re.findall(r"\{[^{}]*\}", text)[::-1]
    for c in cands:
        try:
            obj = json.loads(c)
        except (ValueError, TypeError):
            continue
        if not isinstance(obj, dict):
            continue
        pv, pf = obj.get("predicted_value"), obj.get("p_fulfilled")
        if not isinstance(pv, (int, float)) or isinstance(pv, bool) or not math.isfinite(pv):
            return None, "predicted_value not a finite number"
        if not isinstance(pf, (int, float)) or isinstance(pf, bool) or not (0 <= pf <= 1):
            return None, "p_fulfilled not in [0, 1]"
        return {"predicted_value": float(pv), "p_fulfilled": float(pf)}, None
    return None, "no JSON object"


# Transport retries: the same request is sent again after a rate-limit or server error (no response was received, so the
# experiment is unchanged). Waits double: 15, 30, 60, 120, 240 s.
RETRY_STATUS = {429, 500, 502, 503, 504}
RETRY_ATTEMPTS = 6
RETRY_FIRST_WAIT_S = 15


def http_json(url: str, body: dict | None, headers: dict | None = None, timeout: float = 1800.0) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")[:2000]}


def auth_header(api_key_env: str | None, gcloud_token: bool) -> dict:
    """Credentials are read at call time on the caller's machine and never written to disk."""
    if gcloud_token:
        tok = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True).stdout.strip()
        return {"Authorization": f"Bearer {tok}"}
    if api_key_env and os.environ.get(api_key_env):
        return {"Authorization": f"Bearer {os.environ[api_key_env]}"}
    return {}


def ollama_info(base_url: str, tag: str, http=http_json) -> dict:
    _, ver = http(base_url.rstrip("/") + "/api/version", None)
    _, tags = http(base_url.rstrip("/") + "/api/tags", None)
    hit = next((m for m in tags.get("models", []) if m.get("name") == tag or m.get("model") == tag), {})
    return {"ollama_version": ver.get("version"), "model_digest": hit.get("digest"), "details": hit.get("details")}


def request_for(cfg: dict, model: str, backend: str, request_model: str, p: dict) -> tuple[str, dict]:
    dec = cfg["decoding"]
    if backend == "ollama":
        return "/api/generate", {"model": request_model, "prompt": harmony(cfg, model, p), "raw": True, "stream": False,
                                 "options": {"temperature": dec["temperature"], "top_p": dec["top_p"], "seed": cfg["seed"], "num_ctx": dec["num_ctx"],
                                             "num_predict": dec["max_tokens"]}}
    if backend == "openai":
        dev = f"Current date: {p['t0']}\n\n" + p["developer"]  # chat APIs set their own system date; the t0 date is stated here too
        return "/chat/completions", {"model": request_model, "temperature": dec["temperature"], "top_p": dec["top_p"],
                                     "max_tokens": dec["max_tokens"],
                                     "reasoning_effort": dec["reasoning"], "seed": cfg["seed"],
                                     "messages": [{"role": "system", "content": dev}, {"role": "user", "content": p["user"]}]}
    raise ValueError(f"unknown backend {backend}")


def read_completion(backend: str, resp: dict) -> dict:
    if backend == "ollama":
        raw = resp.get("response") or ""
        text, marker = final_text(raw)
        return {"raw": raw, "final": text, "final_marker": marker, "finish": resp.get("done_reason"),
                "tokens_in": resp.get("prompt_eval_count"), "tokens_out": resp.get("eval_count"), "reasoning": None}
    ch = (resp.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    return {"raw": msg.get("content") or "", "final": (msg.get("content") or "").strip(), "final_marker": True,
            "finish": ch.get("finish_reason"), "tokens_in": (resp.get("usage") or {}).get("prompt_tokens"),
            "tokens_out": (resp.get("usage") or {}).get("completion_tokens"),
            "reasoning": msg.get("reasoning_content") or msg.get("reasoning")}


def safe_name(claim_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", claim_id) + ".json"


def run_calls(cfg: dict, prompts: list[dict], model: str, backend: str, base_url: str, request_model: str, serving: str,
              out_dir: Path, execute: bool, api_key_env: str | None = None, gcloud_token: bool = False, http=http_json,
              sleep=time.sleep) -> dict:
    target = out_dir / "responses" / model
    stale = sorted(f.name for f in target.glob("*.json") if json.loads(f.read_text()).get("prompt_hash") != prompt_hash(cfg)) \
        if target.exists() else []
    if stale:
        raise SystemExit(f"{len(stale)} cached responses in {target} were made with other settings (prompt hash differs); "
                         "move them to another folder before running again")
    todo = [p for p in prompts if not (target / safe_name(p["claim_id"])).exists()]
    path, example = request_for(cfg, model, backend, request_model, todo[0]) if todo else (None, None)
    plan = {"model": model, "backend": backend, "endpoint": base_url, "request_model": request_model, "serving": serving,
            "prompt_hash": prompt_hash(cfg), "prompts": len(prompts), "to_call": len(todo), "execute": execute}
    if not execute:
        plan["example_request"] = example
        return plan
    info = ollama_info(base_url, request_model, http) if backend == "ollama" else {}
    plan["serving_info"] = info
    target.mkdir(parents=True, exist_ok=True)
    done = 0
    for p in todo:
        path, body = request_for(cfg, model, backend, request_model, p)
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        attempts = 0
        while True:
            attempts += 1
            status, resp = http(base_url.rstrip("/") + path, body, auth_header(api_key_env, gcloud_token))
            if status in RETRY_STATUS and attempts < RETRY_ATTEMPTS:
                wait = RETRY_FIRST_WAIT_S * 2 ** (attempts - 1)
                print(f"{p['claim_id']}: HTTP {status}; retry {attempts}/{RETRY_ATTEMPTS - 1} in {wait} s", file=sys.stderr)
                sleep(wait)
                continue
            break
        if status != 200:
            print(f"{p['claim_id']}: HTTP {status} {str(resp)[:200]}; stopping (nothing cached for this claim)", file=sys.stderr)
            plan["stopped_on"] = {"claim_id": p["claim_id"], "http_status": status, "attempts": attempts}
            break
        comp = read_completion(backend, resp)
        answer, err = parse_answer(comp["final"])
        rec = {"claim_id": p["claim_id"], "model": model, "backend": backend, "endpoint": base_url, "request_model": request_model,
               "serving": serving, "serving_info": info, "prompt_hash": prompt_hash(cfg), "prompt_version": cfg["prompt_version"],
               "requested_at": started, "t0": p["t0"], "finish": comp["finish"], "final_marker": comp["final_marker"],
               "tokens_in": comp["tokens_in"], "tokens_out": comp["tokens_out"], "answer": answer, "error": err,
               "final": comp["final"], "raw": comp["raw"], "reasoning": comp["reasoning"], "request": body,
               "http_attempts": attempts}
        (target / safe_name(p["claim_id"])).write_text(json.dumps(rec, indent=1, sort_keys=True))
        done += 1
        print(f"{done}/{len(todo)} {p['claim_id']}: {'ok' if answer else err}", file=sys.stderr)
    plan["called"] = done
    return plan


# ---------- smoke report (format and units only) ----------

def unit_ok(cfg: dict, quantity: str, mid: float | None, pred: float) -> bool | None:
    if mid is None:
        return None
    if quantity in ("level", "yoy_usd"):
        if mid == 0:
            return None
        lo, hi = cfg["smoke"]["level_ratio"]
        return lo <= pred / mid <= hi
    return abs(pred - mid) <= cfg["smoke"]["growth_abs_pp"]


def smoke_report(cfg: dict, prompts: list[dict], recs: dict[str, dict]) -> dict:
    rows = []
    for p in prompts:
        r = recs.get(p["claim_id"])
        if r is None:
            rows.append({"claim_id": p["claim_id"], "status": "missing"})
            continue
        a = r.get("answer")
        rows.append({"claim_id": p["claim_id"], "quantity": p["quantity"], "status": "valid" if a else "invalid",
                     "error": r.get("error"), "final_marker": r.get("final_marker"), "finish": r.get("finish"),
                     "unit_ok": unit_ok(cfg, p["quantity"], p["guidance_mid"], a["predicted_value"]) if a else None,
                     "tokens_in": r.get("tokens_in"), "tokens_out": r.get("tokens_out")})
    n = len(rows)
    valid = [x for x in rows if x["status"] == "valid"]
    toks = [x["tokens_out"] for x in rows if x.get("tokens_out")]
    first = next(iter(recs.values()), {})
    return {"n_prompts": n, "valid_json": len(valid), "invalid": sum(x["status"] == "invalid" for x in rows),
            "missing": sum(x["status"] == "missing" for x in rows),
            "final_marker_found": sum(bool(x.get("final_marker")) for x in rows),
            "unit_ok": sum(x["unit_ok"] is True for x in valid), "unit_bad": sum(x["unit_ok"] is False for x in valid),
            "errors": sorted({x["error"] for x in rows if x.get("error")}),
            "tokens_out_median": sorted(toks)[len(toks) // 2] if toks else None,
            "serving": first.get("serving"), "serving_info": first.get("serving_info"), "request_model": first.get("request_model"),
            "prompt_hash": first.get("prompt_hash"), "rows": rows,
            "note": "Format and unit checks only; realized values were not read or compared."}


def report_md(model: str, rep: dict) -> str:
    return "\n".join([
        f"# LLM outcome baseline smoke test: `{model}` (development, format only)", "",
        f"Serving: {rep['serving']}; request model `{rep['request_model']}`; serving info {json.dumps(rep['serving_info'])}; "
        f"prompt hash `{rep['prompt_hash']}`.", "",
        f"- Prompts: {rep['n_prompts']}; valid JSON answers: {rep['valid_json']}; invalid: {rep['invalid']}; missing: {rep['missing']}",
        f"- Final-channel marker found: {rep['final_marker_found']} of {rep['n_prompts']}",
        f"- Unit check (level within 0.5-2x of the guidance midpoint, growth within 25 points): {rep['unit_ok']} ok, {rep['unit_bad']} not ok",
        f"- Errors: {', '.join(rep['errors']) or 'none'}; median output tokens: {rep['tokens_out_median']}", "",
        "Format and unit checks only. Realized values were not read or compared; no score exists (protocol section 5).",
        "Not investment advice. A guidance miss is not an accusation of bad faith.", ""])


# ---------- held-out run and score (ADR-0015: team decision of 2026-10-19) ----------

APPROVAL = "ADR-0015"
HELDOUT_REQUIRED = ("cik", "proposition_id", "t0_date", "verdict", "realized", "resolved_at")


def require_approval(value: str | None) -> None:
    if value != APPROVAL:
        raise SystemExit(f"the held-out test is read only for the decision recorded in {APPROVAL} (AGENTS.md section 6.6); "
                         f"pass --approval {APPROVAL}")


def read_all_rows(path: str | Path) -> pd.DataFrame:
    """All resolver rows (development and held-out). Only for the ADR-0015 run: held-out claims need the history before their t0."""
    df = pq.read_table(path, columns=READ_COLS).to_pandas()
    for c in DATE_COLS:
        df[c] = pd.to_datetime(df[c])
    return df


def cutoff_end(month: str) -> pd.Timestamp:
    return pd.Timestamp(month + "-01") + pd.offsets.MonthEnd(0)


def heldout_claims(rows: pd.DataFrame, documented_cutoff: str) -> tuple[pd.DataFrame, dict]:
    """One row per scored held-out claim (first issue), eligible only if its outcome became public after the documented cutoff."""
    h = rows[rows["t0_date"] >= pd.Timestamp(data.DEV_END)]
    counts: dict = {"heldout_rows": int(len(h))}
    indet = h[h["verdict"] == "indeterminate"]
    counts["indeterminate_by_reason"] = {str(k): int(v) for k, v in sorted(indet["reason"].value_counts().items())}
    scored = h[h["verdict"].isin(data.SCORED)].copy()
    counts["scored_rows"] = int(len(scored))
    late = scored["resolved_at"] > cutoff_end(documented_cutoff)
    counts["ineligible_rows_outcome_before_cutoff"] = int((~late).sum())
    scored = scored[late]
    g = scored.groupby(data.CLAIM_KEY, dropna=False)
    conflict = (g["verdict"].transform("nunique") > 1) | (g["realized"].transform("nunique") > 1) \
        | (g["resolved_at"].transform("nunique") > 1)
    counts["conflicting_rows"] = int(conflict.sum())
    kept = scored[~conflict].copy()
    kept["n_mentions"] = kept.groupby(data.CLAIM_KEY, dropna=False)["proposition_id"].transform("size")
    kept = kept.sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort")
    claims = kept.drop_duplicates(data.CLAIM_KEY, keep="first").copy()
    claims["fulfilled"] = (claims["verdict"] == "fulfilled").astype(int)
    claims["midpoint"] = (claims["guided_low"] + claims["guided_high"]) / 2.0
    claims = claims.sort_values(["t0_date", "cik", "accession", "proposition_id"], kind="mergesort").reset_index(drop=True)
    counts["claims"] = int(len(claims))
    counts["claims_by_quantity"] = {str(k): int(v) for k, v in sorted(claims["quantity"].value_counts().items())}
    counts["claims_by_verdict"] = {str(k): int(v) for k, v in sorted(claims["verdict"].value_counts().items())}
    return claims, counts


def git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).resolve().parent).stdout.strip()
    except Exception:
        return None


def frozen_settings(cfg: dict, config_path: Path) -> dict:
    return {"code_commit": git_commit(), "config_sha256": hashlib.sha256(Path(config_path).read_bytes()).hexdigest(),
            "prompt_hash": prompt_hash(cfg), "prompt_version": cfg["prompt_version"], "decoding": cfg["decoding"], "seed": cfg["seed"]}


def score_heldout(claims: pd.DataFrame, recs: dict[str, dict], n_boot: int = 2000, seed: int = 20261017) -> dict:
    """LLM scores on the held-out claims, with always-fulfilled and guidance-midpoint references on the same claims.

    An invalid or missing answer counts as a failure: a wrong label for accuracy, p = 0.5 for the Brier score, and it is left out
    of the numeric error (counted)."""
    from . import baselines, metrics
    df = claims.copy().reset_index(drop=True)
    ans = [recs.get(cid, {}).get("answer") for cid in df["proposition_id"]]
    df["valid"] = [a is not None for a in ans]
    df["llm_p"] = [a["p_fulfilled"] if a else 0.5 for a in ans]
    df["llm_pred"] = [a["predicted_value"] if a else float("nan") for a in ans]
    y = df["fulfilled"]
    df["llm_label_p"] = ((df["llm_p"] >= 0.5).astype(int)).where(df["valid"], 1 - y)
    implied = baselines.implied_label(df, df["llm_pred"].fillna(df["midpoint"]))
    df["llm_label_value"] = implied.where(df["valid"], 1 - y)
    df["b3_label"] = baselines.implied_label(df, df["midpoint"])
    fns = {
        "llm_p_fulfilled": lambda d: metrics.classification(d["fulfilled"], d["llm_label_p"], d["llm_p"]),
        "llm_predicted_value": lambda d: metrics.classification(d["fulfilled"], d["llm_label_value"]),
        "B1_always_fulfilled": lambda d: metrics.classification(d["fulfilled"], [1] * len(d), [1.0] * len(d)),
        "B3_guidance_midpoint": lambda d: metrics.classification(d["fulfilled"], d["b3_label"]),
    }
    out = {"n_claims": int(len(df)), "n_valid": int(df["valid"].sum()), "n_companies": int(df["cik"].nunique()),
           "classification": {k: {"point": f(df), "ci95": metrics.bootstrap(df, f, n=n_boot, seed=seed)} for k, f in fns.items()},
           "numeric": {}}
    for q in data.NUMERIC_QUANTITIES:
        sub = df[(df["quantity"] == q) & df["valid"]].reset_index(drop=True)
        if sub.empty:
            continue
        for name, col in (("llm", "llm_pred"), ("B3_guidance_midpoint", "midpoint")):
            f = (lambda c: (lambda d: metrics.numeric(q, d["realized"], d[c])))(col)
            out["numeric"][f"{q}|{name}"] = {"point": f(sub), "ci95": metrics.bootstrap(sub, f, n=n_boot, seed=seed)}
    return out


DISCLOSURE = ("Eligibility rests on the provider's documented pretraining cutoff (June 2024) only; post-training data dates are not "
              "published and no knowledge probe was run, so knowledge of later outcomes cannot be ruled out (ADR-0013). Scored on the "
              "held-out test before the outcome predictor existed (ADR-0015). Not investment advice; a guidance miss is not an "
              "accusation of bad faith. No person checked the extraction output (ADR-0010 rejected).")


def heldout_report_md(model: str, run: dict, sc: dict) -> str:
    def fmt(v):
        return "n/a" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v))
    lines = [f"# LLM outcome baseline on the held-out test: `{model}`", "", DISCLOSURE, "",
             f"Run: {json.dumps(run, default=str)}", "",
             f"Claims {sc['n_claims']} ({sc['n_companies']} companies); valid answers {sc['n_valid']}. 95 % intervals resample companies.", "",
             "| Predictor | n | accuracy | recall not fulfilled | precision not fulfilled | Brier |", "|---|---|---|---|---|---|"]
    for k, v in sc["classification"].items():
        p, ci = v["point"], v["ci95"]
        cell = lambda m: fmt(p.get(m)) + (f" [{ci[m][0]:.3f}, {ci[m][1]:.3f}]" if m in ci else "")
        lines.append(f"| {k} | {p['n']} | {cell('accuracy')} | {cell('recall_not_fulfilled')} | {cell('precision_not_fulfilled')} | "
                     f"{cell('brier') if 'brier' in p else '-'} |")
    if sc["numeric"]:
        lines += ["", "| Quantity and predictor | n | mean error | median error |", "|---|---|---|---|"]
        for k, v in sc["numeric"].items():
            p = v["point"]
            mean_k = next(m for m in p if m.startswith("mean_"))
            med_k = next(m for m in p if m.startswith("median_"))
            lines.append(f"| {k} | {p['n']} | {fmt(p[mean_k])} ({mean_k[5:]}) | {fmt(p[med_k])} |")
    return "\n".join(lines) + "\n"


# ---------- CLI ----------

def input_record(resolved: str | Path, proc: Path) -> dict:
    """Input files by name and sha256 only: no local absolute paths in committed evidence."""
    sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()
    return {"resolved": Path(resolved).name, "resolved_sha256": sha(resolved), "processed_dir": proc.name,
            "processed_sha256": {f: sha(proc / f) for f in ("fin_periods.parquet", "dim_company.parquet")}}


def cmd_smoke(args, cfg) -> None:
    rows = read_dev_rows(args.resolved)
    claims = dev_claims(rows)
    sel = select_smoke(claims, min(args.n or cfg["smoke"]["n_claims"], cfg["smoke"]["n_claims"]), cfg["seed"])
    proc = Path(args.processed_dir)
    fin, dim = pd.read_parquet(proc / "fin_periods.parquet"), pd.read_parquet(proc / "dim_company.parquet")
    prompts = [build_prompt(cfg, c, rows, fin, dim) for c in sel.itertuples()]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompts.jsonl").write_text("".join(json.dumps(p, sort_keys=True) + "\n" for p in prompts))
    plan = run_calls(cfg, prompts, args.model, args.backend, args.base_url, args.request_model or cfg["models"][args.model]["ollama_tag"],
                     args.serving, out, args.execute, args.api_key_env, args.gcloud_token)
    plan["input"] = {**input_record(args.resolved, proc), "claims_available": int(len(claims)),
                     "selected": [p["claim_id"] for p in prompts]}
    (out / f"plan_{args.model}.json").write_text(json.dumps(plan, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps({k: v for k, v in plan.items() if k != "example_request"}, indent=1, default=str))


def cmd_report(args, cfg) -> None:
    out = Path(args.out_dir)
    prompts = [json.loads(x) for x in (out / "prompts.jsonl").read_text().splitlines() if x.strip()]
    recs = {}
    for f in sorted((out / "responses" / args.model).glob("*.json")):
        r = json.loads(f.read_text())
        recs[r["claim_id"]] = r
    rep = smoke_report(cfg, prompts, recs)
    (out / f"smoke_{args.model}.json").write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n")
    (out / f"smoke_{args.model}.md").write_text(report_md(args.model, rep))
    print(report_md(args.model, rep))


def cmd_heldout(args, cfg) -> None:
    require_approval(args.approval)
    rows = read_all_rows(args.resolved)
    claims, counts = heldout_claims(rows, cfg["models"][args.model]["documented_cutoff"])
    if args.limit:
        claims = claims.head(args.limit)
    proc = Path(args.processed_dir)
    fin, dim = pd.read_parquet(proc / "fin_periods.parquet"), pd.read_parquet(proc / "dim_company.parquet")
    prompts = [build_prompt(cfg, c, rows, fin, dim) for c in claims.itertuples()]
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "prompts.jsonl").write_text("".join(json.dumps(p, sort_keys=True) + "\n" for p in prompts))
    plan = run_calls(cfg, prompts, args.model, args.backend, args.base_url, args.request_model, args.serving, out, args.execute,
                     args.api_key_env, args.gcloud_token)
    plan["frozen"] = frozen_settings(cfg, Path(args.config))
    plan["input"] = {**input_record(args.resolved, proc), "counts": counts, "approval": APPROVAL}
    (out / f"plan_{args.model}.json").write_text(json.dumps(plan, indent=1, sort_keys=True, default=str) + "\n")
    print(json.dumps({k: v for k, v in plan.items() if k != "example_request"}, indent=1, default=str))
    if plan.get("stopped_on"):
        raise SystemExit(f"stopped on an HTTP error: {plan['stopped_on']} (cached answers are kept; rerun to continue)")


def cmd_score(args, cfg) -> None:
    require_approval(args.approval)
    out = Path(args.out_dir)
    rows = read_all_rows(args.resolved)
    claims, counts = heldout_claims(rows, cfg["models"][args.model]["documented_cutoff"])
    asked = {json.loads(x)["claim_id"] for x in (out / "prompts.jsonl").read_text().splitlines() if x.strip()}
    claims = claims[claims["proposition_id"].isin(asked)]
    recs = {}
    for f in sorted((out / "responses" / args.model).glob("*.json")):
        r = json.loads(f.read_text())
        recs[r["claim_id"]] = r
    sc = score_heldout(claims, recs, n_boot=args.bootstrap, seed=cfg["seed"])
    plan = json.loads((out / f"plan_{args.model}.json").read_text())
    run = {"frozen": plan.get("frozen"), "serving": plan.get("serving"), "request_model": plan.get("request_model"),
           "resolved_sha256": hashlib.sha256(Path(args.resolved).read_bytes()).hexdigest(), "counts": counts,
           "tokens_in": sum(r.get("tokens_in") or 0 for r in recs.values()),
           "tokens_out": sum(r.get("tokens_out") or 0 for r in recs.values())}
    (out / f"scores_{args.model}.json").write_text(json.dumps({"run": run, "scores": sc, "disclosure": DISCLOSURE}, indent=1,
                                                              sort_keys=True, default=str) + "\n")
    (out / f"scores_{args.model}.md").write_text(heldout_report_md(args.model, run, sc))
    print(heldout_report_md(args.model, run, sc))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.llm")
    ap.add_argument("--config", default=str(CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("smoke", help="development format smoke test (dry run unless --execute)")
    s.add_argument("--resolved", required=True)
    s.add_argument("--processed-dir", required=True)
    s.add_argument("--model", required=True, choices=["gpt-oss-20b", "gpt-oss-120b"])
    s.add_argument("--backend", required=True, choices=["ollama", "openai"])
    s.add_argument("--base-url", required=True)
    s.add_argument("--request-model", help="served model id (default: the configured ollama tag)")
    s.add_argument("--serving", required=True, help="serving stack, recorded with every response (e.g. 'ollama 0.12 on Windows')")
    s.add_argument("--out-dir", required=True)
    s.add_argument("--n", type=int)
    s.add_argument("--execute", action="store_true", help="make the model calls; default is a dry run")
    s.add_argument("--api-key-env")
    s.add_argument("--gcloud-token", action="store_true")
    r = sub.add_parser("report", help="format and unit checks of cached smoke responses")
    r.add_argument("--out-dir", required=True)
    r.add_argument("--model", required=True)
    h = sub.add_parser("heldout", help="held-out run (ADR-0015 only; dry run unless --execute)")
    h.add_argument("--approval", required=True, help="must be ADR-0015")
    h.add_argument("--resolved", required=True)
    h.add_argument("--processed-dir", required=True)
    h.add_argument("--model", required=True, choices=["gpt-oss-20b", "gpt-oss-120b"])
    h.add_argument("--backend", required=True, choices=["ollama", "openai"])
    h.add_argument("--base-url", required=True)
    h.add_argument("--request-model", required=True)
    h.add_argument("--serving", required=True)
    h.add_argument("--out-dir", required=True)
    h.add_argument("--limit", type=int)
    h.add_argument("--execute", action="store_true")
    h.add_argument("--api-key-env")
    h.add_argument("--gcloud-token", action="store_true")
    sc = sub.add_parser("score", help="score cached held-out answers (ADR-0015 only)")
    sc.add_argument("--approval", required=True)
    sc.add_argument("--resolved", required=True)
    sc.add_argument("--out-dir", required=True)
    sc.add_argument("--model", required=True)
    sc.add_argument("--bootstrap", type=int, default=2000)
    args = ap.parse_args(argv)
    cfg = load_config(Path(args.config))
    {"smoke": cmd_smoke, "report": cmd_report, "heldout": cmd_heldout, "score": cmd_score}[args.cmd](args, cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
