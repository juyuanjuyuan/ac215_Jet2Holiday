"""Label store schema v5 (ADR-0042): `company_release` verdicts (M4-12 steps 1 and 2) next to the XBRL verdicts, and M4-13's
`sec_filing_text` / `web` verdicts (`--non-numeric`, ADR-0042 item 8). Offline: the repository sample plus synthetic records cloned from
a sample filing, and small synthetic verdict tables."""
import copy
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import check as checkmod  # noqa: E402
from src.resolve import label_store as ls  # noqa: E402
from src.resolve import non_numeric_pilot as nnp  # noqa: E402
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
    with pytest.raises(SystemExit, match="share a proposition_id"):    # the same run twice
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


# --- M4-13 (ADR-0042 item 8): `--non-numeric`, decided verdicts from later SEC filing text or the web -------------------------------

NN_RUN = "non_numeric_test"
NN_TMPL = "000d20d417a27388b383#1"        # a tier-0 sample record of the same company (metric family none)
NN_ACC = {**FILINGS, "2025-05-01": "0001018724-25-000036", "2025-07-31": "0001018724-25-000084"}
# the columns of a scored M4-13 run, as non_numeric_pilot.final_verdict writes them
NN_COLS = list(nnp.final_verdict(pd.Series({k: "" for k in ("proposition_id", "cik", "t0_date", "stratum", "sentence")}), None, None,
                                 {"split": {"first_test_issue_date": "2025-01-01"}}))
S1 = "We expect to complete the acquisition of Zeta Robotics in the second half of 2018."
S2 = "We plan to open a new fulfillment center in Ohio by the end of 2018."
S3 = "The new campus is expected to receive final zoning approval in early 2019."
S4 = "We expect the Seattle office expansion to be finished in 2024."
S5 = "We intend to launch the delivery service in Europe next year."
S6 = "We expect to close the sale of the grocery unit by mid-2019."
S7 = "The solar program is expected to reach full capacity by 2030."
S8 = "We remain committed to serving our customers well."
SEC_URL = "https://www.sec.gov/Archives/edgar/data/1018724/000101872419000041/amzn-20190331x10q.htm"


def nn_records() -> list[dict]:
    """Tier-0 records cloned from a sample record: statements, their other mentions, and mentions the filter or the dates leave out."""
    tmpl = next(r for r in map(json.loads, SAMPLE.read_text().splitlines()) if r["proposition_id"] == NN_TMPL)
    out = []

    def rec(pid, day, span, **kw):
        r = copy.deepcopy(tmpl)
        k = len(out) + 1
        r.update(proposition_id=pid, raw_span=span, source={**tmpl["source"], "accession": NN_ACC[day], "t0_date": day,
                                                            "sent_id": f"syn_nn_{k}", "char_start": 1000 * k, "char_end": 1000 * k + 80})
        r["metric"] = {**tmpl["metric"], "basis": "GAAP"}
        r.update(kw)
        out.append(r)
    rec("nn_s1#1", "2018-02-01", S1)                          # statement: SEC step, fulfilled, evidence 2018-07-26
    rec("nn_s2#1", "2018-04-26", "We expect to complete the  acquisition of ZETA Robotics in the second half of 2018. ")  # other mention
    rec("nn_s3#1", "2018-07-26", S1)                          # issued on the evidence day: unchanged
    rec("nn_s4#1", "2018-04-26", S1, is_forward_looking=False)                        # outside M4-13's filter: unchanged
    rec("nn_s5#1", "2018-04-26", S1, metric={**tmpl["metric"], "basis": "non_GAAP"})  # outside the filter
    rec("nn_s6#1", "2018-04-26", S1, resolvability_tier=1)                            # outside the filter
    rec("nn_w1#1", "2018-10-25", S2)                          # statement: web step, a news page, not fulfilled, 2019-03-01
    rec("nn_w2#1", "2019-04-25", S2)                          # issued after the evidence: unchanged
    rec("nn_f1#1", "2018-10-25", S3)                          # statement: web step, a sec.gov filing
    rec("nn_g1#1", "2018-10-25", S6)                          # statement: web step, a filing on another host (no accession)
    rec("nn_p1#1", "2019-04-25", S4)                          # statement: SEC step, evidence 2025-07-31 -> purged
    rec("nn_p2#1", "2025-05-01", S4)                          # held-out mention before the evidence: never changed
    rec("nn_i1#1", "2018-02-01", S5)                          # indeterminate statement
    rec("nn_i2#1", "2018-04-26", S5)                          # ... and its other mention: unchanged
    rec("nn_o1#1", "2018-02-01", S7)                          # open statement
    rec("nn_u1#1", "2018-02-01", S8)                          # unscorable statement
    return out


