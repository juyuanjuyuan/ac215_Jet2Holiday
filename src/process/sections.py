"""Block-level structure of a cleaned document: headings, safe-harbor paragraphs, Outlook / Guidance sections.

Used by the sentence stage (B). Everything is a rule on the block text (no model):

heading      a short paragraph (<= 100 chars, <= 14 words) without terminal sentence punctuation that is Title Case or
             ALL CAPS. Formatting (bold) is not available after cleaning, so this is a text heuristic.
safe_harbor  a paragraph with >= 2 distinct boilerplate markers (lexicons/boilerplate.yaml), or >= 1 marker within
             the 8 blocks after a safe-harbor heading ("Forward-Looking Statements", "Safe Harbor", ...).
outlook      blocks after an Outlook / Guidance heading (until the next unrelated heading, a safe-harbor heading,
             a document boundary, or 60 blocks), and the rows of a table whose own header row says Outlook / Guidance.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import lex
from .htmltext import Block

_STOP = frozenset("a an the of and for to in on with by at or as from vs per".split())
_OUTLOOK_HEAD = re.compile(
    r"\b(?:outlook|guidance|investor\s+update|financial\s+targets?|business\s+(?:outlook|update)|"
    r"(?:full[- ]year|fiscal(?:\s+year)?|annual|quarterly|first[- ]quarter|second[- ]quarter|third[- ]quarter|fourth[- ]quarter|q[1-4])\s+(?:expectations|targets|forecast|projections)|"
    r"forecast|expectations\s+for)\b",
    re.I,
)
_NOT_OUTLOOK_HEAD = re.compile(r"forward[- ]looking\s+statements?|safe\s+harbor|cautionary|non-gaap|reconciliation", re.I)
OUTLOOK_BUDGET = 60
SAFE_BUDGET = 8


def _short_special(t: str) -> bool:
    """Sentence-case section titles such as "Business outlook" / "Forward-looking statements"."""
    if len(t) > 60 or len(t.split()) > 7 or t[-1:] in ".!?;":
        return False
    tn = lex.match_text(t).strip()
    return bool(lex.boilerplate()[1].match(tn)) or bool(_OUTLOOK_HEAD.search(tn) and not _NOT_OUTLOOK_HEAD.search(tn))


def is_heading(b: Block) -> bool:
    t = b.text
    if b.kind != "para" or len(t) > 100 or len(t) < 3:
        return False
    if _short_special(t):
        return True
    if t[-1] in ".!?;" and not re.search(r"\b(?:inc|corp|co|ltd|u\.s)\.$", t, re.I):
        return False
    words = [w for w in re.split(r"\s+", t) if w]
    if len(words) > 14 or not any(c.isalpha() for c in t):
        return False
    alpha = [w for w in words if w[0].isalpha()]
    if not alpha:
        return False
    if t.isupper():
        return True
    content = [w for w in alpha if w.lower() not in _STOP]
    if not content:
        return False
    caps = sum(1 for w in content if w[0].isupper())
    return caps / len(content) >= 0.7


@dataclass(slots=True)
class BlockInfo:
    is_heading: bool = False
    safe: bool = False
    outlook: bool = False
    heading_text: str = ""
    n_markers: int = 0


def classify_blocks(blocks: list[Block]) -> list[BlockInfo]:
    markers, head_rx = lex.boilerplate()
    out: list[BlockInfo] = []
    outlook_left = 0
    safe_left = 0
    outlook_table = -1
    cur_heading = ""
    last_doc = blocks[0].doc if blocks else 0
    for b in blocks:
        if b.doc != last_doc:  # new source document: reset modes
            outlook_left = safe_left = 0
            outlook_table = -1
            cur_heading = ""
            last_doc = b.doc
        info = BlockInfo()
        t_norm = lex.match_text(b.text)
        heading = is_heading(b)
        if heading:
            info.is_heading = True
            if head_rx.match(t_norm.strip()):
                safe_left, outlook_left = SAFE_BUDGET, 0
            elif _OUTLOOK_HEAD.search(t_norm) and not _NOT_OUTLOOK_HEAD.search(t_norm):
                outlook_left, safe_left = OUTLOOK_BUDGET, 0
            else:
                outlook_left = 0
                safe_left = 0
            cur_heading = b.text[:120]
        elif b.kind == "table":
            if len(b.text) <= 150 and _OUTLOOK_HEAD.search(t_norm) and not _NOT_OUTLOOK_HEAD.search(t_norm):
                outlook_table = b.table_id
            elif outlook_table != b.table_id:
                outlook_table = -1
        info.heading_text = cur_heading
        if b.kind == "para" and not heading and len(b.text) >= 60:
            keys = {h[2] for h in markers.hits(t_norm)}
            info.n_markers = len(keys)
            if len(keys) >= 2 or (safe_left > 0 and len(keys) >= 1):
                info.safe = True
        if b.kind == "para" and not heading:
            if safe_left > 0:
                safe_left -= 1
        if outlook_left > 0 and not heading:
            info.outlook = True
            outlook_left -= 1
        if b.kind == "table" and outlook_table == b.table_id:
            info.outlook = True
        out.append(info)
    return out
