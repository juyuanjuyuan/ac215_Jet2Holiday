"""Generator of M4-10.5: the prompt, the `claude -p` runner, the strategies of the bake-off and the assembly of the `Explanation`
object of contract 1.4.0.

The LLM writes only `text`. Code copies everything else from the facts: the probability, the threshold, the drivers, the track
record, the citations (the claim's own sentence first, then the retrieved sentences in the order the text cites them), the caveats,
the notice and the versions. Markers `[P<n>]` in the text are rewritten to `[<k>]`, where k is the citation's position in
`citations`.

Strategies (config `strategies`):
- `single:<model>`: one model; a text that fails `validate.check` is regenerated once with the failures named, then the template.
- `cascade:<first>,<second>`: the first model; on a failure, the second model with the failures named; then the template.
- `edit:<drafter>,<editor>`: the drafter writes, the editor revises the draft against the inputs and the validator report; a failure
  after the edit goes to the template.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Callable

from . import template, validate

ROOT = Path(__file__).resolve().parent
OUTPUT_SCHEMA = {"type": "object", "required": ["text"], "additionalProperties": False, "properties": {"text": {"type": "string"}}}
JUDGE_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["faithfulness", "support", "clarity", "wording", "notes"],
                "properties": {**{k: {"type": "integer", "minimum": 1, "maximum": 5}
                                  for k in ("faithfulness", "support", "clarity", "wording")}, "notes": {"type": "string"}}}
NOTICE = "Not investment advice. A missed guidance is not an accusation of bad faith."
LIMIT_RE = re.compile(r"usage limit|rate limit|limit reached|hit your limit|5-hour limit|weekly limit", re.I)
AUTH_RE = re.compile(r"failed to authenticate|claude auth login|not logged in|please run /login", re.I)


class UsageLimit(RuntimeError):
    pass


class NotSignedIn(UsageLimit):
    """The claude CLI is signed out, so every call would fail: stop as at a usage limit (exit 2), never ship templates for it."""


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def prompt_text(name: str) -> str:
    return (ROOT / "prompts" / name).read_text()


# ---- the model's input --------------------------------------------------------------------------------------------------------
def pct(x):
    return None if x is None else round(100 * x)


def llm_input(f: dict) -> dict:
    """What the model sees: the facts with probabilities as whole percentages and the passages labelled P1..Pk. Never the claim's
    verdict or anything dated after the as-of date (the facts hold neither)."""
    p = f["probability"]
    tr = f["track_record"]
    iv = p.get("interval") or {}
    return {
        "company": f.get("company"), "metric_family": f.get("metric_family"), "target_period": f.get("target_period"),
        "horizon": f.get("horizon"), "claim_sentence": f.get("claim_text"), "claim_date": f.get("t0"),
        "guidance": f.get("threshold"),
        "probability": {"percent": pct(p["p_fulfilled"]), "source": p["source"], "as_of": p["as_of"],
                        "interval_percent": [pct(iv.get("low")), pct(iv.get("high"))] if iv else None,
                        "base_rate_sample_size": f.get("base_n")},
        "drivers": [{"label": d["label"], "sign": d["sign"], "effect_points": round(100 * d["effect"])}
                    for d in f.get("drivers") or [] if d.get("listed", True)],
        "dynamic": f.get("dynamic"),
        "track_record_before": tr["before"],
        "company_record": {"met": tr["company"]["k"], "scored": tr["company"]["n"], "percent": pct(tr["company"]["rate"])},
        "peer_record": {"met": tr["peer"]["k"], "scored": tr["peer"]["n"], "percent": pct(tr["peer"]["rate"])},
        "passages": [{"id": f"P{i + 1}", "filed": x["accepted_on"], "form": x["form"], "text": x["text"]}
                     for i, x in enumerate(f.get("passages") or [])],
    }


def numbers_view(f: dict) -> dict:
    """The facts as `validate.check` reads them: the model's input plus the raw values."""
    return {**f, "llm_input": llm_input(f)}