def nn_row(pid, day, span, verdict, **kw) -> dict:
    r = {c: "" for c in NN_COLS}
    r.update(proposition_id=pid, cik=CIK, t0_date=day, stratum="other_event", sentence=span, verdict=verdict, purged="False")
    if verdict in sv.DECIDED and kw.get("reason", "sec") == "sec":
        r.update(checkable="True", verdict_source="sec_filing_text", source_kind="sec_filing", rule="reported_by_deadline",
                 date_check="acceptance_t0", reason="sec", sec_quote=f"Quoted filing sentence about {pid}.")
    elif verdict in sv.DECIDED:
        r.update(checkable="True", verdict_source="web", source_kind="news", rule="dated_after_deadline", date_check="date_in_page",
                 retrieved_at="2026-11-18T04:20:39Z", content_sha256="a" * 64, publisher="A newspaper", fact=f"Stated fact about {pid}.")
    else:
        r.update(reason={"indeterminate": "no_source_states_outcome", "open": "deadline_after_as_of", "unscorable": "not_checkable"}[verdict])
    r.update(kw)
    return r


NN_ROWS = [
    nn_row("nn_s1#1", "2018-02-01", S1, "fulfilled", evidence_accession=FILINGS["2018-07-26"], resolved_at="2018-07-26"),
    nn_row("nn_w1#1", "2018-10-25", S2, "not_fulfilled", reason="web", evidence_url="https://news.example.com/ohio", resolved_at="2019-03-01"),
    nn_row("nn_f1#1", "2018-10-25", S3, "fulfilled", reason="web", verdict_source="sec_filing_text", source_kind="sec_filing",
           evidence_url=SEC_URL, date_check="edgar_acceptance", resolved_at="2019-04-25"),
    nn_row("nn_g1#1", "2018-10-25", S6, "fulfilled", reason="web", verdict_source="sec_filing_text", source_kind="sec_filing",
           evidence_url="https://www.stocktitan.net/sec-filings/AMZN/10-q.html", resolved_at="2019-04-25"),
    nn_row("nn_p1#1", "2019-04-25", S4, "fulfilled", evidence_accession=NN_ACC["2025-07-31"], resolved_at="2025-07-31", purged="True"),
    nn_row("nn_i1#1", "2018-02-01", S5, "indeterminate"),
    nn_row("nn_o1#1", "2018-02-01", S7, "open"),
    nn_row("nn_u1#1", "2018-02-01", S8, "unscorable", checkable="False", not_checkable_reason="vague_or_no_observable_outcome"),
]


def nn_dir(root: Path, rows: list[dict], name: str = "non_numeric", **summary) -> Path:
    d = root / name
    d.mkdir()
    v = pd.DataFrame(rows).reindex(columns=NN_COLS).fillna("")
    v.to_csv(d / "verdicts.csv", index=False)
    s = {"claims": len(v), "verdict": {k: int(n) for k, n in v["verdict"].value_counts().sort_index().items()}, "run_id": NN_RUN,
         "model": "claude-sonnet-5-5", "effort": "medium", "config_sha256": "c" * 64, "prompt_sha256": {"sec": "p" * 64, "web": "q" * 64},
         "schema_sha256": {"sec": "s" * 64, "web": "t" * 64}, "code_commit": "0" * 40}
    (d / "summary.json").write_text(json.dumps({**s, **summary}))
    return d


