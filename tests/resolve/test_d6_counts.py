"""D6 count study (M3-01.10). Offline: a sample label build and inline records."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import d6_counts as d6  # noqa: E402
from src.resolve import label_store as ls  # noqa: E402

RUN = "labels_20261110_r1"
RECS = str(REPO / "data/sample/extractions/*.records.jsonl")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("d6")
    ls.build(REPO / "data/sample/processed", {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}, RUN, root / "l",
             processed_run="sample-5co-r2")
    lab = root / "l" / RUN / "labels.parquet"
    meta = d6.count(lab, REPO / "data/sample/processed", [RECS], root / "out")
    return lab, root / "out", meta


def test_totals_match_the_label_store(built):
    lab, out, meta = built
    labels = pd.read_parquet(lab)
    for fam in d6.FAMILIES:
        assert meta["rows"][fam] == (labels["metric_family"] == fam).sum()
    ftb = pd.read_csv(out / "family_tier_basis.csv")
    assert ftb.groupby("family")["rows"].sum().to_dict() == meta["rows"]
    assert (ftb["claims"] <= ftb["claims_in_filing"]).all() and (ftb["claims_in_filing"] <= ftb["rows"]).all()


def test_sheet_is_blind_and_from_development_period(built):
    lab, out, _ = built
    s = pd.read_csv(out / "gm_basis_sheet.csv", dtype=str, keep_default_na=False)
    assert list(s.columns) == d6.SHEET_COLUMNS and "basis" not in "".join(s.columns).replace("human_basis", "")
    assert (s["human_basis"] == "").all() and s["item"].is_unique
    assert (pd.to_datetime(s["t0_date"]) < pd.Timestamp("2025-01-01")).all()
    labels = pd.read_parquet(lab).set_index("proposition_id")
    assert (labels.loc[s["proposition_id"], "metric_family"] == "gross_margin").all()
    assert labels.loc[s["proposition_id"], "extractor_tier"].isin([2, 3]).all()
    assert s["filing_index"].str.startswith("https://www.sec.gov/Archives/edgar/data/").all()


def test_sheet_is_never_overwritten(built):
    lab, out, _ = built
    with pytest.raises(SystemExit, match="never overwritten"):
        d6.count(lab, REPO / "data/sample/processed", [RECS], out)


def test_dedup_keys():
    labels = pd.DataFrame({"proposition_id": ["a", "b", "c", "d"], "cik": ["1"] * 4, "t0_date": ["2020-01-01", "2020-04-01", "2020-04-01", "2021-01-01"],
                           "split": ["development"] * 4, "metric_family": ["capex"] * 4, "extractor_tier": [3, 3, 3, 3], "label_run_id": ["x"] * 4})
    base = {"family": "capex", "basis": "GAAP", "target": "FY2020", "comparison": "level", "op": "between", "unit": "usd", "mag": "|1.0|2.0",
            "sentence": "s", "doc_type": "10-Q"}
    recs = pd.DataFrame([dict(base, proposition_id="a", accession="A1"),                       # first issue
                         dict(base, proposition_id="b", accession="A2"),                       # restated in a later filing
                         dict(base, proposition_id="c", accession="A2"),                       # repeated in the same filing
                         dict(base, proposition_id="d", accession="A3", target="FY2021")])     # another claim
    d = d6.claims(labels, recs)
    assert d["key_filing"].nunique() == 3 and d["key_claim"].nunique() == 2
    assert list(d6.first_issue(d)["proposition_id"]) == ["a", "d"]


def test_score(built, tmp_path):
    _, out, _ = built
    s = pd.read_csv(out / "gm_basis_sheet.csv", dtype=str, keep_default_na=False)
    with pytest.raises(SystemExit, match="without a human_basis"):
        d6.score(out / "gm_basis_sheet.csv", [RECS], tmp_path)
    s["human_basis"] = "GAAP"                                           # a test fixture, not a reading of the sentences
    s.loc[0, "human_basis"] = "unclear"
    p = tmp_path / "filled.csv"
    s.to_csv(p, index=False)
    res = d6.score(p, [RECS], tmp_path)
    assert res["n"] == len(s) and res["agree"] <= res["n"]
    assert json.loads((tmp_path / "gm_basis_score.json").read_text())["n"] == len(s)
    lo, hi = res["wilson95"]
    assert 0 <= lo <= res["agreement"] <= hi <= 1


def test_wilson():
    assert d6.wilson(80, 80)[1] == 1.0 and d6.wilson(0, 10)[0] == 0.0