# ---- the runner -----------------------------------------------------------------------------------------------------------------
def cli_runner(cfg: dict) -> Callable[[str, str, str, dict], dict]:
    """`claude -p` in an empty directory (no project CLAUDE.md), as src/resolve/nongaap_pilot.py runs it. Returns the CLI's JSON
    result with `answer` (the parsed structured output), `seconds` and `tokens`."""
    def call(model: str, system: str, user: str, schema: dict) -> dict:
        with tempfile.TemporaryDirectory(prefix="claimledger-explain-") as tmp:
            sp = Path(tmp) / "system.md"
            sp.write_text(system)
            cmd = ["claude", "-p", "--model", model, "--effort", cfg["models"][model]["effort"], *cfg["runner"]["flags"],
                   "--system-prompt-file", str(sp), "--json-schema", json.dumps(schema)]
            t = time.time()
            r = subprocess.run(cmd, input=user, capture_output=True, text=True, cwd=tmp, timeout=cfg["runner"]["timeout_s"])
            secs = time.time() - t
        raw = (r.stdout or "") + "\n" + (r.stderr or "")
        try:
            res = json.loads(r.stdout)
        except json.JSONDecodeError:
            res = {"is_error": True, "error": raw[-1500:]}
        if r.returncode != 0 or res.get("is_error"):
            if AUTH_RE.search(raw):
                raise NotSignedIn("the claude CLI is not signed in (run `claude auth login`): " + raw[-300:])
            if res.get("api_error_status") == 429 or LIMIT_RE.search(raw):
                raise UsageLimit(raw[-500:])
            return {"answer": None, "error": str(res.get("error") or raw)[-500:], "seconds": secs, "tokens": 0, "model_used": None}
        ans = res.get("structured_output")
        if ans is None:
            try:
                ans = json.loads(res.get("result") or "")
            except (json.JSONDecodeError, TypeError):
                ans = None
        usage = res.get("usage") or {}
        tokens = sum(int(usage.get(k) or 0) for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                                       "cache_read_input_tokens"))
        used = sorted((res.get("modelUsage") or {}).keys())
        return {"answer": ans, "error": None, "seconds": round(secs, 2), "tokens": tokens,
                "output_tokens": int(usage.get("output_tokens") or 0), "model_used": ",".join(used) or None}
    return call


# ---- one explanation ---------------------------------------------------------------------------------------------------------
def _user(f: dict, extra: str = "") -> str:
    return "Inputs (JSON):\n" + json.dumps(llm_input(f), indent=1, default=str) + ("\n\n" + extra if extra else "")


def _try(call, model: str, system: str, user: str, f: dict, cfg: dict) -> dict:
    r = call(model, system, user, OUTPUT_SCHEMA)
    text = (r["answer"] or {}).get("text", "") if isinstance(r["answer"], dict) else ""
    fails = validate.check(text, numbers_view(f), f.get("passages") or [], cfg["max_words"]) if r["answer"] else [
        f"error: {r['error']}"]
    return {"model": model, "text": text, "fails": fails, "seconds": r["seconds"], "tokens": r["tokens"],
            "model_used": r.get("model_used")}