@pytest.fixture(scope="module")
def nn_built(tmp_path_factory):
    """v5 builds on the sample plus the synthetic records: without and with `--non-numeric` (the latter through the CLI), with a
    withdrawal, and with a run that decides nothing. One label run id, so the tables can be compared byte for byte."""
    root = tmp_path_factory.mktemp("lsv5nn")
    ext = root / "records.jsonl"
    ext.write_text("".join(json.dumps(r) + "\n" for r in records() + nn_records()))
    EXT = {"ext_doc_v1": [ext]}
    empty = root / "empty.jsonl"
    empty.write_text("")
    wd = root / "withdrawals.jsonl"
    wd.write_text(json.dumps(answer("2018-05-15")) + "\n")
    runs = [verdict_dir(root, "magnitude", [MAG]), verdict_dir(root, "direction", [DIRN])]
    nn = nn_dir(root, NN_ROWS)
    none = nn_dir(root, [r for r in NN_ROWS if r["verdict"] not in sv.DECIDED], name="undecided")
    kw = dict(processed_run="sample-5co-r2", schema="label_store_v5", company_release=runs)
    ls.build(PROC, EXT, "labels_20261120_r1", root / "a", withdrawals=empty, **kw)
    assert ls.main(["build", "--label-run-id", "labels_20261120_r1", "--processed-dir", str(PROC), "--extraction", f"ext_doc_v1={ext}",
                    "--processed-run", "sample-5co-r2", "--out-dir", str(root / "b"), "--schema", "label_store_v5", "--withdrawals",
                    str(empty), "--company-release", str(runs[0]), "--company-release", str(runs[1]), "--non-numeric", str(nn)]) == 0
    ls.build(PROC, EXT, "labels_20261120_r1", root / "c", withdrawals=wd, non_numeric=nn, **kw)
    ls.build(PROC, EXT, "labels_20261120_r1", root / "d", withdrawals=empty, non_numeric=none, **kw)
    named = answer("2018-05-15")                                # the same withdrawal, naming the statements' metric family
    named["answer"] = {**named["answer"], "metric_scope": [nn_records()[0]["metric"]["family"]]}
    wd_named = root / "withdrawals_named.jsonl"
    wd_named.write_text(json.dumps(named) + "\n")
    ls.build(PROC, EXT, "labels_20261120_r1", root / "e", withdrawals=wd_named, non_numeric=nn, **kw)
    out = {k: root / k / "labels_20261120_r1" for k in "abcde"}
    read = lambda k: pd.read_parquet(out[k] / "labels.parquet").set_index("proposition_id", drop=False)
    return {"v5": read("a"), "nn": read("b"), "wd": read("c"), "wd_named": read("e"), "dirs": out, "EXT": EXT, "runs": runs, "nn_dir": nn, "root": root,
            "manifest": json.loads((out["b"] / "manifest.json").read_text()), "counts": (out["b"] / "counts.md").read_text()}


def test_non_numeric_verdicts_on_the_statement_and_its_other_mention(nn_built):
    v5, nn = nn_built["v5"], nn_built["nn"]
    for pid in ("nn_s1#1", "nn_s2#1"):
        r, x = nn.loc[pid], v5.loc[pid]
        assert (r["verdict"], r["reason"], r["verdict_source"], r["source_run"]) == ("fulfilled", "reported_by_deadline",
                                                                                      "sec_filing_text", NN_RUN)
        assert pd.isna(r["realized"]) and str(r["resolved_at"]) == "2018-07-26" and r["split"] == "development"
        assert (r["verdict_xbrl"], r["reason_xbrl"]) == ("indeterminate", x["reason"]) and pd.isna(r["resolved_at_xbrl"])
        assert x["verdict"] == "indeterminate" and x["verdict_source"] == "xbrl" and pd.isna(x["source_run"])
        assert r["evidence_accession"] == FILINGS["2018-07-26"] and r["evidence_quote"] == "Quoted filing sentence about nn_s1#1."
        assert pd.isna(r["evidence_url"]) and pd.isna(r["evidence_period"]) and pd.isna(r["evidence_computed"])
        assert r["dir_verdict_source"] == "xbrl" and pd.isna(r["dir_verdict_xbrl"])


