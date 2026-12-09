"""M5-04.7 / M5-05.1: the evaluation window of src/eval/heldout.py (`outcome_after`, `training_labels`) and the prospective-set
manifest (src/eval/prospective.py). Offline: the synthetic label store and temporary repository of conftest.py, a local ledger and a
temporary access log (the repository's own access log is never written); no real label store, no held-out row of the project."""
import datetime as dt
import hashlib
import json
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from src.eval import family_scorers as fs
from src.eval import heldout as H

from .conftest import LABEL_SCHEMA, REPO, lrow

D = dt.date
# outcome window (2025-09-15, 2026-01-01]: h1 (2025-08-01) and h2 (2025-09-01) are the earlier protocol's rows; h3 (2025-10-01) and the
# out-of-scope h6 (2025-11-01) are in the window; h5 (2026-03-01) is after the cut-off; h4 has no outcome date
WINDOW = {"outcome_after": D(2025, 9, 15)}
FINAL_YAML = REPO / "src" / "eval" / "config" / "ms5_prospective.yaml"
FAMILIES_YAML = REPO / "src" / "eval" / "config" / "ms5_prospective_families.yaml"


@pytest.fixture
def training(tmp_path) -> Path:
    """A second label file: the candidates' training labels (development rows only here)."""
    p = tmp_path / "training.parquet"
    pq.write_table(pa.Table.from_pylist([lrow("dev1", D(2023, 2, 1), D(2024, 2, 1))], schema=LABEL_SCHEMA), p)
    return p


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _window_protocol(repo, training, **over):
    P = repo.protocol(**WINDOW, training_labels={"label_run_id": "labels_training_r1", "sha256": _sha(training)}, **over)
    P["candidates"] = {"manifest": {"kind": "prospective_manifest"}, "m": {"kind": "manifest"}}
    repo.write(P)
    return P


def _run(repo, tmp_path, candidate, training=None, out="out", scorers=None):
    return H.run(repo.yaml, candidate, tmp_path / "labels.parquet", tmp_path / out, scorers=scorers,
                 access_log=tmp_path / "access.jsonl", ledger=H.LocalLedger(tmp_path / "ledger"), training_labels=training)


def test_partition_with_a_window_start():
    rows = pd.DataFrame({"metric_family": ["revenue"] * 4, "quantity": ["level"] * 4, "reason": [None, None, None, "no_fact"],
                         "resolved_at": [pd.Timestamp("2025-09-15"), pd.Timestamp("2025-09-16"), pd.Timestamp("2026-01-02"), None]})
    P = {"outcome_cutoff": "2026-01-01", "outcome_after": "2025-09-15", "claims": {}}
    assert H.partition(rows, P).eval_group.tolist() == ["before_window", "scored", "after_cutoff", "indeterminate"]
    assert H.in_window(rows, P).tolist() == [False, True, False, False]
    assert H.partition(rows, {**P, "outcome_after": None}).eval_group.tolist() == ["scored", "scored", "after_cutoff", "indeterminate"]


def test_window_fields_are_freeze_fields(repo):
    P = repo.protocol(outcome_after=None, training_labels={"label_run_id": "x", "sha256": ""})
    assert {"outcome_after", "training_labels.sha256"} <= set(H.missing_fields(P))
    assert "outcome_after (not before outcome_cutoff)" in H.missing_fields(repo.protocol(outcome_after=D(2026, 1, 1)))
    assert not {m for m in H.missing_fields(repo.protocol()) if "outcome_after" in m or "training" in m}   # absent: not required


def test_the_manifest_lists_the_window_once_with_no_verdict(repo, tmp_path, training):
    _window_protocol(repo, training)
    rec = _run(repo, tmp_path, "manifest", training)
    tab = pd.read_parquet(tmp_path / "out" / "manifest.parquet")
    assert list(tab.proposition_id) == ["h3", "h6"]                               # every family in the window, nothing outside it
    assert "verdict" not in tab and "realized" not in tab and "reason" not in tab
    m = rec["metrics"]
    assert m["rows"] == 2 and m["by_metric_family"] == {"gross_margin": 1, "revenue": 1}
    assert m["by_eval_group"] == {"out_of_scope": 1, "scored": 1}
    assert m["outside_window"] == {"before_window": 2, "after_cutoff": 1, "no_outcome_date": 1}
    assert m["window_ids_sha256"] == H.ids_sha256(["h6", "h3"]) == rec["window"]["window_ids_sha256"]
    assert rec["window"]["scored_ids_sha256"] == H.ids_sha256(["h3"])
    assert rec["counts"]["by_group"] == {"scored": 1, "indeterminate": 1, "after_cutoff": 1, "before_window": 2, "out_of_scope": 1}
    assert rec["training_labels"]["sha256"] == _sha(training)
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 1       # one logged read


def test_every_attempt_records_the_same_window_identity(repo, tmp_path, training):
    _window_protocol(repo, training)
    a = _run(repo, tmp_path, "manifest", training, out="a")
    b = _run(repo, tmp_path, "m", training, out="b")
    assert a["window"] == b["window"]


def test_training_labels_are_checked_before_any_read(repo, tmp_path, training, labels):
    _window_protocol(repo, training)
    with pytest.raises(H.Refused, match="pass --training-labels"):
        _run(repo, tmp_path, "manifest")
    with pytest.raises(H.Refused, match="differs from the frozen training labels"):
        _run(repo, tmp_path, "manifest", labels)
    P = repo.protocol()
    P["candidates"] = {"m": {"kind": "manifest"}}
    repo.write(P)
    with pytest.raises(H.Refused, match="no training_labels"):
        _run(repo, tmp_path, "m", training)
    assert not (tmp_path / "access.jsonl").exists() and not (tmp_path / "ledger").exists()


