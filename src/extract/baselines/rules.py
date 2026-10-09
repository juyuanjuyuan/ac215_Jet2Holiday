"""B0: rule-based proposition parser. Maps the rule features of processed/ sentences to schema v0, field by field.

Deterministic, no model. Each mapping is a stated rule (README "B0 field mapping"), not a learned one; the error analysis
(M2-05.8) says where they fail. B1 reuses `parse` for every field except the forward-looking decision.
"""
from __future__ import annotations

import re

NAME = "b0_rules"
VERSION = "0.1.0"

PRIORITY_FAMILIES = ("revenue", "gross_margin", "capex")   # schema families with their own enum value; anything else -> "other"
IN_SCOPE_TO_FAMILY = {"revenue_growth": "revenue", "gross_margin": "gross_margin"}

RE_YOY = re.compile(r"\b(year[- ]over[- ]year|y/y|yoy|from (the )?(prior|previous|last) year|compared (to|with) (the )?(prior|previous|last|same)[- ](fiscal )?(year|quarter of))", re.I)
RE_QOQ = re.compile(r"\b(sequential(ly)?|quarter[- ]over[- ]quarter|q/q|qoq|from (the )?(prior|previous|last) quarter)", re.I)
RE_NON_GAAP = re.compile(r"\b(non[- ]gaap|adjusted|excluding|ex-|constant currency|organic|pro forma)", re.I)
RE_GAAP = re.compile(r"\bgaap\b", re.I)
RE_AT_LEAST = re.compile(r"\b(at least|or more|or higher|or better|in excess of|exceed(s|ing)?|more than|greater than|above)\b", re.I)
RE_AT_MOST = re.compile(r"\b(up to|or less|or lower|no more than|less than|at most|below|not (to )?exceed)\b", re.I)
RE_FY = re.compile(r"^(?:fiscal|year:)\s*(\d{4})$", re.I)
MAG_UNITS = ("pct", "bps", "usd", "x")


def metric_family(row: dict) -> str:
    fam = IN_SCOPE_TO_FAMILY.get(row.get("in_scope_metric") or "none")
    if fam:
        return fam
    present = [m.get("family") for m in (row.get("metric_candidates") or [])]
    for f in PRIORITY_FAMILIES:
        if f in present:
            return f
    return "other" if present else "none"


def basis(text: str) -> str:
    if RE_NON_GAAP.search(text):
        return "non_GAAP"
    if RE_GAAP.search(text):
        return "GAAP"
    return "unclear"


def comparison_type(row: dict) -> str:
    text = row["text"]
    if RE_YOY.search(text):
        return "yoy"
    if RE_QOQ.search(text):
        return "qoq"
    if row.get("level_guidance_flag"):
        return "level"
    return "unspecified"


def target_label(row: dict) -> str | None:
    """FY label only when a fiscal year is named ('fiscal 2018', 'year:2021'); quarters and halves are left to later extractors."""
    years = sorted({int(m.group(1)) for c in (row.get("future_time_cue") or []) if (m := RE_FY.match(str(c).strip()))})
    return f"FY{years[0]}" if len(years) == 1 else None


def magnitude(row: dict) -> dict:
    nums = [n for n in (row.get("numbers") or []) if n.get("unit") in MAG_UNITS or n.get("is_band")]
    if not nums:
        return {"op": None, "value": None, "low": None, "high": None, "unit": None, "source": "none"}
    n = nums[0]   # first quantified number; multi-number sentences are a known B0 limit (README)
    text = row["text"]
    if n.get("is_range") or n.get("is_band"):
        op = "between"
    elif RE_AT_LEAST.search(text):
        op = ">="
    elif RE_AT_MOST.search(text):
        op = "<="
    else:
        op = "="
    return {"op": op, "value": n.get("value"), "low": n.get("low"), "high": n.get("high"), "unit": n.get("unit"),
            "source": "imputed" if n.get("is_band") else "stated"}


def direction(row: dict) -> str:
    d = row.get("direction_cue") or "none"
    return d if d in ("increase", "decrease", "flat") else "none"


def parse(row: dict, is_forward_looking: bool | None = None, fls_specificity: str | None = None,
          extractor: dict | None = None) -> dict:
    """One schema-v0 record for one sentence. is_forward_looking defaults to the rule decision (`is_candidate_fls`)."""
    fls = bool(row["is_candidate_fls"]) if is_forward_looking is None else bool(is_forward_looking)
    qa = row.get("horizon_quarters_heuristic")
    return {
        "schema_version": "v0",
        "proposition_id": f"{row['sent_id']}#0",
        "cik": row["cik"],
        "source": {"doc_type": row["form"], "accession": row["accession"], "sent_id": row["sent_id"], "t0_date": row["t0_date"],
                   "section": row["section"], "char_start": int(row["char_start"]), "char_end": int(row["char_end"])},
        "raw_span": row["text"],
        "is_forward_looking": fls,
        "fls_specificity": fls_specificity,
        "metric": {"family": metric_family(row), "concept": None, "basis": basis(row["text"])},
        "direction": direction(row),
        "target_period": {"label": target_label(row), "kind": row.get("horizon_kind") or "none",
                          "quarters_ahead": None if qa is None or qa < 0 else float(qa)},
        "comparison": {"type": comparison_type(row), "base_period": None},
        "magnitude": magnitude(row),
        "conditionality": "conditional" if row.get("is_conditional_heuristic") else "unconditional",
        "hedge_strength": None if row.get("hedge_proxy") is None else round(float(row["hedge_proxy"]), 6),
        # pre_tier is specificity only; a sentence judged not forward-looking cannot be resolved
        "resolvability_tier": int(row["pre_tier"]) if fls else 0,
        "extractor": extractor or {"name": NAME, "version": VERSION, "model_id": None, "model_revision": None, "scores": None},
    }