def test_non_numeric_web_verdicts_and_their_evidence(nn_built):
    nn = nn_built["nn"]
    w, f, g = nn.loc["nn_w1#1"], nn.loc["nn_f1#1"], nn.loc["nn_g1#1"]
    assert (w["verdict"], w["verdict_source"], w["reason"], str(w["resolved_at"])) == ("not_fulfilled", "web", "dated_after_deadline",
                                                                                        "2019-03-01")
    assert pd.isna(w["evidence_accession"]) and w["evidence_url"] == "https://news.example.com/ohio"
    assert w["evidence_quote"] == "Stated fact about nn_w1#1."
    assert (f["verdict_source"], f["evidence_accession"], f["evidence_url"]) == ("sec_filing_text", "0001018724-19-000041", SEC_URL)
    assert g["verdict_source"] == "sec_filing_text" and pd.isna(g["evidence_accession"]) and g["evidence_url"].startswith("https://www.stock")


def test_rows_the_dates_or_the_filter_leave_out_are_unchanged(nn_built):
    v5, nn = nn_built["v5"], nn_built["nn"]
    keep = ["nn_s3#1", "nn_s4#1", "nn_s5#1", "nn_s6#1", "nn_w2#1", "nn_p2#1", "nn_i1#1", "nn_i2#1", "nn_o1#1", "nn_u1#1"]
    pd.testing.assert_frame_equal(_values(v5.loc[keep]), _values(nn.loc[keep]))
    assert nn.loc["nn_p2#1", "split"] == "heldout" and pd.isna(nn.loc["nn_p2#1", "source_run"])     # held-out: never changed


def _values(df: pd.DataFrame) -> pd.DataFrame:
    """Values only: a column that is all null in one table (evidence_url without M4-13) reads back from parquet as object, else string."""
    return df.astype(object).where(df.notna(), None)


def test_evidence_from_2025_makes_a_row_purged(nn_built):
    r = nn_built["nn"].loc["nn_p1#1"]
    assert (r["verdict"], str(r["resolved_at"]), r["split"], r["source_run"]) == ("fulfilled", "2025-07-31", "purged", NN_RUN)


def test_only_the_applied_rows_differ_from_a_build_without_non_numeric(nn_built):
    v5, nn = nn_built["v5"], nn_built["nn"]
    applied = nn["source_run"].eq(NN_RUN)
    assert sorted(nn.index[applied]) == ["nn_f1#1", "nn_g1#1", "nn_p1#1", "nn_s1#1", "nn_s2#1", "nn_w1#1"]
    pd.testing.assert_frame_equal(_values(v5.loc[~applied]), _values(nn.loc[~applied]))
    moved = [c for c in nn.columns if not _values(v5.loc[applied, [c]]).equals(_values(nn.loc[applied, [c]]))]
    assert set(moved) <= {"verdict", "reason", "realized", "resolved_at", "verdict_source", "split", "source_run", "verdict_xbrl",
                          "reason_xbrl", "resolved_at_xbrl", "evidence_accession", "evidence_url", "evidence_quote",
                          "verdict_without_withdrawal", "resolved_at_without_withdrawal"}    # the withdrawal step copies every row's verdict


def test_a_run_that_decides_nothing_changes_no_byte(nn_built):
    d = nn_built["dirs"]
    assert (d["a"] / "labels.parquet").read_bytes() == (d["d"] / "labels.parquet").read_bytes()
    run = {r["kind"]: r for r in json.loads((d["d"] / "manifest.json").read_text())["sources"]["runs"]}["non_numeric"]
    assert (run["decided_statements"], run["rows"], run["statements_by_verdict"]) == (0, 0, {"indeterminate": 1, "open": 1,
                                                                                               "unscorable": 1})