def test_a_manifest_without_a_window_is_refused_before_the_reservation(repo, tmp_path):
    P = repo.protocol()
    P["candidates"] = {"manifest": {"kind": "prospective_manifest"}}
    repo.write(P)
    with pytest.raises(H.Refused, match="needs `outcome_after`"):
        _run(repo, tmp_path, "manifest")
    assert not (tmp_path / "access.jsonl").exists() and not (tmp_path / "ledger").exists()


def test_scorers_read_development_rows_from_the_training_labels(training, labels):
    P = {"labels": {"sha256": "eval"}, "training_labels": {"label_run_id": "t", "sha256": "train"}}
    assert H.training_sha256(P) == "train" and H.training_sha256({"labels": {"sha256": "eval"}}) == "eval"
    ctx = H.Context(P, "c", {}, None, labels, training_labels=training)
    assert H.development_labels(ctx) == training
    assert H.development_labels(H.Context(P, "c", {}, None, labels)) == labels


def test_family_table_marks_the_earlier_window():
    import numpy as np
    from src.predict import families as fam
    base = {c: None for c in ["accession", "target_label", "quantity", "op", "low", "high", "dir_window", "dir_direction", "ng_target",
                              "measure", "ng_direction"]}
    rows = [{**base, "proposition_id": p, "family": "non_numeric", "verdict": "fulfilled", "cik": "1", "t0_date": "2025-02-01",
             "resolved_at": r} for p, r in (("a", "2025-06-01"), ("b", "2025-10-01"), ("c", "2026-02-01"))]
    c = pd.DataFrame(rows)
    c["t0_date"], c["resolved_at"] = pd.to_datetime(c.t0_date), pd.to_datetime(c.resolved_at)
    c["y"] = c.verdict.map(fam.Y_OF).astype(int)
    T, cnt = fs.heldout_table(c, "2026-01-01", after="2025-09-15")
    assert dict(zip(T.proposition_id, T.eval_group)) == {"a": "before_window", "b": "scored", "c": "after_cutoff"}
    assert cnt["claims"]["before_window"]["non_numeric"] == 1
    T0, cnt0 = fs.heldout_table(c, "2026-01-01")
    assert set(cnt0["claims"]) == {"scored", "after_cutoff"} and (T0.eval_group == "scored").sum() == 2
    assert np.isin(["prospective_manifest"], list(H.all_scorers())).all()


@pytest.mark.parametrize("path", [FINAL_YAML, FAMILIES_YAML])
def test_the_repository_protocols_are_frozen_on_the_cutoff_run_and_carry_the_m402_hashes(path):
    """Frozen on 2026-12-09 before any read (protocol section 7): the cut-off label run of 2026-12-07, the window and the training labels
    of M4-02; every candidate artifact hash equals the one frozen in M4-02 / M4-15 (the same files are evaluated again, on the
    prospective set)."""
    P = H.load_protocol(path)
    assert P["status"] == "frozen" and str(P["frozen_at"]) == "2026-12-09"
    assert P["labels"] == {"label_run_id": "labels_20261207_r1",
                           "sha256": "6696ec3fa002088712426bd6c93f54635546ac1534cf51399612ac60d1496129"}
    assert str(P["outcome_after"]) == "2026-10-29" and str(P["outcome_cutoff"]) == "2026-12-07"
    assert P["training_labels"] == {"label_run_id": "labels_20261123_r2",
                                    "sha256": "13661d96de17bffbf194e1a23ea05cdc60d15329dbf3d8843c94b60c3c44b476"}
    assert P["doc"] == "docs/experiments/ms5-final-protocol.md" and (REPO / P["doc"]).is_file()
    old = yaml.safe_load((REPO / "src" / "eval" / "config" / ("ms4_heldout.yaml" if path == FINAL_YAML else "m415_heldout.yaml")).read_text())
    for cid, c in P["candidates"].items():
        if c["kind"] == "prospective_manifest":
            continue
        assert c["artifacts"] == old["candidates"][cid]["artifacts"], cid
        assert c["kind"] == old["candidates"][cid]["kind"]
    assert set(H.check(path)["unknown_kinds"]) == set()


@pytest.mark.parametrize("path", [FINAL_YAML, FAMILIES_YAML])
def test_the_committed_run_records_match_the_frozen_protocols(path):
    """After the read (2026-12-09) the protocols' code paths may change on main (M5-03 changed `src/predict`), so `check` is no longer
    `ready` and `heldout.py run` refuses any further attempt. What stays fixed: one ok attempt per candidate, made at the frozen code
    commit with this protocol and doc, on the manifest's window."""
    P = H.load_protocol(path)
    ev = REPO / "docs" / "evidence" / "ms5" / "prospective"
    window = json.loads((ev / "manifest" / "run.json").read_text())["window"]["window_ids_sha256"]
    for cid in P["candidates"]:
        r = json.loads((ev / cid / "run.json").read_text())
        assert (r["protocol_id"], r["candidate"], r["attempt"], r["status"]) == (P["protocol_id"], cid, 1, "ok")
        assert r["frozen_code_commit"] == P["code"]["commit"]
        assert r["protocol_sha256"] == hashlib.sha256(Path(path).read_bytes()).hexdigest()
        assert r["doc_sha256"] == hashlib.sha256((REPO / P["doc"]).read_bytes()).hexdigest()
        assert r["window"]["window_ids_sha256"] == window
