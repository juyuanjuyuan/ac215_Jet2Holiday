"""src/eval/heldout.py (M4-02.3): the held-out entry point reads nothing unless the protocol is frozen and committed, the code is as
frozen, the hashes match and the ledger allows another attempt; then it reads held-out rows exactly once (logged), sorts them into
groups, and records the attempt create-only. Offline: a synthetic label store, a temporary git repository, a local ledger, a fake
`gcloud` and a temporary access log (the repository's own `ingest_outputs/heldout_access.jsonl` is never written)."""
import json
import subprocess

import pandas as pd
import pytest

from src.eval import heldout as H

from .conftest import REPO, git

SCORED = {"h1", "h2", "h3"}


def _sha(p):
    return H.sha256(p)


def _fake_scorer(seen: dict, fail: bool = False) -> H.Scorer:
    def score(rows, ctx):
        seen["rows"] = rows.copy()
        seen["ctx"] = ctx
        if fail:
            raise ValueError("scorer broke")
        s = rows[rows.eval_group == "scored"]
        return {"metrics": {"n_scored": int(len(s))}, "tables": {"predictions": s[["proposition_id"]].assign(p=0.5)}}
    return H.Scorer(columns=None, score=score)


@pytest.fixture
def frozen(repo, artifacts):
    P = repo.protocol()
    P["candidates"]["c1"]["artifacts"] = {"model.txt": _sha(artifacts / "model.txt")}
    repo.write(P)
    return repo


def _run(repo, tmp_path, candidate="c1", out="out", scorers=None, ledger=None, labels=None, artifacts=None, seen=None):
    seen = {} if seen is None else seen
    return H.run(repo.yaml, candidate, labels or tmp_path / "labels.parquet", tmp_path / out,
                 candidate_dir=artifacts if artifacts is not None else tmp_path / "cand",
                 scorers=scorers or {**H.SCORERS, "fake": _fake_scorer(seen)}, access_log=tmp_path / "access.jsonl",
                 ledger=ledger or H.LocalLedger(tmp_path / "ledger"))


# ---- the happy path ----------------------------------------------------------------------------------------------------------------

def test_one_attempt_reads_once_groups_rows_and_records(frozen, tmp_path):
    seen = {}
    rec = _run(frozen, tmp_path, seen=seen)
    rows = seen["rows"].set_index("proposition_id")
    assert set(rows.index) == {"h1", "h2", "h3", "h4", "h5", "h6"}                    # held-out only: no dev, purged or live row
    assert rows.eval_group.to_dict() == {"h1": "scored", "h2": "scored", "h3": "scored", "h4": "indeterminate",
                                         "h5": "after_cutoff", "h6": "out_of_scope"}
    assert rec["status"] == "ok" and rec["attempt"] == 1 and rec["metrics"] == {"n_scored": 3}
    assert rec["counts"]["by_group"] == {"scored": 3, "indeterminate": 1, "after_cutoff": 1, "out_of_scope": 1}
    assert rec["counts"]["indeterminate_by_reason"] == {"no_fact": 1}
    assert rec["counts"]["by_group_and_company_group"]["scored"] == {"d25_added": 1, "original_50": 2}
    log = (tmp_path / "access.jsonl").read_text().splitlines()
    assert len(log) == 1 and rec["access_log_lines_before"] == 0 and rec["access_log_lines_after"] == 1
    assert "M4-02 final evaluation: protocol test_v1, candidate c1, attempt 1" in json.loads(log[0])["purpose"]
    assert rec["head"] == git(frozen.root, "rev-parse", "HEAD") and rec["frozen_code_commit"] == frozen.code_commit
    assert rec["protocol_commit"] and rec["labels"]["sha256"] == frozen.labels_sha
    ledger = sorted(p.name for p in (tmp_path / "ledger" / "test_v1" / "c1").iterdir())
    assert ledger == ["attempt_1.result.json", "attempt_1.start.json"]
    start = json.loads((tmp_path / "ledger" / "test_v1" / "c1" / "attempt_1.start.json").read_text())
    assert "counts" not in start and start["access_log_lines_before"] == 0       # reserved before the read
    assert json.loads((tmp_path / "out" / "run.json").read_text())["status"] == "ok"
    assert set(pd.read_parquet(tmp_path / "out" / "predictions.parquet").proposition_id) == SCORED


