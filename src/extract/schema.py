"""Proposition schema v0 (schema/proposition.schema.json, ADR-0004): load and validate.

    from src.extract import schema
    schema.errors(record)        # [] = valid; otherwise messages with the JSON path of each failing field
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA = Path(__file__).resolve().parent / "schema" / "proposition.schema.json"
SCHEMA_VERSION = "v0"


def schema_sha256() -> str:
    """sha256 of the schema file; an LLM extractor records it in extractor.schema_sha256."""
    return hashlib.sha256(SCHEMA.read_bytes()).hexdigest()


@lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def errors(record: dict) -> list[str]:
    """Empty list = valid. Adds the cross-field checks JSON Schema cannot express."""
    out = []
    for e in sorted(validator().iter_errors(record), key=lambda e: list(e.absolute_path)):
        path = "/".join(str(p) for p in e.absolute_path) or "<root>"
        out.append(f"{path}: {e.message}")
    src = record.get("source") or {}
    if isinstance(src.get("char_start"), int) and isinstance(src.get("char_end"), int) and src["char_end"] <= src["char_start"]:
        out.append("source: char_end must be greater than char_start")
    mag = record.get("magnitude") or {}
    if mag.get("op") == "between" and (mag.get("low") is None or mag.get("high") is None):
        out.append("magnitude: op 'between' needs low and high")
    if isinstance(mag.get("low"), (int, float)) and isinstance(mag.get("high"), (int, float)) and mag["low"] > mag["high"]:
        out.append("magnitude: low must not exceed high")
    if mag.get("source") == "none" and any(mag.get(k) is not None for k in ("op", "value", "low", "high", "unit")):
        out.append("magnitude: source 'none' needs op, value, low, high and unit to be null")
    if record.get("reaffirmation") and mag.get("source") not in (None, "none"):
        out.append("reaffirmation: a reaffirmation record is an empty shell; magnitude source must be 'none'")
    if record.get("duplicate_of") is not None and record.get("duplicate_of") == record.get("proposition_id"):
        out.append("duplicate_of: must point to another record")
    pid, sid = record.get("proposition_id", ""), src.get("sent_id")
    if sid and isinstance(pid, str) and not pid.startswith(f"{sid}#"):
        out.append("proposition_id: must start with source.sent_id + '#'")
    return out
