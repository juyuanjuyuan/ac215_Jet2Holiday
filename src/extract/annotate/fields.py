"""The label fields of M2-04 (docs/annotation/label_set.md): one place for names, allowed values and the mapping to schema v0.

A reading is one annotator's labels for one sentence: a list of propositions (usually one). Sentence-level fields
(is_forward_looking) live on proposition 1. Spreadsheet values are short words; `to_proposition` turns a proposition into a
schema-v0 record.
"""
from __future__ import annotations

import re

ROLES = ("prompt_example", "development_audit", "final_audit", "guideline_example")
ANNOTATOR_CODES = ("A", "B", "ADJ")  # ADJ = the adjudicated reading

YES_NO = ("yes", "no")
FAMILIES = ("revenue", "gross_margin", "capex", "other", "none")
BASES = ("GAAP", "non_GAAP", "unclear")
DIRECTIONS = ("increase", "decrease", "flat", "none")
PERIOD_KINDS = ("explicit", "relative", "vague", "none")
COMPARISONS = ("yoy", "qoq", "sequential", "level", "unspecified")
OPS = (">=", "<=", "=", "between")
UNITS = ("pct", "usd", "bps", "x", "count", "ratio_delta")
SCALES = ("units", "thousand", "million", "billion")
MAG_SOURCES = ("stated", "imputed", "none")
CONDITIONALITY = ("unconditional", "conditional", "unclear")
UNSCORABLE = ("not_forward_looking", "out_of_scope_metric", "non_gaap_basis", "no_target_period", "no_direction_or_magnitude",
              "no_comparison_base", "other")
CONFIDENCE = ("sure", "unsure")
SCALE_FACTOR = {"units": 1, "thousand": 1e3, "million": 1e6, "billion": 1e9}
PERIOD_RE = re.compile(r"^FY[0-9]{4}(Q[1-4]|H[12])?$")

# Label columns of the spreadsheet, in order: (column, allowed values or None for free text / numbers, help text).
LABEL_COLUMNS = [
    ("prop_n", None, "1 for the first proposition; add a row with the same item_id and 2, 3 ... for more"),
    ("is_forward_looking", YES_NO, "sentence level, on prop_n 1 only: does it state an expectation about a future period?"),
    ("metric_text", None, "the metric as written, e.g. 'net sales', 'adjusted gross margin'"),
    ("metric_family", FAMILIES, "revenue / gross_margin / capex / other / none"),
    ("basis", BASES, "GAAP only if the text or the metric is GAAP; non_GAAP for adjusted, organic, constant currency, excluding ..."),
    ("direction", DIRECTIONS, "increase / decrease / flat / none (level guidance without a direction word is none)"),
    ("target_period", None, "FY2018, FY2018Q2 or FY2018H2 in the company's fiscal calendar; empty if not determinable"),
    ("target_period_kind", PERIOD_KINDS, "explicit (named), relative ('next quarter'), vague ('long term'), none"),
    ("comparison", COMPARISONS, "yoy / qoq / sequential / level / unspecified"),
    ("base_period", None, "the period compared against, same format; empty if not stated or not applicable"),
    ("magnitude_op", OPS, ">= / <= / = / between; empty if no magnitude"),
    ("value", None, "number as written (with scale below); a range midpoint is computed, leave empty for between"),
    ("low", None, "range low, for between"),
    ("high", None, "range high, for between"),
    ("unit", UNITS, "pct (5 = 5%) / usd / bps / x / count / ratio_delta"),
    ("scale", SCALES, "for usd and count: units / thousand / million / billion"),
    ("magnitude_source", MAG_SOURCES, "stated (number in text) / imputed (a word like 'mid-single-digit') / none"),
    ("conditionality", CONDITIONALITY, "conditional if it depends on a stated assumption ('assuming', 'if', 'subject to')"),
    ("unscorable_reason", UNSCORABLE, "first applicable reason it cannot be scored against XBRL; empty if scorable"),
    ("span_text", None, "the exact words of the sentence that carry this proposition (copy-paste)"),
    ("confidence", CONFIDENCE, "sure / unsure"),
    ("notes", None, "anything unclear; required when confidence is unsure"),
]
LABEL_NAMES = [c for c, _, _ in LABEL_COLUMNS]
ENUMS = {c: v for c, v, _ in LABEL_COLUMNS if v}
# Fields compared between readings and scored against extractors (proposition 1 of a sentence; docs/annotation/label_set.md).
COMPARED = ("is_forward_looking", "metric_family", "basis", "direction", "target_period", "target_period_kind", "comparison",
            "base_period", "magnitude_op", "unit", "magnitude_source", "conditionality", "unscorable_reason", "n_propositions")


def tier(p: dict) -> int:
    """Resolvability tier of schema v0 from the labels: 3 direction or level + magnitude + explicit period; 2 direction + period;
    1 direction with a vague period; 0 otherwise or not forward-looking."""
    if p.get("is_forward_looking") != "yes":
        return 0
    has_dir = p.get("direction") in ("increase", "decrease", "flat") or p.get("comparison") == "level"
    has_mag = p.get("magnitude_source") in ("stated", "imputed")
    kind = p.get("target_period_kind")
    if has_dir and has_mag and kind == "explicit" and p.get("target_period"):
        return 3
    if has_dir and kind in ("explicit", "relative"):
        return 2
    if has_dir and kind == "vague":
        return 1
    return 0


def to_proposition(item: dict, p: dict, export_id: str, annotator: str) -> dict:
    """One labelled proposition -> a schema-v0 record. `item` is the manifest/export row (sent_id, cik, accession, form, ...);
    `p` the validated proposition (numbers already scaled); the sentence-level is_forward_looking is copied onto every proposition."""
    span = p.get("span_text") or item["text"]
    start = item["text"].find(span) if p.get("span_text") else 0
    fls = p["is_forward_looking"] == "yes"
    mag_none = p.get("magnitude_source") in (None, "none")
    return {
        "schema_version": "v0",
        "proposition_id": f"{item['sent_id']}#{p['prop_n']}",
        "cik": item["cik"],
        "source": {"doc_type": item["form"], "accession": item["accession"], "sent_id": item["sent_id"], "t0_date": item["t0_date"],
                   "section": item["section"], "char_start": item["char_start"] + max(start, 0),
                   "char_end": item["char_start"] + max(start, 0) + len(span)},
        "raw_span": span,
        "is_forward_looking": fls,
        "metric": {"family": p.get("metric_family") or "none", "concept": None, "basis": p.get("basis") or "unclear"},
        "direction": p.get("direction") or "none",
        "target_period": {"label": p.get("target_period") or None, "kind": p.get("target_period_kind") or "none", "quarters_ahead": None},
        "comparison": {"type": p.get("comparison") or "unspecified", "base_period": p.get("base_period") or None},
        "magnitude": {"op": None if mag_none else p.get("magnitude_op"), "value": None if mag_none else p.get("value"),
                      "low": None if mag_none else p.get("low"), "high": None if mag_none else p.get("high"),
                      "unit": None if mag_none else p.get("unit"), "source": "none" if mag_none else p["magnitude_source"]},
        "conditionality": p.get("conditionality") or "unclear",
        "hedge_strength": None,
        "resolvability_tier": tier(p),
        "unscorable_reason": "not_forward_looking" if not fls else (p.get("unscorable_reason") or None),
        "extractor": {"name": "human_reference", "version": export_id, "model_id": None, "model_revision": None,
                      "provider": None, "parameters": {"annotator": annotator}},
    }