def test_manifest_reads_no_verdict_and_no_realized_value(frozen, tmp_path):
    rec = H.run(frozen.yaml, "m", tmp_path / "labels.parquet", tmp_path / "out", access_log=tmp_path / "access.jsonl",
                ledger=H.LocalLedger(tmp_path / "ledger"))
    tab = pd.read_parquet(tmp_path / "out" / "manifest.parquet")
    assert "verdict" not in tab and "realized" not in tab
    assert len(tab) == 6 and rec["metrics"] == {"rows": 6} and tab.t0_date.is_monotonic_increasing
    assert set(tab.columns) == set(H.MANIFEST_COLUMNS)


# ---- refusals before any read ------------------------------------------------------------------------------------------------------

def _refused(fn, match):
    with pytest.raises(H.Refused, match=match):
        fn()


def _nothing_read(tmp_path):
    assert not (tmp_path / "access.jsonl").exists() and not (tmp_path / "ledger").exists()


def test_a_draft_protocol_is_refused(repo, tmp_path):
    repo.write(repo.protocol(status="draft"))
    _refused(lambda: _run(repo, tmp_path), "not 'frozen'")
    _nothing_read(tmp_path)


def test_missing_freeze_fields_are_refused(repo, tmp_path):
    repo.write(repo.protocol(outcome_cutoff=None, labels={"label_run_id": "x", "sha256": None}))
    _refused(lambda: _run(repo, tmp_path), "lacks: labels.sha256, outcome_cutoff")
    _nothing_read(tmp_path)


def test_empty_artifact_hashes_ledger_and_reruns(repo, tmp_path):
    P = repo.protocol(ledger=None, reruns=None)                       # `reruns:` left empty in YAML is None, not {}
    assert "candidates.c1.artifacts.model.txt" in H.missing_fields(P) and "ledger" in H.missing_fields(P)
    repo.write(P)
    _refused(lambda: _run(repo, tmp_path), "lacks: candidates.c1.artifacts.model.txt, ledger")
    P = repo.protocol(reruns=None)
    P["candidates"] = {"m": {"kind": "manifest"}}
    repo.write(P)
    assert _run(repo, tmp_path, candidate="m")["attempts_allowed"] == 1


def test_a_protocol_outside_the_repository_is_refused(frozen, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    H._git(outside, "init", "-q")
    with pytest.raises(H.Refused, match="is not inside"):
        H.git_state(frozen.root, outside / "p.yaml", frozen.protocol())


def test_an_uncommitted_protocol_change_is_refused(frozen, tmp_path):
    P = frozen.protocol()
    P["candidates"]["c1"]["artifacts"] = {"model.txt": _sha(tmp_path / "cand" / "model.txt")}
    P["outcome_cutoff"] = "2026-06-01"
    frozen.write(P, commit=False)
    _refused(lambda: _run(frozen, tmp_path), "uncommitted changes")
    _nothing_read(tmp_path)


def test_a_protocol_never_committed_is_refused(repo, tmp_path, artifacts):
    P = repo.protocol()
    P["candidates"]["c1"]["artifacts"] = {"model.txt": _sha(artifacts / "model.txt")}
    repo.write(P, commit=False)
    _refused(lambda: _run(repo, tmp_path), "is not committed")


def test_code_changed_since_the_freeze_is_refused(frozen, tmp_path):
    (frozen.root / "src" / "eval" / "x.py").write_text("FROZEN = 2\n")
    _refused(lambda: _run(frozen, tmp_path), "uncommitted changes")
    git(frozen.root, "commit", "-qam", "change frozen code")
    _refused(lambda: _run(frozen, tmp_path), r"changed since .*\['src/eval/x.py'\]")
    _nothing_read(tmp_path)


def test_an_unknown_frozen_commit_is_refused(frozen, tmp_path):
    P = frozen.protocol(code={"commit": "0" * 40, "paths": ["src/eval"]})
    P["candidates"]["c1"]["artifacts"] = {"model.txt": _sha(tmp_path / "cand" / "model.txt")}
    frozen.write(P)
    _refused(lambda: _run(frozen, tmp_path), "not in this repository")


def test_hash_mismatches_are_refused(frozen, tmp_path, labels):
    (tmp_path / "cand" / "model.txt").write_text("retrained\n")
    _refused(lambda: _run(frozen, tmp_path), "artifact model.txt: sha256")
    _refused(lambda: _run(frozen, tmp_path, artifacts=tmp_path / "nowhere"), "not found")
    other = tmp_path / "other.parquet"
    other.write_bytes(labels.read_bytes() + b"x")
    _refused(lambda: _run(frozen, tmp_path, labels=other), "differs from the frozen")
    _nothing_read(tmp_path)


def test_unknown_candidate_or_kind_and_a_used_out_dir_are_refused(frozen, tmp_path):
    _refused(lambda: _run(frozen, tmp_path, candidate="nope"), "not in protocol")
    _refused(lambda: _run(frozen, tmp_path, scorers=dict(H.SCORERS)), "no scorer for kind 'fake'")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "old.json").write_text("{}")
    _refused(lambda: _run(frozen, tmp_path), "is not empty")
    _nothing_read(tmp_path)


