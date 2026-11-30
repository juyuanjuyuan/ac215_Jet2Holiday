"""Validators of an explanation text (M4-10.5). An LLM text is used only if every check passes; otherwise it is regenerated once,
then the template is used.

Checks (each failure is one string):
- `numbers`: every number in the text is one the inputs hold. Allowed are:
  - the shown probability and its interval;
  - the guidance values, at any of their usual scales;
  - the rates, k and n;
  - the drivers' effects;
  - the dates in the inputs;
  - numbers that occur in the cited sentences or in the claim's own sentence;
  - small counts (0-10).
- `citations`: every marker `[P<n>]` names a retrieved passage.
- `after_as_of`: no year after the as-of date's year; no hindsight phrasing ("turned out", "went on to", ...).
- `advice`: no buy, sell or hold language, and no price targets.
- `bad_faith`: no accusation (lie, mislead, fraud, ...).
- `length`: not empty, and at most `max_words` words.
"""
from __future__ import annotations

import re

NUM = re.compile(r"(?<![A-Za-z0-9])[-+]?\$?\d[\d,]*(?:\.\d+)?%?")
MARK = re.compile(r"\[P(\d+)\]")
YEAR = re.compile(r"\b(19|20)\d{2}\b")
HINDSIGHT = re.compile(r"\b(turned out|went on to|ultimately (?:reported|met|missed|delivered)|later reported|subsequently "
                       r"(?:reported|met|missed)|in hindsight|as it turned)\b", re.I)
ADVICE = re.compile(r"\b(buy|sell|hold rating|overweight|underweight|outperform|underperform|price target|undervalued|overvalued|"
                    r"investors should|should invest|investment opportunity|recommend(?:s|ed|ation)?)\b", re.I)
BAD_FAITH = re.compile(r"\b(lie|lied|lies|lying|mislead\w*|misled|deceiv\w*|decept\w*|fraud\w*|dishonest\w*|manipulat\w*|"
                       r"sandbag\w*)\b", re.I)
SMALL = {float(x) for x in range(0, 11)}


def _num(tok: str) -> float | None:
    t = tok.replace("$", "").replace(",", "").rstrip("%")
    try:
        return float(t)
    except ValueError:
        return None


def _scales(v: float) -> set[float]:
    """A value as a reader would write it: as is, in thousands, millions, billions, as a percentage of a fraction, rounded to 0-2
    decimals."""
    out = set()
    for x in (v, v / 1e3, v / 1e6, v / 1e9, v * 100):
        for d in (0, 1, 2):
            out.add(round(abs(x), d))
    return out


def allowed_numbers(facts: dict, passages: list[dict]) -> set[float]:
    vals: list[float] = []

    def add(v):
        if isinstance(v, bool) or v is None:
            return
        if isinstance(v, (int, float)):
            vals.append(float(v))
        elif isinstance(v, str):
            vals.extend(x for x in (_num(t) for t in NUM.findall(v)) if x is not None)
            vals.extend(float(t) for t in re.findall(r"\d+(?:\.\d+)?", v))     # digits inside labels such as FY2026
        elif isinstance(v, dict):
            for x in v.values():
                add(x)
        elif isinstance(v, (list, tuple)):
            for x in v:
                add(x)

    add({k: v for k, v in facts.items() if k not in ("passages",)})
    for p in passages:
        add(p.get("text"))
        add(p.get("accepted_on"))
    out = set(SMALL)
    for v in vals:
        out |= _scales(v)
    return out


def _counts(facts: dict) -> list[int]:
    tr = facts.get("track_record") or {}
    out = [facts.get("base_n")]
    for k in ("company", "peer"):
        r = tr.get(k) or {}
        out += [r.get("n"), r.get("k")]
    return [int(v) for v in out if isinstance(v, (int, float)) and not isinstance(v, bool)]


def check(text: str, facts: dict, passages: list[dict], max_words: int = 160) -> list[str]:
    fails: list[str] = []
    words = len(text.split())
    if not text.strip() or words > max_words:
        fails.append(f"length: {words} words")
    ok = allowed_numbers(facts, passages)
    body = MARK.sub("", text)
    bad = []
    for tok in NUM.findall(body):
        v = _num(tok)
        if v is None:
            continue
        if not any(round(abs(v), d) in ok for d in (0, 1, 2)):
            bad.append(tok)
    if bad:
        fails.append(f"numbers: {sorted(set(bad))[:5]}")
    n = len(passages)
    marks = [int(m) for m in MARK.findall(text)]
    if any(m < 1 or m > n for m in marks):
        fails.append(f"citations: {sorted(set(m for m in marks if m < 1 or m > n))}")
    as_of_year = int(str(facts["probability"]["as_of"])[:4])
    later = sorted({int(y.group(0)) for y in YEAR.finditer(body)} - set(range(1900, as_of_year + 1)))
    # a fiscal year label may run past the as-of year (FY2026 guidance given in 2025): allowed when the inputs name it
    named = {int(y) for y in re.findall(r"(?:19|20)\d{2}", str(facts.get("target_period") or ""))}
    # a count in the inputs (n = 2083 claims) is not a year
    counts = {float(v) for v in _counts(facts)}
    later = [y for y in later if y not in named and float(y) not in counts]
    if later:
        fails.append(f"after_as_of: years {later}")
    if HINDSIGHT.search(text):
        fails.append(f"after_as_of: {HINDSIGHT.search(text).group(0)!r}")
    t = re.sub(r"not investment advice", "", text, flags=re.I)
    if ADVICE.search(t):
        fails.append(f"advice: {ADVICE.search(t).group(0)!r}")
    if BAD_FAITH.search(text):
        fails.append(f"bad_faith: {BAD_FAITH.search(text).group(0)!r}")
    return fails
