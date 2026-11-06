"""Label store builder and create-only publish (M3-01.7, ADR-0023). Offline: data/sample and a fake gcloud."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from src.resolve import label_store as ls  # noqa: E402
from src.resolve import split as sp  # noqa: E402

PROCESSED = REPO / "data" / "sample" / "processed"
RECORDS = REPO / "data" / "sample" / "extractions" / "ext_doc_v1.records.jsonl"
RUN = "labels_20261105_r1"


def records(n=None):
    with open(RECORDS) as f:
        out = [json.loads(x) for x in f if x.strip()]
    return out[:n] if n else out


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("labels")
    m = ls.build(PROCESSED, {"ext_doc_v1": [RECORDS]}, RUN, root, processed_run="sample-5co-r2")
    return root / RUN, m


def test_columns_are_resolver_v0_then_the_added_ones(built):
    out, m = built
    df = pd.read_parquet(out / "labels.parquet")
    assert list(df.columns) == m["columns"]["resolver_v0"] + ls.ADDED_COLUMNS
    assert m["columns"]["resolver_v0"][:3] == ["processed_run", "rule_version", "proposition_id"]
    assert "withdrawal_checked" in m["columns"]["resolver_v0"]                   # the v0 contract is kept whole
    assert len(df) == 2000 and df["proposition_id"].is_unique
    assert df["split"].isin(sp.SPLITS).all() and (df["extraction_run"] == "ext_doc_v1").all()
    assert (df["label_run_id"] == RUN).all() and (df["schema_version"] == ls.SCHEMA_VERSION).all()
    assert (df["company_group"] == "original_50").all() and (df["inclusion_prob"] == 1.0).all()   # the sample is 5 of the 50


def test_split_column_is_the_shared_split(built):
    df = pd.read_parquet(built[0] / "labels.parquet")
    assert (sp.assign_split(df.drop(columns="split"))["split"] == df["split"]).all()


def test_record_link_columns(built):
    df = pd.read_parquet(built[0] / "labels.parquet").set_index("proposition_id")
    for r in records(50):
        row = df.loc[r["proposition_id"]]
        assert row.sent_id == r["source"]["sent_id"] and row.char_start == r["source"]["char_start"]
        assert row.metric_family == r["metric"]["family"] and row.extractor_tier == r["resolvability_tier"]


def test_build_is_deterministic(built, tmp_path):
    ls.build(PROCESSED, {"ext_doc_v1": [RECORDS]}, RUN, tmp_path, processed_run="sample-5co-r2")
    assert ls.sha256(tmp_path / RUN / "labels.parquet") == ls.sha256(built[0] / "labels.parquet")


def test_manifest_and_counts_hide_heldout_verdicts(built):
    out, m = built
    assert m["outputs"]["labels.parquet"] == ls.sha256(out / "labels.parquet")
    ho = m["split_by_verdict"]["heldout"]
    assert ho["total"] > 0 and all(v is None for k, v in ho.items() if k != "total")
    assert all(isinstance(v, int) for v in m["split_by_verdict"]["development"].values())
    df = pd.read_parquet(out / "labels.parquet")
    assert sum(m["verdicts_outside_heldout"].values()) == int((df["split"] != "heldout").sum())
    line = next(x for x in (out / "counts.md").read_text().splitlines() if x.startswith("| heldout |"))
    assert line == f"| heldout | - | - | - | {ho['total']} |"
    assert m["coverage"]["universe"] == 350 and m["coverage"]["companies_with_rows"] == 5
    assert len(m["coverage"]["without_rows_still_held"]) == 11                    # docs/evidence/d25_run/..._held_after_pr97.csv


def test_realign_t0_uses_the_processed_run_and_keeps_the_record_value():
    recs = records(3)
    for i, r in enumerate(recs):
        r["source"]["accession"] = f"acc-{i}"
    filings = pd.DataFrame({"accession": ["acc-0", "acc-1"],
                            "t0_date": [pd.Timestamp("2030-01-02 16:05"), recs[1]["source"]["t0_date"]]})   # acc-2 not in the run
    out, meta, n = ls.realign_t0(recs, filings)
    assert out[0]["source"]["t0_date"] == "2030-01-02" and recs[0]["source"]["t0_date"] != "2030-01-02"   # input not mutated
    assert meta[recs[0]["proposition_id"]] == (recs[0]["source"]["t0_date"], "processed_run")
    assert meta[recs[1]["proposition_id"]][1] == "processed_run" and out[1]["source"]["t0_date"] == recs[1]["source"]["t0_date"]
    assert meta[recs[2]["proposition_id"]] == (recs[2]["source"]["t0_date"], "record")
    assert dict(n) == {"t0_changed": 1, "t0_same": 1, "t0_from_record": 1}


def test_a_proposition_in_two_runs_stops(tmp_path):
    with pytest.raises(SystemExit, match="is in ext_doc_v1 and ext_doc_v1_d25"):
        ls.build(PROCESSED, {"ext_doc_v1": [RECORDS], "ext_doc_v1_d25": [RECORDS]}, RUN, tmp_path, processed_run="x")


@pytest.mark.parametrize("bad", ["labels_2026_r1", "label_20261105_r1", "proc_20261105_r1"])
def test_run_id_format(tmp_path, bad):
    with pytest.raises(SystemExit, match="labels_YYYYMMDD_rN"):
        ls.build(PROCESSED, {"ext_doc_v1": [RECORDS]}, bad, tmp_path, processed_run="x")


def test_a_used_run_folder_is_refused(built):
    out, _ = built
    with pytest.raises(SystemExit, match="already has files"):
        ls.build(PROCESSED, {"ext_doc_v1": [RECORDS]}, RUN, out.parent, processed_run="x")


def test_no_manifest_needs_processed_run(tmp_path):
    with pytest.raises(SystemExit, match="--processed-run"):
        ls.build(PROCESSED, {"ext_doc_v1": [RECORDS]}, RUN, tmp_path)


def test_company_tables():
    group, prob = ls.company_tables()
    assert sum(g == "original_50" for g in group.values()) == 50 and sum(g == "added_300" for g in group.values()) == 300
    assert all(prob[c] == 1.0 for c, g in group.items() if g == "original_50")
    assert all(0 < prob[c] <= 1 for c, g in group.items() if g == "added_300")


def test_claim_key():
    base = {"cik": "0000320193", "target_label": "FY2016", "quantity": "growth", "op": "between", "guided_low": 0.05, "guided_high": 0.07}
    assert ls.claim_key(base) == ls.claim_key(dict(base, guided_low=0.05 + 1e-12))       # float noise
    assert ls.claim_key(base) != ls.claim_key(dict(base, guided_high=0.08))
    assert ls.claim_key(dict(base, op=None)) is None
    assert ls.claim_key(dict(base, guided_high=float("nan"))) is not None


# ---------------------------------------------------------------- publish with a fake gcloud

class FakeGcloud:
    def __init__(self, existing=(), corrupt=False, ls_error=None):
        self.store = {k: b"x" for k in existing}
        self.corrupt, self.ls_error, self.calls = corrupt, ls_error, []

    def __call__(self, cmd, capture_output=True, text=False):
        self.calls.append(cmd)
        op = cmd[2]
        mk = lambda rc, out, err="": subprocess.CompletedProcess(cmd, rc, out if text else out.encode() if isinstance(out, str) else out, err)
        if op == "ls":
            if self.ls_error:
                return mk(1, "", self.ls_error)
            hits = [k for k in self.store if k.startswith(cmd[3])]
            return mk(0, "\n".join(hits) + "\n") if hits else mk(1, "", "ERROR: One or more URLs matched no objects.")
        if op == "cp":
            assert "--no-clobber" in cmd
            src, dest = cmd[-2], cmd[-1]
            if dest in self.store:
                return mk(0, "")                                       # --no-clobber skips silently
            self.store[dest] = Path(src).read_bytes()
            return mk(0, "")
        if op == "cat":
            data = self.store[cmd[3]]
            return subprocess.CompletedProcess(cmd, 0, data[:-1] if self.corrupt else data, b"")
        raise AssertionError(cmd)


def test_publish_uploads_create_only_and_reads_back(built):
    out, m = built
    g = FakeGcloud()
    res = ls.publish(out, runner=g, bucket="gs://b/labels")
    assert res["objects"] == sorted(ls.OUTPUTS) and res["labels_sha256"] == m["outputs"]["labels.parquet"]
    assert hashlib.sha256(g.store[f"gs://b/labels/{RUN}/labels.parquet"]).hexdigest() == m["outputs"]["labels.parquet"]
    assert all("--no-clobber" in c for c in g.calls if c[2] == "cp")


def test_publish_refuses_a_used_prefix(built):
    g = FakeGcloud(existing=[f"gs://b/labels/{RUN}/labels.parquet"])
    with pytest.raises(SystemExit, match="create-only"):
        ls.publish(built[0], runner=g, bucket="gs://b/labels")
    assert not any(c[2] == "cp" for c in g.calls)


def test_publish_stops_on_auth_error(built):
    with pytest.raises(SystemExit, match="gcloud auth"):
        ls.publish(built[0], runner=FakeGcloud(ls_error="ERROR: Reauthentication failed."), bucket="gs://b/labels")


def test_publish_fails_on_a_bad_read_back(built):
    with pytest.raises(SystemExit, match="read-back"):
        ls.publish(built[0], runner=FakeGcloud(corrupt=True), bucket="gs://b/labels")


def test_publish_refuses_a_changed_file(built, tmp_path):
    import shutil
    d = tmp_path / RUN
    shutil.copytree(built[0], d)
    (d / "labels.parquet").write_bytes(b"changed")
    with pytest.raises(SystemExit, match="does not match its manifest"):
        ls.publish(d, runner=FakeGcloud(), bucket="gs://b/labels")
