"""Label store schema v5 (ADR-0042): `company_release` verdicts (M4-12 steps 1 and 2) next to the XBRL verdicts. Offline: the
repository sample plus four synthetic non-GAAP records cloned from a sample filing, and small synthetic verdict tables."""
import copy
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import source_verdicts as sv  # noqa: E402

PROC = REPO / "data/sample/processed"
SAMPLE = REPO / "data/sample/extractions/ext_doc_v1.records.jsonl"
CIK = "0001018724"
FILINGS = {"2018-02-01": "0001018724-18-000002", "2018-04-26": "0001018724-18-000070", "2018-07-26": "0001018724-18-000106",
           "2018-10-25": "0001018724-18-000157", "2019-04-25": "0001018724-19-000041"}
READER = {"run_id": "nongaap_actual_v1_full", "model": "claude-sonnet-5-5", "effort": "medium", "config_sha256": "c" * 64,
          "prompt_sha256": "p" * 64, "schema_sha256": "s" * 64}
VCOLS = ["proposition_id", "cik", "t0_date", "target", "measure", "quantity", "op", "low", "high", "release_accession", "release_t0",
         "raw_span", "verdict", "reason", "realized", "within_range", "actual_period", "actual_basis", "computed", "quote", "note"]


def records() -> list[dict]:
    recs = [json.loads(line) for line in SAMPLE.read_text().splitlines()]
    tmpl = next(r for r in recs if r["proposition_id"] == "df256bf8a0b13a3595cc#2")   # a non-GAAP revenue claim with a range
    src = {r["source"]["accession"]: r["source"] for r in recs if r["cik"] == CIK}

    def clone(pid, day, target, **kw):
        r = copy.deepcopy(tmpl)
        s = src[FILINGS[day]]
        r.update(proposition_id=pid, cik=CIK, source={**r["source"], "accession": s["accession"], "t0_date": day, "sent_id": s["sent_id"],
                                                      "doc_type": s["doc_type"]})
        r["raw_span"] = "net sales growth of 11% to 18% excluding currency"
        r["target_period"] = {"label": target, "kind": "explicit", "quarters_ahead": None}
        r["comparison"] = {"type": "yoy", "base_period": None}
        for k, v in kw.items():
            r[k] = v
        return r
    mag = dict(resolvability_tier=3)
    dirn = dict(resolvability_tier=2, magnitude={"op": None, "value": None, "low": None, "high": None, "unit": None, "source": None},
                unscorable_reason="no_direction_or_magnitude", raw_span="we expect net sales to grow excluding currency")
    return recs + [clone("syn_m1#1", "2018-02-01", "FY2018Q2", **mag),      # the scored claim (first mention)
                   clone("syn_m2#1", "2018-04-26", "FY2018Q2", **mag),      # the same claim again, before the release
                   clone("syn_m3#1", "2018-07-26", "FY2018Q2", **mag),      # the same claim on the release day: not changed
                   clone("syn_d1#1", "2018-10-25", "FY2019Q1", **dirn)]     # a direction-only claim (step 2)


def verdict_dir(root: Path, kind: str, rows: list[dict]) -> Path:
    d = root / kind
    d.mkdir()
    cols = VCOLS if kind == "magnitude" else VCOLS[:9] + ["direction"] + VCOLS[9:]
    pd.DataFrame(rows).reindex(columns=cols).fillna("").to_csv(d / "verdicts.csv", index=False)
    (d / "summary.json").write_text(json.dumps({"reader": {**READER, "run_id": f"nongaap_{kind}_test"}}))
    return d


MAG = {"proposition_id": "syn_m1#1", "cik": CIK, "t0_date": "2018-02-01", "target": "FY2018Q2", "measure": "revenue", "quantity": "yoy_pct",
       "op": "between", "low": "11.0", "high": "18.0", "release_accession": FILINGS["2018-07-26"], "release_t0": "2018-07-26",
       "verdict": "fulfilled", "reason": "", "realized": "13.5", "within_range": "True", "actual_period": "FY2018Q2",
       "actual_basis": "non_GAAP", "computed": "False", "quote": "net sales increased 39% ... excluding currency, 13.5%"}
DIRN = {"proposition_id": "syn_d1#1", "cik": CIK, "t0_date": "2018-10-25", "target": "FY2019Q1", "measure": "revenue", "quantity": "yoy_pct",
        "op": "direction", "direction": "increase", "release_accession": FILINGS["2019-04-25"], "release_t0": "2019-04-25",
        "verdict": "not_fulfilled", "reason": "", "realized": "-1.2", "within_range": "False", "actual_period": "FY2019Q1",
        "actual_basis": "non_GAAP", "computed": "False", "quote": "net sales decreased 1.2% excluding currency"}


