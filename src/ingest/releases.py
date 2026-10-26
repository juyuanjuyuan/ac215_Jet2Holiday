"""
Which 8-Ks filed without Item 2.02 are earnings releases or guidance updates (D14, ADR-0018).

Item 2.02 is where SEC rules put an earnings release, but some companies file theirs under Items 7.01, 8.01 or 9.01 only.
The raw audit (2026-09-29, F2) found 7 such releases and 18 AAL "Investor Relations Update" 8-Ks with guidance among the 50
companies. This module decides from the filing's own bytes: it reads the title area (the first 700 visible characters) of the
press-release exhibits (EX-99*, then EX-1*) or, when there is none, of the 8-K body.

  earnings  the title reports results for a period ("Reports Third Quarter 2019 Results", "Q3 2019 Revenues of $3.6 Billion",
            "Q2 2020 Update"), and is not a notice of a coming release ("... Conference Call Dates"), a recast of results
            already reported, or the results of a tender offer or a clinical trial
  guidance  the title issues, raises, lowers, reaffirms or updates guidance or an outlook, or is an "Investor (Relations) Update"
  None      anything else

Measured on the audit's hand-read data (tests/ingest/test_releases.py): of the 644 non-2.02 8-Ks the audit opened, 30 are
flagged (all 7 confirmed releases, all 18 AAL updates, 5 other guidance releases) and nothing the audit called a release is
missed. On the 2,091 8-K-2.02 releases already in raw/ (a recall proxy; some are not releases) 1,922 are flagged.
"""
from __future__ import annotations

import html
import re

RULE_VERSION = "release-title-v1"

PERIOD = (r"(?:first|second|third|fourth|1st|2nd|3rd|4th)[- ]quarter|q[1-4]|full[- ]year|fiscal(?: year)?(?: \d{4})?"
          r"|year[- ]end(?:ed)?|annual|quarterly|quarter|year")
VERB = r"(?:reports?|reported|announces?|announced|posts?|posted|delivers?|delivered|achieves?)"  # not "release": "Press Release"
RESULT = r"(?:results|earnings|revenues?|sales|net income|income|eps|profits?)"
MONEY_NOUN = r"(?:revenues?|sales|net income|eps|earnings per share|net bookings|operating income)"
QUARTER = r"(?:first|second|third|fourth|1st|2nd|3rd|4th)[- ]quarter|q[1-4]|full[- ]year|fiscal(?: year)?(?: \d{4})?|quarterly"
SEP = r"[^.•●·;:]"  # a title phrase does not cross a sentence end or a bullet

EARNINGS = re.compile(
    rf"\b{VERB}\b{SEP}{{0,140}}?\b(?:{PERIOD})\b{SEP}{{0,80}}?\b{RESULT}\b"           # Reports Third Quarter 2019 Results
    rf"|\b(?:{PERIOD})\b{SEP}{{0,60}}?\b(?:financial |operating )?results\b"           # Second Quarter Financial Results
    rf"|\bresults for (?:the )?(?:{PERIOD})"                                           # Financial Results for Fourth Quarter
    rf"|\bearnings (?:press )?release for the (?:{PERIOD})"                            # Earnings Release for the Quarter Ended
    rf"|\b(?:{QUARTER})\b{SEP}{{0,40}}?\b{MONEY_NOUN}\b{SEP}{{0,40}}?\$ ?\d"            # Quarterly revenue of $3.97 billion
    rf"|\b(?:(?:first|second|third|fourth)[- ]quarter|q[1-4]|full[- ]year)"
    rf"(?: (?:and (?:full[- ])?(?:fy|year) ?)?(?:fy)?\d{{4}})? update\b"                # Q2 2020 Update (shareholder deck)
    rf"|\bfellow shareholders\b.{{0,300}}?\b(?:quarter|q[1-4])\b", re.I)               # quarterly shareholder letter
# A notice about a coming release, or a restatement of results already reported: vetoes a match anywhere near it.
NEAR_VETO = re.compile(
    r"conference call|earnings call|webcast|reschedul|\bto (?:report|release|announce|host|discuss|issue)\b"
    r"|\bwill (?:report|release|announce|host|issue)\b|\bwill be (?:made available|released|reported|issued|announced)\b"
    r"|\b(?:release|call|report(?:ing)?) dates?\b|\bdates? (?:of|for)\b|\bschedule[sd]?\b|previously reported|recast|pro forma"
    r"|\bhistorical\b|\baccreti(?:on|ve)\b", re.I)
