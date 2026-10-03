"""A2: locate the MD&A inside a cleaned 10-K / 10-Q, working on the block list (one block = one line).

Methods, in priority order (the first one that yields a span of at least MIN_SPAN chars wins):
  item_heading        a heading `Item 7.` (10-K) / `Item 2.` (10-Q) followed by "Management's Discussion ...".
                      Tolerates a drop-cap split `I tem 7` (TSLA) and table-row headings `Item 7. | Management's ...`.
  crossref_index      topic-organised filings (INTC, ILMN): there is no `Item 7` heading in the body, the filing
                      ends with a "Form 10-K Cross-Reference Index". The body-level title "Management's Discussion
                      and Analysis ..." (no Item number) starts the span, the market-risk heading ends it.
  narrative_analysis  reduced-disclosure registrants (DISH): "Management's Narrative Analysis of Results of
                      Operations" in place of the MD&A title.
If none works the method is 'FAILED'. Nothing here falls back silently.

A candidate span runs from the start heading to the first following end heading. Table-of-contents rows are
harmless because their "first following end heading" is the next TOC row (tiny span); among the remaining
candidates the longest span wins.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .htmltext import Block

MIN_SPAN = 1500  # chars; shorter than this is not an MD&A (a TOC row, a cross-reference stub)
SHORT_SPAN = 15000  # below this the result is flagged `short` for human review (not a failure)
HEAD_MAX = 200  # a heading block is short

_APOS = "['’`´]"
_ITEM = r"i\s?t\s?e\s?m"  # tolerates drop-cap splits: "I tem 7", "I TEM 7"
_PART = r"(?:part\s+[iv]+[\s,.:\-–—|]*)?"
_SEP = r"[\s|.:\-–—]*"

_ITEM_NUM = re.compile(rf"^{_PART}{_ITEM}\s*(\d{{1,2}}[a-c]?)\b", re.I)


def _item_re(num: str, title: str) -> re.Pattern:
    return re.compile(rf"^{_PART}{_ITEM}\s*{num}\b{_SEP}{title}", re.I)


def _item_only_re(num: str) -> re.Pattern:
    """A heading block that holds only `Item 2` / `ITEM 7.` (the title sits in the next block: INTU)."""
    return re.compile(rf"^{_PART}{_ITEM}\s*{num}{_SEP}$", re.I)


_MDNA_TITLE = rf"(?:management{_APOS}?s?\s+discussion|md&a\b)"
_NARR_TITLE = rf"management{_APOS}?s?\s+narrative\s+analysis"

START_ITEM = {"10-K": _item_re("7", _MDNA_TITLE), "10-Q": _item_re("2", _MDNA_TITLE)}
START_NARR_ITEM = {"10-K": _item_re("7", _NARR_TITLE), "10-Q": _item_re("2", _NARR_TITLE)}
# body-level titles without an Item number (INTC: "MD&A - results of operations"; ILMN: "MANAGEMENT'S DISCUSSION & ANALYSIS")
ITEM_ONLY = {"10-K": _item_only_re("7"), "10-Q": _item_only_re("2")}
START_TITLE = re.compile(rf"^(?:{_MDNA_TITLE})(?:\s*(?:and|&)\s*analysis)?", re.I)
START_NARR_TITLE = re.compile(rf"^{_NARR_TITLE}", re.I)

END_TITLE = re.compile(
    r"^(?:quantitative\s+and\s+qualitative\s+disclosures?\s+(?:about|of|on|regarding)\s+market\s+risks?"
    r"|financial\s+statements\s+and\s+supplementary\s+data"
    r"|controls\s+and\s+procedures"
    r"|report\s+of\s+independent\s+registered\s+public\s+accounting\s+firm"
    r"|consolidated\s+financial\s+statements\b)",
    re.I,
)
_XREF_INDEX = re.compile(r"cross[\s\-]*reference\s+index|form\s+10-[kq]\s+cross", re.I)
_REDUCED = re.compile(r"reduced\s+disclosure\s+format", re.I)


@dataclass
class MdnaResult:
    method: str  # item_heading | crossref_index | narrative_analysis | FAILED
    start_block: int | None = None
    end_block: int | None = None  # exclusive: first block NOT in the MD&A
    char_start: int | None = None
    char_end: int | None = None
    flag: str = ""  # '' | short | reduced_disclosure_format
    cover_reduced: bool = False  # the cover carries a "reduced disclosure format" statement (co-registrant or not)
    note: str = ""

    @property
    def char_len(self) -> int | None:
        return None if self.char_start is None else self.char_end - self.char_start


_TOC_TAIL = re.compile(r"(?:\|\s*|\.{2,}\s*)(?:[A-Z]-)?\d{1,3}(?:\s*[,;\-–]\s*\d{1,3})*\s*$")


def _toc_like(b: Block) -> bool:
    """A table-of-contents entry: the heading text followed by a page number cell or dot leaders."""
    return bool(_TOC_TAIL.search(b.text))


def _prefer_body(cands: list[int], blocks: list[Block]) -> list[int]:
    """Drop table-of-contents entries when at least one real heading exists."""
    body = [i for i in cands if not _toc_like(blocks[i])]
    return body or cands


def _heading_like(b: Block) -> bool:
    return len(b.text) <= HEAD_MAX


def _is_item_end(b: Block, start_item: str) -> bool:
    """An `Item N` heading with a different item number (Item 7A, 8, 3, 4 ...). TOC rows count: that is
    what makes a table-of-contents candidate span only one row."""
    if not _heading_like(b):
        return False
    m = _ITEM_NUM.match(b.text)
    return bool(m) and m.group(1).lower() != start_item


def _is_title_end(b: Block, start_item: str) -> bool:
    return _heading_like(b) and (bool(END_TITLE.match(b.text)) or _is_item_end(b, start_item))


def _split_starts(blocks: list[Block], form: str, title: re.Pattern) -> list[int]:
    """`Item N` alone in a block, title in one of the next two blocks."""
    out = []
    for i, b in enumerate(blocks):
        if _heading_like(b) and ITEM_ONLY[form].match(b.text):
            for j in (i + 1, i + 2):
                if j < len(blocks) and _heading_like(blocks[j]) and title.match(blocks[j].text):
                    out.append(i)
                    break
    return out


def _best_span(blocks: list[Block], starts: list[int], ends: list[int], starts_off: list[int]) -> tuple[int, int] | None:
    best = None
    best_len = -1
    for s in starts:
        e = next((j for j in ends if j > s), None)
        if e is None:
            continue
        ln = starts_off[e] - starts_off[s]
        if ln >= MIN_SPAN and ln > best_len:
            best, best_len = (s, e), ln
    return best


def locate_mdna(blocks: list[Block], starts_off: list[int], ends_off: list[int], form: str) -> MdnaResult:
    """`blocks` after merge_dropcaps; starts_off/ends_off are the blocks' char offsets in the cleaned text."""
    if form not in ("10-K", "10-Q"):
        raise ValueError(form)
    item_id = "7" if form == "10-K" else "2"
    reduced = any(_REDUCED.search(b.text) for b in blocks[:150])

    cand_item = [i for i, b in enumerate(blocks) if _heading_like(b) and START_ITEM[form].match(b.text)]
    cand_item += _split_starts(blocks, form, START_TITLE)
    cand_item = _prefer_body(cand_item, blocks)
    cand_narr_item = [i for i, b in enumerate(blocks) if _heading_like(b) and START_NARR_ITEM[form].match(b.text)]
    cand_narr_item += _split_starts(blocks, form, START_NARR_TITLE)
    cand_narr_item = _prefer_body(cand_narr_item, blocks)
    cand_title = [i for i, b in enumerate(blocks) if b.kind == "para" and _heading_like(b) and START_TITLE.match(b.text)]
    cand_narr_title = [i for i, b in enumerate(blocks) if b.kind == "para" and _heading_like(b) and START_NARR_TITLE.match(b.text)]
    ends_item = [i for i, b in enumerate(blocks) if _is_item_end(b, item_id)]
    ends_title = [i for i, b in enumerate(blocks) if _is_title_end(b, item_id)]
    has_xref = any(_XREF_INDEX.search(b.text) for b in blocks if len(b.text) <= HEAD_MAX)

    # (method, start candidates, end candidates); item-based ends first, title-based ends as the fallback
    attempts = [
        ("item_heading", cand_item, ends_item),
        ("item_heading", cand_item, ends_title),
        ("crossref_index", cand_title, ends_title),
        ("narrative_analysis", cand_narr_item + cand_narr_title, ends_item),
        ("narrative_analysis", cand_narr_item + cand_narr_title, ends_title),
    ]
    notes = []
    for method, starts, ends in attempts:
        span = _best_span(blocks, sorted(starts), ends, starts_off)
        if span is None:
            notes.append(f"{method}: {len(starts)} start(s), {len(ends)} end(s), none >= {MIN_SPAN} chars")
            continue
        s, e = span
        cs, ce = starts_off[s], starts_off[e] - 1  # drop the newline that precedes the end heading
        flag = ""
        if method == "narrative_analysis":
            flag = "reduced_disclosure_format"
        elif ce - cs < SHORT_SPAN:
            flag = "short"
        note = ""
        if method == "crossref_index":
            note = "cross-reference index present" if has_xref else "title-only heading, no cross-reference index detected"
        return MdnaResult(method, s, e, cs, ce, flag, reduced, note)
    return MdnaResult("FAILED", cover_reduced=reduced, note="; ".join(notes))
