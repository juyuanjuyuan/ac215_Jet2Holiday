import datetime as dt

from src.process import t0

# The part of an EDGAR filing-index page that holds the two dates (shape of raw/edgar-index/filing-index/*.htm, edgar-v0.5).
PAGE = """<div class="formGrouping">
         <div class="infoHead">Filing Date</div>
         <div class="info">2017-08-02</div>
         <div class="infoHead">Accepted</div>
         <div class="info">2017-08-02 16:31:28</div>
         <div class="infoHead">Documents</div>"""


def test_filing_index_page_gives_eastern_accepted_time_and_filing_date():
    assert t0.parse_filing_index(PAGE) == (dt.datetime(2017, 8, 2, 16, 31, 28), dt.date(2017, 8, 2))
    assert t0.parse_filing_index("<html>no fields</html>") == (None, None)


def test_object_name_of_the_stored_page():
    assert t0.filing_index_object("0000320193", "0000320193-17-000009") == \
        "raw/edgar-index/filing-index/0000320193/0000320193-17-000009-index.htm"


def test_header_acceptance_is_eastern_wall_clock():
    assert t0.header_acceptance_date("20180125073024") == dt.date(2018, 1, 25)
    assert t0.header_acceptance_et("20180125073024") == dt.datetime(2018, 1, 25, 7, 30, 24)


def test_acceptance_picks_the_source_by_form_and_never_converts_time_zones():
    # 8-K: the SGML header, as written (a late-evening Eastern time stays on its own day)
    assert t0.acceptance(True, "20240813223000", PAGE) == (dt.datetime(2024, 8, 13, 22, 30), "sgml_header")
    # 10-K / 10-Q: the filing-index page, never the header
    assert t0.acceptance(False, "20240813223000", PAGE) == (dt.datetime(2017, 8, 2, 16, 31, 28), "filing_index")


def test_missing_source_gives_no_time():
    assert t0.acceptance(True, None, PAGE) == (None, "sgml_header")
    assert t0.acceptance(False, None, None) == (None, "filing_index")
    assert t0.acceptance(False, None, "<html></html>") == (None, "filing_index")