# Results that are operating statistics or study outcomes, not financial results: vetoes a match that contains it.
OPERATING_RESULTS = re.compile(r"\b(?:traffic|customer|subscriber|delivery|deliveries|production|clinical|trial|study)\s+results\b",
                               re.I)
# "Results" that are not financial results: vetoes only when it directly follows the matched words.
AFTER_VETO = re.compile(
    r"^\W*(?:of|from|in|on)\s+(?:\S+\s+){0,4}?(?:tender|exchange offer|consent|phase|clinical|trials?\b|study|studies"
    r"|annual meeting|vote|election)", re.I)
GUIDANCE = re.compile(
    r"investor (?:relations )?update|\b(?:guidance|outlook) update\b"
    rf"|\b(?:issues|issued|provides|provided|updates|updated|raises|raised|lowers|lowered|reaffirms|reaffirmed|increases"
    rf"|increased|narrows|narrowed|initiates|initiated|revises|revised|confirms|confirmed)\b{SEP}{{0,80}}?"
    rf"\b(?:guidance|outlook|expectations)\b",
    re.I)
# The SGML echo before a document's text: "EX-99.1 2 q32019pressrelease.htm ".
_ECHO = re.compile(r"^(?:\S+ ){0,3}?(?:EX-\S+|8-K)\s+\d+\s+\S+\s+", re.I)
TITLE_CHARS = 700

_DOC = re.compile(rb"<DOCUMENT>(.*?)</DOCUMENT>", re.S | re.I)
_TYPE = re.compile(rb"<TYPE>[ \t]*([^\s<]+)", re.I)
_SCRIPT = re.compile(r"(?is)<(script|style)\b.*?</\1>")
_TAG = re.compile(r"(?s)<[^>]+>")
_WS = re.compile(r"\s+")
DOC_BYTES = 400_000  # enough for the title of any exhibit; skips decoding embedded graphics
MAX_DOCS = 3


def visible_text(b: bytes, limit: int = 3000) -> str:
    t = b[:DOC_BYTES].decode("utf-8", "ignore")
    t = _TAG.sub(" ", _SCRIPT.sub(" ", t))
    return _WS.sub(" ", html.unescape(t)).strip()[:limit]


def title_area(text: str) -> str:
    return _ECHO.sub("", text, count=1)[:TITLE_CHARS]


def _earnings(h: str) -> re.Match | None:
    for m in EARNINGS.finditer(h):
        if (NEAR_VETO.search(h[max(0, m.start() - 80): m.end() + 80]) or AFTER_VETO.search(h[m.end(): m.end() + 80])
                or OPERATING_RESULTS.search(m.group(0))):
            continue
        return m
    return None


def classify_text(text: str) -> tuple[str | None, str]:
    """(release class, matched title words) for one document's visible text. When both kinds match, the one that starts
    first wins: the title comes before the body ("Investor Relations Update ... when the company reports quarterly results")."""
    h = title_area(text)
    hits = [(m.start(), cls, m.group(0)) for cls, m in (("earnings", _earnings(h)), ("guidance", GUIDANCE.search(h))) if m]
    if not hits:
        return None, ""
    _, cls, words = min(hits)
    return cls, words


def documents(submission: bytes) -> list[tuple[str, bytes]]:
    """(TYPE, bytes) of every <DOCUMENT> in a full EDGAR submission (.txt)."""
    out = []
    for d in _DOC.findall(submission):
        m = _TYPE.search(d)
        out.append(((m.group(1).decode("ascii", "ignore").upper() if m else ""), d))
    return out


def release_documents(docs: list[tuple[str, bytes]]) -> list[tuple[str, bytes]]:
    """The documents that can carry the release, in the order they are read: EX-99*, then EX-1* (not EX-10 and up), else the body."""
    ex99 = [d for d in docs if d[0].startswith("EX-99")]
    ex1 = [d for d in docs if re.fullmatch(r"EX-1(?:\.\d+)?", d[0])]
    picked = (ex99 + ex1)[:MAX_DOCS]
    if not picked:
        picked = [d for d in docs if d[0] == "8-K"][:1]
    return picked


def classify_submission(submission: bytes) -> dict:
    """Decision for one 8-K: {release_class, release_doc, release_match}; release_class is None when it is not a release."""
    for doc_type, body in release_documents(documents(submission)):
        cls, match = classify_text(visible_text(body))
        if cls:
            return {"release_class": cls, "release_doc": doc_type, "release_match": match[:120]}
    return {"release_class": None, "release_doc": "", "release_match": ""}