def test_a_withdrawal_that_names_no_metric_leaves_the_non_numeric_verdicts(nn_built):
    w = nn_built["wd"]                                         # "we are withdrawing our guidance" on 2018-05-15 (metric scope `all`)
    for pid in ("nn_s1#1", "nn_s2#1"):                         # ADR-0035 item 5 amendment: it withdraws financial guidance only
        r = w.loc[pid]
        assert (r["verdict"], r["verdict_source"], r["verdict_without_withdrawal"]) == ("fulfilled", "sec_filing_text", "fulfilled")
        assert (r["source_run"], str(r["resolved_at"])) == (NN_RUN, "2018-07-26") and pd.isna(r["withdrawn_at"])
    assert w.loc["nn_w1#1", "verdict"] == "not_fulfilled"


def test_a_withdrawal_that_names_the_family_applies_after_the_non_numeric_verdicts(nn_built):
    w = nn_built["wd_named"]
    for pid in ("nn_s1#1", "nn_s2#1"):                         # withdrawn on 2018-05-15: after both mentions, before the evidence
        r = w.loc[pid]
        assert (r["verdict"], r["verdict_source"], r["verdict_without_withdrawal"]) == ("withdrawn", "sec_filing_text", "fulfilled")
        assert (r["verdict_xbrl"], r["source_run"], str(r["resolved_at"])) == ("indeterminate", NN_RUN, "2018-05-15")
    assert w.loc["nn_w1#1", "verdict"] == "not_fulfilled"     # issued after the withdrawal


def test_manifest_and_counts_of_the_non_numeric_run(nn_built):
    m, counts = nn_built["manifest"], nn_built["counts"]
    run = {r["kind"]: r for r in m["sources"]["runs"]}["non_numeric"]
    assert (run["run_id"], run["statements"], run["decided_statements"], run["rows"], run["rows_other_mentions"]) == (NN_RUN, 8, 5, 6, 1)
    assert run["statements_by_verdict"] == {"fulfilled": 4, "indeterminate": 1, "not_fulfilled": 1, "open": 1, "unscorable": 1}
    assert run["rows_by_verdict"] == {"fulfilled": 5, "not_fulfilled": 1}
    assert run["rows_by_verdict_source"] == {"sec_filing_text": 5, "web": 1}
    assert run["rows_by_split"] == {"development": 5, "purged": 1}
    assert run["reader"]["model"] == "claude-sonnet-5-5" and len(run["file_sha256"]) == 64 and len(run["summary_sha256"]) == 64
    dev = m["sources"]["development_by_source_and_verdict"]
    assert (dev["sec_filing_text|fulfilled"], dev["web|not_fulfilled"], dev["company_release|fulfilled"]) == (4, 1, 2)
    assert f"run `{NN_RUN}` (non_numeric, M4-13" in counts and "6 rows (1 other mentions)" in counts


def test_label_checks_pass_on_the_built_table(nn_built):
    r = checkmod.check(nn_built["dirs"]["b"] / "labels.parquet")
    assert r["errors"] == 0, r["findings"]


def test_non_numeric_stops(nn_built, tmp_path):
    EXT, runs, root = nn_built["EXT"], nn_built["runs"], nn_built["root"]
    kw = dict(processed_run="sample-5co-r2", withdrawals=root / "empty.jsonl")
    with pytest.raises(SystemExit, match="input of label_store_v5 only"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "a", schema="label_store_v4", non_numeric=nn_built["nn_dir"], **kw)
    gone = nn_dir(tmp_path, NN_ROWS + [nn_row("not_a_row#1", "2018-02-01", "We will build a moon base.", "fulfilled",
                                              evidence_accession=FILINGS["2018-07-26"], resolved_at="2018-07-26")], name="gone")
    with pytest.raises(SystemExit, match="1 decided statements of non_numeric_test are not rows of this label store"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "b", schema="label_store_v5", company_release=runs, non_numeric=gone, **kw)
    other = nn_dir(tmp_path, [{**NN_ROWS[0], "sentence": "A sentence its record does not have."}], name="other")
    with pytest.raises(SystemExit, match="not rows of this label store"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "c", schema="label_store_v5", company_release=runs, non_numeric=other, **kw)


