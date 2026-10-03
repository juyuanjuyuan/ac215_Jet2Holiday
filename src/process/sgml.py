"""SGML-level parsing of EDGAR documents: the <DOCUMENT> shell around some 10-K/10-Q primary docs, the
SEC edge-injected CDN <script> (audit finding F7), and the full-submission .txt of an 8-K.

Everything here works on bytes/str and is deterministic.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# F7: bot-management script injected by the SEC edge just before </body> (rotating path, 70 chars in the audit).
CDN_SCRIPT_RE = re.compile(r'<script[^>]*\bsrc="/[A-Za-z0-9_/=\-]{30,}"[^>]*>\s*</script>', re.I)

_SHELL_HEAD_RE = re.compile(
    r"\A\s*<DOCUMENT>\s*<TYPE>(?P<type>[^\n]*)\n"
    r"(?:<SEQUENCE>[^\n]*\n)?(?:<FILENAME>[^\n]*\n)?(?:<DESCRIPTION>[^\n]*\n)?<TEXT>[ \t]*\n?",
)
_SHELL_TAIL_RE = re.compile(r"\s*</TEXT>\s*</DOCUMENT>\s*\Z", re.I)
_XML_DECL_RE = re.compile(r"\A\s*<\?xml[^>]*\?>", re.I)


def decode_bytes(b: bytes) -> str:
    """UTF-8 first (every 10-K/10-Q/8-K document in raw/ decodes), cp1252 as the documented fallback."""
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252", errors="replace")


def strip_sgml_shell(s: str) -> tuple[str, bool, str | None]:
    """Remove the <DOCUMENT><TYPE>..<TEXT> ... </TEXT></DOCUMENT> wrapper. Returns (content, had_shell, type)."""
    m = _SHELL_HEAD_RE.match(s)
    if not m:
        return s, False, None
    body = s[m.end():]
    body = _SHELL_TAIL_RE.sub("", body)
    return body, True, m.group("type").strip()


def strip_cdn_script(s: str) -> tuple[str, int]:
    """Remove the injected CDN script element(s). Returns (content, number removed)."""
    out, n = CDN_SCRIPT_RE.subn("", s)
    return out, n


def strip_xml_decl(s: str) -> str:
    """lxml refuses str input that carries an encoding declaration; drop a leading <?xml ...?>."""
    return _XML_DECL_RE.sub("", s, count=1)


# ---------------------------------------------------------------- 8-K full submission (.txt)

@dataclass
class SgmlDoc:
    type: str
    sequence: str
    filename: str
    description: str
    start: int  # byte offsets of the text payload inside the submission (between <TEXT> and </TEXT>)
    end: int


@dataclass
class Submission:
    header: dict
    items: list[str]
    docs: list[SgmlDoc] = field(default_factory=list)
    n_docs: int = 0


_HDR_KV_RE = re.compile(r"^([A-Z][A-Z \-]*[A-Z]):[ \t]*(.*)$")


def parse_header(h: str) -> tuple[dict, list[str]]:
    hdr: dict = {}
    items: list[str] = []
    for line in h.splitlines():
        if line.startswith("<ACCEPTANCE-DATETIME>"):
            hdr["ACCEPTANCE-DATETIME"] = line.split(">", 1)[1].strip()
            continue
        m = _HDR_KV_RE.match(line.strip())
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if k == "ITEM INFORMATION":
            items.append(v)
        elif k not in hdr:  # first value wins: the first FILER block is the registrant
            hdr[k] = v
    return hdr, items


def parse_submission(b: bytes) -> Submission:
    """Split a full-submission .txt into header + documents without decoding the payloads.

    Payloads (images, ZIP, XBRL, ...) are never decoded: the caller decides from `type` which ones to read.
    The largest object is 38 MB, so we find boundaries with bytes.find and slice only what we keep.
    """
    hs = b.find(b"<SEC-HEADER>")
    he = b.find(b"</SEC-HEADER>")
    if hs < 0 or he < 0:
        raise ValueError("no SEC-HEADER")
    # <ACCEPTANCE-DATETIME> sits above <SEC-HEADER>; pull from the start of the file
    hdr, items = parse_header(b[:he].decode("latin-1"))
    sub = Submission(header=hdr, items=items)
    pos = he
    while True:
        s = b.find(b"<DOCUMENT>", pos)
        if s < 0:
            break
        e = b.find(b"</DOCUMENT>", s)
        if e < 0:
            raise ValueError("unterminated <DOCUMENT>")
        ts = b.find(b"<TEXT>", s, e)
        if ts < 0:
            raise ValueError("document without <TEXT>")
        meta = b[s:ts].decode("latin-1")
        te = b.rfind(b"</TEXT>", ts, e)
        if te < 0:
            te = e

        def tag(name: str) -> str:
            m = re.search(rf"<{name}>([^\n]*)", meta)
            return m.group(1).strip() if m else ""

        pay_start = ts + len(b"<TEXT>")
        if b[pay_start:pay_start + 1] == b"\n":
            pay_start += 1
        sub.docs.append(SgmlDoc(tag("TYPE"), tag("SEQUENCE"), tag("FILENAME"), tag("DESCRIPTION"), pay_start, te))
        pos = e + len(b"</DOCUMENT>")
    sub.n_docs = len(sub.docs)
    return sub


_EX99_RE = re.compile(r"^EX-99", re.I)
_EX1_RE = re.compile(r"^EX-1(\.\d+)?$", re.I)
_MAIN_RE = re.compile(r"^8-K(/A)?$", re.I)


def classify_doc_type(t: str) -> str:
    """ex99 | ex1 | main | drop. EX-99 is a prefix match on purpose: the raw layer has EX-99, EX-99.01,
    EX-99.02, malformed 'EX-99.' and 'EX-99..1' (audit F5)."""
    if _EX99_RE.match(t):
        return "ex99"
    if _EX1_RE.match(t):
        return "ex1"
    if _MAIN_RE.match(t):
        return "main"
    return "drop"  # GRAPHIC, ZIP, XML, EXCEL, JSON, EX-101.*, other exhibits (EX-10.x, EX-3.x)
