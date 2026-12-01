"""The API's flat claim row: the resolver's verdict and numbers joined with the claim fields and source text of the extraction record.

Shared by the API (`main.py`, sample mode: the join runs at request time) and the serving-bundle builder (`bundle.py`, label-store
mode: the join runs once, offline). No FastAPI import here, so the builder does not need the web stack.
"""
from __future__ import annotations

from collections import namedtuple
from typing import Any

# Columns read from the resolver output (src/resolve/README.md). The label store keeps them unchanged (ADR-0023).
RESOLVER_COLUMNS = [
    "proposition_id", "cik", "accession", "t0_date", "comparison_type", "unit", "op", "conditionality", "verdict", "reason",
    "quantity", "guided_low", "guided_high", "realized", "base_revenue", "fact_accession", "resolved_at", "rule_version",
]
# unit of the realized number by the resolver's `quantity`
REALIZED_UNIT = {"level": "usd", "yoy_usd": "usd", "yoy_pct": "pct", "qoq_pct": "pct"}
# the flat row, in this order (also the column order of the bundle's claims.parquet)
FLAT_COLUMNS = [
    "proposition_id", "cik", "accession", "sent_id", "t0_date", "raw_span", "metric_family", "metric_text", "basis",
    "target_period", "target_period_kind", "comparison", "base_period", "op", "value", "low", "high", "unit", "conditionality",
    "unscorable_reason", "verdict", "verdict_reason", "realized_value", "base_value", "actual_unit", "fact_accession",
    "fact_filed_date", "resolver_version",
    # contract 1.4.0 (M4-05, ADR-0048): the verdict's source and evidence (ADR-0032), the directional verdict (ADR-0027), the tier;
    # null in sample mode (the resolver output has none of them) and for label stores older than the column
    *("extractor_tier", "verdict_source", "evidence_accession", "evidence_url", "evidence_quote", "withdrawal_accession",
      "withdrawal_sent_id", "withdrawal_quote", "dir_verdict", "dir_reason", "dir_direction", "retrieved_at", "content_hash"),
]
# label store columns copied unchanged into the flat row when the label store has them (src/resolve/README.md, label_store_v3 to v5)
OPTIONAL_LABEL_COLUMNS = ["extractor_tier", "verdict_source", "evidence_accession", "evidence_url", "evidence_quote",
                          "withdrawal_accession", "withdrawal_sent_id", "withdrawal_quote", "dir_verdict", "dir_reason", "dir_direction"]


_FlatBase = namedtuple("_FlatBase", FLAT_COLUMNS)


class FlatRow(_FlatBase):
    """A flat row with dict-style reads (`r["verdict"]`), stored as a tuple: 180k label-store rows take about a third of the memory
    of dicts (M3-05.2 measured 331 MB as dicts, over half of the Cloud Run service's 1 GiB)."""
    __slots__ = ()

    def __getitem__(self, key):
        return getattr(self, key) if isinstance(key, str) else tuple.__getitem__(self, key)


def flat_row(r: dict[str, Any], rec: dict[str, Any] | None) -> dict[str, Any]:
    """One flat row from a resolver row `r` (RESOLVER_COLUMNS) and its extraction record `rec` (schema v0; None if missing)."""
    rec = rec or {}
    src, metric, target = rec.get("source") or {}, rec.get("metric") or {}, rec.get("target_period") or {}
    comp, mag = rec.get("comparison") or {}, rec.get("magnitude") or {}
    return {
        "proposition_id": r["proposition_id"], "cik": r["cik"], "accession": r["accession"] or src.get("accession"),
        "sent_id": src.get("sent_id"), "t0_date": r["t0_date"] or src.get("t0_date"), "raw_span": rec.get("raw_span"),
        "metric_family": metric.get("family"), "metric_text": metric.get("concept"), "basis": metric.get("basis"),
        "target_period": target.get("label"), "target_period_kind": target.get("kind"),
        "comparison": comp.get("type") or r["comparison_type"], "base_period": comp.get("base_period"),
        "op": mag.get("op") or r["op"], "value": mag.get("value"), "low": mag.get("low"), "high": mag.get("high"),
        "unit": mag.get("unit") or r["unit"], "conditionality": rec.get("conditionality") or r["conditionality"],
        "unscorable_reason": rec.get("unscorable_reason"),
        "verdict": r["verdict"], "verdict_reason": r["reason"],
        "realized_value": r["realized"], "base_value": r["base_revenue"], "actual_unit": REALIZED_UNIT.get(r["quantity"]),
        "fact_accession": r["fact_accession"], "fact_filed_date": r["resolved_at"], "resolver_version": r["rule_version"],
        **{c: r.get(c) for c in OPTIONAL_LABEL_COLUMNS},
        # the label store copies the record's tier as extractor_tier; the resolver output (sample mode) has only the record's field
        "extractor_tier": r.get("extractor_tier") if r.get("extractor_tier") is not None else rec.get("resolvability_tier"),
        "retrieved_at": None, "content_hash": None,   # web evidence only: joined by the bundle builder from M4-13's evidence file
    }
