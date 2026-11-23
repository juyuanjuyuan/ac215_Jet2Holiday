"""ingest_edgar.py selection: Item 2.02 8-Ks as before, the release scan of other 8-Ks (edgar-v0.4), and the filing-index page
of every 10-K / 10-Q (edgar-v0.5, ADR-0019). Offline: a fake SEC client and the in-memory bucket from conftest.py."""
import argparse
import json
from collections import Counter, defaultdict

import pytest

import ingest_edgar as ie

CIK = "0000000001"
ROWS = [  # accessionNumber, filingDate, form, items, primaryDocument
    ("0000000001-21-000001", "2021-04-28", "8-K", "2.02,9.01", "a.htm"),     # Item 2.02: stored, no content check
    ("0000000001-21-000002", "2021-07-27", "8-K", "9.01", "b.htm"),          # earnings release without 2.02
    ("0000000001-21-000003", "2021-08-10", "8-K", "7.01,9.01", "c.htm"),     # dividend notice: read, not kept
    ("0000000001-21-000004", "2021-09-01", "8-K", "5.02", "d.htm"),          # officer change: never read
    ("0000000001-21-000005", "2021-10-12", "8-K", "7.01", "e.htm"),          # guidance update in the body
    ("0000000001-21-000006", "2021-08-02", "10-Q", "", "q.htm"),
    ("0000000001-15-000007", "2015-12-01", "8-K", "9.01", "f.htm"),          # before --start
]


def _sub(*docs):
    body = "".join(f"<DOCUMENT>\n<TYPE>{t}\n<SEQUENCE>{i}\n<FILENAME>d{i}.htm\n<TEXT>\n<p>{x}</p>\n</TEXT>\n</DOCUMENT>\n"
                   for i, (t, x) in enumerate(docs, 1))
    return f"<SEC-DOCUMENT>\n{body}</SEC-DOCUMENT>\n".encode()


INDEX_PAGE = (b'<html><div class="formGrouping"><div class="infoHead">Filing Date</div>\n<div class="info">2021-08-02</div>\n'
              b'<div class="infoHead">Accepted</div>\n<div class="info">2021-08-02 16:05:12</div></div>\n'
              b'<div id="secNum"><strong>SEC Accession No.</strong> 0000000001-21-000006</div></html>')
INDEX_PATH = "raw/edgar-index/filing-index/0000000001/0000000001-21-000006-index.htm"

FILES = {
    "0000000001-21-000001.txt": _sub(("8-K", "Item 2.02"), ("EX-99.1", "Acme Reports First Quarter 2021 Results")),
    "0000000001-21-000002.txt": _sub(("8-K", "Item 9.01"), ("EX-99.1", "Acme Reports Second Quarter 2021 Results")),
    "0000000001-21-000003.txt": _sub(("8-K", "Item 7.01"), ("EX-99.1", "Acme Declares Quarterly Dividend")),
    "0000000001-21-000005.txt": _sub(("8-K", "Item 7.01 Regulation FD. Acme raises its fiscal 2021 revenue guidance.")),
    "q.htm": b"<html>10-Q</html>",
    "0000000001-21-000006-index.htm": INDEX_PAGE,
}


class FakeSec:
    def __init__(self):
        self.urls = []
        table = {k: [r[i] for r in ROWS] for i, k in enumerate(("accessionNumber", "filingDate", "form", "items",
                                                                   "primaryDocument"))}
        table["acceptanceDateTime"] = [f"{r[1]}T16:05:00.000Z" for r in ROWS]
        table["reportDate"] = ["" for _ in ROWS]
        self.submissions = json.dumps({"filings": {"recent": table, "files": []}}).encode()

    def get(self, url):
        self.urls.append(url)
        if url.endswith(f"/submissions/CIK{CIK}.json"):
            return self.submissions
        if "companyfacts" in url:
            return b"{}"
        name = url.rsplit("/", 1)[1]
        if name in FILES:
            return FILES[name]
        raise FileNotFoundError(url)


def _run(fake_client, sec=None, dry_run=False, scan=True, scan_since=None, release_scan_only=False, filing_index_only=False):
    sec = sec or FakeSec()
    store = ie.RawStore("claimledger", dry_run=dry_run, client=fake_client)
    expected, failures = defaultdict(Counter), []
    found = [] if scan else None
    ie.ingest_company(sec, store, "ACME", CIK, "2016-01-01", "2026-10-25", expected, failures, scan=found,
                      scan_since=scan_since, release_scan_only=release_scan_only, filing_index_only=filing_index_only)
    return sec, store, expected, failures, found


def _filings(fake_client):
    return {n.split("/")[3]: b.metadata for n, b in fake_client.the_bucket.objects.items() if n.startswith("raw/edgar/")}


