"""B3: rule-based, deterministic sentence features. No model, no network.

`sentence_features(text, ctx, para_safe)` returns every feature column of sentences.parquet that depends on the
sentence text. Lexicons live in src/process/lexicons/*.yaml (versioned); formulas are in the docstrings below and
in src/process/README.md.

pre_tier (pre-adjudication estimate of how specific a statement is; sampling and baselines only):
    0  safe-harbor boilerplate, OR no forward-looking cue, OR a cue without both a metric and a direction
    1  forward-looking cue + metric + direction, horizon vague or absent
    2  ... + clear horizon (explicit or relative), no quantified magnitude
    3  ... + clear horizon + quantified magnitude
It measures specificity only; whether the metric is one the project adjudicates is `in_scope_metric`.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from . import lex
from .horizon import parse_horizon
from .numbers import extract_numbers, has_quantified_magnitude

HELPER_FAMILIES = ("growth_word",)
_YEAR_RX = re.compile(r"\b(20\d\d)\b")


@dataclass
class Ctx:
    t0_year: int
    ref_end: dt.date | None  # end of the period the filing reports on (8-K: the quarter just reported)
    fye_m: int | None
    start_year_label: bool = False


def _uniq(seq):
    seen, out = set(), []
    for x in seq:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _choose_direction(n: str, anchor: int) -> tuple[str, list[str]]:
    d = lex.direction()
    best = None
    hits_out: list[str] = []
    for cat, tag in (("increase", "inc"), ("decrease", "dec"), ("flat", "flat")):
        hs = d.hits(n, cat)
        if not hs:
            continue
        hits_out += [f"{tag}:{h[2]}" for h in hs]
        dist, pos = min((abs(h[0] - anchor), h[0]) for h in hs)
        key = (dist, pos)
        if best is None or key < best[0]:
            best = (key, cat)
    return (best[1] if best else "none"), _uniq(hits_out)


def sentence_features(text: str, ctx: Ctx, para_safe: bool, is_table_row: bool = False) -> dict:
    n = lex.match_text(text)

    # --- FLS cues / future time -------------------------------------------------------------------
    fls = _uniq(h[3] for h in lex.fls_cues().hits(n))
    fut = [h[3] for h in lex.future_time().hits(n)]
    fut += [f"year:{y}" for y in _uniq(m.group(1) for m in _YEAR_RX.finditer(n)) if int(y) > ctx.t0_year]

    # --- boilerplate ------------------------------------------------------------------------------
    marks = {h[2] for h in lex.boilerplate()[0].hits(n)}
    boiler = min(1.0, len(marks) / 3.0)

    # --- metrics ----------------------------------------------------------------------------------
    fams = lex.metric_families()
    metric_hits: dict[str, list[tuple[int, str]]] = {}
    for fam, rx in fams.items():
        hs = [(m.start(), m.group(0)) for m in rx.finditer(n)]
        if hs:
            metric_hits[fam] = hs
    if "margin_other" in metric_hits and ("gross_margin" in metric_hits or "operating_margin" in metric_hits):
        del metric_hits["margin_other"]
    helper_growth = "growth_word" in metric_hits
    metric_candidates = [
        {"family": fam, "hits": _uniq(h[1] for h in hs)}
        for fam, hs in sorted(metric_hits.items()) if fam not in HELPER_FAMILIES
    ]
    anchors = [hs[0][0] for fam, hs in metric_hits.items() if fam not in HELPER_FAMILIES]
    anchor = min(anchors) if anchors else (n.find(fls[0]) if fls else 0)

    # --- direction --------------------------------------------------------------------------------
    direction_cue, direction_hits = _choose_direction(n, max(anchor, 0))

    # --- numbers / magnitude ----------------------------------------------------------------------
    numbers = extract_numbers(text, n)
    quant = has_quantified_magnitude(numbers)

    # --- horizon ----------------------------------------------------------------------------------
    hz = parse_horizon(n, ctx.ref_end, ctx.fye_m, ctx.start_year_label)
    hz_text = text[hz.cue[0]:hz.cue[1]] if hz.cue else None
    if hz.kind in ("explicit", "relative") and (hz.quarters is None or hz.quarters >= 1):
        fut.append(f"horizon:{hz.kind}")

    # --- tone -------------------------------------------------------------------------------------
    t = lex.tone()
    hedge = [h[2] for h in t.hits(n, "hedge")]
    boost = [h[2] for h in t.hits(n, "booster")]
    hedge_proxy = len(hedge) / (len(hedge) + len(boost) + 1.0)

    # --- conditionality ---------------------------------------------------------------------------
    cond = _uniq(h[3] for h in lex.conditional().hits(n))

    # --- scope + tier -----------------------------------------------------------------------------
    fam_names = {c["family"] for c in metric_candidates}
    if "gross_margin" in fam_names:
        in_scope = "gross_margin"
    elif "revenue" in fam_names and (
        (direction_cue != "none" or helper_growth or any(e["unit"] in ("pct", "bps") for e in numbers))
        if is_table_row else (direction_cue != "none" or helper_growth or quant)
    ):
        in_scope = "revenue_growth"  # a table row is only a growth statement if it shows a rate / direction, not just a line item
    else:
        in_scope = "none"
    is_safe = bool(para_safe)
    is_candidate = bool(fls) and not is_safe
    clear_h = hz.kind in ("explicit", "relative")
    has_metric, has_dir = bool(fam_names), direction_cue != "none"
    if is_safe or boiler >= 2 / 3 or not fls or not (has_metric and has_dir):
        tier = 0
    elif clear_h and quant:
        tier = 3
    elif clear_h:
        tier = 2
    else:
        tier = 1
    level_guidance = bool(is_candidate and has_metric and not has_dir and clear_h and quant)

    return {
        "fls_cues": fls,
        "future_time_cue": _uniq(fut),
        "is_safe_harbor": is_safe,
        "boilerplate_score": round(boiler, 4),
        "is_candidate_fls": is_candidate,
        "metric_candidates": metric_candidates,
        "in_scope_metric": in_scope,
        "direction_cue": direction_cue,
        "direction_hits": direction_hits,
        "numbers": numbers,
        "has_quantified_magnitude": quant,
        "horizon_cue_text": hz_text,
        "horizon_kind": hz.kind,
        "horizon_quarters_heuristic": hz.quarters,
        "hedge_cues": _uniq(hedge),
        "booster_cues": _uniq(boost),
        "n_hedge_hits": len(hedge),
        "n_booster_hits": len(boost),
        "hedge_proxy": round(hedge_proxy, 4),
        "conditional_cues": cond,
        "is_conditional_heuristic": bool(cond),
        "pre_tier": tier,
        "level_guidance_flag": level_guidance,
    }
