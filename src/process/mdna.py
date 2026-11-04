"""A2: locate the MD&A inside a cleaned 10-K / 10-Q, working on the block list (one block = one line).

Methods, in priority order (the first one that yields a span of at least MIN_SPAN chars wins):
  item_heading        a heading `Item 7.` (10-K) / `Item 2.` (10-Q) followed by "Management's Discussion ...".
                      Tolerates a drop-cap split `I tem 7` (TSLA) and table-row headings `Item 7. | Management's ...`.
  crossref_index      topic-organised filings (INTC, ILMN): there is no `Item 7` heading in the body, the filing
                      ends with a "Form 10-K Cross-Reference Index". The body-level title "Management's Discussion
                      and Analysis ..." (no Item number) starts the span, the market-risk heading ends it.
  narrative_analysis  reduced-disclosure registrants (DISH): "Management's Narrative Analysis of Results of
                      Operations" in place of the MD&A title.
  relaxed_heading     tried only when all of the above fail, so no filing they locate changes. Heading layouts of
                      D25 companies that `proc_20261030_r2` held: a heading split over several short blocks (ORC, one
                      word per block in CALM), one stray glyph before ITEM (THG "0ITEM 7", PN "fITEM 2."), "ITEM. 2"
                      (RES), "Items 2. and 3." (NTRS), a heading longer than HEAD_MAX (UTL), "Item 7" in a 10-Q (TASR),
                      a body titled "Financial Review" ended by the first statement (PNC 10-Q); a multi-cell
                      cross-reference row that names Item 8 is not an end (NBL). The note says which start matched.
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
    method: str  # item_heading | crossref_index | narrative_analysis | relaxed_heading | incorporated_by_reference | document_too_short | FAILED
    start_block: int | None = None
    end_block: int | None = None  # exclusive: first block NOT in the MD&A
    char_start: int | None = None
    char_end: int | None = None
    flag: str = ""  # '' | short | reduced_disclosure_format | word_per_block_layout (relaxed_heading only)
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
    relaxed = _locate_relaxed(blocks, starts_off, form)
    if relaxed is not None:
        s, e, kind = relaxed
        cs, ce = starts_off[s], starts_off[e] - 1
        # word_per_block_layout: located, but its sentences are mostly fragments of a few words (CALM 10-Qs from 2021)
        flag = "word_per_block_layout" if _word_per_block(blocks) else ("short" if ce - cs < SHORT_SPAN else "")
        return MdnaResult("relaxed_heading", s, e, cs, ce, flag, reduced, f"start: {kind}")
    notes.append(f"relaxed_heading: none >= {MIN_SPAN} chars")
    no_mdna = _no_mdna_here(blocks, starts_off, form)
    if no_mdna is not None:
        return MdnaResult(no_mdna[0], cover_reduced=reduced, note=no_mdna[1])
    return MdnaResult("FAILED", cover_reduced=reduced, note="; ".join(notes))


# ---- the stored document holds no MD&A (2026-11-04); the filing is kept, out of scope (filings.build) ----------------------------
NO_MDNA_METHODS = ("incorporated_by_reference", "document_too_short")
_ANNUAL_REPORT = re.compile(r"annual\s+report", re.I)


def _no_mdna_here(blocks: list[Block], starts_off: list[int], form: str) -> tuple[str, str] | None:
    """Tried after every method fails. `document_too_short`: the whole document is shorter than MIN_SPAN (ORC 2021: the stored object
    is the 10-K's Exhibit 21.1). `incorporated_by_reference`: a body MD&A heading followed, before the next item heading, by less
    than MIN_SPAN chars that refer to the Annual Report (PGR, VZ, SEB, RPM, SRE, BKS, SNBC, CSBK: the MD&A is in Exhibit 13, which
    raw/ does not store)."""
    total = starts_off[-1] + len(blocks[-1].text) if blocks else 0
    if total < MIN_SPAN:
        return "document_too_short", f"the stored document has {total} chars"
    not_end = {"7"} if form == "10-K" else {"2", "7"}
    for i, b in enumerate(blocks):
        if len(b.text) > RELAXED_HEAD_MAX or _toc_like(b) or not _START_RELAXED[form].match(b.text):
            continue
        j = next((k for k in range(i + 1, len(blocks)) if _heading_like(blocks[k])
                  and (m := _ITEM_NUM_RELAXED.match(blocks[k].text)) and m.group(1).lower() not in not_end), None)
        if j is None or starts_off[j] - starts_off[i] >= MIN_SPAN:
            continue
        between = " ".join(x.text for x in blocks[i + 1:j])
        if _ANNUAL_REPORT.search(between):
            return "incorporated_by_reference", between[:200]
    return None


# ---- relaxed_heading (see the module docstring) -------------------------------------------------------------------
JOIN_MAX_BLOCKS = 8     # a heading split over at most this many blocks
JOIN_PART_MAX = 60      # each joined block is this short
RELAXED_HEAD_MAX = 400  # a single-block heading may be this long (UTL: "... (MD&A) (Note references are to ...)")
WORD_LAYOUT_MEDIAN = 20  # median paragraph-block length (chars) below which a filing is laid out word by word
_ITEM_RELAXED = rf"[0-9a-z]?{_ITEM}s?\.?"  # one stray glyph before ITEM; "Items"; "ITEM."
_ITEM_NUM_RELAXED = re.compile(rf"^{_PART}{_ITEM_RELAXED}\s*(\d{{1,2}}[a-c]?)\b", re.I)
_START_RELAXED = {
    "10-K": re.compile(rf"^{_PART}{_ITEM_RELAXED}\s*7\b{_SEP}{_MDNA_TITLE}", re.I),
    # "Items 2. and 3. Management's ..." (NTRS); "Item 7" in a 10-Q (TASR)
    "10-Q": re.compile(rf"^{_PART}{_ITEM_RELAXED}\s*(?:2\b(?:\.?\s*(?:and|&)\s*3\b)?|7\b){_SEP}{_MDNA_TITLE}", re.I),
}
_FIN_REVIEW = re.compile(r"^financial\s+review$", re.I)
FIN_REVIEW_START = "Financial Review title"
_END_STATEMENT = re.compile(r"^consolidated\s+(?:income\s+statements?|statements?\s+of\s+(?:income|operations|earnings))$", re.I)


def _joined(blocks: list[Block], i: int) -> list[str]:
    """Block i's text, then block i joined with each of the next short blocks (a heading split over several lines)."""
    out = [blocks[i].text]
    if len(blocks[i].text) > JOIN_PART_MAX:
        return out
    parts = [blocks[i].text]
    for j in range(i + 1, min(len(blocks), i + JOIN_MAX_BLOCKS)):
        if len(blocks[j].text) > JOIN_PART_MAX:
            break
        parts.append(blocks[j].text)
        out.append(" ".join(parts))
    return out


_XREF_DASH = re.compile(rf"^{_PART}{_ITEM_RELAXED}\s*\d{{1,2}}[a-c]?\.?\s+[^|]+?\s[–—-]\s+\S", re.I)


def _xref_row(b: Block) -> bool:
    """A cross-reference table row near the MD&A heading (NBL): `Item 8. Financial Statements ... – Cash Flows | Liquidity ...`
    (more than one cell, the first cell holds more than the item label, no page number) or the one-cell `Item 8. Financial
    Statements and Supplementary Data – Note 5. ...` (a title, then " – " and the part referred to). A TOC row or
    `Item 7A. | Quantitative ...` is not one."""
    if b.kind != "table" or _toc_like(b):
        return False
    if _XREF_DASH.match(b.text):
        return True
    if " | " not in b.text:
        return False
    first = b.text.split(" | ", 1)[0]
    return not re.fullmatch(rf"{_PART}{_ITEM_RELAXED}\s*\d{{1,2}}[a-c]?[\s.:\-–—]*", first, re.I)


def _word_per_block(blocks: list[Block]) -> bool:
    """A filing laid out one word or a few per block (CALM 10-Qs from 2021): prose references ("Item 8", "Consolidated Financial
    Statements") then look like short headings."""
    paras = sorted(len(b.text) for b in blocks if b.kind == "para")
    return bool(paras) and paras[len(paras) // 2] < WORD_LAYOUT_MEDIAN


def _locate_relaxed(blocks: list[Block], starts_off: list[int], form: str) -> tuple[int, int, str] | None:
    not_end = {"7"} if form == "10-K" else {"2", "7"}  # the MD&A's own item numbers (a 10-Q may call it Item 7: TASR)
    caps_only = _word_per_block(blocks)  # then only an all-caps heading ends the span
    starts: dict[int, str] = {}
    item_ends: list[int] = []
    title_ends: list[int] = []
    for i, b in enumerate(blocks):
        texts = _joined(blocks, i)
        # PNC: the table row "Item 2. ... (MD&A)." heads a list of TOC rows (THG's body heading is a paragraph followed by its
        # MD&A contents list, and stays a start)
        toc_header = b.kind == "table" and i + 1 < len(blocks) and _toc_like(blocks[i + 1])
        if len(b.text) <= RELAXED_HEAD_MAX and _START_RELAXED[form].match(b.text) and not toc_header:
            starts[i] = "item heading"
        elif any(_START_RELAXED[form].match(t) for t in texts[1:]):
            starts[i] = "item heading split over blocks"
        elif _FIN_REVIEW.match(b.text):
            starts[i] = FIN_REVIEW_START
        if not _heading_like(b) or _xref_row(b):
            continue
        for t in texts:
            if caps_only and not t.isupper():
                continue
            m = _ITEM_NUM_RELAXED.match(t)
            if m and m.group(1).lower() not in not_end:
                item_ends.append(i)
                break
            if END_TITLE.match(t) or _END_STATEMENT.match(t):
                title_ends.append(i)
                break
    body = _prefer_body(sorted(starts), blocks)
    if not all(_toc_like(blocks[i]) for i in body):  # a body heading: a TOC row after it (THG's MD&A contents list) is not its end
        item_ends = [i for i in item_ends if not _toc_like(blocks[i])]
        title_ends = [i for i in title_ends if not _toc_like(blocks[i])]
    by_item = [i for i in body if starts[i] != FIN_REVIEW_START]
    by_title = [i for i in body if starts[i] == FIN_REVIEW_START]
    # as in the methods above: item-numbered ends first, a title only as the fallback (THG's MD&A has a market-risk
    # subsection before its ITEM 7A); "Financial Review" ends at the first statement (PNC 10-Q)
    for st, en in ((by_item, item_ends), (by_item, item_ends + title_ends), (by_title, title_ends)):
        span = _best_span(blocks, st, sorted(set(en) - set(body)), starts_off)
        if span is not None:
            return span[0], span[1], starts[span[0]]
    return None
