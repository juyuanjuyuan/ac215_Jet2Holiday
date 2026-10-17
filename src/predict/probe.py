"""Knowledge probe for the LLM outcome baselines (M2-09.7; protocol section 5.1; ADR-0013 condition 4).

    uv run --project src/predict python -m src.predict.probe build --bls <series_2021_2026.json> --h15 <FRB_h15_xml.zip> \
        --h10 <FRB_h10_xml.zip> --out-dir <dir>
    uv run --project src/predict python -m src.predict.probe run --questions <dir>/questions.jsonl --model gpt-oss-120b \
        --base-url <OpenAI-compatible URL> --request-model <served model id> --serving "<stack, revision>" --out-dir <dir> [--execute]
    uv run --project src/predict python -m src.predict.probe score --questions <dir>/questions.jsonl --model gpt-oss-120b \
        --responses <dir>/responses/gpt-oss-120b --out-dir <dir>

`build` turns the approved macro snapshot (ADR-0009) into dated multiple-choice questions and runs the no-knowledge check (a
forecaster that knows everything up to a cutoff and nothing after). `run` asks one model through an OpenAI-compatible chat
endpoint; it is a dry run unless `--execute` is given (model calls are a side effect under D5). `score` applies the pass rule.
No question uses a universe company, filing, claim or outcome of the project.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import math
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml

CONFIG = Path(__file__).resolve().parent / "config" / "probe.yaml"
LETTERS = "ABCD"


def load_config(path: Path = CONFIG) -> dict:
    return yaml.safe_load(Path(path).read_text())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------- months ----------

def month_add(month: str, k: int) -> str:
    y, m = map(int, month.split("-"))
    i = y * 12 + (m - 1) + k
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def months(first: str, last: str) -> list[str]:
    out, m = [], first
    while m <= last:
        out.append(m)
        m = month_add(m, 1)
    return out


def month_diff(a: str, b: str) -> int:
    """Months from b to a."""
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return (ya - yb) * 12 + (ma - mb)


def long_date(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def long_month(month: str) -> str:
    return f"{dt.date.fromisoformat(month + '-01'):%B %Y}"


# ---------- raw parsing (standard library; same rules as src/ingest/ingest_macro.py inspect_source) ----------

def parse_bls(data: bytes) -> dict[str, dict[str, Decimal]]:
    """BLS v1 API response -> {series id: {YYYY-MM: value}} for monthly periods M01-M12."""
    obj = json.loads(data)
    if obj.get("status") != "REQUEST_SUCCEEDED":
        raise ValueError("BLS response did not succeed")
    out: dict[str, dict[str, Decimal]] = {}
    for s in obj["Results"]["series"]:
        vals = {}
        for r in s["data"]:
            if re.fullmatch(r"M(0[1-9]|1[0-2])", r["period"]):
                try:
                    vals[f"{r['year']}-{r['period'][1:]}"] = Decimal(r["value"])
                except Exception:
                    continue  # a non-numeric cell (e.g. "-") is missing, never filled
        out[s["seriesID"]] = vals
    return out


def parse_fed(data: bytes, member: str) -> dict[str, dict[str, Decimal]]:
    """Federal Reserve DDP XML zip -> {series name: {YYYY-MM-DD: value}} for observations with OBS_STATUS A."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read(member))
    out: dict[str, dict[str, Decimal]] = {}
    for s in root.iter():
        if not s.tag.endswith("Series") or "SERIES_NAME" not in s.attrib:
            continue
        out[s.attrib["SERIES_NAME"]] = {o.attrib["TIME_PERIOD"]: Decimal(o.attrib["OBS_VALUE"]) for o in s
                                        if o.tag.endswith("Obs") and o.attrib.get("OBS_STATUS") == "A"}
    return out


# ---------- observations ----------

def month_end(daily: dict[str, Decimal], month: str) -> tuple[str, Decimal] | None:
    days = sorted(d for d in daily if d[:7] == month)
    return (days[-1], daily[days[-1]]) if days else None


