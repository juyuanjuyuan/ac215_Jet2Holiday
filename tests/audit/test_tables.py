"""src/audit/tables.py: t0 classes, row builders, counts and gates on hand-made inputs. Offline."""
from datetime import datetime

from src.audit import tables


def test_classify_against_eastern_acceptance_time():
    edt = datetime(2026, 10, 6, 7, 51, 50)   # EDT: UTC = ET + 4 h
    est = datetime(2016, 1, 6, 19, 28, 29)   # EST: UTC = ET + 5 h, crosses midnight
    assert tables.classify("2026-10-06T11:51:50.000Z", edt) == tables.CLASS_A
    assert tables.classify("2026-10-06T07:51:50.000Z", edt) == tables.CLASS_B
    assert tables.classify("2026-10-06T15:51:50.000Z", edt) == tables.CLASS_C   # the +4 h value SEC served on 2026-10-10
    assert tables.classify("2016-01-07T00:28:29.000Z", est) == tables.CLASS_A
    assert tables.classify("2016-01-07T00:28:29.000Z", None) == tables.UNCLASSIFIED


def test_header_and_index_times():
    assert tables.header_et("20261006075150") == datetime(2026, 10, 6, 7, 51, 50)
    assert tables.header_et("202610060751") is None and tables.header_et(None) is None
    assert tables.index_et({"index_accepted_et": "2026-10-06 21:13:15"}) == datetime(2026, 10, 6, 21, 13, 15)
    assert tables.index_et(None) is None


def _f(name, cik, tk, acc, st, fd, pub, form=None, rd=""):
    return {"name": name, "size": 10, "generation": 1, "sha256": "x", "cik": cik, "ticker": tk, "accession": acc, "source_type": st,
            "form": form or ("8-K" if st.startswith("8-K") else st), "filing_date": fd, "report_date": rd, "published_at": pub, "fetcher": "t"}


FILINGS = [
    _f("raw/edgar/0000000001/A-1/a.txt", "0000000001", "AAA", "A-1", "8-K-2.02", "2026-10-06", "2026-10-06T11:51:50.000Z"),
    _f("raw/edgar/0000000001/A-2/a.htm", "0000000001", "AAA", "A-2", "10-K", "2026-10-07", "2026-10-07T05:13:15.000Z", rd="2026-08-30"),
    _f("raw/edgar/0000000002/B-1/b.txt", "0000000002", "BBB", "B-1", "8-K-guidance", "2017-01-05", "2017-01-05T17:11:46.000Z"),
]
RESULTS = {
    FILINGS[0]["name"]: {"sha_ok": True, "err_strings": [], "hdr_acceptance": "20261006075150", "hdr_accession": "A-1", "hdr_ciks": ["0000000001"],
                         "hdr_type": "8-K", "hdr_items": ["Results"], "starts_sgml": True, "ends_sgml": True, "types": ["8-K", "EX-99.1"],
                         "main_kw": {"results": 1, "outlook": 0, "guidance": 0, "expects": 0, "text_len": 50}},
    FILINGS[1]["name"]: {"sha_ok": True, "err_strings": [], "starts_document_tag": False, "tail_has_html_close": True,
                         "outlier": {"liq_headings": 2, "cmp_near_liq": 40, "reduced_disclosure_cover": False, "narrative_title": 0}},
    FILINGS[2]["name"]: {"sha_ok": True, "err_strings": [], "hdr_acceptance": "20170105171146", "hdr_accession": "B-1", "hdr_ciks": ["0000000002"],
                         "hdr_type": "8-K", "hdr_items": [], "starts_sgml": True, "ends_sgml": True, "types": ["8-K"], "main_kw": None},
}
REFEREE = {"A-1": {"index_accepted_et": "2026-10-06 07:51:50", "index_filing_date": "2026-10-06"},
           "A-2": {"index_accepted_et": "2026-10-06 21:13:15", "index_filing_date": "2026-10-07"},
           "B-1": {"index_accepted_et": "2017-01-05 17:11:46", "index_filing_date": "2017-01-05"}}


def test_classification_rows_use_header_for_8k_and_index_for_periodic():
    c2 = tables.classification_rows(FILINGS, RESULTS, REFEREE)
    assert [r["class"] for r in c2] == [tables.CLASS_A, tables.CLASS_C, tables.CLASS_B]
    assert [r["basis"] for r in c2] == [tables.BASIS_8K, tables.BASIS_INDEX, tables.BASIS_8K]
    assert c2[1]["pub_date_minus_filing_date_days"] == 0 and list(c2[0]) == tables.C2_FIELDS
    acc = tables.acceptance_rows(FILINGS, RESULTS, REFEREE, c2)
    assert [(a["t0_date"], a["acceptance_source"], a["published_minus_acceptance_hours"]) for a in acc] == [
        ("2026-10-06", "sgml_header", 0.0), ("2026-10-06", "edgar_index_page", 4.0), ("2017-01-05", "sgml_header", -5.0)]


def test_exhibit_outlier_rows_and_counts():
    ex = tables.exhibit_rows(FILINGS, RESULTS)
    assert [r["accession"] for r in ex] == ["A-1", "B-1"] and list(ex[0]) == tables.EXHIBIT_FIELDS
    assert ex[0]["class"] == "EX-99.1" and ex[0]["main_body_has_results_text"] == "" and ex[0]["hdr_cik_ok"] is True
    assert ex[1]["class"] == "no EX-99" and ex[1]["main_body_has_results_text"] is False and ex[1]["main_body_len"] == ""
    out = tables.outlier_rows(FILINGS, RESULTS)
    assert [r["name"] for r in out] == [FILINGS[1]["name"]] and list(out[0]) == tables.OUTLIER_FIELDS
    counts = tables.derived_counts(FILINGS, RESULTS, ex, out)
    assert counts == {"filings_total": 3, "filings_by_form": {"10-K": 1, "8-K": 2}, "periodic_total": 1, "n_companies": 2, "sgml_shell_docs": 0,
                      "source_used": {"ex99": 1, "ex1": 0, "body_only": 1}, "mdna_regression_total": 1, "mdna_regression_by_ticker": {"AAA": 1}}