def run_strategy(strategy: str, f: dict, call, cfg: dict) -> dict:
    """The attempts of one strategy on one claim and the text it ships (`kind` llm or template)."""
    kind, models = strategy.split(":", 1)
    models = models.split(",")
    sysp = prompt_text(cfg["prompts"]["generate"])
    attempts = []
    if kind == "single":
        a = _try(call, models[0], sysp, _user(f), f, cfg)
        attempts.append(a)
        if a["fails"]:
            attempts.append(_try(call, models[0], sysp, _user(f, "Your previous text failed these checks; fix them: "
                                                                  + "; ".join(a["fails"])), f, cfg))
    elif kind == "cascade":
        a = _try(call, models[0], sysp, _user(f), f, cfg)
        attempts.append(a)
        if a["fails"]:
            attempts.append(_try(call, models[1], sysp, _user(f, "A previous text failed these checks; avoid them: "
                                                                  + "; ".join(a["fails"])), f, cfg))
    elif kind == "edit":
        a = _try(call, models[0], sysp, _user(f), f, cfg)
        attempts.append(a)
        report = "none" if not a["fails"] else "; ".join(a["fails"])
        attempts.append(_try(call, models[1], prompt_text(cfg["prompts"]["edit"]),
                             _user(f, f"Draft:\n{a['text']}\n\nValidator failures of the draft: {report}"), f, cfg))
    else:
        raise ValueError(f"unknown strategy {strategy}")
    last = attempts[-1]
    shipped = last if not last["fails"] else None
    return {"strategy": strategy, "attempts": attempts, "first_pass": not attempts[0]["fails"],
            "kind": "llm" if shipped else "template", "text": shipped["text"] if shipped else template.text(f),
            "llm": shipped["model"] if shipped else None,
            "seconds": round(sum(x["seconds"] for x in attempts), 2), "tokens": sum(x["tokens"] for x in attempts)}


# ---- the Explanation object ------------------------------------------------------------------------------------------------
def citations_and_text(f: dict, text: str) -> tuple[list[dict], str]:
    cites = []
    if f.get("accession") and f.get("sent_id") and f.get("claim_text"):
        cites.append({"accession": f["accession"], "sent_id": f["sent_id"], "text": f["claim_text"], "filing_url": f.get("filing_url")})
    order: dict[int, int] = {}
    passages = f.get("passages") or []
    for m in validate.MARK.finditer(text):
        i = int(m.group(1))
        if i not in order and 1 <= i <= len(passages):
            p = passages[i - 1]
            cites.append({"accession": p["accession"], "sent_id": p["sent_id"], "text": p["text"], "filing_url": p.get("filing_url")})
            order[i] = len(cites)
    return cites, validate.MARK.sub(lambda m: f"[{order.get(int(m.group(1)), '?')}]", text)


def caveats(f: dict, kind: str, llm: str | None, cfg: dict) -> list[str]:
    out = []
    if kind == "llm":
        out.append(f"Written by {llm} from the inputs and the cited filing sentences; every number is copied from the model and the "
                   f"label store by code and checked against the text.")
    else:
        out.append("Template explanation: written by code from the same inputs (an LLM text was not used or failed a check).")
    if f["probability"]["source"] == "base_rate":
        out.append("This probability is the development base rate of the metric family, not a claim-specific model, so there are "
                   "no drivers.")
    else:
        out.append("Drivers are the change in the model's probability when a group of inputs is set to a typical claim's values "
                   "(occlusion); they describe the model, not causes.")
    if f["track_record"]["company"]["n"] < cfg.get("small_n", 5):
        out.append(f"The company's track record has fewer than {cfg.get('small_n', 5)} scored claims.")
    out.append("Rates count development claims whose outcome was public before the date shown; guidance repeated in later "
               "filings counts once per mention.")
    out.append(NOTICE)
    return out


def explanation(f: dict, result: dict, cfg: dict, versions: dict) -> dict:
    cites, text = citations_and_text(f, result["text"])
    p = f["probability"]
    tr = f["track_record"]
    return {
        "kind": result["kind"], "text": text,
        "probability": {"p_fulfilled": p["p_fulfilled"], "interval": p.get("interval"), "source": p["source"], "as_of": p["as_of"]},
        "threshold": f["threshold"],
        "drivers": [{"feature": d["group"], "label": d["label"], "sign": d["sign"]} for d in f.get("drivers") or [] if d.get("listed", True)],
        "track_record": {"company": tr["company"], "peer": tr["peer"]},
        "citations": cites, "caveats": caveats(f, result["kind"], result.get("llm"), cfg), "notice": f.get("notice") or NOTICE,
        "versions": {**versions, "llm": result.get("llm") if result["kind"] == "llm" else None,
                     "predictor": f.get("model_version")},
    }
