"""Label store schema v2 (ADR-0034): resolver v1, verdict source, lineage columns. Offline, on the repository sample."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import lineage  # noqa: E402

PROC = REPO / "data/sample/processed"
EXT = {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("lsv2")
    m1 = ls.build(PROC, EXT, "labels_20261112_r1", root / "v1", processed_run="sample-5co-r2")
    m2 = ls.build(PROC, EXT, "labels_20261112_r2", root / "v2", processed_run="sample-5co-r2", schema="label_store_v2")
    v1 = pd.read_parquet(root / "v1" / "labels_20261112_r1" / "labels.parquet")
    v2 = pd.read_parquet(root / "v2" / "labels_20261112_r2" / "labels.parquet")
    return v1, v2, m1, m2, root


def test_default_schema_is_v1_and_unchanged(built):
    v1, _, m1, _, _ = built
    assert m1["schema_version"] == "label_store_v1" and m1["rule_version"] == "resolve_v0"
    assert list(v1.columns) == m1["columns"]["resolver_v0"] + ls.ADDED_COLUMNS
    assert "added_v2" not in m1["columns"]


def test_v2_columns_in_order(built):
    v1, v2, _, m2, _ = built
    assert m2["schema_version"] == "label_store_v2" and m2["rule_version"] == "resolve_v1"
    assert list(v2.columns) == list(v1.columns) + ls.ADDED_COLUMNS_V2
    assert (v2["schema_version"] == "label_store_v2").all() and (v2["rule_version"] == "resolve_v1").all()
    assert v2["verdict_source"].eq("xbrl").all() and v2["claim_id"].notna().all()


def test_v2_non_gross_margin_rows_equal_v1(built):
    v1, v2, _, _, _ = built
    cols = [c for c in v1.columns if c not in ("label_run_id", "schema_version", "rule_version")]
    keep = (v2["metric_family"] != "gross_margin").to_numpy()
    pd.testing.assert_frame_equal(v1.loc[keep, cols].reset_index(drop=True), v2.loc[keep, cols].reset_index(drop=True))
    assert v2.loc[keep, ["target_value", "base_value", "gm_reason"]].isna().all().all()


def test_v2_gross_margin_rows_are_scored_by_rule_v1(built):
    _, v2, _, m2, _ = built
    g = v2[v2["metric_family"] == "gross_margin"]
    s = g[g["verdict"].isin(["fulfilled", "not_fulfilled"])]
    assert len(s) and s["quantity"].str.startswith(("gm_", "gp_")).all() and s["target_revenue"].isna().all()
    assert (pd.to_datetime(s["resolved_at"]) > pd.to_datetime(s["t0_date"])).all()
    assert m2["scored_rows_by_family_outside_heldout"].get("gross_margin", 0) <= len(s)


def test_v2_lineage_columns_match_lineage_build(built):
    _, v2, _, _, _ = built
    lin = lineage.build(lineage.records_frame([str(p) for p in EXT["ext_doc_v1"]]), v2.set_index("proposition_id")["t0_date"])
    def norm(d):  # a parquet round trip turns None into NaN in object columns; compare values, not the null spelling
        d = d[lineage.COLUMNS].set_index("proposition_id").sort_index().astype(object)
        return d.where(pd.notna(d), None)
    pd.testing.assert_frame_equal(norm(v2), norm(lin), check_dtype=False)


def test_v2_manifest_masks_heldout_verdicts(built):
    _, _, _, m2, root = built
    assert all(v is None for k, v in m2["split_by_verdict"]["heldout"].items() if k != "total")
    disk = json.loads((root / "v2" / "labels_20261112_r2" / "manifest.json").read_text())
    assert disk["columns"]["added_v2"] == ls.ADDED_COLUMNS_V2 and isinstance(disk["scored_rows_heldout_total"], int)


def test_unknown_schema_stops(tmp_path):
    with pytest.raises(SystemExit):
        ls.build(PROC, EXT, "labels_20261112_r3", tmp_path, processed_run="sample-5co-r2", schema="label_store_v9")
