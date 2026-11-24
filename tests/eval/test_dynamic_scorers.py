"""Offline tests of src/eval/dynamic_scorers.py (protocol row B2, ADR-0041 item 4): registration, the input checks, the I/B/E/S held-out
loader, group B's claim columns, the consensus-only model in its child process, the metrics and the table written. No TabPFN weights,
no licensed data, no held-out row: synthetic tables only."""
import json

import numpy as np
import pandas as pd
import pytest

from src.eval import dynamic_scorers as DS
from src.eval import heldout as H
from src.predict import consensus, freeze, price

from tests.predict.test_freeze import QN, development
from tests.predict.test_points import synthetic


def test_both_kinds_are_registered_and_read_the_withdrawal_columns():
    s = H.all_scorers()
    assert {"dynamic_model", "analyst_benchmark"} <= set(s)
    read = set(s["dynamic_model"].columns) | set(H.KEY_COLUMNS)                 # heldout.run adds the key columns
    assert {"resolved_at_without_withdrawal", "verdict", "guided_low", "metric_family"} <= read
    assert not set(H.KEY_COLUMNS) & set(s["analyst_benchmark"].columns)


def test_crsp_digest_covers_every_daily_file_but_not_the_links(tmp_path):
    for d, f, v in (("0000000001", "a.parquet", b"1"), ("0000000002", "b.parquet", b"2"), ("_links/x", "crsp_links.csv", b"l")):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
        (tmp_path / d / f).write_bytes(v)
    first = DS.crsp_digest(tmp_path)
    (tmp_path / "_links" / "x" / "crsp_links.csv").write_bytes(b"changed")
    assert DS.crsp_digest(tmp_path) == first
    (tmp_path / "0000000002" / "b.parquet").write_bytes(b"3")
    assert DS.crsp_digest(tmp_path) != first


def test_the_heldout_pull_refuses_development_statistics(tmp_path):
    d = pd.DataFrame({"statpers": ["2025-02-15", "2026-08-20"], "fpedats": ["2025-03-31"] * 2, "anndats_act": [None, None]})
    d.to_parquet(tmp_path / DS.HELDOUT_IBES)
    assert len(DS.load_ibes_heldout(tmp_path)) == 2
    d.assign(statpers=["2024-12-19", "2025-02-15"]).to_parquet(tmp_path / DS.HELDOUT_IBES)
    with pytest.raises(AssertionError, match="before the held-out start"):
        DS.load_ibes_heldout(tmp_path)


def test_a_withdrawn_claims_snapshots_are_placed_against_its_reported_value():
    H_ = pd.DataFrame({"resolved_at": pd.to_datetime(["2025-05-01", "2025-06-01"]), "withdrawn": [False, True],
                       "resolved_at_without_withdrawal": pd.to_datetime(["2025-05-01", "2025-08-15"])})
    out = DS.group_b_claims(H_)
    assert out.reported_at.tolist() == [pd.Timestamp("2025-05-01"), pd.Timestamp("2025-08-15")]
    assert out.resolved_at.tolist() == H_.resolved_at.tolist()                 # the withdrawal date stays the outcome date


def _table(seed=0):
    D, _ = synthetic(seed=seed)
    rng = np.random.default_rng(seed + 5)
    T = D[["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled", "g_n_update", "c_rel"]].copy()
    for c in (f"p_{DS.B2}", f"p_{DS.B2P}", "p_consensus"):
        T[c] = rng.uniform(0.05, 0.95, len(T))
    T["p_base"] = np.where(T.target_is_fy, 0.85, 0.75)
    T["b0"], T["fold"], T["fulfilled"] = 0.8, T.year, T.fulfilled.astype(int)
    T["quantity"] = np.where(T.i % 2 == 0, "level", "yoy_pct")
    T["withdrawn"], T["company_group"] = False, np.where(T.i % 3 == 0, "original_50", "added_300")
    T["claim_kind"] = np.where(T.target_is_fy, "full_year", "single_quarter")
    return T


def test_metrics_have_the_development_definitions():
    T = _table()
    M = DS.dynamic_metrics(T, n_boot=50)
    assert set(M["points"]) == {"t0", "90", "30", "7"} and {"B0", "B2", "B2p"} <= set(M["points"]["30"])
    assert M["counts"]["claims"] == T.i.nunique()
    A = DS.analyst_metrics(T, n_boot=50)
    h = A["headline_adr_0041"]
    assert h["point"] == "30" and h["n_claims"] == T[(T.point == "30") & T.c_rel.notna()].i.nunique()
    assert set(h["beats"]) == {"B2 - consensus-only", "B2p - consensus-only"} and "headline" not in A
    with_c = T[(T.point == "30") & T.c_rel.notna()]
    y = with_c.fulfilled.to_numpy()
    assert A["all"]["30"]["brier"][DS.B2] == pytest.approx(np.mean((with_c[f"p_{DS.B2}"].to_numpy() - y) ** 2))
    assert A["consensus_share"]["30"] == pytest.approx(T[T.point == "30"].c_rel.notna().mean())