@pytest.mark.parametrize("form,items,kind", [
    ("8-K", "2.02,9.01", "8-K-2.02"), ("8-K", "9.01", ie.RELEASE_CANDIDATE), ("8-K", "8.01", ie.RELEASE_CANDIDATE),
    ("8-K", "7.01", ie.RELEASE_CANDIDATE), ("8-K", "5.02", None), ("8-K", "", None), ("8-K/A", "9.01", None),
    ("10-K", "", "10-K"), ("10-Q", "", "10-Q"),
])
def test_classify_by_index_row(form, items, kind):
    assert ie.classify({"filingDate": "2021-01-01", "form": form, "items": items}, "2016-01-01") == kind


def test_release_scan_keeps_earnings_and_guidance(fake_client):
    sec, store, expected, failures, scan = _run(fake_client)
    stored = _filings(fake_client)
    assert {a: md["source_type"] for a, md in stored.items()} == {
        "0000000001-21-000001": "8-K-2.02", "0000000001-21-000002": "8-K-earnings",
        "0000000001-21-000005": "8-K-guidance", "0000000001-21-000006": "10-Q"}
    rel = stored["0000000001-21-000002"]
    assert (rel["release_rule"], rel["release_doc"], rel["release_match"]) == (
        "release-title-v1", "EX-99.1", "Reports Second Quarter 2021 Results")
    assert rel["published_at"] == "2021-07-27T16:05:00.000Z" and rel["items"] == "9.01" and rel["fetcher"] == "edgar-v0.5"
    assert "release_rule" not in stored["0000000001-21-000001"]  # Item 2.02 filings are not content-checked
    assert [(r["accession"], r["source_type"], r["outcome"]) for r in scan] == [
        ("0000000001-21-000002", "8-K-earnings", "created"), ("0000000001-21-000003", "", "not_a_release"),
        ("0000000001-21-000005", "8-K-guidance", "created")]
    assert not any(u.endswith(("0000000001-21-000004.txt", "0000000001-15-000007.txt")) for u in sec.urls)
    assert expected["ACME"] == Counter({"8-K-2.02": 1, "8-K-earnings": 1, "8-K-guidance": 1, "10-Q": 1, "filing-index": 1})
    assert failures == []


def test_rerun_reads_no_stored_candidate_again(fake_client):
    _run(fake_client)
    sec, store, expected, failures, scan = _run(fake_client)
    assert store.stats["created"] == 0
    assert [(r["accession"], r["source_type"], r["outcome"]) for r in scan] == [
        ("0000000001-21-000002", "8-K-earnings", "skipped_existing"), ("0000000001-21-000003", "", "not_a_release"),
        ("0000000001-21-000005", "8-K-guidance", "skipped_existing")]
    fetched = [u.rsplit("/", 1)[1] for u in sec.urls if u.endswith(".txt")]
    assert fetched == ["0000000001-21-000003.txt"]  # only the rejected candidate is read again
    assert expected["ACME"]["8-K-earnings"] == 1 and expected["ACME"]["8-K-guidance"] == 1


def test_dry_run_reads_candidates_and_writes_nothing(fake_client):
    sec, store, expected, failures, scan = _run(fake_client, dry_run=True)
    assert fake_client.the_bucket.objects == {}
    assert [r["outcome"] for r in scan] == ["would_create", "not_a_release", "would_create"]


def test_no_release_scan_is_the_v03_selection(fake_client):
    sec, store, expected, failures, scan = _run(fake_client, scan=False)
    assert scan is None
    assert {md["source_type"] for md in _filings(fake_client).values()} == {"8-K-2.02", "10-Q"}
    assert not any(u.endswith(("-000002.txt", "-000003.txt", "-000005.txt")) for u in sec.urls)


def test_scan_since_limits_the_candidates(fake_client):
    sec, store, expected, failures, scan = _run(fake_client, scan_since="2021-08-01")
    assert [r["accession"] for r in scan] == ["0000000001-21-000003", "0000000001-21-000005"]


def test_missing_candidate_is_a_failure_not_a_crash(fake_client):
    sec = FakeSec()
    del FILES["0000000001-21-000003.txt"]
    try:
        _, _, _, failures, scan = _run(fake_client, sec=sec)
    finally:
        FILES["0000000001-21-000003.txt"] = _sub(("8-K", "Item 7.01"), ("EX-99.1", "Acme Declares Quarterly Dividend"))
    assert [r["outcome"] for r in scan] == ["created", "not_found", "created"]
    assert [f["reason"] for f in failures] == ["not_found"]


def test_release_scan_only_stores_nothing_else(fake_client):
    sec, store, expected, failures, scan = _run(fake_client, release_scan_only=True)
    names = sorted(fake_client.the_bucket.objects)
    assert names == ["raw/edgar/0000000001/0000000001-21-000002/0000000001-21-000002.txt",
                     "raw/edgar/0000000001/0000000001-21-000005/0000000001-21-000005.txt"]
    assert not any("companyfacts" in u or u.endswith(("-000001.txt", "q.htm", "-index.htm")) for u in sec.urls)
    assert expected["ACME"] == Counter({"8-K-earnings": 1, "8-K-guidance": 1})