# --- several runs of one reader method (M4-14.6): a later run over companies an earlier run did not have ------------------------------

NN_A = [r for r in NN_ROWS if r["proposition_id"] in ("nn_s1#1", "nn_i1#1", "nn_o1#1", "nn_u1#1")]
NN_B = [r for r in NN_ROWS if r not in NN_A]


def test_two_non_numeric_runs_of_one_method_give_the_one_run_table(nn_built, tmp_path):
    EXT, runs, root = nn_built["EXT"], nn_built["runs"], nn_built["root"]
    a, b = nn_dir(tmp_path, NN_A, name="a"), nn_dir(tmp_path, NN_B, name="b", run_id="non_numeric_test_b")
    assert ls.main(["build", "--label-run-id", "labels_20261120_r1", "--processed-dir", str(PROC), "--extraction",
                    f"ext_doc_v1={EXT['ext_doc_v1'][0]}", "--processed-run", "sample-5co-r2", "--out-dir", str(tmp_path / "out"),
                    "--schema", "label_store_v5", "--withdrawals", str(root / "empty.jsonl"), "--company-release", str(runs[0]),
                    "--company-release", str(runs[1]), "--non-numeric", str(a), "--non-numeric", str(b)]) == 0
    out = tmp_path / "out" / "labels_20261120_r1"
    two = pd.read_parquet(out / "labels.parquet").set_index("proposition_id", drop=False)
    from_b = two["source_run"].eq("non_numeric_test_b")
    assert sorted(two.index[from_b]) == ["nn_f1#1", "nn_g1#1", "nn_p1#1", "nn_w1#1"]
    assert sorted(two.index[two["source_run"].eq(NN_RUN)]) == ["nn_s1#1", "nn_s2#1"]
    expected = nn_built["nn"].copy()                            # the same statements in one run
    expected.loc[from_b, "source_run"] = "non_numeric_test_b"
    pd.testing.assert_frame_equal(_values(expected), _values(two))
    nn_runs = [r for r in json.loads((out / "manifest.json").read_text())["sources"]["runs"] if r["kind"] == "non_numeric"]
    assert [(r["run_id"], r["statements"], r["rows"]) for r in nn_runs] == [(NN_RUN, 4, 2), ("non_numeric_test_b", 4, 4)]
    assert checkmod.check(out / "labels.parquet")["errors"] == 0


def test_two_company_release_runs_of_one_method(built, tmp_path):
    *_, root, _ = built
    tmpl = next(r for r in records() if r["proposition_id"] == "syn_m1#1")
    extra = {**copy.deepcopy(tmpl), "proposition_id": "syn_m4#1",
             "target_period": {"label": "FY2018Q3", "kind": "explicit", "quarters_ahead": None}}
    ext = tmp_path / "records.jsonl"
    ext.write_text("".join(json.dumps(r) + "\n" for r in records() + [extra]))
    (tmp_path / "first").mkdir()
    (tmp_path / "second").mkdir()
    first = verdict_dir(tmp_path / "first", "magnitude", [MAG])
    second = verdict_dir(tmp_path / "second", "magnitude", [{**MAG, "proposition_id": "syn_m4#1", "target": "FY2018Q3", "verdict": "not_fulfilled",
                                                            "release_accession": FILINGS["2018-10-25"], "release_t0": "2018-10-25",
                                                            "actual_period": "FY2018Q3", "realized": "9.0", "within_range": "False"}])
    m = ls.build(PROC, {"ext_doc_v1": [ext]}, "labels_20261122_r1", tmp_path / "a", processed_run="sample-5co-r2",
                 withdrawals=root / "empty.jsonl", schema="label_store_v5", company_release=[first, second])
    df = pd.read_parquet(tmp_path / "a" / "labels_20261122_r1" / "labels.parquet").set_index("proposition_id", drop=False)
    assert df.loc["syn_m1#1", ["verdict", "verdict_source"]].tolist() == ["fulfilled", "company_release"]
    assert df.loc["syn_m4#1", ["verdict", "verdict_source"]].tolist() == ["not_fulfilled", "company_release"]
    assert [r["rows"] for r in m["sources"]["runs"] if r["kind"] == "magnitude"] == [2, 1]