def test_the_written_table_holds_no_licensed_value(monkeypatch):
    T = _table()
    out = DS.written_table(T)
    assert not set(out.columns) & (set(consensus.CONS) | set(price.PX) | {"c_rel", "p_consensus"})
    assert len(out) == len(T) and out.tau.str.match(r"\d{4}-\d{2}-\d{2}$").all()
    monkeypatch.setattr(DS, "TABLE", DS.TABLE + ["c_rel"])
    with pytest.raises(AssertionError, match="licensed"):
        DS.written_table(T)


def test_the_consensus_model_runs_in_a_child_process_with_the_same_probabilities(tmp_path):
    D, X = development()
    m = freeze.FrozenConsensus(QN).fit(D, X)
    m.save(tmp_path / "cons", {"inputs_sha256": {"labels": "x"}, "withdrawn": "not_fulfilled"})
    S = D.head(150)
    p = DS.consensus_probabilities(tmp_path / "cons", S)
    assert np.allclose(p, m.predict(S), rtol=0, atol=1e-12)
    assert DS._child(["check", str(tmp_path / "cons")])["counts"] == m.counts()
    (tmp_path / "cons" / "q" / "q_seed2.txt").write_text("changed")
    with pytest.raises(RuntimeError, match="changed after the bundle was saved"):
        DS._child(["check", str(tmp_path / "cons")])


def _inputs_world(tmp_path):
    """Files standing in for the processed run, records, I/B/E/S and CRSP, and B2's run.json with their sha256."""
    proc, ibes, crsp, ext = (tmp_path / d for d in ("proc", "ibes", "crsp", "ext"))
    for d in (proc, ibes, crsp / "0000000001", crsp / "_links" / "v1", ext):
        d.mkdir(parents=True)
    for f in DS.PROCESSED_RUN + DS.PROCESSED_PIN:
        (proc / f).write_bytes(f.encode())
    for f in (consensus.DEV_FILE, consensus.LINKS_FILE, DS.HELDOUT_IBES):
        (ibes / f).write_bytes(f.encode())
    (crsp / "0000000001" / "d.parquet").write_bytes(b"daily")
    (crsp / "_links" / "v1" / "crsp_links_v1.csv").write_bytes(b"links")
    (ext / "a.records.jsonl").write_bytes(b"{}\n")
    labels = tmp_path / "labels.parquet"
    labels.write_bytes(b"labels")
    run = {"inputs": {"processed_dir": str(proc), "records": [str(ext / "*.records.jsonl")], "ibes_dir": str(ibes), "crsp_dir": str(crsp)},
           "inputs_sha256": {"labels": H.sha256(labels), "records": {str(ext / "a.records.jsonl"): H.sha256(ext / "a.records.jsonl")},
                             **{f: H.sha256(proc / f) for f in DS.PROCESSED_RUN}, "ibes_summary": H.sha256(ibes / consensus.DEV_FILE),
                             "crsp_links": {"x": H.sha256(crsp / "_links" / "v1" / "crsp_links_v1.csv")}}}
    pin = {"processed_sha256": {f: H.sha256(proc / f) for f in DS.PROCESSED_PIN}, "ibes_heldout_sha256": H.sha256(ibes / DS.HELDOUT_IBES),
           "ibes_links_sha256": H.sha256(ibes / consensus.LINKS_FILE), "crsp_digest": DS.crsp_digest(crsp)}
    return labels, run, pin, crsp


def _ctx(labels, inputs, tmp_path):
    P = {"labels": {"sha256": H.sha256(labels), "label_run_id": "fixture"}}
    return H.Context(protocol=P, candidate_id="b2", candidate={"kind": "dynamic_model", "inputs": inputs}, candidate_dir=tmp_path,
                     labels=labels, repo=tmp_path)


def test_inputs_are_checked_against_b2s_run_and_the_protocols_pins(tmp_path):
    labels, run, pin, crsp = _inputs_world(tmp_path)
    got = DS.verify_inputs(_ctx(labels, pin, tmp_path), run)
    assert got.record["crsp_digest"] == pin["crsp_digest"] and got.records and got.processed_dir.is_dir()
    assert DS.inputs_to_pin(_ctx(labels, {}, tmp_path), run) == pin            # what the preflight rehearsal prints
    for drop in ("ibes_heldout_sha256", "crsp_digest"):
        with pytest.raises(H.Refused, match=drop):
            DS.verify_inputs(_ctx(labels, {k: v for k, v in pin.items() if k != drop}, tmp_path), run)
    (crsp / "0000000001" / "d.parquet").write_bytes(b"daily, later")
    with pytest.raises(H.Refused, match="CRSP daily files"):
        DS.verify_inputs(_ctx(labels, pin, tmp_path), run)
    bad = json.loads(json.dumps(run))
    bad["inputs_sha256"]["labels"] = "0" * 64
    with pytest.raises(H.Refused, match="trained on labels"):
        DS.verify_inputs(_ctx(labels, pin, tmp_path), bad)