def answer(day):
    return {"candidate_id": "w00001", "sent_id": "sent_w00001", "cik": CIK, "accession": "0000000000-18-000001", "t0_date": day,
            "status": "ok", "grounded": True, "attempts": 1, "error": None, "model_used": "claude-sonnet-5-5",
            "answer": {"is_withdrawal": "yes", "metric_scope": ["all"], "period_scope": "all_open", "periods": [],
                       "evidence_quote": "we are withdrawing our guidance", "reason": "r"}, "run_id": "withdrawal_cls_v1",
            "model": "claude-sonnet-5-5", "effort": "medium", "config_sha256": "c" * 64, "prompt_sha256": "p" * 64, "schema_sha256": "s" * 64}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("lsv5")
    ext = root / "records.jsonl"
    ext.write_text("".join(json.dumps(r) + "\n" for r in records()))
    EXT = {"ext_doc_v1": [ext]}
    empty = root / "empty.jsonl"
    empty.write_text("")
    runs = [verdict_dir(root, "magnitude", [MAG]), verdict_dir(root, "direction", [DIRN])]
    kw = dict(processed_run="sample-5co-r2")
    ls.build(PROC, EXT, "labels_20261119_r1", root / "a", schema="label_store_v4", withdrawals=empty, **kw)
    m5 = ls.build(PROC, EXT, "labels_20261119_r2", root / "b", schema="label_store_v5", withdrawals=empty, company_release=runs, **kw)
    wd = root / "withdrawals.jsonl"
    wd.write_text(json.dumps(answer("2018-05-15")) + "\n")
    ls.build(PROC, EXT, "labels_20261119_r3", root / "c", schema="label_store_v5", withdrawals=wd, company_release=runs, **kw)
    read = lambda d, r: pd.read_parquet(root / d / r / "labels.parquet").set_index("proposition_id", drop=False)
    return (read("a", "labels_20261119_r1"), read("b", "labels_20261119_r2"), read("c", "labels_20261119_r3"), m5, EXT, runs, root,
            (root / "b" / "labels_20261119_r2" / "counts.md").read_text())


def test_v5_columns_and_versions(built):
    v4, v5, _, m5, *_ = built
    assert list(v5.columns) == list(v4.columns) + ls.ADDED_COLUMNS_V5
    assert m5["schema_version"] == "label_store_v5" and m5["rule_version"] == "resolve_v3"
    assert m5["columns"]["added_v5"] == ls.ADDED_COLUMNS_V5


def test_rows_without_a_company_release_verdict_equal_v4(built):
    v4, v5, *_ = built
    keep = v5["source_run"].isna()
    cols = [c for c in v4.columns if c not in ("label_run_id", "schema_version", "rule_version")]
    pd.testing.assert_frame_equal(v4.loc[keep[keep].index, cols], v5.loc[keep, cols])
    assert v5.loc[keep, "verdict_source"].eq("xbrl").all() and v5["dir_verdict_source"].eq("xbrl").sum() == len(v5) - 1


def test_magnitude_verdict_on_the_claim_and_its_earlier_mentions(built):
    _, v5, *_ = built
    for pid in ("syn_m1#1", "syn_m2#1"):
        r = v5.loc[pid]
        assert (r["verdict"], r["realized"], r["verdict_source"]) == ("fulfilled", 13.5, "company_release") and pd.isna(r["reason"])
        assert str(r["resolved_at"]) == "2018-07-26" and r["split"] == "development"
        assert (r["verdict_xbrl"], r["reason_xbrl"]) == ("indeterminate", "non_gaap_basis") and pd.isna(r["resolved_at_xbrl"])
        assert (r["evidence_accession"], r["evidence_period"], r["evidence_computed"]) == (FILINGS["2018-07-26"], "FY2018Q2", False)
        assert r["evidence_quote"].endswith("13.5%") and pd.isna(r["evidence_url"]) and r["source_run"] == "nongaap_magnitude_test"
        assert r["dir_verdict_source"] == "xbrl" and pd.isna(r["dir_verdict_xbrl"])
    r3 = v5.loc["syn_m3#1"]                                       # issued on the release day: not a claim about an unreported outcome
    assert (r3["verdict"], r3["verdict_source"]) == ("indeterminate", "xbrl") and pd.isna(r3["source_run"])