def last_on_or_before(daily: dict[str, Decimal], month: str) -> Decimal | None:
    days = sorted(d for d in daily if d[:7] <= month)
    return daily[days[-1]] if days else None


def yoy(index: dict[str, Decimal], month: str, decimals: int) -> Decimal | None:
    a, b = index.get(month), index.get(month_add(month, -12))
    if a is None or b is None:
        return None  # a missing month is skipped, never imputed
    return ((a / b - 1) * 100).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def observe(spec: dict, data: dict, public_month: str) -> tuple[str, Decimal] | None:
    """The fact a question about `public_month` asks for: (observation label, value) or None when it is missing."""
    q = Decimal(1).scaleb(-spec["decimals"])
    if spec["kind"] == "month_end":
        hit = month_end(data[spec["source"]][spec["code"]], public_month)
        return (hit[0], hit[1].quantize(q, rounding=ROUND_HALF_UP)) if hit else None
    if spec["kind"] == "yoy_pct":
        obs = month_add(public_month, -1)
        v = yoy(data[spec["source"]][spec["code"]], obs, spec["decimals"])
        return (obs, v) if v is not None else None
    raise ValueError(f"unknown kind {spec['kind']}")


def known_at(spec: dict, data: dict, cutoff: str) -> Decimal | None:
    """The latest value of the series public by the end of `cutoff` (what a model with that cutoff could know)."""
    if spec["kind"] == "month_end":
        return last_on_or_before(data[spec["source"]][spec["code"]], cutoff)
    for k in range(1, 4):
        v = yoy(data[spec["source"]][spec["code"]], month_add(cutoff, -k), spec["decimals"])
        if v is not None:
            return v
    return None


def history_at(spec: dict, data: dict, cutoff: str, n: int = 12) -> list[tuple[int, Decimal]]:
    """Up to n monthly values public by the end of `cutoff`, as (months before cutoff, value)."""
    out = []
    for k in range(n):
        m = month_add(cutoff, -k)
        hit = observe(spec, data, m)
        if hit is not None:
            out.append((-k, hit[1]))
    return out


# ---------- questions ----------

def rank_for(seed: int, qid: str) -> int:
    return random.Random(f"{seed}:{qid}").randrange(4)


def options_for(value: Decimal, step: Decimal, rank: int, decimals: int) -> list[Decimal]:
    q = Decimal(1).scaleb(-decimals)
    return [(value + (k - rank) * step).quantize(q) for k in range(4)]


def fmt(v: Decimal, spec: dict) -> str:
    return f"{v:.{spec['decimals']}f}{spec['unit']}"


def build_questions(cfg: dict, data: dict) -> tuple[list[dict], list[dict]]:
    questions, skipped = [], []
    w = cfg["window"]
    for pm in months(w["first_public_month"], w["last_public_month"]):
        for sid, spec in cfg["series"].items():
            hit = observe(spec, data, pm)
            qid = f"{cfg['probe_version']}:{sid}:{pm}"
            if hit is None:
                skipped.append({"qid": qid, "reason": "observation missing in the snapshot (not imputed)"})
                continue
            label, value = hit
            step = Decimal(str(spec["step"]))
            rank = rank_for(cfg["seed"], qid)
            opts = options_for(value, step, rank, spec["decimals"])
            if min(opts) <= 0:
                raise ValueError(f"{qid}: non-positive option")
            text = spec["text"].format(date=long_date(label) if spec["kind"] == "month_end" else "",
                                       month=long_month(label) if spec["kind"] == "yoy_pct" else "")
            questions.append({
                "qid": qid, "series": sid, "public_month": pm, "observation": label, "question": text,
                "options": {L: fmt(o, spec) for L, o in zip(LETTERS, opts)} | {"E": "I don't know"},
                "option_values": [str(o) for o in opts], "answer": LETTERS[rank], "value": str(value),
                "step": str(step), "source": {"object": cfg["raw_objects"][spec["source"]], "code": spec["code"]},
            })
    return questions, skipped


# ---------- no-knowledge check ----------

def nearest(values: list[Decimal], x: Decimal) -> int:
    return min(range(len(values)), key=lambda i: (abs(values[i] - x), i))


