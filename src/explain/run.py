"""M4-10 runner. The steps run in order; each writes its output and a JSON record with input sha256s:

    retrieve  facts.jsonl + processed sentences (+ drivers) -> inputs.jsonl, with BM25 passages and drivers attached
    attach    drivers.parquet -> the drivers added to an existing inputs.jsonl
    bakeoff   [SIDE EFFECT: LLM calls] the strategies of the config on a stratified sample -> bakeoff/attempts.jsonl
    judge     [SIDE EFFECT: LLM calls] the judge scores every shipped text of the bake-off, blind -> bakeoff/judged.jsonl
    report    the bake-off table and the strategy the config's rule picks -> bakeoff/report.json
    seed      an earlier run's explanations.jsonl -> the lines that still hold for this run's inputs, as this run's explanations.jsonl
              (same rule as the API: probability and threshold equal; an LLM text must also pass every validator on the new inputs)
    batch     [SIDE EFFECT: LLM calls] one strategy on every claim -> explanations.jsonl (resumable: done claims are skipped;
              a usage limit stops it with exit 2)
    check     every explanation validates against the schema, and its numbers equal the facts

    uv run --project src/explain python -m src.explain.run <step> --run-dir ingest_outputs/explain_local/<run_id> ...
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import random
import sys
import time
from pathlib import Path

import jsonschema
import pandas as pd
import pyarrow.dataset as pads
import yaml

from . import generate, index, schema, template, validate

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "config" / "explain_v1.yaml"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_config(path: Path) -> tuple[dict, dict]:
    cfg = yaml.safe_load(Path(path).read_text())
    prov = {"config": Path(path).name, "config_sha256": sha256(Path(path)),
            "prompts_sha256": {k: sha256(ROOT / "prompts" / v) for k, v in cfg["prompts"].items()}}
    return cfg, prov


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()] if Path(p).exists() else []


def filing_url(cik: str, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/"


# ---- retrieve ------------------------------------------------------------------------------------------------------------------
# The drivers come from a local refit of the frozen B2p. TabPFN on another platform (macOS here, Linux for the served run)
# reproduces the served p only up to numerical noise; a larger gap means another bundle or snapshot and stops.
DRIVER_MAX_GAP = 0.02
GAPS: list[float] = []


def load_drivers(a, facts: list[dict]) -> dict[str, list[dict]]:
    """Drivers per dynamic claim id (drivers.py output, keyed by the first issue id; `--dynamic` maps mention ids to it). Stops when
    a driver row's p is not the served p."""
    drivers: dict[str, list[dict]] = {}
    if not a.drivers:
        return drivers
    D = pd.read_parquet(a.drivers)
    first = pd.read_parquet(a.dynamic)[["claim_id", "first_issue_id"]] if a.dynamic else None
    fmap = dict(zip(first.claim_id, first.first_issue_id)) if first is not None else {}
    by_first = {k: g.sort_values("effect", key=abs, ascending=False) for k, g in D.groupby("proposition_id")}
    for f in facts:
        if f["probability"]["source"] != "dynamic":
            continue
        g = by_first.get(fmap.get(f["claim_id"], f["claim_id"]))
        if g is None:
            continue
        gap = abs(float(g.p.iloc[0]) - float(f["probability"]["p_fulfilled"]))
        GAPS.append(gap)
        if gap > DRIVER_MAX_GAP:
            raise SystemExit(f"STOP: drivers of {f['claim_id']} are for p={g.p.iloc[0]}, the served p is "
                             f"{f['probability']['p_fulfilled']} (gap above {DRIVER_MAX_GAP})")
        drivers[f["claim_id"]] = [{"group": r.group, "label": r.label, "sign": r.sign, "effect": round(float(r.effect), 6),
                                   "listed": bool(r.listed)} for r in g.itertuples()]
    return drivers