# ---- one attempt per candidate -----------------------------------------------------------------------------------------------------

def test_a_second_attempt_needs_an_approved_rerun(frozen, tmp_path):
    _run(frozen, tmp_path, out="out1")
    _refused(lambda: _run(frozen, tmp_path, out="out2"), r"already has attempt\(s\) \[1\].*approves 1 attempt")
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 1        # the refused rerun read nothing
    P = frozen.protocol(reruns={"c1": [{"reason": "label run republished", "approved_by": "team", "ref": "PR #0"}]})
    P["candidates"]["c1"]["artifacts"] = {"model.txt": _sha(tmp_path / "cand" / "model.txt")}
    frozen.write(P)
    rec = _run(frozen, tmp_path, out="out2")
    assert rec["attempt"] == 2 and rec["reruns_approved"][0]["ref"] == "PR #0"
    _refused(lambda: _run(frozen, tmp_path, out="out3"), r"\[1, 2\].*approves 2")
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 2


def test_a_failed_attempt_counts(frozen, tmp_path):
    with pytest.raises(ValueError, match="scorer broke"):
        _run(frozen, tmp_path, scorers={"fake": _fake_scorer({}, fail=True)})
    res = json.loads((tmp_path / "ledger" / "test_v1" / "c1" / "attempt_1.result.json").read_text())
    assert res["status"] == "failed" and "scorer broke" in res["error"] and res["access_log_lines_after"] == 1
    _refused(lambda: _run(frozen, tmp_path, out="out2"), "already has attempt")


def test_a_concurrent_reservation_is_refused(frozen, tmp_path):
    class Racing(H.LocalLedger):
        def create(self, pid, cand, name, record):
            raise H.LedgerConflict(name)
    _refused(lambda: _run(frozen, tmp_path, ledger=Racing(tmp_path / "ledger")), "reserved by another run")
    assert not (tmp_path / "access.jsonl").exists()


def test_the_access_log_must_grow_by_exactly_one_line(frozen, tmp_path, monkeypatch):
    real = H.split.read_split

    def twice(*a, **k):
        real(*a, **k)
        return real(*a, **k)
    monkeypatch.setattr(H.split, "read_split", twice)
    with pytest.raises(RuntimeError, match="grew by 2 lines"):
        _run(frozen, tmp_path)
    res = json.loads((tmp_path / "ledger" / "test_v1" / "c1" / "attempt_1.result.json").read_text())
    assert res["status"] == "failed"


def test_a_relative_ledger_location_is_inside_the_repository(frozen, tmp_path):
    rec = H.run(frozen.yaml, "m", tmp_path / "labels.parquet", tmp_path / "out", access_log=tmp_path / "access.jsonl")
    assert rec["ledger_result"] == str(frozen.root / "ledger" / "test_v1" / "m" / "attempt_1.result.json")
    assert isinstance(H.ledger_for("gs://claimledger/runs/heldout/", frozen.root), H.GcsLedger)


# ---- rows --------------------------------------------------------------------------------------------------------------------------

def test_partition_precedence():
    rows = pd.DataFrame({"metric_family": ["revenue", "revenue", "revenue", "gross_margin"], "quantity": ["level"] * 3 + ["gm_level_pct"],
                         "resolved_at": [pd.Timestamp("2025-05-01"), pd.Timestamp("2026-05-01"), None, pd.Timestamp("2026-05-01")],
                         "reason": [None, "no_fact", "no_fact", "no_fact"]})
    out = H.partition(rows, {"outcome_cutoff": "2026-01-01", "claims": {"metric_family": "revenue", "quantities": ["level"]}})
    assert out.eval_group.tolist() == ["scored", "after_cutoff", "indeterminate", "out_of_scope"]


# ---- the bucket ledger (fake gcloud) -----------------------------------------------------------------------------------------------

