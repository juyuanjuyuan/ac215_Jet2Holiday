"""Proposition schema v0 (schema/proposition.schema.json, ADR-0004): load and validate."""
from __future__ import annotations

import json
from functools import lru_cache

from jsonschema import Draft202012Validator, FormatChecker

from .common import SCHEMA


@lru_cache(maxsize=1)
def validator() -> Draft202012Validator:
    with open(SCHEMA) as f:
        schema = json.load(f)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def errors(record: dict) -> list[str]:
    """Empty list = valid. Messages carry the JSON path of the failing field."""
    out = []
    for e in sorted(validator().iter_errors(record), key=lambda e: list(e.absolute_path)):
        path = "/".join(str(p) for p in e.absolute_path) or "<root>"
        out.append(f"{path}: {e.message}")
    src = record.get("source") or {}
    if isinstance(src.get("char_start"), int) and isinstance(src.get("char_end"), int) and src["char_end"] <= src["char_start"]:
        out.append("source: char_end must be greater than char_start")
    return out
