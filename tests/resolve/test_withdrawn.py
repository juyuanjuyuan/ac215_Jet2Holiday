"""`withdrawn` (ADR-0022 items 2-5) and label store schema v3. Offline: synthetic classifier answers on the repository sample."""
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import withdrawn as wd  # noqa: E402

PROC = REPO / "data/sample/processed"
EXT = {"ext_doc_v1": [REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"]}
PROV = {"run_id": "withdrawal_cls_v1", "model": "claude-sonnet-5-5", "effort": "medium", "config_sha256": "c" * 64,
        "prompt_sha256": "p" * 64, "schema_sha256": "s" * 64}


def answer(cid, cik, day, metric=("all",), scope="all_open", periods=(), status="ok", is_w="yes", acc="0000000000-20-000001"):
    return {"candidate_id": cid, "sent_id": f"sent_{cid}", "cik": cik, "accession": acc, "t0_date": str(day), "status": status,
            "grounded": status == "ok", "attempts": 1, "error": None, "model_used": PROV["model"],
            "answer": {"is_withdrawal": is_w, "metric_scope": list(metric), "period_scope": scope, "periods": list(periods),
                       "evidence_quote": "we are withdrawing our guidance", "reason": "r"}, **PROV}


def write(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return path


def row(**kw):
    base = {"cik": "0000000001", "metric_family": "revenue", "verdict": "fulfilled", "reason": None, "target_label": "FY2020",
            "t0": dt.date(2020, 2, 1), "resolved": dt.date(2021, 2, 1)}
    return {**base, **kw}


def ev(**kw):
    base = {"cik": "0000000001", "withdrawn_at": dt.date(2020, 4, 1), "metric_scope": ("all",), "period_scope": "all_open", "periods": ()}
    return {**base, **kw}


@pytest.mark.parametrize("r,e,expected", [
    (row(), ev(), True),
    (row(cik="0000000002"), ev(), False),
    (row(metric_family="gross_margin"), ev(metric_scope=("revenue",)), False),           # named metric: only that one
    (row(metric_family="gross_margin"), ev(metric_scope=("all",)), True),                # no metric named: all guidance (item 1)
    (row(t0=dt.date(2020, 4, 1)), ev(), False),                                            # issued with the withdrawal: a new claim
    (row(t0=dt.date(2020, 5, 1)), ev(), False),                                            # reinstated guidance after it
    (row(resolved=dt.date(2020, 3, 15)), ev(), False),                                     # outcome public before the withdrawal
    (row(resolved=dt.date(2020, 4, 1)), ev(), False),                                      # ... or on the same day
    (row(verdict="indeterminate", reason="not_yet_reported", resolved=None), ev(), True),  # open claim
    (row(verdict="indeterminate", reason="fact_missing", resolved=None), ev(), False),     # other indeterminate stays
    (row(verdict="indeterminate", reason="not_gaap", resolved=None), ev(), False),
    (row(target_label="FY2020Q2"), ev(period_scope="periods", periods=("FY2020",)), False),
    (row(target_label="FY2020"), ev(period_scope="periods", periods=("FY2020",)), True),
    (row(target_label="FY2021"), ev(period_scope="all_open"), True),
    (row(non_numeric=True, metric_family="none"), ev(metric_scope=("all",)), False),        # ADR-0035 item 5 amendment: no metric
    (row(non_numeric=True, metric_family="revenue"), ev(metric_scope=("all",)), False),     # named withdraws financial guidance only
    (row(non_numeric=True, metric_family="revenue"), ev(metric_scope=("revenue",)), True),  # a named metric still reaches its family
    (row(non_numeric=True, metric_family="revenue"), ev(metric_scope=("gross_margin",)), False),
    (row(non_numeric=False, metric_family="none"), ev(metric_scope=("all",)), True),        # other rows: unchanged
])
def test_reaches(r, e, expected):
    assert wd.reaches(r, e) is expected


def test_events_keep_only_grounded_yes(tmp_path):
    p = write(tmp_path / "a.jsonl", [answer("w1", "1", "2020-04-02"), answer("w2", "1", "2020-04-03", status="ungrounded"),
                                     answer("w3", "1", "2020-04-04", is_w="no"), answer("w4", "1", "2020-04-05", is_w="unsure")])
    e = wd.events(p)
    assert list(e["candidate_id"]) == ["w1"] and e["cik"][0] == "0000000001" and e["withdrawn_at"][0] == dt.date(2020, 4, 2)


def test_earliest_event_wins():
    df = pd.DataFrame([{"cik": "0000000001", "metric_family": "revenue", "verdict": "fulfilled", "reason": None, "target_label": "FY2020",
                        "t0_date": "2020-02-01", "resolved_at": dt.date(2021, 2, 1), "withdrawal_checked": False}])
    e = pd.DataFrame([dict(ev(withdrawn_at=dt.date(2020, 3, 20)), accession="a1", sent_id="s1", quote="q1", candidate_id="w1"),
                      dict(ev(withdrawn_at=dt.date(2020, 5, 1)), accession="a2", sent_id="s2", quote="q2", candidate_id="w2")])
    out = wd.apply(df, e)
    wd.check(out)
    assert out["verdict"][0] == "withdrawn" and out["withdrawal_accession"][0] == "a1" and out["resolved_at"][0] == dt.date(2020, 3, 20)
    assert out["verdict_without_withdrawal"][0] == "fulfilled" and out["resolved_at_without_withdrawal"][0] == dt.date(2021, 2, 1)
    assert out["reason"][0] is None and out["withdrawal_checked"][0]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("lsv3")
    ls.build(PROC, EXT, "labels_20261112_r2", root / "v2", processed_run="sample-5co-r2", schema="label_store_v2")
    v2 = pd.read_parquet(root / "v2" / "labels_20261112_r2" / "labels.parquet")
    s = v2[v2["verdict"].isin(["fulfilled", "not_fulfilled"])].copy()
    s["gap"] = (pd.to_datetime(s["resolved_at"]) - pd.to_datetime(s["t0_date"])).dt.days
    target = s[s["gap"] >= 3].sort_values(["t0_date", "proposition_id"]).iloc[0]
    day = (pd.Timestamp(target["t0_date"]) + pd.Timedelta(days=1)).date()
    answers = write(root / "answers.jsonl", [answer("w00001", target["cik"], day, metric=(target["metric_family"],),
                                                    scope="periods", periods=(target["target_label"],)),
                                             answer("w00002", target["cik"], day, status="ungrounded")])
    m3 = ls.build(PROC, EXT, "labels_20261112_r3", root / "v3", processed_run="sample-5co-r2", schema="label_store_v3", withdrawals=answers)
    v3 = pd.read_parquet(root / "v3" / "labels_20261112_r3" / "labels.parquet")
    empty = write(root / "empty.jsonl", [])
    ls.build(PROC, EXT, "labels_20261112_r4", root / "v3e", processed_run="sample-5co-r2", schema="label_store_v3", withdrawals=empty)
    v3e = pd.read_parquet(root / "v3e" / "labels_20261112_r4" / "labels.parquet")
    return v2, v3, v3e, m3, target, day


def test_v3_columns_and_versions(built):
    v2, v3, _, m3, _, _ = built
    assert list(v3.columns) == list(v2.columns) + ls.ADDED_COLUMNS_V3
    assert m3["schema_version"] == "label_store_v3" and m3["rule_version"] == "resolve_v2" and (v3["rule_version"] == "resolve_v2").all()
    assert v3["withdrawal_checked"].all() and m3["columns"]["added_v3"] == ls.ADDED_COLUMNS_V3


def test_v3_withdraws_only_what_the_event_reaches(built):
    v2, v3, _, m3, target, day = built
    w = v3[v3["verdict"] == "withdrawn"]
    assert target["proposition_id"] in set(w["proposition_id"])
    assert (w["cik"] == target["cik"]).all() and (w["metric_family"] == target["metric_family"]).all()
    assert (w["target_label"] == target["target_label"]).all() and (w["verdict_source"] == "sec_filing_text").all()
    assert (pd.to_datetime(w["withdrawn_at"]).dt.date == day).all() and (pd.to_datetime(w["t0_date"]).dt.date < day).all()
    old = v2.set_index("proposition_id").loc[w["proposition_id"]]
    assert list(w["verdict_without_withdrawal"]) == list(old["verdict"])
    assert m3["withdrawals"]["events"] == 1 and m3["withdrawals"]["answers_by_status"] == {"ok": 1, "ungrounded": 1}


def test_v3_other_rows_equal_v2(built):
    v2, v3, _, _, _, _ = built
    keep = (v3["verdict"] != "withdrawn").to_numpy()
    cols = [c for c in v2.columns if c not in ("label_run_id", "schema_version", "rule_version", "withdrawal_checked")]
    pd.testing.assert_frame_equal(v2.loc[keep, cols].reset_index(drop=True), v3.loc[keep, cols].reset_index(drop=True))


def test_v3_without_events_equals_v2(built):
    v2, _, v3e, _, _, _ = built
    cols = [c for c in v2.columns if c not in ("label_run_id", "schema_version", "rule_version", "withdrawal_checked")]
    pd.testing.assert_frame_equal(v2[cols], v3e[cols])
    assert v3e[ls.ADDED_COLUMNS_V3[2:]].isna().all().all()


def test_v3_needs_withdrawals_and_only_v3_takes_them(tmp_path):
    with pytest.raises(SystemExit, match="withdrawals"):
        ls.build(PROC, EXT, "labels_20261112_r5", tmp_path, processed_run="sample-5co-r2", schema="label_store_v3")
    with pytest.raises(SystemExit, match="withdrawals"):
        ls.build(PROC, EXT, "labels_20261112_r6", tmp_path, processed_run="sample-5co-r2", schema="label_store_v2",
                 withdrawals=tmp_path / "a.jsonl")


def test_directional_columns_withdraw_a_tier2_claim_the_main_verdict_never_scores():
    """Tier 2: the main verdict is indeterminate by scope, the directional verdict is scored; only the directional one is withdrawn."""
    df = pd.DataFrame([{"cik": "0000000001", "metric_family": "revenue", "verdict": "indeterminate", "reason": "tier_below_3",
                        "target_label": "FY2020", "t0_date": "2020-02-01", "resolved_at": None, "withdrawal_checked": False,
                        "dir_verdict": "not_fulfilled", "dir_reason": None, "dir_resolved_at": dt.date(2021, 2, 1)}])
    e = pd.DataFrame([dict(ev(withdrawn_at=dt.date(2020, 4, 1)), accession="a1", sent_id="s1", quote="q1", candidate_id="w1")])
    main = wd.apply(df, e)
    wd.check(main)
    assert main["verdict"][0] == "indeterminate" and main["withdrawn_at"].isna().all()
    d = wd.apply(main, e, wd.DIRECTIONAL)
    wd.check(d, wd.DIRECTIONAL)
    assert d["dir_verdict"][0] == "withdrawn" and d["dir_verdict_without_withdrawal"][0] == "not_fulfilled"
    assert d["dir_resolved_at"][0] == dt.date(2020, 4, 1) and d["dir_resolved_at_without_withdrawal"][0] == dt.date(2021, 2, 1)
    assert d["dir_withdrawal_accession"][0] == "a1" and d["verdict"][0] == "indeterminate"
    assert "withdrawal_quote" in d and d["withdrawal_quote"].isna().all()      # main columns untouched by the directional pass
