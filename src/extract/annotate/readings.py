"""Validate filled sheet rows and turn them into readings: one reading = one annotator's propositions for one sentence.

Every rule here is stated in docs/annotation/guideline.md. A sheet with any error is rejected as a whole (the annotator fixes it);
the error list names the sheet row and the column.
"""
from __future__ import annotations

from collections import defaultdict

from .fields import ENUMS, LABEL_NAMES, PERIOD_RE, SCALE_FACTOR

REQUIRED_IF_FLS = ("metric_family", "basis", "direction", "target_period_kind", "comparison", "magnitude_source", "conditionality",
                   "span_text", "confidence")
MAG_FIELDS = ("magnitude_op", "value", "low", "high", "unit", "scale")


def _num(v: str | None, where: str, errs: list[str]) -> float | None:
    if v is None:
        return None
    try:
        return float(str(v).replace(",", "").replace("%", "").replace("$", ""))
    except ValueError:
        errs.append(f"{where}: not a number: {v!r}")
        return None


def check_proposition(d: dict, sentence: str, where: str) -> tuple[dict, list[str]]:
    """One sheet row -> (proposition with typed values, errors)."""
    errs: list[str] = []
    p = {k: d.get(k) for k in LABEL_NAMES}  # context columns and helper columns are never part of a reading
    for col, allowed in ENUMS.items():
        v = p.get(col)
        if v is not None and v not in allowed:
            errs.append(f"{where} {col}: {v!r} not in {list(allowed)}")
    try:
        p["prop_n"] = int(float(p.get("prop_n") or 0))
    except ValueError:
        errs.append(f"{where} prop_n: not an integer: {p.get('prop_n')!r}")
        p["prop_n"] = 0
    if p["prop_n"] < 1:
        errs.append(f"{where} prop_n: must be 1, 2, ...")
    for col in ("target_period", "base_period"):
        if p.get(col) is not None and not PERIOD_RE.match(p[col]):
            errs.append(f"{where} {col}: {p[col]!r} is not FY2018 / FY2018Q2 / FY2018H2")
    if p.get("confidence") == "unsure" and not p.get("notes"):
        errs.append(f"{where} notes: required when confidence is unsure")
    span = p.get("span_text")
    if span is not None and span not in sentence:
        errs.append(f"{where} span_text: not an exact substring of the sentence")
    for col in ("value", "low", "high"):
        p[col] = _num(p.get(col), f"{where} {col}", errs)
    return p, errs


def check_magnitude(p: dict, where: str) -> list[str]:
    errs = []
    src = p.get("magnitude_source")
    if src in (None, "none"):
        filled = [c for c in MAG_FIELDS if p.get(c) is not None]
        if filled:
            errs.append(f"{where}: magnitude_source is none/empty but {filled} are filled")
        return errs
    if p.get("magnitude_op") is None or p.get("unit") is None:
        errs.append(f"{where}: magnitude_source {src} needs magnitude_op and unit")
    if p.get("magnitude_op") == "between":
        if p.get("low") is None or p.get("high") is None:
            errs.append(f"{where}: between needs low and high")
        elif p["low"] > p["high"]:
            errs.append(f"{where}: low > high")
    elif p.get("magnitude_op") is not None and p.get("value") is None:
        errs.append(f"{where}: {p['magnitude_op']} needs value")
    if p.get("unit") in ("usd", "count"):
        if p.get("scale") is None:
            errs.append(f"{where}: unit {p['unit']} needs scale (units / thousand / million / billion)")
    elif p.get("scale") not in (None, "units"):
        errs.append(f"{where}: scale applies only to usd and count")
    return errs


def finalize(p: dict) -> dict:
    """Apply scale and the range midpoint; drop the scale column."""
    f = SCALE_FACTOR.get(p.get("scale") or "units", 1)
    for col in ("value", "low", "high"):
        if p.get(col) is not None:
            p[col] = p[col] * f
    if p.get("magnitude_op") == "between" and p.get("low") is not None and p.get("high") is not None:
        p["value"] = (p["low"] + p["high"]) / 2
    p.pop("scale", None)
    return p


def build_readings(rows: list[dict], items: dict[str, dict], annotator: str, expected: set[str] | None = None) -> tuple[dict, list[str]]:
    """Sheet rows -> ({sent_id: [propositions sorted by prop_n]}, errors). `expected`: the sent_ids this sheet must cover."""
    errs: list[str] = []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for d in rows:
        sid = d["item_id"]
        where = f"row {d['_row']}"
        if sid not in items:
            errs.append(f"{where}: item_id {sid} is not in the manifest")
            continue
        if annotator not in ("ADJ",) and annotator not in items[sid]["readings"]:
            errs.append(f"{where}: item_id {sid} is not assigned to annotator {annotator}")
        p, e = check_proposition(d, items[sid]["text"], where)
        errs += e
        p["_where"] = where
        grouped[sid].append(p)
    out = {}
    for sid, props in sorted(grouped.items()):
        props.sort(key=lambda p: p["prop_n"])
        ns = [p["prop_n"] for p in props]
        where = props[0]["_where"]
        if ns != list(range(1, len(ns) + 1)):
            errs.append(f"{where} ({sid}): prop_n must be 1..{len(ns)} without gaps or repeats, got {ns}")
        first = props[0]
        fls = first.get("is_forward_looking")
        if fls is None:
            errs.append(f"{where} ({sid}): is_forward_looking is required on prop_n 1")
        for p in props[1:]:
            if p.get("is_forward_looking") not in (None, fls):
                errs.append(f"{p['_where']} ({sid}): is_forward_looking is a sentence field; leave it empty or equal to prop_n 1")
            p["is_forward_looking"] = fls
        if fls == "no":
            if len(props) > 1:
                errs.append(f"{where} ({sid}): a sentence that is not forward-looking has exactly one row")
            filled = [c for c in LABEL_NAMES if c not in ("prop_n", "is_forward_looking", "confidence", "notes") and first.get(c) is not None]
            if filled:
                errs.append(f"{where} ({sid}): not forward-looking, so leave {filled} empty")
        elif fls == "yes":
            for p in props:
                miss = [c for c in REQUIRED_IF_FLS if p.get(c) is None]
                if miss:
                    errs.append(f"{p['_where']} ({sid}): forward-looking proposition needs {miss}")
                errs += check_magnitude(p, f"{p['_where']} ({sid})")
                if p.get("basis") == "non_GAAP" and p.get("unscorable_reason") is None:
                    errs.append(f"{p['_where']} ({sid}): non_GAAP basis needs unscorable_reason non_gaap_basis (or an earlier reason)")
        out[sid] = [finalize({k: v for k, v in p.items() if k != "_where"}) for p in props]
    if expected is not None:
        missing = sorted(expected - set(out))
        if missing:
            errs.append(f"{len(missing)} assigned item(s) have no row, e.g. {missing[:3]}")
    return out, errs


def first_labels(props: list[dict]) -> dict:
    """The compared fields of a reading: proposition 1 plus the number of propositions."""
    p = props[0]
    out = {k: p.get(k) for k in ("is_forward_looking", "metric_family", "basis", "direction", "target_period", "target_period_kind",
                                 "comparison", "base_period", "magnitude_op", "unit", "magnitude_source", "conditionality",
                                 "unscorable_reason")}
    if out["is_forward_looking"] == "no":
        out = {k: (v if k == "is_forward_looking" else None) for k, v in out.items()}
        out["unscorable_reason"] = "not_forward_looking"
    out["n_propositions"] = str(len(props)) if p.get("is_forward_looking") == "yes" else "0"
    return out