def attach(a, cfg) -> int:
    """Add the drivers to an existing inputs.jsonl (retrieval is not repeated)."""
    run = Path(a.run_dir)
    rows = read_jsonl(run / "inputs.jsonl")
    drivers = load_drivers(a, rows)
    with (run / "inputs.jsonl").open("w") as fh:
        for r in rows:
            fh.write(json.dumps({**r, "drivers": drivers.get(r["claim_id"], [])}, default=str) + "\n")
    info = json.loads((run / "inputs.json").read_text())
    info["with_drivers"] = len(drivers)
    info["drivers_gap_to_served_p"] = {"max": round(max(GAPS), 6), "median": round(sorted(GAPS)[len(GAPS) // 2], 6),
                                       "allowed": DRIVER_MAX_GAP} if GAPS else None
    info["inputs_sha256"]["drivers"] = sha256(Path(a.drivers))
    info["output_sha256"] = sha256(run / "inputs.jsonl")
    (run / "inputs.json").write_text(json.dumps(info, indent=2))
    n_dyn = sum(r["probability"]["source"] == "dynamic" for r in rows)
    print(f"drivers attached to {len(drivers)} of {n_dyn} dynamic claims")
    return 0 if len(drivers) == n_dyn else 1


def retrieve(a, cfg) -> int:
    facts = read_jsonl(Path(a.facts))
    rc = cfg["retrieval"]
    drivers = load_drivers(a, facts)
    ciks = sorted({f["cik"] for f in facts})
    path = Path(a.processed_dir) / "sentences.parquet"
    ds = pads.dataset(path)
    out = Path(a.run_dir) / "inputs.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    by_cik: dict[str, list[dict]] = {}
    for f in facts:
        by_cik.setdefault(f["cik"], []).append(f)
    n_pass, t = 0, time.time()
    with out.open("w") as fh:
        for b in range(0, len(ciks), a.batch):
            batch = ciks[b: b + a.batch]
            S = ds.to_table(columns=index.COLUMNS, filter=pads.field("cik").isin(batch)).to_pandas()
            comp = index.build(index.eligible(S, rc))
            for cik in batch:
                c = comp.get(cik)
                for f in by_cik[cik]:
                    ps = index.retrieve(c, index.query_for(f), f["t0"], f.get("accession"), f.get("sent_id"), rc["k"],
                                        rc["max_jaccard"])
                    for p in ps:
                        if p["accepted_on"] >= f["t0"] and p["accession"] != f.get("accession"):
                            raise AssertionError(f"leak: {p['sent_id']} accepted {p['accepted_on']} for t0 {f['t0']}")
                        p["filing_url"] = filing_url(cik, p["accession"])
                    n_pass += len(ps)
                    fh.write(json.dumps({**f, "passages": ps, "drivers": drivers.get(f["claim_id"], [])}, default=str) + "\n")
            print(f"  {min(b + a.batch, len(ciks))}/{len(ciks)} companies, {time.time() - t:.0f} s", flush=True)
    info = {"claims": len(facts), "passages": n_pass, "with_drivers": len(drivers), "retrieval": rc,
            "inputs_sha256": {"facts": sha256(Path(a.facts)), "sentences": sha256(path),
                              **({"drivers": sha256(Path(a.drivers))} if a.drivers else {})},
            "output_sha256": sha256(out), "seconds": round(time.time() - t, 1)}
    (Path(a.run_dir) / "inputs.json").write_text(json.dumps(info, indent=2))
    print(json.dumps({k: info[k] for k in ("claims", "passages", "with_drivers", "seconds")}))
    return 0


# ---- bake-off ------------------------------------------------------------------------------------------------------------------
def sample(rows: list[dict], cfg: dict) -> list[dict]:
    """The bake-off sample: development claims (base rate) stratified by metric family, plus live claims with the B2p probability
    (a third of the sample). No verdict is read: the facts hold none."""
    bo = cfg["bakeoff"]
    rng = random.Random(bo["seed"])
    dyn = sorted((r for r in rows if r["probability"]["source"] == "dynamic"), key=lambda r: r["claim_id"])
    dev = sorted((r for r in rows if r["probability"]["source"] == "base_rate" and r["split"] == "development"),
                 key=lambda r: r["claim_id"])
    n_dyn = bo["sample"] // 3
    pick = rng.sample(dyn, min(n_dyn, len(dyn)))
    fams: dict[str, list[dict]] = {}
    for r in dev:
        fams.setdefault(r["metric_family"], []).append(r)
    need = bo["sample"] - len(pick)
    order = sorted(fams)
    i = 0
    pools = {k: rng.sample(v, len(v)) for k, v in fams.items()}
    while need > 0 and any(pools.values()):
        k = order[i % len(order)]
        if pools[k]:
            pick.append(pools[k].pop())
            need -= 1
        i += 1
    return pick


def _parallel(fn, items, workers):
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(fn, x): x for x in items}
        for fut in cf.as_completed(futs):
            yield futs[fut], fut.result()


def bakeoff(a, cfg, prov) -> int:
    rows = read_jsonl(Path(a.run_dir) / "inputs.jsonl")
    pick = sample(rows, cfg)
    bo_dir = Path(a.run_dir) / "bakeoff"
    bo_dir.mkdir(parents=True, exist_ok=True)
    (bo_dir / "sample.json").write_text(json.dumps([r["claim_id"] for r in pick], indent=1))
    out = bo_dir / "attempts.jsonl"
    done = {(r["claim_id"], r["strategy"]) for r in read_jsonl(out)}
    call = generate.cli_runner(cfg)
    jobs = [(r, s) for s in cfg["bakeoff"]["strategies"] for r in pick if (r["claim_id"], s) not in done]
    if a.only_source:                       # e.g. the base-rate claims while the dynamic claims' drivers are not attached yet
        jobs = [j for j in jobs if j[0]["probability"]["source"] == a.only_source]
    print(f"bake-off: {len(pick)} claims x {len(cfg['bakeoff']['strategies'])} strategies, {len(jobs)} to run")
    with out.open("a") as fh:
        try:
            for (r, s), res in _parallel(lambda j: generate.run_strategy(j[1], j[0], call, cfg), jobs, cfg["runner"]["workers"]):
                fh.write(json.dumps({"claim_id": r["claim_id"], "source": r["probability"]["source"], **res}) + "\n")
                fh.flush()
        except generate.UsageLimit as e:
            print(f"usage limit: {e}; run bakeoff again later (done claims are kept)")
            return 2
    (bo_dir / "bakeoff.json").write_text(json.dumps({**prov, "sample": len(pick)}, indent=2))
    return 0


NORAG = "norag:claude-sonnet-5-5"


def arms(a, cfg, prov) -> int:
    """The comparison arms of M4-10.6 on the bake-off sample: the LLM without retrieval (`norag:`, Sonnet with no passages, one
    regeneration, no template fallback recorded as its text). The template arm needs no call: `derived` adds it."""
    rows = read_jsonl(Path(a.run_dir) / "inputs.jsonl")
    pick = sample(rows, cfg)
    out = Path(a.run_dir) / "bakeoff" / "attempts.jsonl"
    done = {(r["claim_id"], r["strategy"]) for r in read_jsonl(out)}
    jobs = [r for r in pick if (r["claim_id"], NORAG) not in done]
    call = generate.cli_runner(cfg)
    print(f"arms: {len(pick)} claims, {len(jobs)} to run without retrieval")
    with out.open("a") as fh:
        try:
            for r, res in _parallel(lambda f: generate.run_strategy(NORAG.replace("norag:", "single:"), {**f, "passages": []},
                                                                    call, cfg), jobs, cfg["runner"]["workers"]):
                fh.write(json.dumps({"claim_id": r["claim_id"], "source": r["probability"]["source"], **res,
                                     "strategy": NORAG}) + "\n")
                fh.flush()
        except generate.UsageLimit as e:
            print(f"usage limit: {e}; run arms again later (done claims are kept)")
            return 2
    return 0


def _passages(r: dict, f: dict) -> list:
    return [] if r["strategy"].startswith("norag:") else (f.get("passages") or [])


def refresh(att: list[dict], rows: dict, cfg: dict) -> list[dict]:
    """The stored attempts re-checked with the current validator (a validator fix applies to every arm alike): `fails`,
    `first_pass` and the shipped text (the last attempt that passes, else the template)."""
    out = []
    for r in att:
        f = rows[r["claim_id"]]
        atts = [{**x, "fails": validate.check(x["text"], generate.numbers_view(f), _passages(r, f), cfg["max_words"])
                 if x.get("text") else x["fails"]} for x in r["attempts"]]
        # single / cascade ship the first attempt that passes; edit ships the editor's text
        cands = atts[-1:] if r["strategy"].startswith("edit:") else atts
        ship = next((x for x in cands if not x["fails"]), None)
        out.append({**r, "attempts": atts, "first_pass": not atts[0]["fails"], "kind": "llm" if ship else "template",
                    "text": ship["text"] if ship else None, "llm": ship["model"] if ship else None})
    return out


def derived(att: list[dict]) -> list[dict]:
    """`cascade:<sonnet>,<opus>` from the single arms' first attempts: the first model's text if it passed, else the second model's
    first attempt if it passed, else the template. Its time and tokens are the first attempt's plus the second's when it was needed."""
    by = {(r["claim_id"], r["strategy"]): r for r in att}
    out = []
    for (cid, s), r in by.items():
        if not s.startswith("single:claude-sonnet"):
            continue
        out.append({"claim_id": cid, "source": r["source"], "strategy": "template", "attempts": [], "first_pass": True,
                    "kind": "template", "text": None, "llm": None, "seconds": 0.0, "tokens": 0})
        o = by.get((cid, "single:claude-opus-5-5"))
        if o is None:
            continue
        a1, b1 = r["attempts"][0], o["attempts"][0]
        if not a1["fails"]:
            ship, secs, toks = a1, a1["seconds"], a1["tokens"]
        else:
            ship = b1 if not b1["fails"] else None
            secs, toks = a1["seconds"] + b1["seconds"], a1["tokens"] + b1["tokens"]
        out.append({"claim_id": cid, "source": r["source"], "strategy": "cascade:claude-sonnet-5-5,claude-opus-5-5",
                    "attempts": [a1] + ([b1] if a1["fails"] else []), "first_pass": not a1["fails"],
                    "kind": "llm" if ship else "template", "text": ship["text"] if ship else None,
                    "llm": ship["model"] if ship else None, "seconds": round(secs, 2), "tokens": toks})
    return out


def judge(a, cfg, prov) -> int:
    rows = {r["claim_id"]: r for r in read_jsonl(Path(a.run_dir) / "inputs.jsonl")}
    bo_dir = Path(a.run_dir) / "bakeoff"
    att = refresh(read_jsonl(bo_dir / "attempts.jsonl"), rows, cfg)
    att += derived(att)
    out = bo_dir / "judged.jsonl"
    done = {(r["claim_id"], r["text_sha256"]) for r in read_jsonl(out)}
    texts = {}
    for r in att:
        text = r["text"] if r.get("text") else template.text(rows[r["claim_id"]])
        texts[(r["claim_id"], generate.sha(text))] = (r["claim_id"], text)
    jobs = [v for k, v in sorted(texts.items()) if k not in done]
    call = generate.cli_runner(cfg)
    sysp = generate.prompt_text(cfg["prompts"]["judge"])
    model = cfg["judge_model"]

    def one(j):
        cid, text = j
        user = ("Inputs (JSON):\n" + json.dumps(generate.llm_input(rows[cid]), indent=1, default=str)
                + "\n\nExplanation:\n" + text)
        return call(model, sysp, user, generate.JUDGE_SCHEMA)

    print(f"judge: {len(jobs)} distinct texts")
    with out.open("a") as fh:
        try:
            for (cid, text), res in _parallel(one, jobs, cfg["runner"]["workers"]):
                fh.write(json.dumps({"claim_id": cid, "text_sha256": generate.sha(text), "scores": res["answer"],
                                     "error": res["error"], "seconds": res["seconds"], "tokens": res["tokens"]}) + "\n")
                fh.flush()
        except generate.UsageLimit as e:
            print(f"usage limit: {e}; run judge again later")
            return 2
    return 0


def _table(att: list[dict], rows: dict, J: dict, cfg: dict) -> list[dict]:
    tab = []
    for s in sorted({r["strategy"] for r in att}):
        rs = [r for r in att if r["strategy"] == s]
        scores, faith, shipped_ok = [], [], 0
        for r in rs:
            f = rows[r["claim_id"]]
            text = r["text"] if r.get("text") else template.text(f)
            sc = J.get((r["claim_id"], generate.sha(text)))
            if sc:
                scores.append(sum(sc[k] for k in ("faithfulness", "support", "clarity", "wording")) / 4)
                faith.append(sc["faithfulness"])
            shipped_ok += not validate.check(text, generate.numbers_view(f), _passages(r, f), cfg["max_words"])
        tab.append({"strategy": s, "claims": len(rs), "first_pass_rate": round(sum(r["first_pass"] for r in rs) / len(rs), 3),
                    "llm_shipped_rate": round(sum(r["kind"] == "llm" for r in rs) / len(rs), 3),
                    "shipped_pass_rate": round(shipped_ok / len(rs), 3),
                    "judge_mean": round(sum(scores) / len(scores), 3) if scores else None,
                    "faithfulness_mean": round(sum(faith) / len(faith), 3) if faith else None, "judged": len(scores),
                    "seconds_per_claim": round(sum(r["seconds"] for r in rs) / len(rs), 1),
                    "tokens_per_claim": round(sum(r["tokens"] for r in rs) / len(rs))})
    return tab


def report(a, cfg, prov) -> int:
    """The strategy rule picks among the LLM strategies (the bake-off's and the cascade); the arms `template` and `norag:` are
    reported but never picked. Ship rule (M4-10.6): the picked strategy ships if its mean faithfulness is not below the template's
    and all its shipped texts pass the validators; otherwise the template ships."""
    rows = {r["claim_id"]: r for r in read_jsonl(Path(a.run_dir) / "inputs.jsonl")}
    bo_dir = Path(a.run_dir) / "bakeoff"
    att = refresh(read_jsonl(bo_dir / "attempts.jsonl"), rows, cfg)
    att += derived(att)
    J = {(r["claim_id"], r["text_sha256"]): r["scores"] for r in read_jsonl(bo_dir / "judged.jsonl") if r["scores"]}
    tab = _table(att, rows, J, cfg)
    by_source = {src: _table([r for r in att if r["source"] == src], rows, J, cfg) for src in sorted({r["source"] for r in att})}
    cands = set(cfg["bakeoff"]["strategies"]) | {"cascade:claude-sonnet-5-5,claude-opus-5-5"}
    ok = [t for t in tab if t["strategy"] in cands and t["shipped_pass_rate"] == 1.0 and t["judge_mean"] is not None]
    best = max((t["judge_mean"] for t in ok), default=None)
    keep = [t for t in ok if best is not None and t["judge_mean"] >= best - 0.3]
    keep.sort(key=lambda t: t["seconds_per_claim"])
    pick = None
    if keep:
        fastest = keep[0]
        close = [t for t in keep if t["seconds_per_claim"] <= fastest["seconds_per_claim"] * 1.1]
        pick = min(close, key=lambda t: t["tokens_per_claim"])["strategy"]
    tpl = next((t for t in tab if t["strategy"] == "template"), None)
    pk = next((t for t in tab if t["strategy"] == pick), None)
    ships = "template"
    if pk and (tpl is None or tpl["faithfulness_mean"] is None or pk["faithfulness_mean"] >= tpl["faithfulness_mean"]):
        ships = pick
    rep = {**prov, "rule": cfg["bakeoff"]["rule"], "table": tab, "by_source": by_source, "picked": pick, "ships": ships}
    (bo_dir / "report.json").write_text(json.dumps(rep, indent=2))
    print(pd.DataFrame(tab).to_string(index=False))
    print(f"picked: {pick}; ships: {ships}")
    return 0


# ---- batch -------------------------------------------------------------------------------------------------------------------
def versions(cfg: dict, prov: dict, inputs_info: dict, strategy: str) -> dict:
    return {"prompt": f"{cfg['version']}:{prov['prompts_sha256']['generate'][:12]}", "strategy": strategy,
            "index": f"bm25:{inputs_info['inputs_sha256']['sentences'][:12]}", "explain_config": prov["config_sha256"][:12]}


# ---- seed ----------------------------------------------------------------------------------------------------------------------
# A new label or serving run moves `as_of` and some probabilities, and the API then serves the template for those claims. `seed`
# keeps every earlier explanation that still holds, so `batch` (which skips done claims) writes only the stale and missing ones.

def seed(a, cfg, prov) -> int:
    run = Path(a.run_dir)
    out = run / "explanations.jsonl"
    if read_jsonl(out):
        raise SystemExit(f"STOP: {out} already has lines; seed only a fresh run directory")
    if not a.seed_from:
        raise SystemExit("seed needs --seed-from <earlier run>/explanations.jsonl")
    facts = {r["claim_id"]: r for r in read_jsonl(run / "inputs.jsonl")}
    if not facts:
        raise SystemExit(f"STOP: {run / 'inputs.jsonl'} is empty; run retrieve (and attach) first")
    kept, why, tr_changed = [], {}, 0
    for r in read_jsonl(Path(a.seed_from)):
        reason = _seed_problem(r, facts.get(r["claim_id"]), cfg)
        if reason:
            why[reason] = why.get(reason, 0) + 1
            continue
        f = facts[r["claim_id"]]
        tr_changed += r["explanation"]["track_record"] != {"company": f["track_record"]["company"], "peer": f["track_record"]["peer"]}
        kept.append(r)
    with out.open("w") as fh:
        for r in kept:
            fh.write(json.dumps(r) + "\n")
    by_source = {}
    for r in kept:
        s = r["explanation"]["probability"]["source"]
        by_source[s] = by_source.get(s, 0) + 1
    done, todo = {r["claim_id"] for r in kept}, {}
    for cid, f in facts.items():
        if cid not in done:
            s = f["probability"]["source"]
            todo[s] = todo.get(s, 0) + 1
    info = {"seed_from": str(a.seed_from), "seed_from_sha256": sha256(Path(a.seed_from)), "claims_in_inputs": len(facts),
            "kept": len(kept), "kept_by_source": by_source, "dropped": dict(sorted(why.items())),
            "kept_with_other_track_record": tr_changed, "left_for_batch_by_source": todo}
    (run / "seed.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=1))
    return 0


def _seed_problem(r: dict, f: dict | None, cfg: dict) -> str | None:
    """Why an earlier explanation line does not hold for the new inputs, or None (it is kept)."""
    if f is None:
        return "claim_not_in_inputs"           # held out, or no probability shown any more
    e = r.get("explanation") or {}
    if e.get("kind") != "llm":
        return "not_llm"                       # an earlier template is not carried over: batch writes this run's own
    p = f["probability"]
    if e.get("probability") != {k: p[k] for k in ("p_fulfilled", "interval", "source", "as_of")}:
        return "probability_changed"
    if e.get("threshold") != f["threshold"]:
        return "threshold_changed"
    if validate.check(_unmark(e), generate.numbers_view(f), f.get("passages") or [], cfg["max_words"]):
        return "fails_a_validator_on_new_inputs"
    return None


def batch(a, cfg, prov) -> int:
    run = Path(a.run_dir)
    rows = read_jsonl(run / "inputs.jsonl")
    info = json.loads((run / "inputs.json").read_text())
    if a.only_source:
        rows = [r for r in rows if r["probability"]["source"] == a.only_source]
    out = run / "explanations.jsonl"
    done = {r["claim_id"] for r in read_jsonl(out)}
    todo = [r for r in rows if r["claim_id"] not in done]
    if a.limit:
        todo = todo[: a.limit]
    call = generate.cli_runner(cfg)
    ver = versions(cfg, prov, info, a.strategy)
    sch = schema.load()
    print(f"batch {a.strategy}: {len(todo)} to run, {len(done)} done")
    t, n = time.time(), 0
    with out.open("a") as fh:
        try:
            for f, res in _parallel(lambda f: generate.run_strategy(a.strategy, f, call, cfg), todo, a.workers or cfg["runner"]["workers"]):
                e = generate.explanation(f, res, cfg, ver)
                jsonschema.validate(e, sch)
                fh.write(json.dumps({"claim_id": f["claim_id"], "as_of": f["probability"]["as_of"],
                                     "first_pass": res["first_pass"], "llm_shipped": res["kind"] == "llm",
                                     "fails": [x["fails"] for x in res["attempts"]], "models": [x["model"] for x in res["attempts"]],
                                     "seconds": res["seconds"], "tokens": res["tokens"], "explanation": e}) + "\n")
                fh.flush()
                n += 1
                if n % 50 == 0:
                    print(f"  {n}/{len(todo)} in {time.time() - t:.0f} s", flush=True)
        except generate.UsageLimit as e:
            print(f"usage limit after {n}: {e}; run batch again later (done claims are kept)")
            return 2
    print(f"batch done: {n} in {time.time() - t:.0f} s")
    return 0


def check(a, cfg, prov) -> int:
    run = Path(a.run_dir)
    facts = {r["claim_id"]: r for r in read_jsonl(run / "inputs.jsonl")}
    sch = schema.load()
    ex = read_jsonl(run / "explanations.jsonl")
    errs, kinds = [], {"llm": 0, "template": 0}
    for r in ex:
        e = r["explanation"]
        f = facts[r["claim_id"]]
        try:
            jsonschema.validate(e, sch)
        except jsonschema.ValidationError as err:
            errs.append(f"{r['claim_id']}: schema {err.message[:80]}")
        p = f["probability"]
        if e["probability"] != {k: p[k] for k in ("p_fulfilled", "interval", "source", "as_of")} or e["threshold"] != f["threshold"]:
            errs.append(f"{r['claim_id']}: numbers differ from the facts")
        if e["kind"] == "llm" and validate.check(_unmark(e), generate.numbers_view(f), f.get("passages") or [], cfg["max_words"]):
            errs.append(f"{r['claim_id']}: shipped text fails a validator")
        kinds[e["kind"]] += 1
    first = sum(r["first_pass"] for r in ex)
    summary = {"explanations": len(ex), "claims_in_inputs": len(facts), "kinds": kinds, "first_pass": first,
               "errors": len(errs), "first_errors": errs[:10]}
    (run / "check.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=1))
    return 1 if errs else 0


def _unmark(e: dict) -> str:
    """The shipped text with its citation numbers removed (the validator reads `[P<n>]` markers; shipped texts carry `[<k>]`)."""
    import re
    return re.sub(r"\[\d+\]", "", e["text"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=["retrieve", "attach", "bakeoff", "arms", "judge", "report", "seed", "batch", "check"])
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--facts")
    ap.add_argument("--processed-dir")
    ap.add_argument("--drivers")
    ap.add_argument("--dynamic", help="predictions_dynamic.parquet: claim_id -> first_issue_id for the drivers")
    ap.add_argument("--batch", type=int, default=25, help="retrieve: companies per read of sentences.parquet")
    ap.add_argument("--strategy", default=None)
    ap.add_argument("--seed-from", help="seed: an earlier run's explanations.jsonl")
    ap.add_argument("--only-source", choices=["dynamic", "base_rate"], default=None)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=0)
    a = ap.parse_args(argv)
    cfg, prov = load_config(Path(a.config))
    if a.step in ("retrieve", "attach"):
        return {"retrieve": retrieve, "attach": attach}[a.step](a, cfg)
    return {"bakeoff": bakeoff, "arms": arms, "judge": judge, "report": report, "seed": seed, "batch": batch, "check": check}[a.step](a, cfg, prov)


if __name__ == "__main__":
    sys.exit(main())