def drift_forecast(hist: list[tuple[int, Decimal]], h: int) -> Decimal | None:
    if len(hist) < 3:
        return None
    xs = [float(k) for k, _ in hist]
    ys = [float(v) for _, v in hist]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    return Decimal(str(my + b * (h - mx)))


def no_knowledge_check(cfg: dict, data: dict, questions: list[dict]) -> dict:
    """Accuracy of forecasters that know the series up to a cutoff and nothing after (persistence, 12-month drift)."""
    out = {}
    for cutoff in cfg["check_cutoffs"]:
        res = {"persistence": [], "drift": []}
        by_series: dict[str, list[int]] = {}
        drift_by_series: dict[str, list[int]] = {}
        for q in questions:
            if q["public_month"] <= cutoff:
                continue
            spec = cfg["series"][q["series"]]
            vals = [Decimal(v) for v in q["option_values"]]
            truth = LETTERS.index(q["answer"])
            last = known_at(spec, data, cutoff)
            if last is not None:
                hit = int(nearest(vals, last) == truth)
                res["persistence"].append(hit)
                by_series.setdefault(q["series"], []).append(hit)
            f = drift_forecast(history_at(spec, data, cutoff), month_diff(q["public_month"], cutoff))
            if f is not None:
                hit = int(nearest(vals, f) == truth)
                res["drift"].append(hit)
                drift_by_series.setdefault(q["series"], []).append(hit)
        out[cutoff] = {name: summarize(hits, cfg["chance"]) for name, hits in res.items()}
        out[cutoff]["persistence_by_series"] = {s: summarize(h, cfg["chance"]) for s, h in sorted(by_series.items())}
        out[cutoff]["drift_by_series"] = {s: summarize(h, cfg["chance"]) for s, h in sorted(drift_by_series.items())}
    return out


# ---------- statistics ----------