def test_runs_of_one_kind_must_share_the_method_and_no_claim(nn_built, tmp_path):
    EXT, runs, root = nn_built["EXT"], nn_built["runs"], nn_built["root"]
    kw = dict(processed_run="sample-5co-r2", withdrawals=root / "empty.jsonl", schema="label_store_v5")
    a = nn_dir(tmp_path, NN_A, name="a")
    other = nn_dir(tmp_path, NN_B, name="other", run_id="non_numeric_test_b", prompt_sha256={"sec": "x" * 64, "web": "q" * 64})
    with pytest.raises(SystemExit, match="differ in the reader's model, effort, prompt or schema"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "o1", company_release=runs, non_numeric=[a, other], **kw)
    dup = nn_dir(tmp_path, NN_ROWS[:1], name="dup", run_id="non_numeric_test_b")
    with pytest.raises(SystemExit, match="share a proposition_id"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "o2", company_release=runs, non_numeric=[a, dup], **kw)
    same_text = nn_dir(tmp_path, [{**NN_ROWS[0], "proposition_id": "nn_s3#1"}], name="same_text", run_id="non_numeric_test_b")
    with pytest.raises(SystemExit, match="share a claim key"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "o3", company_release=runs, non_numeric=[a, same_text], **kw)
    (tmp_path / "m").mkdir()
    mag2 = verdict_dir(tmp_path / "m", "magnitude", [{**MAG, "proposition_id": "syn_m4#1", "target": "FY2018Q3"}])
    s = json.loads((mag2 / "summary.json").read_text())
    s["reader"]["prompt_sha256"] = "x" * 64
    (mag2 / "summary.json").write_text(json.dumps(s))
    with pytest.raises(SystemExit, match="differ in the reader's model, effort, prompt or schema"):
        ls.build(PROC, EXT, "labels_20261120_r9", tmp_path / "o4", company_release=[runs[0], mag2, runs[1]], **kw)


def test_apply_non_numeric_stops_on_a_decided_xbrl_verdict_or_a_second_source(nn_built):
    v, prov = sv.load_non_numeric(nn_built["nn_dir"])
    recs = records() + nn_records()
    df = nn_built["v5"].drop(columns=ls.ADDED_COLUMNS_V5).pipe(sv.init).reset_index(drop=True)    # what the builder hands it
    out, st = sv.apply_non_numeric(df, recs, v, prov)
    assert st["rows"] == 6 and out["source_run"].eq(NN_RUN).sum() == 6
    decided = df.copy()
    decided.loc[decided["proposition_id"].eq("nn_s2#1"), "verdict"] = "fulfilled"
    with pytest.raises(SystemExit, match="would replace a decided XBRL verdict"):
        sv.apply_non_numeric(decided, recs, v, prov)
    both = df.copy()
    both.loc[both["proposition_id"].eq("nn_s2#1"), "source_run"] = "nongaap_magnitude_test"
    with pytest.raises(SystemExit, match="would get a verdict from both"):
        sv.apply_non_numeric(both, recs, v, prov)
    taken = out.copy()                                         # the direction run comes later: its row already has an M4-13 verdict
    taken.loc[taken["proposition_id"].eq("syn_d1#1"), "source_run"] = NN_RUN
    dv, dprov = sv.load(nn_built["runs"][1])
    with pytest.raises(SystemExit, match="would get a verdict from both"):
        sv.apply(taken, recs, dv, dprov)


