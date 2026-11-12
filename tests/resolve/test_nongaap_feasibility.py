"""Feasibility count for non-GAAP and non-numeric guidance (src/resolve/nongaap_feasibility.py). Offline."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import nongaap_feasibility as nf  # noqa: E402
from src.resolve import split as splitmod  # noqa: E402

RUN = "labels_20261112_r8"
RECS = str(REPO / "data/sample/extractions/*.records.jsonl")
PROC = REPO / "data/sample/processed"


@pytest.mark.parametrize("basis,tier,group", [
    ("non_GAAP", "3", "nongaap_numeric"), ("non_GAAP", "2", "nongaap_direction"), ("non_GAAP", "1", "nongaap_direction"),
    ("non_GAAP", "0", "nongaap_tier0"), ("GAAP", "0", "gaap_non_numeric"), ("unclear", "0", "gaap_non_numeric"),
    ("GAAP", "3", None), ("GAAP", "2", None)])
def test_groups(basis, tier, group):
    assert nf.group_of(basis, tier) == group


@pytest.mark.parametrize("sentence,event", [
    ("The transaction is expected to close in the second half of 2017.", "deal_closing"),
    ("We expect to complete the spin-off of our consumer business next year", "spin_off_or_divestiture"),
    ("Echo and Alexa are coming to Italy later this year, and we will launch in Spain", "launch_or_opening"),
    ("We expect FDA approval in 2019", "regulatory_or_legal"),
    ("We intend to refinance the notes due 2020", "financing"),
    ("on a path to achieve 100% renewable energy by 2025", "environmental_or_esg"),
    ("Our outlook is positive", "other_event"),
])
def test_event_type(sentence, event):
    assert nf.event_type(sentence) == event


def test_metric_matches_uses_family_keywords_and_the_other_lexicon():
    assert nf.metric_matches("revenue", "Non-GAAP revenue of $5.1 billion")
    assert nf.metric_matches("gross_margin", "Adjusted gross margin was 61.2%")
    assert nf.metric_matches("eps", "Non-GAAP diluted EPS of $1.32")
    assert not nf.metric_matches("eps", "Non-GAAP operating income of $2.1 billion")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("nf")
    ls.build(PROC, {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}, RUN, root / "l",
             processed_run="sample-5co-r2")
    lab = root / "l" / RUN / "labels.parquet"
    meta = nf.count(lab, [RECS], PROC, root / "out")
    return lab, root / "out", meta


def test_count_reads_development_only_and_writes_every_output(built):
    lab, out, meta = built
    for f in ("groups.csv", "nongaap_numeric_match.csv", "match_check.csv", "non_numeric_events.csv", "meta.json"):
        assert (out / f).exists(), f
    assert meta["split"].startswith("development")
    d = nf.claims(lab, [RECS])
    dev = set(splitmod.read_split(lab, "development", columns=["proposition_id"])["proposition_id"])
    assert set(d["proposition_id"]) <= dev
    assert meta["release_found"] <= meta["nongaap_numeric_with_explicit_target"]
    assert meta["with_candidate"] <= meta["release_found"]


def test_match_check_has_no_extractor_value_column(built):
    _, out, _ = built
    cols = list(pd.read_csv(out / "match_check.csv").columns)
    assert cols == ["cls", "proposition_id", "target", "release_accession", "claim_sentence", "first_candidate"]


def test_match_needs_the_target_release_after_t0_and_a_candidate_sentence():
    num = pd.DataFrame({"proposition_id": ["p#1", "p#2"], "cik": ["0000000001"] * 2, "cls": ["eps", "eps"],
                        "target": ["FY2020Q2", "FY2020"], "t0_date": ["2020-04-30", "2020-04-30"], "sentence": ["x", "y"]})
    sents = pd.DataFrame({
        "cik": ["0000000001"] * 3, "accession": ["a", "a", "b"], "form": ["8-K"] * 3, "section": ["press_release"] * 3,
        "t0_date": pd.to_datetime(["2020-07-30", "2020-07-30", "2021-02-01"]), "fiscal_year": [2020, 2020, 2020],
        "fiscal_quarter": [2, 2, 4], "is_candidate_fls": [False, True, False],
        "text": ["Non-GAAP diluted EPS was $1.10", "We expect non-GAAP EPS of $1.20 next quarter", "GAAP EPS was $4.00"]})
    m = nf.match(num, sents).set_index("proposition_id")
    assert m.loc["p#1", "release_found"] and m.loc["p#1", "n_candidates"] == 1           # the forward-looking sentence is not a candidate
    assert m.loc["p#2", "release_found"] and m.loc["p#2", "n_candidates"] == 0           # no non-GAAP marker in the Q4 release sentence
