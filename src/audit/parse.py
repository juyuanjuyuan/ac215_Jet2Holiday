"""What the audit reads out of one raw object. Pure functions on bytes: no I/O, no GCS, no SEC.

Ported from the one-off raw audit of 2026-09-29 (`ingest_outputs/audit/scripts/`): the regular expressions and the text
normalisation are those of `cd_fullpass.py` (10-K/10-Q markers, 8-K SGML parse), `open_rest.py` (the per-document check of
the MD&A outliers) and `d3_facts.py` (companyfacts per stored filing), so the tables reproduce the committed ones byte for
byte. They are deliberately not shared with `src/process`: the audit is the independent side of every gate (ADR-0017 D1).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date, timedelta

# SEC error pages that a bad fetch would have stored instead of the filing (cd_fullpass.ERR)
ERR = [b"request rate threshold exceeded", b"undeclared automated tool", b"access denied"]

# ---------------------------------------------------------------------------------------------- text (cd_fullpass)
_ENT = [(re.compile(r"&nbsp;|&#160;|&#xa0;", re.I), " "),
        (re.compile(r"&rsquo;|&lsquo;|&#8217;|&#8216;|&#x2019;|&#x2018;|&#146;|&#145;|&apos;|&#39;", re.I), "'"),
        (re.compile(r"&ndash;|&mdash;|&#8211;|&#8212;|&#x2013;|&#x2014;|&#150;|&#151;", re.I), "-"),
        (re.compile(r"&amp;", re.I), "&")]
_HDR = re.compile(r"<ix:header>.*?</ix:header>", re.S)
_SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.S)
_TAG = re.compile(r"<[^>]{0,4000}>")
_WS = re.compile(r"\s+")


def to_text(low_str: str) -> str:
    """Lower-cased markup -> one line of text (tags dropped, a few entities and typographic characters normalised)."""
    s = _HDR.sub(" ", low_str)
    s = _SCRIPT.sub(" ", s)
    s = _TAG.sub(" ", s)
    for rx, rep in _ENT:
        s = rx.sub(rep, s)
    s = s.replace("’", "'").replace("‘", "'").replace("\xa0", " ").replace("–", "-").replace("—", "-")
    return _WS.sub(" ", s)


# ---------------------------------------------------------------------------------------------- 10-K / 10-Q
SEP = r"\s*[\.\-:]?\s*"
H7 = re.compile(r"item\s*7" + SEP + r"management\W{0,3}s\s+discussion")
B7 = re.compile(r"item\s*(?:7a|8)" + SEP + r"(?:quantitative|financial\s+statements|consolidated|report|controls)")
H2 = re.compile(r"item\s*2" + SEP + r"management\W{0,3}s\s+discussion")
B2 = re.compile(r"item\s*(?:3|4)" + SEP + r"(?:quantitative|controls|mine)")
TITLE = re.compile(r"management\W{0,3}s\s+discussion\s+and\s+analysis")

_LIQ = re.compile(r"liquidity and capital resources")
_CMP = re.compile(r"compared (?:to|with)|increased|decreased")
_REDUCED = re.compile(r"reduced disclosure format|general instruction i\(1\)\(a\)|instruction i\(2\)")
_NARR = re.compile(r"management\W{0,3}s narrative analysis")


def mdna_span(text: str, h: re.Pattern, b: re.Pattern) -> tuple[int, int, int | None]:
    """The naive splitter: longest distance from an "Item 7/2 Management's Discussion" heading to the next end heading."""
    heads = [m.start() for m in h.finditer(text)]
    bounds = [m.start() for m in b.finditer(text)]
    best, best_h = 0, None
    for s in heads:
        nxt = next((e for e in bounds if e > s), None)
        span = (nxt - s) if nxt is not None else len(text) - s
        if span > best:
            best, best_h = span, s
    return len(heads), best, best_h


def outlier_check(text: str) -> dict:
    """Per-document evidence that an MD&A exists where the naive splitter found none (open_rest.chk)."""
    n = len(text)
    liq = [m.start() for m in _LIQ.finditer(text) if m.start() > 0.03 * n]
    cmp_ = [m.start() for m in _CMP.finditer(text)]
    best = 0
    for p in (liq or [0]):
        c = sum(1 for x in cmp_ if p - 40000 <= x <= p + 40000)
        best = max(best, c)
    return {"liq_headings": len(liq), "cmp_near_liq": best,
            "reduced_disclosure_cover": bool(_REDUCED.search(text[:60000])), "narrative_title": len(_NARR.findall(text))}


def periodic(data: bytes, form: str, min_span: int) -> dict:
    """10-K/10-Q primary document: SGML-shell flag, SEC error strings, the naive MD&A span, and the outlier check when the
    span is shorter than `min_span` characters (the audit's F4 regression set)."""
    low_b = data.lower()
    text = to_text(low_b.decode("utf-8", "ignore"))
    if form == "10-K":
        n_heading, span, _ = mdna_span(text, H7, B7)
    else:
        n_heading, span, _ = mdna_span(text, H2, B2)
    out = {"starts_document_tag": data[:300].lstrip()[:10] == b"<DOCUMENT>",
           "err_strings": [e.decode() for e in ERR if e in low_b],
           "tail_has_html_close": b"</html>" in low_b[-3000:],
           "n_mdna_heading": n_heading, "mdna_span_chars": span, "text_len": len(text), "outlier": None}
    if span < min_span:
        out["outlier"] = outlier_check(text)
    return out


# ---------------------------------------------------------------------------------------------- 8-K full submission
HDR_ACC = re.compile(r"<ACCEPTANCE-DATETIME>\s*(\d{8,14})")
HDR_FILED = re.compile(r"FILED AS OF DATE:\s*(\d{8})")
HDR_TYPE = re.compile(r"CONFORMED SUBMISSION TYPE:\s*(\S+)")
HDR_ACCNO = re.compile(r"ACCESSION NUMBER:\s*(\S+)")
HDR_CIK = re.compile(r"CENTRAL INDEX KEY:\s*(\d+)")
HDR_ITEMS = re.compile(r"ITEM INFORMATION:\s*([^\r\n]+)")
KW = ["results", "outlook", "guidance", "expects"]


def eightk(data: bytes) -> dict:
    """SGML header fields, the <TYPE> of every <DOCUMENT>, and keyword counts in the 8-K body (cd_fullpass.eightk)."""
    s = data.decode("latin-1")
    head = s[:8000]
    out = {"err_strings": [e.decode() for e in ERR if e in data.lower()] if len(data) < 5_000_000 else [],
           "hdr_acceptance": (HDR_ACC.search(head) or [None, None])[1],
           "hdr_filed": (HDR_FILED.search(head) or [None, None])[1],
           "hdr_type": (HDR_TYPE.search(head) or [None, None])[1],
           "hdr_accession": (HDR_ACCNO.search(head) or [None, None])[1],
           "hdr_ciks": HDR_CIK.findall(head),
           "hdr_items": [x.strip() for x in HDR_ITEMS.findall(head)],
           "starts_sgml": s.lstrip()[:14].upper() == "<SEC-DOCUMENT>",
           "ends_sgml": s.rstrip()[-15:].upper() == "</SEC-DOCUMENT>"}
    types = []
    main_kw = None
    for d in s.split("<DOCUMENT>")[1:]:
        m = re.match(r"\s*<TYPE>([^\r\n<]+)", d)
        t = m.group(1).strip().upper() if m else "?"
        types.append(t)
        if t == "8-K" and main_kw is None:
            body = d[d.find("<TEXT>"):] if "<TEXT>" in d else d
            txt = to_text(body.lower())
            main_kw = {k: txt.count(k) for k in KW}
            main_kw["text_len"] = len(txt)
    out["types"] = types
    out["main_kw"] = main_kw
    return out


def exhibit_class(types: list[str]) -> str:
    """The audit's exhibit class of an 8-K (8k_exhibits.csv `class`)."""
    if "EX-99.1" in types:
        return "EX-99.1"
    if any(t.startswith("EX-99") for t in types):
        return "other EX-99.x"
    return "no EX-99"


def release_source(types: list[str]) -> str:
    """Which documents carry the release text: any EX-99*, else an EX-1 / EX-1.n, else the 8-K body. This is the audit side
    of gate D5 (`source_used`); the rule is the one stated in the audit report (R8) and in src/process/README.md."""
    if any(t.upper().startswith("EX-99") for t in types):
        return "ex99"
    if any(re.fullmatch(r"EX-1(\.\d+)?", t, re.I) for t in types):
        return "ex1"
    return "body_only"


# ---------------------------------------------------------------------------------------------- companyfacts (d3_facts)
REV = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
       "RevenuesNetOfInterestExpense", "SalesRevenueGoodsNet", "RegulatedAndUnregulatedOperatingRevenue", "SalesRevenueServicesNet", "RevenuesExcludingInterestAndDividends"]