@pytest.mark.parametrize("i, edit, match", [
    (0, {"verdict": "maybe"}, "verdicts outside"),
    (1, {"proposition_id": "nn_s1#1"}, "repeated proposition_id"),
    (0, {"rule": ""}, "without a valid source"),
    (0, {"evidence_accession": ""}, "without a valid source"),
    (1, {"evidence_url": ""}, "without a valid source"),
    (0, {"resolved_at": "2018-02-01"}, "without a valid source"),
    (0, {"verdict_source": "xbrl"}, "without a valid source"),
    (5, {"verdict_source": "web"}, "a source on an undecided statement"),
    (0, {"t0_date": "2025-01-02"}, "development statements only"),
    (0, {"cik": "1018724"}, "not 10 digits"),
    (1, {"sentence": S1.upper()}, "same key"),
])
def test_malformed_non_numeric_runs_stop(tmp_path, i, edit, match):
    rows = [dict(r) for r in NN_ROWS]
    rows[i] = {**rows[i], **edit}
    with pytest.raises(SystemExit, match=match):
        sv.load_non_numeric(nn_dir(tmp_path, rows))


def test_a_non_numeric_run_must_match_its_summary(tmp_path):
    with pytest.raises(SystemExit, match="does not match its summary.json"):
        sv.load_non_numeric(nn_dir(tmp_path, NN_ROWS, name="a", claims=99))
    with pytest.raises(SystemExit, match="no run_id"):
        sv.load_non_numeric(nn_dir(tmp_path, NN_ROWS, name="b", run_id=""))
    d = nn_dir(tmp_path, NN_ROWS, name="c")
    pd.read_csv(d / "verdicts.csv", dtype=str, keep_default_na=False).drop(columns="rule").to_csv(d / "verdicts.csv", index=False)
    with pytest.raises(SystemExit, match="missing columns"):
        sv.load_non_numeric(d)


def test_gates_accept_non_numeric_rows_of_their_run_only(nn_built):
    nn = nn_built["nn"].reset_index(drop=True)
    sv.check(nn, (NN_RUN,))
    with pytest.raises(AssertionError):                       # without the run id, `web` / `sec_filing_text` verdicts are not accepted
        sv.check(nn)
    i = nn.index[nn["proposition_id"].eq("nn_w1#1")][0]
    for col, val, msg in (("t0_date", dt.date(2025, 3, 1), "held-out"), ("verdict_xbrl", "fulfilled", "decided XBRL verdict replaced"),
                          ("resolved_at", dt.date(2018, 1, 2), "not after the claim")):
        bad = nn.copy()
        bad.at[i, col] = val
        with pytest.raises(AssertionError, match=msg):
            sv.check(bad, (NN_RUN,))
    stray = nn.copy()                                          # a `web` verdict on a row no run set
    j = stray.index[stray["proposition_id"].eq("nn_i1#1")][0]
    stray.at[j, "verdict_source"], stray.at[j, "verdict"] = "web", "fulfilled"
    resolver_cols = [c for c in stray.columns if c not in ls.ADDED_COLUMNS + ls.ADDED_COLUMNS_V2 + ls.ADDED_COLUMNS_V3
                     + ls.ADDED_COLUMNS_V4 + ls.ADDED_COLUMNS_V5]
    ls.gates(nn, resolver_cols, "label_store_v5", (NN_RUN,))
    with pytest.raises(AssertionError):
        ls.gates(stray, resolver_cols, "label_store_v5", (NN_RUN,))


def test_the_tracked_non_numeric_evidence_loads():
    v, prov = sv.load_non_numeric(REPO / "docs/evidence/m4/non_numeric_pilot/v3_full")
    assert (prov["kind"], prov["run_id"], prov["statements"], prov["decided_statements"]) == (
        "non_numeric", "non_numeric_v3_full", 37036, 16472)
    assert prov["statements_by_verdict"] == {"fulfilled": 12123, "indeterminate": 9204, "not_fulfilled": 4349, "open": 344,
                                             "unscorable": 11016}
    assert prov["reader"]["model"] == "claude-sonnet-5-5" and prov["file"] == "verdicts.csv.gz"