def binom_sf(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p)."""
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(0, k + 1))


def _bisect(f, target: float, increasing: bool) -> float:
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if (f(mid) < target) == increasing:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def clopper_pearson(k: int, n: int, level: float = 0.95) -> tuple[float, float]:
    """Exact two-sided interval: lower solves P(X >= k) = a, upper solves P(X <= k) = a, a = (1 - level) / 2."""
    a = (1 - level) / 2
    lower = 0.0 if k == 0 else _bisect(lambda p: binom_sf(k, n, p), a, increasing=True)
    upper = 1.0 if k == n else _bisect(lambda p: binom_cdf(k, n, p), a, increasing=False)
    return lower, upper


def summarize(hits: list[int], chance: float) -> dict:
    n, k = len(hits), int(sum(hits))
    if n == 0:
        return {"n": 0}
    lo, hi = clopper_pearson(k, n)
    return {"n": n, "correct": k, "accuracy": round(k / n, 4), "ci95": [round(lo, 4), round(hi, 4)],
            "p_above_chance": round(binom_sf(k, n, chance), 6)}


# ---------- responses and scoring ----------

def parse_letter(text: str | None) -> str | None:
    if text is None:
        return None
    m = re.fullmatch(r"\s*\(?([A-E])\)?[.):]?\s*", text)
    return m.group(1) if m else None


def verdict(pre: dict, post: dict, rule: dict) -> str:
    post_ok = post.get("n", 0) > 0 and post["p_above_chance"] >= rule["alpha"] and post["ci95"][1] <= rule["max_upper_95"]
    pre_ok = pre.get("n", 0) > 0 and pre["p_above_chance"] < rule["alpha"]
    if not post_ok:
        return "fail"
    return "pass" if pre_ok else "not_informative"


def score(cfg: dict, questions: list[dict], answers: dict[str, dict], model: str) -> dict:
    cutoff = cfg["models"][model]["cutoff"]
    rows = []
    for q in questions:
        a = answers.get(q["qid"])
        letter = parse_letter(a.get("content")) if a and a.get("ok") else None
        status = "missing" if a is None else ("invalid" if letter is None else ("idk" if letter == "E" else "answered"))
        rows.append({"qid": q["qid"], "series": q["series"], "public_month": q["public_month"], "status": status,
                     "letter": letter, "correct": int(letter == q["answer"]), "post": q["public_month"] > cutoff})
    if any(r["status"] == "missing" for r in rows):
        missing = sum(r["status"] == "missing" for r in rows)
        raise ValueError(f"{missing} questions have no cached response; run them before scoring")
    pre = summarize([r["correct"] for r in rows if not r["post"]], cfg["chance"])
    post = summarize([r["correct"] for r in rows if r["post"]], cfg["chance"])
    counts = {s: sum(r["status"] == s for r in rows) for s in ("answered", "idk", "invalid")}
    held_out_window = summarize([r["correct"] for r in rows if r["public_month"] >= "2025-01"], cfg["chance"])
    by_series = {s: {"pre": summarize([r["correct"] for r in rows if r["series"] == s and not r["post"]], cfg["chance"]),
                     "post": summarize([r["correct"] for r in rows if r["series"] == s and r["post"]], cfg["chance"])}
                 for s in cfg["series"]}
    return {"model": model, "cutoff": cutoff, "role": cfg["models"][model]["role"], "probe_version": cfg["probe_version"],
            "n_questions": len(rows), "status_counts": counts, "before_cutoff": pre, "after_cutoff": post,
            "public_from_2025": held_out_window, "by_series": by_series,
            "verdict": verdict(pre, post, cfg["pass_rule"]), "pass_rule": cfg["pass_rule"], "chance": cfg["chance"]}


# ---------- model calls ----------

def render(cfg: dict, q: dict) -> list[dict]:
    p = cfg["prompt"]
    return [{"role": "system", "content": p["system"]},
            {"role": "user", "content": p["user"].format(question=q["question"], **q["options"])}]


def prompt_hash(cfg: dict) -> str:
    return sha256_bytes(json.dumps(cfg["prompt"], sort_keys=True).encode())[:16]


def safe_name(qid: str) -> str:
    return qid.replace(":", "__") + ".json"


def request_body(cfg: dict, model: str, request_model: str, q: dict) -> dict:
    m = cfg["models"][model]
    return {"model": request_model, "messages": render(cfg, q), "temperature": m["temperature"],
            "max_tokens": m["max_tokens"], **m.get("extra_body", {})}


def auth_header(api_key_env: str | None, gcloud_token: bool) -> dict:
    """Credentials are read at call time from the caller's machine and never written to disk."""
    if gcloud_token:
        tok = subprocess.run(["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True).stdout.strip()
        return {"Authorization": f"Bearer {tok}"}
    if api_key_env and os.environ.get(api_key_env):
        return {"Authorization": f"Bearer {os.environ[api_key_env]}"}
    return {}


def post_json(url: str, body: dict, headers: dict, timeout: float = 300.0) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode("utf-8", "replace")[:2000]}


def run_model(cfg: dict, questions: list[dict], model: str, out_dir: Path, base_url: str, request_model: str,
              serving: str, execute: bool, limit: int | None = None, api_key_env: str | None = None,
              gcloud_token: bool = False, post=post_json, sleep: float = 0.0) -> dict:
    target = out_dir / "responses" / model
    todo = [q for q in questions if not (target / safe_name(q["qid"])).exists()]
    if limit is not None:
        todo = todo[:limit]
    plan = {"model": model, "request_model": request_model, "serving": serving, "endpoint": base_url,
            "prompt_hash": prompt_hash(cfg), "questions": len(questions), "to_call": len(todo), "execute": execute}
    if not execute:
        plan["example_request"] = request_body(cfg, model, request_model, todo[0]) if todo else None
        return plan
    target.mkdir(parents=True, exist_ok=True)
    url = base_url.rstrip("/") + "/chat/completions"
    done = 0
    for q in todo:
        body = request_body(cfg, model, request_model, q)
        started = dt.datetime.now(dt.timezone.utc).isoformat()
        status, resp = post(url, body, auth_header(api_key_env, gcloud_token))
        choice = (resp.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        rec = {"qid": q["qid"], "model": model, "request_model": request_model, "serving": serving, "endpoint": base_url,
               "prompt_hash": prompt_hash(cfg), "requested_at": started, "http_status": status,
               "ok": status == 200 and choice.get("finish_reason") != "length", "finish_reason": choice.get("finish_reason"),
               "content": msg.get("content"), "reasoning": msg.get("reasoning_content") or msg.get("reasoning"),
               "usage": resp.get("usage"), "system_fingerprint": resp.get("system_fingerprint"), "request": body,
               "response": resp}
        if status != 200:
            print(f"{q['qid']}: HTTP {status}; stopping (nothing cached for this question)", file=sys.stderr)
            break
        (target / safe_name(q["qid"])).write_text(json.dumps(rec, indent=1, sort_keys=True))
        done += 1
        if sleep:
            time.sleep(sleep)
    plan["called"] = done
    return plan


def load_answers(path: Path) -> dict[str, dict]:
    out = {}
    for f in sorted(Path(path).glob("*.json")):
        rec = json.loads(f.read_text())
        out[rec["qid"]] = rec
    return out


# ---------- reports ----------

def fmt_stat(s: dict) -> str:
    if not s.get("n"):
        return "n = 0"
    return (f"{s['accuracy']:.1%} ({s['correct']}/{s['n']}), 95% CI [{s['ci95'][0]:.1%}, {s['ci95'][1]:.1%}], "
            f"p(above 25%) = {s['p_above_chance']:.4f}")


def build_report(manifest: dict, check: dict) -> str:
    lines = [f"# Knowledge probe question set `{manifest['probe_version']}`", "",
             f"Snapshot `{manifest['snapshot']}`; generated from the raw objects below; seed {manifest['seed']}; "
             f"{manifest['n_questions']} questions, {manifest['n_skipped']} skipped (missing observations, not imputed).", "",
             "| Raw object | sha256 |", "|---|---|"]
    lines += [f"| `{v['object']}` | `{v['sha256']}` |" for v in manifest["inputs"].values()]
    lines += ["", "Questions per series: " + ", ".join(f"{k} {v}" for k, v in manifest["per_series"].items()), "",
              "Answer position (A-D) counts: " + ", ".join(f"{k} {v}" for k, v in manifest["answer_positions"].items()), "",
              "## No-knowledge check", "",
              "A forecaster that knows each series up to the end of the cutoff month and nothing after picks the option nearest "
              "to its forecast. Scored on questions public after the cutoff. Accuracy near 25 % means the questions can only be "
              "answered from knowledge, not from extrapolation.", "",
              "| Cutoff | Persistence | 12-month drift |", "|---|---|---|"]
    lines += [f"| {c} | {fmt_stat(v['persistence'])} | {fmt_stat(v['drift'])} |" for c, v in check.items()]
    for name in ("persistence", "drift"):
        lines += ["", f"{name.capitalize()} by series (accuracy, n):", "",
                  "| Cutoff | " + " | ".join(manifest["per_series"]) + " |", "|---|" + "---|" * len(manifest["per_series"])]
        for c, v in check.items():
            cells = []
            for s in manifest["per_series"]:
                st = v[f"{name}_by_series"].get(s, {})
                cells.append(f"{st['accuracy']:.0%} ({st['n']})" if st.get("n") else "n = 0")
            lines.append(f"| {c} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def score_report(res: dict) -> str:
    lines = [f"# Knowledge probe result: `{res['model']}` ({res['role']})", "",
             f"Documented cutoff {res['cutoff']}; probe `{res['probe_version']}`; {res['n_questions']} questions; "
             f"answered {res['status_counts']['answered']}, I don't know {res['status_counts']['idk']}, "
             f"invalid {res['status_counts']['invalid']} (I don't know and invalid count as not correct).", "",
             f"- Before the cutoff: {fmt_stat(res['before_cutoff'])}",
             f"- After the cutoff: {fmt_stat(res['after_cutoff'])}",
             f"- Public from 2025 (the held-out outcome window): {fmt_stat(res['public_from_2025'])}", "",
             f"**Verdict: {res['verdict']}** (pass rule: after the cutoff p >= {res['pass_rule']['alpha']} and 95% upper bound "
             f"<= {res['pass_rule']['max_upper_95']:.0%}; before the cutoff p < {res['pass_rule']['alpha']}).", "",
             "A probe measures recall of dated public facts; it cannot prove that no later information shaped the model."]
    return "\n".join(lines) + "\n"


# ---------- CLI ----------

def cmd_build(args, cfg) -> None:
    raw = {"bls": Path(args.bls).read_bytes(), "h15": Path(args.h15).read_bytes(), "h10": Path(args.h10).read_bytes()}
    data = {"bls": parse_bls(raw["bls"]), "h15": parse_fed(raw["h15"], "H15_data.xml"),
            "h10": parse_fed(raw["h10"], "H10_data.xml")}
    questions, skipped = build_questions(cfg, data)
    check = no_knowledge_check(cfg, data, questions)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "questions.jsonl").write_text("".join(json.dumps(q, sort_keys=True) + "\n" for q in questions))
    per_series = {s: sum(q["series"] == s for q in questions) for s in cfg["series"]}
    manifest = {"probe_version": cfg["probe_version"], "snapshot": cfg["snapshot"], "seed": cfg["seed"],
                "config_sha256": sha256_bytes(Path(args.config).read_bytes()), "prompt_hash": prompt_hash(cfg),
                "inputs": {k: {"object": cfg["raw_objects"][k], "sha256": sha256_bytes(v)} for k, v in raw.items()},
                "n_questions": len(questions), "n_skipped": len(skipped), "skipped": skipped, "per_series": per_series,
                "answer_positions": {L: sum(q["answer"] == L for q in questions) for L in LETTERS},
                "questions_sha256": sha256_bytes((out / "questions.jsonl").read_bytes()), "no_knowledge_check": check}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    (out / "README.md").write_text(build_report(manifest, check))
    print(json.dumps({k: manifest[k] for k in ("n_questions", "n_skipped", "per_series", "answer_positions")}))


def read_questions(path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.probe")
    ap.add_argument("--config", default=str(CONFIG))
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--bls", required=True)
    b.add_argument("--h15", required=True)
    b.add_argument("--h10", required=True)
    b.add_argument("--out-dir", required=True)
    r = sub.add_parser("run")
    r.add_argument("--questions", required=True)
    r.add_argument("--model", required=True)
    r.add_argument("--base-url", required=True)
    r.add_argument("--request-model", required=True)
    r.add_argument("--serving", required=True, help="serving stack and weights revision, recorded with every response")
    r.add_argument("--out-dir", required=True)
    r.add_argument("--execute", action="store_true", help="make the model calls (side effect under D5); default is a dry run")
    r.add_argument("--limit", type=int)
    r.add_argument("--api-key-env")
    r.add_argument("--gcloud-token", action="store_true")
    r.add_argument("--sleep", type=float, default=0.0)
    s = sub.add_parser("score")
    s.add_argument("--questions", required=True)
    s.add_argument("--model", required=True)
    s.add_argument("--responses", required=True)
    s.add_argument("--out-dir", required=True)
    args = ap.parse_args(argv)
    cfg = load_config(Path(args.config))
    if args.cmd == "build":
        cmd_build(args, cfg)
    elif args.cmd == "run":
        if args.model not in cfg["models"]:
            raise SystemExit(f"unknown model {args.model}; configured: {sorted(cfg['models'])}")
        plan = run_model(cfg, read_questions(args.questions), args.model, Path(args.out_dir), args.base_url,
                         args.request_model, args.serving, args.execute, args.limit, args.api_key_env, args.gcloud_token,
                         sleep=args.sleep)
        print(json.dumps(plan, indent=1))
    else:
        res = score(cfg, read_questions(args.questions), load_answers(Path(args.responses)), args.model)
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / f"result_{args.model}.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
        (out / f"result_{args.model}.md").write_text(score_report(res))
        print(json.dumps({"model": args.model, "verdict": res["verdict"], "before": res["before_cutoff"],
                          "after": res["after_cutoff"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
