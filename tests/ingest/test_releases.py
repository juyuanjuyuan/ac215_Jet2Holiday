"""releases.py: which 8-Ks filed without Item 2.02 are earnings releases or guidance updates (D14, ADR-0018).

The main check replays the raw audit's hand-read sweep (ingest_outputs/audit/f2_sweep_results.csv, tracked): the opening text of
644 non-2.02 8-Ks the auditor opened and judged (audit_report.md, F2).
"""
import csv
from collections import Counter
from pathlib import Path

import pytest

import releases

SWEEP = Path(__file__).resolve().parents[2] / "ingest_outputs" / "audit" / "f2_sweep_results.csv"

# Audit F2: the 7 earnings releases filed under Items other than 2.02 (audit_report.md, "Completeness").
AUDIT_RELEASES = {
    "0000908937-21-000019", "0000908937-21-000027", "0000908937-21-000033",  # SIRI Q1-Q3 2021
    "0000875045-19-000038",  # BIIB Q3 2019
    "0001104659-18-047181",  # CMCSA Q2 2018
    "0000898173-19-000146",  # ORLY Q3 2019
    "0000006951-24-000017",  # AMAT Q2 2024
}
# Guidance releases the audit named as forward-looking but not earnings, besides AAL's IR updates.
OTHER_GUIDANCE = {
    "0000908937-21-000003": "guidance",  # SIRI 2021-01-07 "Issues 2021 Guidance"
    "0000050863-16-000147": "guidance",  # INTC 2016-09-16 "Intel Raises Third-Quarter Revenue Expectations"
    "0001058290-16-000039": "guidance",  # CTSH 2016-01-12 "Reaffirms revenue ... guidance"
    "0001193125-17-049530": "guidance",  # MDLZ 2017 "Reaffirms Outlook"
    "0001193125-26-045679": "guidance",  # TMUS 2026 "Increasing its Multi-Year Growth Outlook"
}


@pytest.fixture(scope="module")
def sweep():
    with open(SWEEP, newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 644
    return {r["accession"]: (r, releases.classify_text(r["opening_text"])[0]) for r in rows}


def test_audit_releases_are_all_earnings(sweep):
    assert {a: sweep[a][1] for a in AUDIT_RELEASES} == {a: "earnings" for a in AUDIT_RELEASES}


def test_aal_investor_relations_updates_are_guidance(sweep):
    aal = {a: cls for a, (r, cls) in sweep.items() if r["ticker"] == "AAL" and "Investor Relations Update" in r["opening_text"]}
    assert len(aal) == 18
    assert set(aal.values()) == {"guidance"}


def test_nothing_else_in_the_sweep_is_flagged(sweep):
    flagged = {a: cls for a, (r, cls) in sweep.items() if cls}
    aal = {a for a, (r, _) in sweep.items() if r["ticker"] == "AAL" and "Investor Relations Update" in r["opening_text"]}
    assert {a: c for a, c in flagged.items() if a not in AUDIT_RELEASES | aal} == OTHER_GUIDANCE
    assert Counter(flagged.values()) == Counter(earnings=7, guidance=23)


@pytest.mark.parametrize("title", [
    "COSTCO WHOLESALE CORPORATION REPORTS SECOND QUARTER AND YEAR-TO-DATE OPERATING RESULTS FOR FISCAL 2025",
    "Incyte Reports 2018 Second Quarter Financial Results and Updates on Key Clinical Programs",
    "BIOGEN REPORTS Q3 2019 REVENUES OF $3.6 BILLION GAAP diluted EPS increased 17%",
    "Illumina Reports Financial Results for Fourth Quarter and Fiscal Year 2023",
    "EARNINGS RELEASE FOR THE QUARTER ENDED SEPTEMBER 30, 2018 21ST CENTURY FOX REPORTS FIRST QUARTER INCOME",
    "APPLIED MATERIALS DELIVERS RECORD PERFORMANCE • Record quarterly revenue of $3.97 billion",
    "Q2 2020 Update Highlights Financial Summary",
])
def test_earnings_titles(title):
    assert releases.classify_text(f"EX-99.1 2 ex991.htm EX-99.1 Document Exhibit 99.1 {title} and more text")[0] == "earnings"


@pytest.mark.parametrize("title", [
    "O'Reilly Automotive, Inc. Announces Third Quarter 2019 Earnings Release and Conference Call Dates",
    "Company Announces Final Results of Its Exchange Offer for Senior Notes due 2025",
    "Company Reports Positive Annual Results from Phase 3 Trial of Drug X",
    "Summary of Segment Reporting Changes The following table presents previously reported segment results for the year",
    "Company Announces Pricing of $1.5 Billion Senior Notes Offering",
    "Company Declares Quarterly Dividend",
])
def test_not_releases(title):
    assert releases.classify_text(f"EX-99.1 2 ex991.htm EX-99.1 Document Exhibit 99.1 {title}")[0] is None


def _submission(*docs: tuple[str, str]) -> bytes:
    body = "".join(f"<DOCUMENT>\n<TYPE>{t}\n<SEQUENCE>{i}\n<FILENAME>d{i}.htm\n<TEXT>\n<html><body><p>{text}</p></body></html>\n"
                   f"</TEXT>\n</DOCUMENT>\n" for i, (t, text) in enumerate(docs, 1))
    return f"<SEC-DOCUMENT>\n<SEC-HEADER>\nACCESSION NUMBER: 0000000000-00-000000\n</SEC-HEADER>\n{body}</SEC-DOCUMENT>\n".encode()


def test_exhibit_99_is_read_before_an_underwriting_agreement():
    sub = _submission(("8-K", "Item 8.01 Other Events"), ("EX-1.1", "Underwriting Agreement"),
                      ("EX-99.1", "Acme Reports Third Quarter 2021 Results"))
    assert releases.classify_submission(sub) == {"release_class": "earnings", "release_doc": "EX-99.1",
                                                 "release_match": "Reports Third Quarter 2021 Results"}


def test_body_is_read_when_there_is_no_exhibit():
    sub = _submission(("8-K", "Item 7.01 Regulation FD. Acme reaffirms its fiscal 2019 guidance."), ("GRAPHIC", "x"))
    assert releases.classify_submission(sub)["release_class"] == "guidance"
    assert releases.classify_submission(sub)["release_doc"] == "8-K"


def test_ex10_is_not_a_release_document():
    sub = _submission(("8-K", "Item 1.01"), ("EX-10.1", "Credit Agreement for fiscal year results"))
    assert [t for t, _ in releases.release_documents(releases.documents(sub))] == ["8-K"]
    assert releases.classify_submission(sub)["release_class"] is None