# ----------------------------------------------------------------------- filing-index pages (edgar-v0.5, ADR-0019)

def test_periodic_filing_gets_its_filing_index_page(fake_client):
    sec, store, expected, failures, scan = _run(fake_client)
    blob = fake_client.the_bucket.objects[INDEX_PATH]
    assert blob.data == INDEX_PAGE  # the bytes as fetched
    md = blob.metadata
    assert (md["source_type"], md["accession"], md["form"], md["filing_date"], md["cik"]) == (
        "filing-index", "0000000001-21-000006", "10-Q", "2021-08-02", CIK)
    assert md["source_url"] == "https://www.sec.gov/Archives/edgar/data/1/000000000121000006/0000000001-21-000006-index.htm"
    assert md["fetcher"] == "edgar-v0.5" and md["sha256"]
    # 8-Ks get no page: their acceptance time is in the stored SGML header
    assert [n for n in fake_client.the_bucket.objects if "filing-index" in n] == [INDEX_PATH]


def test_rerun_does_not_fetch_a_stored_page_again(fake_client):
    _run(fake_client)
    sec, store, expected, failures, scan = _run(fake_client)
    assert not any(u.endswith("-index.htm") for u in sec.urls)
    assert expected["ACME"]["filing-index"] == 1 and failures == []


def test_page_is_added_when_the_document_is_already_stored(fake_client):
    _run(fake_client)
    del fake_client.the_bucket.objects[INDEX_PATH]  # a state from before edgar-v0.5: the 10-Q without its page
    sec, store, expected, failures, scan = _run(fake_client)
    assert INDEX_PATH in fake_client.the_bucket.objects
    assert not any(u.endswith("q.htm") for u in sec.urls)  # the stored document is not read again


def test_filing_index_only_stores_the_pages_and_nothing_else(fake_client):
    sec, store, expected, failures, scan = _run(fake_client, filing_index_only=True)
    assert sorted(fake_client.the_bucket.objects) == [INDEX_PATH]
    assert not any("companyfacts" in u or u.endswith((".txt", "q.htm")) for u in sec.urls)  # no snapshot, filing or scan read
    assert scan == [] and expected["ACME"] == Counter({"filing-index": 1}) and failures == []


def test_unreadable_page_is_a_failure_and_is_not_stored(fake_client):
    FILES["0000000001-21-000006-index.htm"] = b"<html>Your request rate is too high</html>"
    try:
        sec, store, expected, failures, scan = _run(fake_client, filing_index_only=True)
    finally:
        FILES["0000000001-21-000006-index.htm"] = INDEX_PAGE
    assert fake_client.the_bucket.objects == {}
    assert [(f["accession"], f["reason"]) for f in failures] == [("0000000001-21-000006", "filing_index_unreadable")]


def test_missing_page_is_a_failure_not_a_crash(fake_client):
    del FILES["0000000001-21-000006-index.htm"]
    try:
        sec, store, expected, failures, scan = _run(fake_client)
    finally:
        FILES["0000000001-21-000006-index.htm"] = INDEX_PAGE
    assert INDEX_PATH not in fake_client.the_bucket.objects
    assert [f["reason"] for f in failures] == ["not_found"]
    assert "raw/edgar/0000000001/0000000001-21-000006/q.htm" in fake_client.the_bucket.objects  # the 10-Q itself is stored


def test_dry_run_reads_no_page(fake_client):
    sec, store, expected, failures, scan = _run(fake_client, dry_run=True, filing_index_only=True)
    assert fake_client.the_bucket.objects == {} and not any(u.endswith("-index.htm") for u in sec.urls)
    assert store.stats["would_create"] == 1


def test_the_two_backfill_modes_exclude_each_other(fake_client):
    with pytest.raises(ValueError):
        _run(fake_client, release_scan_only=True, filing_index_only=True)


@pytest.mark.parametrize("page,ok", [
    (INDEX_PAGE, True),
    (INDEX_PAGE.replace(b"0000000001-21-000006", b"0000000001-21-000099"), False),       # another filing's page
    (INDEX_PAGE.replace(b"2021-08-02 16:05:12", b""), False),                             # no Accepted time
])
def test_is_filing_index_page(page, ok):
    assert ie.is_filing_index_page(page, "0000000001-21-000006") is ok


def test_report_args_leave_out_the_sec_contact():
    ns = argparse.Namespace(bucket="claimledger", user_agent="ClaimLedger someone@example.edu", start="2026-10-29", dry_run=False)
    rec = ie.report_args(ns)
    assert rec["user_agent"] == "<not recorded>" and "someone@example.edu" not in json.dumps(rec)
    assert rec["start"] == "2026-10-29" and ns.user_agent == "ClaimLedger someone@example.edu"  # the run itself still uses it
    assert ie.report_args(argparse.Namespace(user_agent=None))["user_agent"] is None