def test_direction_verdict_in_the_directional_columns(built):
    _, v5, *_ = built
    r = v5.loc["syn_d1#1"]
    assert (r["dir_verdict"], r["dir_realized"], r["dir_verdict_source"], str(r["dir_resolved_at"])) == (
        "not_fulfilled", -1.2, "company_release", "2019-04-25")
    assert r["dir_verdict_xbrl"] == "indeterminate" and r["dir_reason_xbrl"] == "non_gaap_basis" and r["dir_split"] == "development"
    assert (r["verdict"], r["verdict_source"]) == ("indeterminate", "xbrl") and pd.isna(r["verdict_xbrl"])
    assert r["source_run"] == "nongaap_direction_test" and r["evidence_accession"] == FILINGS["2019-04-25"]


def test_withdrawal_applies_to_company_release_verdicts(built):
    _, _, w, *_ = built
    r1, r2 = w.loc["syn_m1#1"], w.loc["syn_m2#1"]          # withdrawn on 2018-05-15: after both mentions, before the release
    for r in (r1, r2):
        assert (r["verdict"], r["verdict_source"], r["verdict_without_withdrawal"]) == ("withdrawn", "sec_filing_text", "fulfilled")
        assert r["verdict_xbrl"] == "indeterminate" and r["source_run"] == "nongaap_magnitude_test"
    d = w.loc["syn_d1#1"]                                  # issued after the withdrawal: untouched
    assert d["dir_verdict"] == "not_fulfilled" and d["dir_verdict_source"] == "company_release"


def test_manifest_and_counts_by_source(built):
    _, _, _, m5, *_, counts = built
    s = m5["sources"]
    runs = {r["kind"]: r for r in s["runs"]}
    assert runs["magnitude"]["rows"] == 2 and runs["magnitude"]["rows_other_mentions"] == 1 and runs["direction"]["rows"] == 1
    assert runs["magnitude"]["reader"]["model"] == "claude-sonnet-5-5" and len(runs["magnitude"]["file_sha256"]) == 64
    assert s["development_by_source_and_verdict"]["company_release|fulfilled"] == 2
    assert s["development_by_dir_source_and_dir_verdict"]["company_release|not_fulfilled"] == 1
    assert "## Verdict sources" in counts and "nongaap_magnitude_test" in counts


def test_stops(built, tmp_path):
    *_, EXT, runs, root, _ = built
    empty = root / "empty.jsonl"
    kw = dict(processed_run="sample-5co-r2", withdrawals=empty)
    with pytest.raises(SystemExit, match="required by label_store_v5"):
        ls.build(PROC, EXT, "labels_20261119_r4", tmp_path / "a", schema="label_store_v5", **kw)
    with pytest.raises(SystemExit, match="only by it"):
        ls.build(PROC, EXT, "labels_20261119_r4", tmp_path / "b", schema="label_store_v4", company_release=runs, **kw)
    with pytest.raises(SystemExit, match="one --company-release run per kind"):
        ls.build(PROC, EXT, "labels_20261119_r4", tmp_path / "c", schema="label_store_v5", company_release=[runs[0], runs[0]], **kw)
    gone = verdict_dir(tmp_path, "magnitude", [{**MAG, "proposition_id": "not_a_row#1", "target": "FY2018Q3"}])
    with pytest.raises(SystemExit, match="not rows of this label store"):
        ls.build(PROC, EXT, "labels_20261119_r4", tmp_path / "d", schema="label_store_v5", company_release=[gone], **kw)
    (tmp_path / "h").mkdir()
    held = verdict_dir(tmp_path / "h", "magnitude", [{**MAG, "t0_date": "2025-01-29"}])
    with pytest.raises(SystemExit, match="development verdicts only"):
        sv.load(held)


def test_apply_never_replaces_a_decided_xbrl_verdict(built):
    _, v5, *_ = built
    df = v5.copy()
    df.loc["syn_m2#1", "verdict"] = "fulfilled"
    df = df.drop(columns=ls.ADDED_COLUMNS_V5).pipe(sv.init)
    recs = [r for r in records() if r["proposition_id"] in set(df["proposition_id"])]
    v, prov = sv.load(built[5][0])
    with pytest.raises(SystemExit, match="replace a decided XBRL verdict"):
        sv.apply(df.reset_index(drop=True), recs, v, prov)


def test_the_tracked_evidence_loads():
    full, pf = sv.load(REPO / "docs/evidence/m4/nongaap_full/v1")
    dirn, pd_ = sv.load(REPO / "docs/evidence/m4/nongaap_direction/v1")
    assert (pf["kind"], pf["claims"], pf["run_id"]) == ("magnitude", 8053, "nongaap_actual_v1_full")
    assert (pd_["kind"], pd_["claims"]) == ("direction", 244)
    assert full["verdict"].value_counts().to_dict() == {"fulfilled": 5321, "indeterminate": 1479, "not_fulfilled": 1253}
