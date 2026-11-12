"""Count study of the `other` family (src/resolve/other_counts.py). Offline: a sample label build and synthetic inputs."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import other_counts as oc  # noqa: E402
from src.resolve import split as splitmod  # noqa: E402

RUN = "labels_20261112_r9"
RECS = str(REPO / "data/sample/extractions/*.records.jsonl")


@pytest.mark.parametrize("sentence,cls", [
    ("We expect adjusted EBITDA margin to expand", "ebitda"),
    ("Free cash flow should exceed operating income", "free_cash_flow"),
    ("Diluted earnings per share of $1.20 to $1.30", "eps"),
    ("Net income per diluted common share is expected to be in the range of $3.02 to $3.26", "eps"),
    ("AFFO per share of $2.10 to $2.20", "ffo"),
    ("Funds from operations per diluted share of $1.95", "ffo"),
    ("We expect net operating income to increase in 2017", "noi"),
    ("quarterly dividends of $0.50 per share", "dividend"),
    ("a share count of 303 million for purposes of calculating fourth quarter diluted earnings per share", "share_count"),
    ("We expect the property tax rate on our stores to rise", "operational"),
    ("We expect our effective tax rate to be about 15%", "effective_tax_rate"),
    ("Operating income is expected to be between $3.0 billion and $6.5 billion", "operating_income"),
    ("For Reality Labs, we expect operating losses to increase", "operating_income"),
    ("Research and development expenses will increase in 2017", "rnd_expense"),
    ("We expect sales and marketing expenses to increase as a percentage of revenues", "sga_expense"),
    ("Total operating expenses are expected to grow", "operating_expenses"),
    ("We expect 2022 total expenses to be in the range of $87-92 billion", "operating_expenses"),
    ("Other income/(expense) of approximately $550 million", "other_income"),
    ("We expect share-based compensation expense to grow", "stock_compensation"),
    ("We expect to incur exit costs relating to office space", "restructuring"),
    ("on track to complete its current $40 billion share repurchase program", "share_repurchase"),
    ("Cost of revenues will increase", "cost_of_revenue"),
    ("We expect depreciation to grow", "depreciation_amortization"),
    ("Net income will decline", "net_income"),
    ("We expect headcount to grow", "operational"),
    ("We expect non-ads revenue to be down year-over-year", "revenue_like"),
    ("We expect cash paid for taxes to increase", "income_taxes_paid"),
    ("this trend is expected to continue in fiscal year 2017", "unmatched"),
])
def test_classify_first_match_wins(sentence, cls):
    assert oc.classify(sentence) == cls


def test_quality_hints():
    assert oc.SEGMENT_RX.search("our Chicken segment's operating margin") and not oc.SEGMENT_RX.search("operating margin of 10%")


def test_lexicon_has_unique_classes_and_a_stable_hash():
    names = [c for c, *_ in oc.LEXICON]
    assert len(names) == len(set(names)) and "unmatched" not in names
    assert oc.lexicon_sha256() == oc.lexicon_sha256() and len(oc.lexicon_sha256()) == 64


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("oc")
    ls.build(REPO / "data/sample/processed", {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}, RUN, root / "l",
             processed_run="sample-5co-r2")
    lab = root / "l" / RUN / "labels.parquet"
    meta = oc.count(lab, [RECS], root / "out")
    return lab, root / "out", meta


def test_only_development_rows_are_counted(built):
    lab, out, meta = built
    dev = splitmod.read_split(lab, "development", columns=["proposition_id"])
    assert meta["development_rows"] == len(dev)
    fam = pd.read_csv(out / "families.csv")
    assert fam["development_rows"].sum() == len(dev)
    allrows = pd.read_parquet(lab, columns=["metric_family", "split"])
    want = allrows[allrows["split"] == "development"].groupby("metric_family").size().to_dict()
    assert fam.set_index("family")["development_rows"].to_dict() == want


def test_summary_covers_every_other_row_once(built):
    _, out, meta = built
    sm = pd.read_csv(out / "summary.csv")
    assert set(sm["class"]) == set(oc.CLASSES)
    assert sm["rows"].sum() == meta["other_rows"]
    assert (sm["tier3_claims_not_non_gaap"] <= sm["tier23_claims_not_non_gaap"]).all()
    ctb = pd.read_csv(out / "class_tier_basis.csv")
    assert ctb["rows"].sum() == meta["other_rows"] and (ctb["claims"] <= ctb["rows"]).all()


def test_lexicon_check_is_seeded_and_has_no_label_column(built, tmp_path):
    lab, out, _ = built
    first = pd.read_csv(out / "lexicon_check.csv")
    assert list(first.columns) == ["class", "proposition_id", "tier", "basis", "sentence"]
    assert first.groupby("class").size().max() <= oc.CHECK_N
    oc.count(lab, [RECS], tmp_path / "again")
    assert first.equals(pd.read_csv(tmp_path / "again" / "lexicon_check.csv"))
    meta = json.loads((out / "meta.json").read_text())
    assert meta["split"].startswith("development") and meta["lexicon_sha256"] == oc.lexicon_sha256()


def test_heldout_rows_are_never_loaded(tmp_path):
    lab = pd.DataFrame({
        "proposition_id": ["a#1", "b#1"], "cik": ["0000000001"] * 2, "t0_date": pd.to_datetime(["2024-03-01", "2025-03-01"]).date,
        "metric_family": ["other", "other"], "extractor_tier": [3, 3], "label_run_id": [RUN] * 2,
        "resolved_at": [None, None], "reason": ["out_of_scope_metric"] * 2})
    p = tmp_path / "labels.parquet"
    lab.to_parquet(p, index=False)
    rec = {"proposition_id": "a#1", "source": {"accession": "x"}, "metric": {"family": "other", "basis": "GAAP"},
           "target_period": {"label": "FY2024"}, "comparison": {"type": "level"}, "magnitude": {"op": "=", "value": 1.0},
           "raw_span": "Operating income of $1 billion"}
    (tmp_path / "r.records.jsonl").write_text(json.dumps(rec) + "\n")   # no record for b#1: loading it would stop the count
    meta = oc.count(p, [str(tmp_path / "*.records.jsonl")], tmp_path / "out")
    assert meta["development_rows"] == 1
    sm = pd.read_csv(tmp_path / "out" / "summary.csv").set_index("class")
    assert sm.loc["operating_income", "tier3_claims_not_non_gaap"] == 1