COST = ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices", "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization", "CostOfPurchasedOilAndGas"]
GP = ["GrossProfit"]


def _d(s: str) -> date:
    y, m, d = map(int, s[:10].split("-"))
    return date(y, m, d)


def companyfacts_rows(data: bytes, filings: list[tuple[str, str, str, str]]) -> list[dict]:
    """For each stored 10-K/10-Q of the company (accession, form, report_date, filing_date), which revenue, gross-profit and
    cost concepts the companyfacts snapshot tags with that accession for the filing's own period ("now", end within 4 days)
    and the prior-year period ("prior", within 8 days), and whether the facts' `filed` date equals the filing date."""
    j = json.loads(data)
    us = (j.get("facts") or {}).get("us-gaap", {})
    by = {}
    for name in REV + COST + GP:
        c = us.get(name)
        if not c or "USD" not in c["units"]:
            continue
        acc_periods, filed_map = defaultdict(set), defaultdict(set)
        for f in c["units"]["USD"]:
            if "start" not in f or "end" not in f:
                continue
            e, s_ = _d(f["end"]), _d(f["start"])
            dd = (e - s_).days
            typ = "A" if 350 <= dd <= 380 else ("Q" if 80 <= dd <= 100 else None)
            if typ:
                acc_periods[f.get("accn")].add((typ, e))
                filed_map[f.get("accn")].add(f.get("filed"))
        by[name] = (acc_periods, filed_map)
    rows = []
    for acc, form, rd, fd in filings:
        typ = "A" if form == "10-K" else "Q"
        end = _d(rd)

        def has(names, prior=False):
            hit = []
            for n in names:
                if n not in by:
                    continue
                tgt = (end - timedelta(days=365)) if prior else end
                for (t2, e2) in by[n][0].get(acc, ()):
                    if t2 == typ and abs((e2 - tgt).days) <= (4 if not prior else 8):
                        hit.append(n)
                        break
            return hit

        rv = has(REV)
        filed_ok = None
        for n in rv[:1]:
            filed_ok = by[n][1].get(acc) == {fd}
        rows.append({"accession": acc, "form": form, "report_date": rd, "filing_date": fd,
                     "rev_now": rv, "rev_prior": has(REV, True), "gp_now": has(GP), "gp_prior": has(GP, True),
                     "cost_now": has(COST), "cost_prior": has(COST, True), "filed_eq_filing_date": filed_ok})
    return rows