class FakeGcloud:
    def __init__(self, ls=(0, "", ""), cp=(0, "", "")):
        self.calls, self.ls, self.cp = [], ls, cp

    def __call__(self, cmd):
        self.calls.append(cmd)
        code, out, err = self.ls if cmd[2] == "ls" else self.cp
        return subprocess.CompletedProcess(cmd, code, out, err)


def test_gcs_ledger_lists_and_creates_create_only():
    g = FakeGcloud(ls=(0, "gs://b/runs/heldout/p/c/attempt_1.start.json\ngs://b/runs/heldout/p/c/attempt_1.result.json\n", ""))
    L = H.GcsLedger("gs://b/runs/heldout", runner=g)
    assert H.attempts(L.names("p", "c")) == [1]
    assert L.create("p", "c", "attempt_2.start.json", {"a": 1}) == "gs://b/runs/heldout/p/c/attempt_2.start.json"
    cp = g.calls[-1]
    assert cp[:4] == ["gcloud", "storage", "cp", "--if-generation-match=0"] and cp[-1].endswith("attempt_2.start.json")


def test_gcs_ledger_errors():
    assert H.GcsLedger("gs://b/x/", runner=FakeGcloud(ls=(1, "", "ERROR: One or more URLs matched no objects."))).names("p", "c") == []
    with pytest.raises(H.Refused, match="cannot list"):
        H.GcsLedger("gs://b/x/", runner=FakeGcloud(ls=(1, "", "Reauthentication failed"))).names("p", "c")
    with pytest.raises(H.LedgerConflict):
        H.GcsLedger("gs://b/x/", runner=FakeGcloud(cp=(1, "", "HTTPError 412: Precondition Failed"))).create("p", "c", "n", {})
    with pytest.raises(RuntimeError, match="failed"):
        H.GcsLedger("gs://b/x/", runner=FakeGcloud(cp=(1, "", "HTTPError 403"))).create("p", "c", "n", {})


# ---- the repository's protocol and the CLI -----------------------------------------------------------------------------------------

MS4_YAML = REPO / "src" / "eval" / "config" / "ms4_heldout.yaml"
MS4_RECORDS = REPO / "docs" / "evidence" / "ms4" / "heldout"


def run_record_problems(yaml_path, records_dir) -> list[str]:
    """What is wrong with the protocol's run records `<records_dir>/<candidate>/run.json`: each candidate ran once (attempt 1, `ok`, no
    rerun) under this very protocol file and document, at the frozen code commit and label run, with its frozen artifacts; its output
    files match the hashes it recorded; one access-log line per attempt; and every candidate recorded the same row counts."""
    P = H.load_protocol(yaml_path)
    doc = H.repo_root(yaml_path) / P["doc"]
    problems, counts = [], {}
    for cand, spec in P["candidates"].items():
        f = records_dir / cand / "run.json"
        if not f.is_file():
            problems.append(f"{cand}: no run record")
            continue
        r = json.loads(f.read_text())
        want = {"protocol_id": P["protocol_id"], "candidate": cand, "kind": spec["kind"], "status": "ok", "attempt": 1,
                "reruns_approved": [], "protocol_sha256": H.sha256(yaml_path), "doc_sha256": H.sha256(doc),
                "frozen_code_commit": P["code"]["commit"], "code_paths": P["code"]["paths"],
                "outcome_cutoff": str(P["outcome_cutoff"]), "artifacts": spec.get("artifacts") or {}}
        problems += [f"{cand}: {k} is {r.get(k)!r}" for k, v in want.items() if r.get(k) != v]
        if {k: r["labels"].get(k) for k in P["labels"]} != P["labels"]:
            problems.append(f"{cand}: labels {r['labels']}")
        if r.get("access_log_lines_after") != r.get("access_log_lines_before", -2) + 1:
            problems.append(f"{cand}: not one access-log line")
        problems += [f"{cand}: {name} differs from its recorded sha256" for name, sha in r.get("output_files", {}).items()
                     if not (records_dir / cand / name).is_file() or H.sha256(records_dir / cand / name) != sha]
        counts[cand] = r.get("counts")
    if len({json.dumps(c, sort_keys=True) for c in counts.values()}) > 1:
        problems.append(f"the candidates recorded different counts: {sorted(counts)}")
    return problems


