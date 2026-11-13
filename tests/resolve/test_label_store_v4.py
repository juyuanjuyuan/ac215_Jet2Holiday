"""Label store schema v4 (ADR-0027 in the label store): directional columns, withdrawals on `dir_verdict`, `dir_split`, and
`read_split` on the directional outcome. Offline: the repository sample and synthetic classifier answers."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import split as splitmod  # noqa: E402
from src.resolve import tiers  # noqa: E402
from src.resolve.run import load_records  # noqa: E402

PROC = REPO / "data/sample/processed"
EXT = {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}
PROV = {"run_id": "withdrawal_cls_v1", "model": "claude-sonnet-5-5", "effort": "medium", "config_sha256": "c" * 64,
        "prompt_sha256": "p" * 64, "schema_sha256": "s" * 64}


def answer(cid, cik, day):
    return {"candidate_id": cid, "sent_id": f"sent_{cid}", "cik": cik, "accession": f"0000000000-20-{cid[-6:]}", "t0_date": str(day),
            "status": "ok", "grounded": True, "attempts": 1, "error": None, "model_used": PROV["model"],
            "answer": {"is_withdrawal": "yes", "metric_scope": ["all"], "period_scope": "all_open", "periods": [],
                       "evidence_quote": "we are withdrawing our guidance", "reason": "r"}, **PROV}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("lsv4")
    empty = root / "empty.jsonl"
    empty.write_text("")
    ls.build(PROC, EXT, "labels_20261112_r1", root / "a", processed_run="sample-5co-r2", schema="label_store_v4", withdrawals=empty)
    base = pd.read_parquet(root / "a" / "labels_20261112_r1" / "labels.parquet")
    # a withdrawal one day after a directionally scored claim of tier 1 or 2 (main verdict indeterminate), else of tier 3
    sc = base[base["dir_verdict"].isin(["fulfilled", "not_fulfilled"])].copy()
    sc["gap"] = (pd.to_datetime(sc["dir_resolved_at"]) - pd.to_datetime(sc["t0_date"])).dt.days
    sc = sc[sc["gap"] >= 3].sort_values(["extractor_tier", "t0_date", "proposition_id"])
    target = sc.iloc[0]
    day = (pd.Timestamp(target["t0_date"]) + pd.Timedelta(days=1)).date()
    ans = root / "answers.jsonl"
    ans.write_text(json.dumps(answer("w00001", target["cik"], day)) + "\n")
    m4 = ls.build(PROC, EXT, "labels_20261112_r2", root / "b", processed_run="sample-5co-r2", schema="label_store_v4", withdrawals=ans)
    v4 = pd.read_parquet(root / "b" / "labels_20261112_r2" / "labels.parquet")
    ls.build(PROC, EXT, "labels_20261112_r3", root / "c", processed_run="sample-5co-r2", schema="label_store_v3", withdrawals=ans)
    v3 = pd.read_parquet(root / "c" / "labels_20261112_r3" / "labels.parquet")
    return base, v4, v3, m4, target, day, root / "b" / "labels_20261112_r2" / "labels.parquet"


def test_v4_columns_and_manifest(built):
    _, v4, v3, m4, _, _, _ = built
    assert list(v4.columns) == list(v3.columns) + ls.ADDED_COLUMNS_V4
    assert m4["schema_version"] == "label_store_v4" and m4["rule_version"] == "resolve_v2"
    assert m4["columns"]["added_v4"] == ls.ADDED_COLUMNS_V4 and (v4["dir_rule_version"] == tiers.DIR_RULE_VERSION).all()
    d = m4["directional"]
    assert d["window_quarters"] == tiers.WINDOW_QUARTERS and sum(d["rows_by_dir_split"].values()) == len(v4)
    assert not any(k.endswith("|indeterminate") for k in d["development_by_tier_and_dir_verdict"])


def test_v4_main_columns_equal_v3(built):
    _, v4, v3, _, _, _, _ = built
    cols = [c for c in v3.columns if c not in ("label_run_id", "schema_version")]
    pd.testing.assert_frame_equal(v3[cols], v4[cols])


def test_dir_verdict_without_withdrawal_is_tiers_output(built):
    base, v4, _, _, _, _, _ = built
    recs = {r["proposition_id"]: r for r in load_records(EXT["ext_doc_v1"])}
    ctx = tiers.load_ctx(PROC)
    t0 = v4.set_index("proposition_id")["t0_date"]
    exp = []
    for pid in v4["proposition_id"]:
        r = json.loads(json.dumps(recs[pid]))
        r["source"]["t0_date"] = pd.Timestamp(t0[pid]).date().isoformat()
        exp.append(tiers.resolve_direction(r, ctx)["dir_verdict"])
    assert list(v4["dir_verdict_without_withdrawal"]) == exp
    assert list(base["dir_verdict"]) == exp                         # no withdrawals: the directional verdict is the rule's
    assert base[ls.withdrawn.DIR_COLUMNS[2:]].isna().all().all()


def test_withdrawal_reaches_the_directional_verdict(built):
    _, v4, _, m4, target, day, _ = built
    row = v4.set_index("proposition_id").loc[target["proposition_id"]]
    assert row["dir_verdict"] == "withdrawn" and row["dir_verdict_without_withdrawal"] == target["dir_verdict"]
    assert pd.Timestamp(row["dir_withdrawn_at"]).date() == day and pd.Timestamp(row["dir_resolved_at"]).date() == day
    assert pd.isna(row["dir_reason"]) and row["dir_withdrawal_accession"] == "0000000000-20-w00001"
    assert pd.isna(row["withdrawn_at"]) or row["verdict"] == "withdrawn"        # the main verdict follows its own eligibility
    w = v4[v4["dir_verdict"] == "withdrawn"]
    assert (w["cik"] == target["cik"]).all() and (w["metric_family"] == "revenue").all()
    assert (pd.to_datetime(w["t0_date"]).dt.date < day).all()
    assert m4["directional"]["dir_withdrawn_rows_outside_heldout"] == int((w["dir_split"] != "heldout").sum())


def test_dir_split_is_the_split_of_the_directional_outcome(built):
    _, v4, _, _, _, _, _ = built
    exp = splitmod.assign_split(v4, resolved_col="dir_resolved_at", reason_col="dir_reason")["split"]
    assert list(v4["dir_split"]) == list(exp)
    assert (v4.loc[v4["dir_verdict"] == "indeterminate", "dir_split"].isin(["development", "heldout", "purged", "live"])).all()


def test_read_split_on_the_directional_outcome(built):
    _, v4, _, _, _, _, path = built
    log = path.parent / "access.jsonl"
    dev = splitmod.read_split(path, "development", resolved_col="dir_resolved_at", reason_col="dir_reason", log_path=log)
    assert len(dev) == int((v4["dir_split"] == "development").sum())
    assert (pd.to_datetime(dev["t0_date"]) < pd.Timestamp(splitmod.HELDOUT_START)).all()
    main_dev = splitmod.read_split(path, "development", log_path=log)
    assert len(main_dev) == int((v4["split"] == "development").sum())
    with pytest.raises(splitmod.HeldOutAccessError):
        splitmod.read_split(path, "heldout", resolved_col="dir_resolved_at", reason_col="dir_reason")