def test_outliers_sorted_by_ticker_then_filing_date():
    fs = [_f("raw/edgar/2/x", "2", "ZZZ", "Z-1", "10-Q", "2020-01-01", "2020-01-01T12:00:00.000Z"),
          _f("raw/edgar/1/y", "1", "AAA", "Y-2", "10-Q", "2021-01-01", "2021-01-01T12:00:00.000Z"),
          _f("raw/edgar/1/z", "1", "AAA", "Y-1", "10-Q", "2019-01-01", "2019-01-01T12:00:00.000Z")]
    res = {f["name"]: {"outlier": {"liq_headings": 0, "cmp_near_liq": 0, "reduced_disclosure_cover": False, "narrative_title": 0}} for f in fs}
    assert [r["filing_date"] for r in tables.outlier_rows(fs, res)] == ["2019-01-01", "2021-01-01", "2020-01-01"]


def test_gates_list_class_c_and_mixed_companies_and_flag_bad_referee():
    c2 = tables.classification_rows(FILINGS, RESULTS, REFEREE)
    g = {x["gate"]: x for x in tables.gates(FILINGS, RESULTS, REFEREE, c2, [], ["0000000001", "0000000002", "0000000003"], {})}
    # since ADR-0019 the published_at classes are evidence: listed, never failing
    cls_c, mixed = g["every_filing_class_a_or_b"], g["no_company_with_mixed_classes"]
    assert cls_c["passed"] and cls_c["kind"] == "evidence" and cls_c["actual"] == 1 and "A-2" in cls_c["detail"]
    assert mixed["passed"] and mixed["kind"] == "evidence" and mixed["detail"] == "AAA 0000000001"
    assert g["8k_header_is_eastern_per_referee"]["passed"] and g["referee_filing_date_equals_stored"]["passed"]
    assert g["ciks_without_filings"]["detail"] == "0000000003"
    bad = dict(REFEREE, **{"A-1": {"index_accepted_et": "2026-10-06 07:51:51", "index_filing_date": "2026-10-07"}})
    g = {x["gate"]: x for x in tables.gates(FILINGS, RESULTS, bad, c2, [], [], {})}
    assert not g["8k_header_is_eastern_per_referee"]["passed"] and not g["referee_filing_date_equals_stored"]["passed"]
    g = {x["gate"]: x for x in tables.gates(FILINGS, RESULTS, {}, c2, [{"object": "o", "reason": "r"}], [], {})}
    assert not g["referee_present_every_filing"]["passed"] and not g["raw_objects_usable"]["passed"]


def test_companyfacts_rows_ordered_by_ticker():
    per = {"2": [{"accession": "B", "rev_now": ["Revenues"], "filed_eq_filing_date": None}], "1": [{"accession": "A", "rev_now": [], "filed_eq_filing_date": True}]}
    rows = tables.companyfacts_rows(per, {"1": "ZZZ", "2": "AAA"})
    assert [(r["ticker"], r["accession"], r["rev_now"]) for r in rows] == [("AAA", "B", "Revenues"), ("ZZZ", "A", "")]


PAGE = {"name": "raw/edgar-index/filing-index/0000000001/A-2-index.htm", "size": 10, "generation": 1, "sha256": "y", "cik": "0000000001",
        "accession": "A-2", "filing_date": "2026-10-07"}


def _page_gates(page_result, pages=None):
    c2 = tables.classification_rows(FILINGS, RESULTS, REFEREE)
    res = dict(RESULTS, **{PAGE["name"]: {"sha_ok": True, **page_result}})
    return {x["gate"]: x for x in tables.gates(FILINGS, res, REFEREE, c2, [], [], {}, {"A-2": PAGE} if pages is None else pages)}


def test_stored_filing_index_page_must_equal_the_referee():
    ok = {"page_accepted": "2026-10-06 21:13:15", "page_filing_date": "2026-10-07", "page_has_accession": True}
    g = _page_gates(ok)
    assert g["stored_filing_index_matches_referee"]["passed"] and g["stored_filing_index_matches_referee"]["actual"] == "1 of 1"
    assert g["periodic_filings_with_stored_filing_index"]["actual"] == "1 of 1" and g["sha256_matches_metadata"]["actual"] == "4 of 4"
    for bad in ({"page_accepted": "2026-10-07 01:13:15"}, {"page_filing_date": "2026-10-06"}, {"page_has_accession": False}):
        g = _page_gates({**ok, **bad})
        assert not g["stored_filing_index_matches_referee"]["passed"] and g["stored_filing_index_matches_referee"]["detail"] == "A-2"


def test_a_periodic_filing_without_a_page_is_listed_not_failed():
    g = _page_gates({}, pages={})
    assert g["stored_filing_index_matches_referee"]["passed"] and g["stored_filing_index_matches_referee"]["actual"] == "0 of 0"
    ev = g["periodic_filings_with_stored_filing_index"]
    assert ev["passed"] and ev["kind"] == "evidence" and ev["actual"] == "0 of 1" and ev["detail"] == "A-2"
