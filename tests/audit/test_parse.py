"""src/audit/parse.py on synthetic documents. Offline: no GCS, no network, no gitignored input."""
import json

from src.audit import parse


def test_to_text_drops_markup_and_normalises():
    s = ("<html><ix:header>hidden</ix:header><script>x()</script><style>p{}</style>"
         "<p>Management’s&nbsp;Discussion &amp; Analysis&#8212;results</p></html>").lower()
    assert parse.to_text(s) == " management's discussion & analysis-results "


def _ten_k(body: str, shell: bool = False) -> bytes:
    html = f"<html><body><p>FORM 10-K</p>{body}</body></html>\n"
    return (f"<DOCUMENT>\n<TYPE>10-K\n<TEXT>\n{html}</TEXT>\n</DOCUMENT>\n" if shell else html).encode()


def test_periodic_naive_span_and_no_outlier():
    body = "<p>Item 7. Management's Discussion and Analysis</p>" + "<p>revenue increased</p>" * 400 + "<p>Item 7A. Quantitative</p>"
    out = parse.periodic(_ten_k(body), "10-K", min_span=6000)
    assert out["n_mdna_heading"] == 1 and out["mdna_span_chars"] > 6000
    assert out["outlier"] is None and out["starts_document_tag"] is False and out["err_strings"] == [] and out["tail_has_html_close"]


def test_periodic_outlier_check_runs_when_the_naive_split_fails():
    # no "Item 7 Management's Discussion" heading at all (topic-organised 10-K), a reduced-disclosure cover, a narrative title
    body = ("<p>reduced disclosure format</p>" + "<p>filler text</p>" * 50 + "<p>Management's Narrative Analysis</p>"
            + "<p>Liquidity and Capital Resources</p>" + "<p>sales increased compared to last year</p>" * 30)
    out = parse.periodic(_ten_k(body, shell=True), "10-K", min_span=6000)
    assert out["mdna_span_chars"] == 0 and out["starts_document_tag"] is True
    o = out["outlier"]
    assert o == {"liq_headings": 1, "cmp_near_liq": 60, "reduced_disclosure_cover": True, "narrative_title": 1}


def test_periodic_10q_uses_item_2_and_flags_sec_error_pages():
    body = "<p>Item 2. Management's Discussion</p>" + "x " * 4000 + "<p>Item 3. Quantitative</p><p>Access Denied</p>"
    out = parse.periodic(_ten_k(body).replace(b"10-K", b"10-Q"), "10-Q", min_span=6000)
    assert out["n_mdna_heading"] == 1 and out["mdna_span_chars"] >= 8000
    assert out["err_strings"] == ["access denied"]


SGML = """<SEC-DOCUMENT>0000000001-26-000001.txt : 20261006
<SEC-HEADER>0000000001-26-000001.hdr.sgml : 20261006
<ACCEPTANCE-DATETIME>20261006075150
ACCESSION NUMBER:		0000000001-26-000001
CONFORMED SUBMISSION TYPE:	8-K
ITEM INFORMATION:		Results of Operations and Financial Condition
ITEM INFORMATION:		Financial Statements and Exhibits
FILED AS OF DATE:		20261006
		CENTRAL INDEX KEY:			0000000001
</SEC-HEADER>
<DOCUMENT>
<TYPE>8-K
<TEXT>
<html><p>Item 2.02 Results of Operations. The company expects results.</p></html>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>EX-99.1
<TEXT>
<html>press release</html>
</TEXT>
</DOCUMENT>
<DOCUMENT>
<TYPE>GRAPHIC
<TEXT>
begin 644 logo.jpg
</TEXT>
</DOCUMENT>
</SEC-DOCUMENT>
"""


def test_eightk_header_types_and_keywords():
    x = parse.eightk(SGML.encode("latin-1"))
    assert x["hdr_acceptance"] == "20261006075150" and x["hdr_accession"] == "0000000001-26-000001"
    assert x["hdr_type"] == "8-K" and x["hdr_ciks"] == ["0000000001"] and x["hdr_filed"] == "20261006"
    assert x["hdr_items"] == ["Results of Operations and Financial Condition", "Financial Statements and Exhibits"]
    assert x["types"] == ["8-K", "EX-99.1", "GRAPHIC"]
    assert x["starts_sgml"] and x["ends_sgml"] and x["err_strings"] == []
    assert x["main_kw"]["results"] == 2 and x["main_kw"]["expects"] == 1 and x["main_kw"]["guidance"] == 0


def test_exhibit_class_and_release_source():
    assert parse.exhibit_class(["8-K", "EX-99.1"]) == "EX-99.1"
    assert parse.exhibit_class(["8-K", "EX-99.01"]) == "other EX-99.x"
    assert parse.exhibit_class(["8-K", "EX-1"]) == "no EX-99"
    assert parse.release_source(["8-K", "EX-99"]) == "ex99"
    assert parse.release_source(["8-K", "EX-99..1"]) == "ex99"
    assert parse.release_source(["8-K", "EX-1.1"]) == "ex1"
    assert parse.release_source(["8-K", "EX-10.1"]) == "body_only"
    assert parse.release_source([]) == "body_only"


def test_companyfacts_rows_now_prior_and_filed_date():
    def fact(start, end, accn, filed):
        return {"start": start, "end": end, "val": 1, "accn": accn, "filed": filed}
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [fact("2025-07-01", "2025-09-30", "A1", "2025-10-30"), fact("2024-07-01", "2024-09-30", "A1", "2025-10-30"),
                                       fact("2025-01-01", "2025-12-31", "K1", "2026-02-01")]}},
        "CostOfRevenue": {"units": {"USD": [fact("2025-07-01", "2025-09-30", "A1", "2025-10-30")]}},
        "GrossProfit": {"units": {"USD": [{"end": "2025-09-30", "val": 1, "accn": "A1"}]}},  # instant: ignored
    }}}
    rows = parse.companyfacts_rows(json.dumps(facts).encode(), [("A1", "10-Q", "2025-09-30", "2025-10-30"),
                                                                ("K1", "10-K", "2025-12-31", "2026-02-02"),
                                                                ("Q9", "10-Q", "2026-03-31", "2026-04-30")])
    assert rows[0] == {"accession": "A1", "form": "10-Q", "report_date": "2025-09-30", "filing_date": "2025-10-30", "rev_now": ["Revenues"],
                       "rev_prior": ["Revenues"], "gp_now": [], "gp_prior": [], "cost_now": ["CostOfRevenue"], "cost_prior": [],
                       "filed_eq_filing_date": True}
    assert rows[1]["rev_now"] == ["Revenues"] and rows[1]["rev_prior"] == [] and rows[1]["filed_eq_filing_date"] is False
    assert rows[2]["rev_now"] == [] and rows[2]["filed_eq_filing_date"] is None
