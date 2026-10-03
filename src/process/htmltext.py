"""HTML / iXBRL -> ordered text blocks.

One block = one line of the cleaned text. Block kinds:
  para   a paragraph-like run of text (block-level element boundaries and <br> end a block)
  table  one row of a data table, cells joined as `cell1 | cell2 | cell3`

What is dropped: <head>, <script>, <style>, <noscript>, <template>, inline-XBRL hidden headers
(<ix:header>, <ix:hidden>, <ix:references>, <ix:resources>), anything with `display:none`, images, comments.
Layout tables (no row with two or more non-empty cells, or tables that contain other tables) are not
linearised: their cells flow as ordinary paragraphs. Everything is deterministic for a fixed lxml/libxml2.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import lxml.html
from lxml import etree

BLOCK_TAGS = frozenset(
    "address article aside blockquote body caption center dd details dir div dl dt fieldset figcaption figure "
    "footer form h1 h2 h3 h4 h5 h6 header hgroup hr html legend li main menu nav ol p pre section summary ul "
    "table thead tbody tfoot tr td th".split()
)
SKIP_TAGS = frozenset(
    "head script style noscript template title meta link object embed iframe svg canvas button select option "
    "ix:header ix:hidden ix:references ix:resources xbrli:context".split()
)
_DISPLAY_NONE = re.compile(r"display\s*:\s*none", re.I)

# characters removed outright / mapped before whitespace collapsing
_DROP = dict.fromkeys(map(ord, "​‌‍⁠﻿­‎‏"), None)
_MAP = {ord("‑"): "-", ord("‐"): "-", ord("−"): "-", ord(" "): " ", ord(" "): " "}
_TRANS = {**_DROP, **_MAP}
_WS = re.compile(r"[\s -   　]+")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

_PAGE_NUM = re.compile(r"^(?:\d{1,3}|[ivx]{1,5}|[A-Z]-\d{1,3}|page \d+(?: of \d+)?)$", re.I)
_TOC_BACKLINK = re.compile(r"^(?:table\s+of\s+contents|index|back\s+to\s+(?:top|contents))$", re.I)
_PREFIX_CELLS = {"$", "US$", "(", "($", "($)", "€", "£", "¥", "•", "·", "●", "▪", "◦", "-$", "–$"}
_SUFFIX_CELLS = {")", "%", ")%", "%)", "x", "pts", "bp", "bps", "*", "**", "†", "‡", "(a)", "(1)", "(2)", "(3)"}
_BULLETS = {"•", "·", "●", "▪", "◦", "■", "□", "–", "-", "—", "*"}
LONG_CELL = 300  # a cell this long is prose, not a table value: such rows flow as paragraphs


@dataclass(slots=True)
class Block:
    text: str
    kind: str  # 'para' | 'table'
    table_id: int = -1  # sequence number of the data table (kind == 'table')
    doc: int = 0  # source document index inside a multi-document filing (8-K)


def norm(s: str) -> str:
    s = s.translate(_TRANS)
    if _CTRL.search(s):
        s = _CTRL.sub("", s)
    return _WS.sub(" ", s).strip()


def _hidden(el) -> bool:
    st = el.get("style")
    return bool(st) and _DISPLAY_NONE.search(st) is not None


def _is_skipped(el, tag: str) -> bool:
    return tag in SKIP_TAGS or (el.get("style") is not None and _hidden(el))


def cell_text(cell) -> str:
    """Visible text of one table cell on a single line (block boundaries inside the cell become spaces)."""
    parts: list[str] = []
    walker = etree.iterwalk(cell, events=("start", "end"))
    skipped = None
    for ev, el in walker:
        tag = el.tag
        if not isinstance(tag, str):
            continue
        if ev == "start":
            if _is_skipped(el, tag):
                skipped = el
                walker.skip_subtree()
                continue
            if tag in BLOCK_TAGS or tag == "br":
                parts.append(" ")
            if el.text:
                parts.append(el.text)
        else:
            if el is skipped:
                skipped = None
            elif tag in BLOCK_TAGS:
                parts.append(" ")
            if el is not cell and el.tail:
                parts.append(el.tail)
    return norm("".join(parts))


def _glue_cells(cells: list[str]) -> list[str]:
    """Rejoin `$` / `(` ... `)` / `%` fragments that financial tables split across cells."""
    out: list[str] = []
    pending = ""
    for c in cells:
        if not c:
            continue
        if c in _PREFIX_CELLS:
            pending += (c if c not in _BULLETS else c + " ")
            continue
        if c in _SUFFIX_CELLS and out:
            out[-1] += c
            continue
        out.append(pending + c)
        pending = ""
    if pending.strip():
        out.append(pending.strip())
    return out


def _table_rows(table) -> list[list[str]] | None:
    """Cell texts per row, or None when the table must flow (nested tables)."""
    if table.find(".//table") is not None:
        return None
    rows: list[list[str]] = []
    for tr in table.iter("tr"):
        cells = [cell_text(c) for c in tr if isinstance(c.tag, str) and c.tag in ("td", "th")]
        rows.append(cells)
    return rows


def _is_data_table(rows: list[list[str]]) -> bool:
    return any(sum(1 for c in r if c) >= 2 for r in rows)


def html_to_blocks(html: str, doc: int = 0) -> list[Block]:
    """Convert an HTML/iXBRL document (already a str, without SGML shell) to blocks."""
    from .sgml import strip_xml_decl

    html = strip_xml_decl(html)
    if not html.strip():
        return []
    parser = lxml.html.HTMLParser(remove_comments=True, remove_pis=True, huge_tree=True)
    root = lxml.html.fromstring(html, parser=parser)
    if root is None:
        return []
    blocks: list[Block] = []
    buf: list[str] = []
    n_tables = 0

    def flush() -> None:
        if buf:
            t = norm("".join(buf))
            buf.clear()
            if t:
                blocks.append(Block(t, "para", -1, doc))

    walker = etree.iterwalk(root, events=("start", "end"))
    skip_el = None
    for ev, el in walker:
        tag = el.tag
        if not isinstance(tag, str):
            continue
        if ev == "start":
            if _is_skipped(el, tag):
                flush()
                skip_el = el
                walker.skip_subtree()
                continue
            if tag == "table":
                flush()
                rows = _table_rows(el)
                if rows is not None and _is_data_table(rows):
                    tid = n_tables
                    n_tables += 1
                    for cells in rows:
                        glued = _glue_cells(cells)
                        if not glued:
                            continue
                        if max(len(c) for c in glued) > LONG_CELL:
                            # prose in a label/value layout (e.g. `(1) | We expect ...`): flow, do not linearise
                            for c in glued:
                                if c not in _BULLETS:
                                    blocks.append(Block(c, "para", -1, doc))
                        else:
                            blocks.append(Block(" | ".join(glued), "table", tid, doc))
                    skip_el = el
                    walker.skip_subtree()
                    continue
                continue  # layout / nested table: block container, cells flow
            if tag in BLOCK_TAGS or tag == "br":
                flush()
            if el.text:
                buf.append(el.text)
        else:
            if el is skip_el:
                skip_el = None
            elif tag in BLOCK_TAGS:
                flush()
            if el.tail:
                buf.append(el.tail)
    flush()
    return _drop_page_artifacts(merge_dropcaps(blocks))  # merge first: a lone `I` would look like a roman page number


def _drop_page_artifacts(blocks: list[Block]) -> list[Block]:
    """Remove lone page numbers and 'Table of Contents' back-links that interrupt running text."""
    out = []
    for b in blocks:
        if b.kind == "para" and len(b.text) <= 20 and (_PAGE_NUM.match(b.text) or _TOC_BACKLINK.match(b.text)):
            continue
        out.append(b)
    return out


_HTML_HINT = re.compile(r"<\s*(?:html|body|div|p|table|font|br|span|center|h[1-6]|ul|ol|li|pre)\b", re.I)


def looks_like_html(s: str) -> bool:
    return _HTML_HINT.search(s[:200000]) is not None


def plain_to_blocks(text: str, doc: int = 0) -> list[Block]:
    """Fallback for payloads without any HTML tag: blank-line separated paragraphs; a line with two or more
    runs of 3+ spaces is a fixed-width table row. (Not hit by the current raw layer; kept so new files do not
    need a code change.)"""
    blocks: list[Block] = []
    para: list[str] = []
    tid = -1
    in_table = False

    def flush() -> None:
        if para:
            t = norm(" ".join(para))
            para.clear()
            if t:
                blocks.append(Block(t, "para", -1, doc))

    for line in text.splitlines():
        if not line.strip():
            flush()
            in_table = False
            continue
        cols = [c for c in re.split(r"\s{3,}", line.strip()) if c]
        if len(cols) >= 3:
            flush()
            if not in_table:
                tid += 1
                in_table = True
            blocks.append(Block(" | ".join(norm(c) for c in cols), "table", tid, doc))
        else:
            in_table = False
            para.append(line)
    flush()
    return _drop_page_artifacts(merge_dropcaps(blocks))  # merge first: a lone `I` would look like a roman page number


def merge_dropcaps(blocks: list[Block]) -> list[Block]:
    """`I` + `tem 7.` split over two blocks by a drop-cap element (TSLA) -> one block `Item 7.`."""
    out: list[Block] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if (
            b.kind == "para" and len(b.text) == 1 and b.text.isupper() and i + 1 < len(blocks)
            and blocks[i + 1].text[:3].lower() in ("tem", "art")
        ):
            nxt = blocks[i + 1]
            out.append(Block(b.text + nxt.text, nxt.kind, nxt.table_id, nxt.doc))
            i += 2
            continue
        out.append(b)
        i += 1
    return out


def blocks_to_text(blocks: list[Block]) -> tuple[str, list[int], list[int]]:
    """Join blocks with one newline; return (text, starts, ends) where text[starts[i]:ends[i]] == blocks[i].text."""
    starts: list[int] = []
    ends: list[int] = []
    pos = 0
    for b in blocks:
        starts.append(pos)
        pos += len(b.text)
        ends.append(pos)
        pos += 1
    text = "\n".join(b.text for b in blocks)
    return text, starts, ends
