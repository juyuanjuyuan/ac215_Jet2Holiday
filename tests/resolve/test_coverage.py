"""Label coverage tables (M3-01.8). Offline: a sample label build and inline rows."""
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import coverage as cv  # noqa: E402
from src.resolve import label_store as ls  # noqa: E402

RUN = "labels_20261105_r1"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("cov")
    ls.build(REPO / "data/sample/processed", {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}, RUN, root / "labels",
             processed_run="sample-5co-r2")
    lab = root / "labels" / RUN
    res = cv.build(lab / "labels.parquet", root / "out", lab / "manifest.json")
    return lab, root / "out", res


def test_outputs_and_totals(built):
    lab, out, res = built
    assert sorted(p.name for p in out.iterdir()) == ["coverage.md", "metric_year_tier.csv", "per_company.csv", "verdict_reason.csv"]
    labels = pd.read_parquet(lab / "labels.parquet")
    myt = pd.read_csv(out / "metric_year_tier.csv")
    assert myt["rows"].sum() == (labels["reason"] != "not_forward_looking").sum() == res["forward_looking"]
    vr = pd.read_csv(out / "verdict_reason.csv")
    assert vr["total"].sum() == (labels["split"] != "heldout").sum()
    pc = pd.read_csv(out / "per_company.csv", dtype={"cik": str})
    assert len(pc) == 350 and pc["rows"].fillna(0).sum() == len(labels) and (pc["company_group"] == "no rows").sum() == 345


def test_no_heldout_verdicts_anywhere(built):
    lab, out, _ = built
    labels = pd.read_parquet(lab / "labels.parquet")
    assert (labels["split"] == "heldout").sum() > 0                       # the sample has held-out rows, so the check means something
    vr = pd.read_csv(out / "verdict_reason.csv")
    assert list(vr.columns) == ["verdict", "reason", "development", "purged", "live", "total"]
    pc = pd.read_csv(out / "per_company.csv", dtype={"cik": str}).set_index("cik")
    vis = labels[labels["split"] != "heldout"]
    exp = vis[vis["verdict"].isin(["fulfilled", "not_fulfilled"])].groupby("cik").size()
    assert (pc.loc[exp.index, "scored_outside_heldout"] == exp).all()
    md = (out / "coverage.md").read_text()
    assert "held-out" in md.lower() and "| heldout |" not in md


def test_manifest_mismatch_stops(built, tmp_path):
    lab, _, _ = built
    bad = tmp_path / "manifest.json"
    bad.write_text((lab / "manifest.json").read_text().replace(ls.sha256(lab / "labels.parquet"), "0" * 64))
    with pytest.raises(SystemExit, match="does not match"):
        cv.build(lab / "labels.parquet", tmp_path / "o", bad)


def test_cannot_falsify_definition():
    df = pd.DataFrame({
        "proposition_id": list("abcdef"), "cik": ["1"] * 6, "t0_date": ["2020-01-01"] * 6,
        "verdict": ["indeterminate", "indeterminate", "fulfilled", "indeterminate", "indeterminate", "indeterminate"],
        "reason": ["tier_below_3", "unscorable_by_extractor", None, "not_forward_looking", "out_of_scope_metric", "tier_below_3"],
        "split": ["development"] * 6, "company_group": ["original_50"] * 6, "metric_family": ["revenue", "revenue", "revenue", None, "capex", "other"],
        "extractor_tier": pd.array([0, 2, 3, 0, 1, None], dtype="Int64"), "claim_key": [None, None, "k", None, None, None]})
    d = cv.prepare(df)
    assert list(d["cannot_falsify"]) == [True, True, False, False, False, False]   # tier 0, unscorable; not the non-forward-looking row
    assert list(d["tier"]) == ["0", "2", "3", "0", "1", "none"] and d.loc[3, "metric_family"] == "none"
