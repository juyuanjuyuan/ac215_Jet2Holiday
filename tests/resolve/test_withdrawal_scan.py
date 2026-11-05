"""Offline tests for the withdrawal candidate scan (M3-01.5, ADR-0022 proposed). Inline fixtures only: no GCS, no gitignored input."""
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import withdrawal_scan as ws  # noqa: E402

LEX = ws.Lexicon(ws.DEFAULT_LEXICON)


@pytest.mark.parametrize("text,cls,cand", [
    ("Due to COVID-19, the Company is withdrawing its full-year 2020 guidance issued on February 5.", "withdraw", True),
    ("The company withdrew its fiscal 2020 financial outlook.", "withdraw", True),
    ("We are suspending our outlook for the second quarter.", "suspend", True),
    ("Guidance for fiscal 2020 is rescinded.", "rescind", True),
    ("Our previously issued guidance should no longer be relied upon.", "no_longer", True),
    ("We are no longer providing quarterly guidance.", "no_longer", True),
    ("Investors should not rely on the outlook provided on May 1.", "should_not_rely", True),
    ("We are not providing guidance for the second quarter or full-year 2020.", "not_providing", False),
    ("While we are not providing a full year 2025 revenue outlook, we expect growth.", "not_providing", False),
    ("Deposit withdrawals increased; we remain cautious on the outlook.", None, False),   # plural `withdrawals` is not in the list
    ("We expect revenue of $5.0 to $5.2 billion.", None, False),                         # no guidance object
    ("We withdrew from the joint venture in 2019 and sold the remaining assets, which ended our involvement with the partner "
     "in that market entirely, and we provide our outlook below.", None, False),         # verb and object too far apart
])
def test_classify(text, cls, cand):
    got_cls, matched, is_cand = LEX.classify(text)
    assert (got_cls, is_cand) == (cls, cand)
    assert (matched is None) == (cls is None)


def test_candidate_class_wins_over_count_only():
    # "no longer providing" is a candidate (a suspension), even though "providing" alone would be count-only
    assert LEX.classify("We are no longer providing guidance and are not providing an outlook.")[0] == "no_longer"


def fixture(tmp_path):
    rows = [
        ("s1", "0000000001", "0000000001-20-000010", "8-K", dt.date(2020, 3, 20), "press_release", "EX-99.1", 0, 80,
         "The Company is withdrawing its full-year 2020 guidance."),
        ("s2", "0000000001", "0000000001-20-000020", "10-Q", dt.date(2020, 5, 5), "mdna", "10-Q", 100, 180,
         "As previously announced, we withdrew our 2020 outlook."),
        ("s3", "0000000002", "0000000002-21-000001", "8-K", dt.date(2021, 2, 1), "press_release", "EX-99.1", 0, 60,
         "We are not providing guidance for 2021."),
        ("s4", "0000000002", "0000000002-21-000001", "8-K", dt.date(2021, 2, 1), "press_release", "EX-99.1", 61, 120,
         "Revenue grew 5%."),
    ]
    sent = pd.DataFrame(rows, columns=ws.SENT_COLS)
    d = tmp_path / "proc_x"
    d.mkdir()
    sent.to_parquet(d / "sentences.parquet", index=False)
    pd.DataFrame({"accession": ["0000000001-20-000010", "0000000001-20-000020", "0000000002-21-000001"],
                  "ticker_2015": ["AAA", "AAA", "BBB"], "cik": ["0000000001", "0000000001", "0000000002"]}
                 ).to_parquet(d / "filings.parquet", index=False)
    (d / "manifest.json").write_text(json.dumps({"run_id": "proc_x"}))
    return d


def test_run_outputs_counts_and_checker_sheet(tmp_path):
    d = fixture(tmp_path)
    c = ws.run(d, tmp_path / "out")
    assert c["processed_run"] == "proc_x" and c["sentences_read"] == 4
    assert c["candidates"] == 2 and c["candidate_companies"] == 1 and c["candidate_filings"] == 2
    assert c["candidates_by_class"] == {"withdraw": 2} and c["candidates_by_year"] == {"2020": 2}
    assert c["count_only_by_class"] == {"not_providing": 1}
    assert len(c["lexicon_sha256"]) == 64 and len(c["sentences_sha256"]) == 64
    sheet = pd.read_csv(tmp_path / "out" / "checker_sheet.csv", dtype=str, keep_default_na=False)
    assert list(sheet.columns) == ws.CHECKER_COLS
    assert "match_class" not in sheet.columns and "matched_text" not in sheet.columns   # the list's guess does not steer the checker
    assert (sheet[["is_withdrawal", "period_scope", "metric_scope", "checker", "note"]] == "").all().all()
    assert list(sheet["candidate_id"]) == ["w00001", "w00002"] and list(sheet["ticker"]) == ["AAA", "AAA"]
    assert sheet["filing_url"][0] == "https://www.sec.gov/Archives/edgar/data/1/000000000120000010/0000000001-20-000010-index.htm"
    assert "candidates: 2" in (tmp_path / "out" / "summary.md").read_text()


def test_rerun_is_byte_identical(tmp_path):
    d = fixture(tmp_path)
    ws.run(d, tmp_path / "a")
    ws.run(d, tmp_path / "b")
    for name in ["candidates.csv", "checker_sheet.csv", "counts.json", "summary.md"]:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes(), name


def test_missing_input_stops(tmp_path):
    with pytest.raises(SystemExit, match="missing"):
        ws.run(tmp_path, tmp_path / "out")


# ------------------------------------------------------------------ v2: masked terms (v1 kept for the record)

V1 = ws.Lexicon(ws.DEFAULT_LEXICON.with_name("withdrawal_lexicon_v1.yaml"))


@pytest.mark.parametrize("text", [
    "Our 2021 outlook excludes the results of discontinued operations.",
    "Guidance for income from continuing operations; discontinued operations are presented separately.",
    "The outlook assumes no change in the discontinued reference rate.",
    "Guidance reflects discontinued merchandise categories.",
])
def test_v2_masks_terms_that_v1_flagged(text):
    assert V1.classify(text)[0] == "discontinue"          # v1 caught these (the reason for v2)
    assert LEX.classify(text)[0] is None                  # v2 does not


def test_v2_keeps_a_real_candidate_next_to_a_masked_term():
    text = "We withdrew our full-year guidance; discontinued operations are excluded from all figures."
    assert LEX.classify(text)[0] == "withdraw"
    assert LEX.classify("We will discontinue providing quarterly guidance.")[0] == "discontinue"


def test_default_is_v2_and_v1_has_no_exclusions():
    assert LEX.version == "withdrawal_lexicon_v2" and LEX.exclude is not None
    assert V1.version == "withdrawal_lexicon_v1" and V1.exclude is None