def test_every_candidate_of_the_repository_protocol_ran_once_under_it():
    """M4-02: `ms4_heldout_v1` was frozen on 2026-11-24 and every candidate has run once (a0 2026-11-25; b2 and analyst 2026-11-26,
    PR #234). This replaces the pre-run test that held `src/eval`, `src/predict` and `src/resolve/split.py` at the frozen commit: those
    paths may change now. What stays fixed is the record: the protocol file and its document, and each run record with its outputs. A
    further attempt would need an approved rerun in the protocol and in the bucket ledger, and `heldout.py run` refuses code that differs
    from the frozen commit."""
    rep = H.check(MS4_YAML)
    assert rep["protocol_id"] == "ms4_heldout_v1" and rep["status"] == "frozen" and rep["missing"] == [] and rep["unknown_kinds"] == []
    assert rep["candidates"] == {"a0": "quantile_model", "b2": "dynamic_model", "analyst": "analyst_benchmark"}
    assert rep["ledger"] == "gs://claimledger/runs/heldout/"
    assert run_record_problems(MS4_YAML, MS4_RECORDS) == []
    a0 = json.loads((MS4_RECORDS / "a0" / "run.json").read_text())
    assert a0["counts"]["by_group"] == {"scored": 981, "indeterminate": 72, "after_cutoff": 0, "out_of_scope": 28643}
    P = H.load_protocol(MS4_YAML)
    assert P.get("reruns") in ({}, None)
    assert P["code"]["commit"] == "bba1dea22a50a1486268bf0029203593b79a3a43" and str(P["frozen_at"]) == "2026-11-24"
    assert str(P["outcome_cutoff"]) == "2026-10-29"
    assert (REPO / P["doc"]).is_file() and P["claims"] == {"metric_family": "revenue", "quantities": ["level", "yoy_pct"],
                                                     "withdrawn_in_value_metrics": True}
    assert P["labels"] == {"label_run_id": "labels_20261123_r2",
                           "sha256": "13661d96de17bffbf194e1a23ea05cdc60d15329dbf3d8843c94b60c3c44b476"}
    assert len(P["candidates"]["a0"]["artifacts"]) == 580 and sum(k.startswith("llm/") for k in P["candidates"]["a0"]["artifacts"]) == 557


def test_run_record_problems_finds_a_changed_or_missing_record(tmp_path):
    import shutil
    shutil.copytree(MS4_RECORDS, tmp_path / "rec", ignore=shutil.ignore_patterns("*.py"))
    assert run_record_problems(MS4_YAML, tmp_path / "rec") == []
    f = tmp_path / "rec" / "b2" / "run.json"
    r = json.loads(f.read_text())
    r["counts"]["by_group"]["scored"] = 980
    r["attempt"] = 2
    f.write_text(json.dumps(r))
    found = run_record_problems(MS4_YAML, tmp_path / "rec")
    assert "b2: attempt is 2" in found and any("different counts" in p for p in found)
    (tmp_path / "rec" / "analyst" / "snapshots.parquet").write_bytes(b"changed")
    (tmp_path / "rec" / "a0" / "run.json").unlink()
    found = run_record_problems(MS4_YAML, tmp_path / "rec")
    assert "a0: no run record" in found and "analyst: snapshots.parquet differs from its recorded sha256" in found


def test_check_is_ready_on_a_frozen_protocol(frozen):
    rep = H.check(frozen.yaml)
    assert rep["ready"] is False and rep["unknown_kinds"] == ["fake"]            # the test kind has no production scorer
    P = frozen.protocol()
    P["candidates"] = {"m": {"kind": "manifest"}}
    frozen.write(P)
    rep = H.check(frozen.yaml)
    assert rep["ready"] is True and rep["git"]["frozen_code_commit"] == frozen.code_commit


def test_cli(frozen, tmp_path, capsys):
    # every candidate has run, so `src/eval` / `src/predict` may differ from the frozen commit: then `check` exits 1 (not ready)
    assert H.main(["check", "--protocol", str(MS4_YAML)]) in (0, 1)
    assert json.loads(capsys.readouterr().out)["status"] == "frozen"
    assert H.main(["run", "--protocol", str(frozen.yaml), "--candidate", "nope", "--labels", str(tmp_path / "labels.parquet"),
                   "--out", str(tmp_path / "out")]) == 2
    assert "refused, nothing read" in capsys.readouterr().err


def test_cli_run_records_an_attempt(frozen, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(H.split, "ACCESS_LOG", tmp_path / "access.jsonl")       # never the repository's own access log
    assert H.main(["run", "--protocol", str(frozen.yaml), "--candidate", "m", "--labels", str(tmp_path / "labels.parquet"),
                   "--out", str(tmp_path / "out")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["attempt"] == 1 and out["status"] == "ok" and out["counts"]["heldout_rows"] == 6
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 1
