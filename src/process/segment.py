"""B1: sentence splitting that is safe for financial text.

Deterministic, rule-based. Returns (start, end) character spans into the block text with surrounding
whitespace excluded, so `block[start:end]` is the sentence and the caller can add the block's offset in the
cleaned text. Table rows are never split (one span for the whole row).

Do not split after: abbreviations (Inc., Corp., U.S., approx., e.g., No. 5, Fig. 2), initials (J. Smith),
month abbreviations before a digit (Dec. 31), a period followed by a lower-case letter, or the decimal point
of a number ($1.2 billion has no whitespace after the dot, so it is never a candidate).
"""
from __future__ import annotations

import re

from . import lex

# end punctuation (+ closing quotes/brackets), whitespace, then the first char of the next sentence
_CAND = re.compile(r"([.!?]+)([\"')\]”’]*)(\s+)(?=\S)")
_TOKEN_BEFORE = re.compile(r"([A-Za-z][A-Za-z.&\-]*|\d+)$")
_NEXT_WORD = re.compile(r"[\"'(\[“‘]*([A-Za-z0-9$]+)")


def _prev_token(s: str, end: int) -> str:
    """Token immediately before position `end` (the index of the first punctuation char)."""
    m = _TOKEN_BEFORE.search(s, max(0, end - 25), end)
    return m.group(1) if m else ""


def split_sentences(s: str, table_row: bool = False) -> list[tuple[int, int]]:
    n = len(s)
    if n == 0:
        return []
    if table_row:
        return [(0, n)] if s.strip() else []
    ab = lex.abbreviations()
    spans: list[tuple[int, int]] = []
    start = 0
    for m in _CAND.finditer(s):
        punct = m.group(1)
        p_end = m.start(1)  # index of the first punctuation char
        nxt = s[m.end(3):m.end(3) + 40]
        nw = _NEXT_WORD.match(nxt)
        next_word = nw.group(1) if nw else ""
        first = nxt[:1]
        if punct == ".":
            tok = _prev_token(s, p_end)
            tl = tok.lower().rstrip(".")
            # 1) next sentence cannot start with a lower-case letter
            if next_word and next_word[0].islower():
                continue
            # 2) enumerators: "1." "(a)." at the very start of the block
            if tok.isdigit() and len(tok) <= 2 and p_end - start <= len(tok) + 1:
                continue
            # 3) a single capital letter is an initial (J. Smith, U. S.)
            if len(tok) == 1 and tok.isupper():
                continue
            if tl in ab["always"] or tok.lower() in ab["always"]:
                continue
            if tl in ab["months"] and (first.isdigit() or (next_word[:1].isdigit() if next_word else False)):
                continue
            if tl in ab["ampm"] and next_word.lower() in ab["timezones"]:
                continue
            if tl in ab["corporate"] or tok.lower().rstrip(".") in ab["corporate"]:
                if next_word.lower() not in ab["starters"]:
                    continue
        # boundary accepted: the sentence ends after the closing quotes/brackets
        end = m.end(2)
        if end > start:
            spans.append((start, end))
        start = m.end(3)
    if start < n:
        spans.append((start, n))
    out = []
    for a, b in spans:
        while a < b and s[a].isspace():
            a += 1
        while b > a and s[b - 1].isspace():
            b -= 1
        if b > a and any(c.isalnum() for c in s[a:b]):
            out.append((a, b))
    return out
