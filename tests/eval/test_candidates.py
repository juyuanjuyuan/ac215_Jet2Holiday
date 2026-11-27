"""src/eval/candidates.py (M4-02.6/.7/.8) through src/eval/heldout.py, end to end and offline: a synthetic label store, processed run and
extraction records; a candidate trained and written by the real `src/predict/predictor.py` (so a change of its output format shows here);
a frozen protocol in a temporary git repository, a local ledger and a temporary access log (the repository's own access log is never
written)."""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from src.eval import candidates as C
from src.eval import heldout as H
from src.eval import scoring
from src.predict import dataset, features, models, predictor
from src.resolve import split

from .conftest import Repo, git

D = dt.date
REPO = Path(__file__).resolve().parents[2]
CIKS = [f"{i:010d}" for i in range(1, 9)]
GROUP = {c: ("original_50" if i < 4 else "added_300") for i, c in enumerate(CIKS)}
PROB = {c: (1.0 if i < 4 else 0.25) for i, c in enumerate(CIKS)}
SCHEMA = pa.schema([
    ("processed_run", pa.string()), ("rule_version", pa.string()), ("proposition_id", pa.string()), ("cik", pa.string()),
    ("accession", pa.string()), ("doc_type", pa.string()), ("t0_date", pa.date32()), ("target_label", pa.string()),
    ("op", pa.string()), ("verdict", pa.string()), ("reason", pa.string()), ("quantity", pa.string()), ("guided_low", pa.float64()),
    ("guided_high", pa.float64()), ("tolerance", pa.float64()), ("realized", pa.float64()), ("resolved_at", pa.date32()),
    ("unit", pa.string()), ("label_run_id", pa.string()), ("company_group", pa.string()), ("inclusion_prob", pa.float64()),
    ("metric_family", pa.string()),
])
FAST = {"num_leaves": 4, "learning_rate": 0.1, "n_estimators": 25, "min_child_samples": 5}


def _row(pid, cik, t0, label, verdict, realized=None, resolved=None, quantity="level", lo=100.0, hi=110.0, tol=0.0, reason=None,
         family="revenue", acc=None):
    return {"processed_run": "fixture-r1", "rule_version": "resolve_v2", "proposition_id": pid, "cik": cik, "accession": acc or f"a-{pid}",
            "doc_type": "8-K", "t0_date": t0, "target_label": label, "op": "between", "verdict": verdict, "reason": reason,
            "quantity": quantity, "guided_low": lo, "guided_high": hi, "tolerance": tol, "realized": realized, "resolved_at": resolved,
            "unit": "usd", "label_run_id": "labels_fixture_r1", "company_group": GROUP[cik], "inclusion_prob": PROB[cik],
            "metric_family": family}


def _claim(pid, cik, t0, label, resolved, rng, quantity="level", **k):
    lo, hi = (100.0, 110.0) if quantity == "level" else (3.0, 5.0)
    mid = (lo + hi) / 2
    realized = mid * (1 + rng.normal(0.01, 0.06)) if quantity == "level" else mid + rng.normal(0.2, 1.5)
    return _row(pid, cik, t0, label, "fulfilled" if realized >= lo else "not_fulfilled", realized, resolved, quantity, lo, hi, **k)


@pytest.fixture
def world(tmp_path):
    """Labels (development 2016-2024, held-out 2025-2026 with the special cases, one live claim), records, a processed run."""
    rng = np.random.default_rng(11)
    rows = []
    for y in range(2016, 2025):
        for c in CIKS:
            for k in range(4):
                rows.append(_claim(f"d{y}{c[-1]}{k}", c, D(y, 1, 10 + k), f"FY{y}Q{k + 1}", D(y, 10, 15), rng))
            rows.append(_claim(f"g{y}{c[-1]}", c, D(y, 2, 1), f"FY{y}", D(y, 10, 20), rng, quantity="yoy_pct"))
    held = []
    for c in CIKS:
        for k in range(5):
            held.append(_claim(f"h25{c[-1]}{k}", c, D(2025, 2, 1 + k), f"FY2025Q{k + 1}" if k < 4 else "FY2025", D(2025, 10, 15), rng))
        held.append(_claim(f"h26{c[-1]}", c, D(2026, 1, 20), "FY2026", D(2026, 5, 1), rng, quantity="yoy_pct"))
    rows += held
    c0, c1 = CIKS[0], CIKS[1]
    rows += [
        _row("hlate", c0, D(2025, 6, 1), "FY2026", "fulfilled", 105.0, D(2026, 11, 2)),                    # after the cut-off
        _row("hwd", c1, D(2025, 3, 1), "FY2026", "withdrawn", None, D(2025, 8, 1), tol=None),              # withdrawn
        _row("hind", c1, D(2025, 3, 2), "FY2025", "indeterminate", reason="no_fact"),                       # indeterminate
        _row("himp", c1, D(2025, 3, 3), "FY2025Q3", "fulfilled", 1e12, D(2025, 11, 1), lo=200.0, hi=210.0),  # implausible level
        _row("hnorec", c1, D(2025, 3, 4), "FY2026Q2", "fulfilled", 106.0, D(2025, 8, 1)),                   # no extraction record
        _row("hgm", c1, D(2025, 3, 5), "FY2025", "fulfilled", 40.0, D(2025, 11, 1), quantity="gm_level_pct", family="gross_margin"),
        _row("live1", c0, D(2025, 9, 1), "FY2026", "indeterminate", reason="not_yet_reported", tol=None),   # live
    ]
    # a later mention of the first held-out claim of c0 (same guidance): one claim, two mentions
    first = next(r for r in held if r["proposition_id"] == f"h25{c0[-1]}0")
    rows.append({**first, "proposition_id": "h25again", "accession": "a-h25again", "t0_date": D(2025, 4, 1)})
    labels = tmp_path / "labels.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), labels)

    recs = []
    for r in rows:
        if r["proposition_id"] in ("hnorec", "hgm"):
            continue
        recs.append({"proposition_id": r["proposition_id"], "direction": "increase", "conditionality": "unconditional",
                     "source": {"sent_id": "s-" + r["proposition_id"]},
                     "magnitude": {"op": "between", "low": r["guided_low"], "high": r["guided_high"], "value": None}})
    rec_path = tmp_path / "ext" / "fixture.records.jsonl"
    rec_path.parent.mkdir()
    rec_path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")

    proc = tmp_path / "proc"
    proc.mkdir()
    pd.DataFrame({"cik": CIKS, "fye_month": 12, "sic2": [35, 36, 73, 28, 35, 36, 73, 28]}).to_parquet(proc / "dim_company.parquet")
    pd.DataFrame({"sent_id": ["s-" + r["proposition_id"] for r in rows], "t0_date": [r["t0_date"] for r in rows],
                  "n_hedge_hits": rng.integers(0, 3, len(rows)), "hedge_proxy": rng.uniform(0, 1, len(rows)),
                  "is_conditional_heuristic": rng.random(len(rows)) < 0.2}).to_parquet(proc / "sentences.parquet")
    ctx_cols = ["last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8",
                "n_quarters_history"]
    pd.DataFrame({"accession": [r["accession"] for r in rows], **{c: rng.normal(0, 1, len(rows)) for c in ctx_cols},
                  "asof_max_known_date": [r["t0_date"] - dt.timedelta(days=10) for r in rows]}).to_parquet(proc / "filing_context.parquet")
    pd.DataFrame({"cik": pd.Series([], dtype=str)}).to_parquet(proc / "fin_periods.parquet")
    return {"labels": labels, "records": rec_path, "proc": proc, "rows": rows}


@pytest.fixture
def candidate(world, tmp_path, monkeypatch):
    """A0 as `src/predict/predictor.py` writes it (fast LightGBM settings), plus three LLM responses."""
    monkeypatch.setattr(models, "CONFIG", FAST)
    out = tmp_path / "train"
    assert predictor.main(["--labels", str(world["labels"]), "--processed-dir", str(world["proc"]), "--records", str(world["records"]),
                           "--out", str(out), "--bootstrap", "20"]) == 0
    cand = tmp_path / "cand"
    (cand / "model").mkdir(parents=True)
    shutil.copy(out / "run.json", cand / "run.json")
    for f in (out / "model").iterdir():
        shutil.copy(f, cand / "model" / f.name)
    (cand / "llm").mkdir()
    c0 = CIKS[0][-1]
    for cid, ans in ((f"h25{c0}1", {"p_fulfilled": 0.7, "predicted_value": 104.0}),
                     ("h25again", {"p_fulfilled": 0.9, "predicted_value": 107.0}),       # a later mention: scored as its claim
                     (f"h25{c0}2", None)):                                              # no valid answer
        (cand / "llm" / f"{cid}.json").write_text(json.dumps(
            {"claim_id": cid, "answer": ans, "error": None if ans else "parse", "model": "gpt-oss-120b", "prompt_hash": "ph"}))
    return cand


def _repo(tmp_path, labels, cand, **claims) -> Repo:
    root = (tmp_path / "repo").resolve()
    (root / "src" / "eval" / "config").mkdir(parents=True)
    (root / "docs").mkdir()
    git(root, "init", "-q")
    (root / "src" / "eval" / "x.py").write_text("FROZEN = 1\n")
    (root / "docs" / "protocol.md").write_text("# protocol\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "frozen code")
    r = Repo(root, H.sha256(labels))
    r.code_commit = git(root, "rev-parse", "HEAD")
    P = r.protocol(outcome_cutoff=D(2026, 9, 30),
                   claims={"metric_family": "revenue", "quantities": ["level", "yoy_pct"], "withdrawn_in_value_metrics": False, **claims},
                   candidates={"a0": {"kind": "quantile_model", "role": "A0", "artifacts": H.dir_hashes(cand)}})
    r.write(P)
    return r


def _scorers(n_boot=40):
    return {"quantile_model": H.Scorer(columns=C.COLUMNS, score=lambda rows, ctx: C.score(rows, ctx, n_boot=n_boot),
                                       preflight=C.preflight)}


def _run(repo, tmp_path, world, cand, out="out"):
    return H.run(repo.yaml, "a0", world["labels"], tmp_path / out, candidate_dir=cand, scorers=_scorers(),
                 access_log=tmp_path / "access.jsonl", ledger=H.LocalLedger(tmp_path / "ledger"))


# ---- end to end --------------------------------------------------------------------------------------------------------------------

def test_a_frozen_predictor_is_scored_once_with_its_baselines_and_the_llm(world, candidate, tmp_path):
    real_log = split.ACCESS_LOG.read_text() if split.ACCESS_LOG.exists() else None
    repo = _repo(tmp_path, world["labels"], candidate)
    rec = _run(repo, tmp_path, world, candidate)
    assert rec["status"] == "ok" and rec["attempt"] == 1
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 1
    assert (split.ACCESS_LOG.read_text() if split.ACCESS_LOG.exists() else None) == real_log     # the real log is untouched
    m = rec["metrics"]
    c = m["counts"]
    assert c["excluded_by_reason"] == {"implausible_level": 1, "no_extraction_record": 1}
    assert c["modelled_by_verdict"]["withdrawn"] == 1 and c["insufficient_support"] == 0
    assert rec["counts"]["by_group"]["after_cutoff"] == 1 and rec["counts"]["by_group"]["out_of_scope"] == 1
    pooled = m["main"]["pooled"]
    assert pooled["n"] == c["evaluated_claims"] == 48 + 1 and pooled["n_value"] == 48 and pooled["withdrawn"] == 1
    for k in ("candidate.pinball", "candidate.mae", "candidate.rmse", "candidate.coverage80", "candidate.width80", "candidate.brier",
              "candidate.reliability", "candidate.ece", "b1.brier", "b2.brier", "b3.mae", "b4.mae", "candidate-b3.mae",
              "candidate-b4.mae", "candidate-b2.brier"):
        assert len(pooled[k]) == 3 and pooled[k][1] <= pooled[k][0] <= pooled[k][2], k
    assert m["product_rule_check"]["candidate-b2.brier"] == pooled["candidate-b2.brier"]
    assert m["main"]["by_company_group"]["added_300_weighted"]["weighted"]
    assert set(m["main"]["by_year"]) == {2025, 2026} and m["main"]["by_year"][2026]["sparse"]       # 8 claims in 2026
    # the LLM: two valid answers on two claims (the later mention counts for its first issue), one invalid; too few for metrics
    assert m["llm"]["matched_claims"] == 3 and m["llm"]["matched_valid"] == 2 and m["llm"]["unmatched_responses"] == 0
    assert m["llm_common"]["pooled"]["sparse"] and m["llm_common"]["pooled"]["n"] == 2

    tab = pd.read_parquet(tmp_path / "out" / "claims.parquet").set_index("proposition_id")
    assert "himp" not in tab.index and "hnorec" not in tab.index and "h25again" not in tab.index
    assert tab.loc["hwd", "value_ok"] == False and tab.loc[f"h25{CIKS[0][-1]}0", "n_mentions"] == 2   # noqa: E712
    assert tab.loc[f"h25{CIKS[0][-1]}0", "llm_claim_id"] == "h25again" and tab.loc[f"h25{CIKS[0][-1]}0", "llm_p"] == 0.9
    assert pd.read_parquet(tmp_path / "out" / "excluded.parquet").reason.tolist() == ["no_extraction_record", "implausible_level"]
    # B2 is the base rate of the development claims the final fold may use; B4 the mean development surprise of the company and kind
    dev, *_ = dataset.development_claims(str(world["labels"]), [str(world["records"])])
    assert tab.b2_p.iloc[0] == pytest.approx(dev.fulfilled.mean())
    h = tab.loc[f"h25{CIKS[2][-1]}0"]
    assert h.b4_pred == pytest.approx(dev[(dev.cik == CIKS[2]) & (dev.quantity == "level")].target.mean())
    assert rec["preflight"]["development"]["b2_n"] == len(dev)
    # p and quantiles are the frozen model's: rebuild one claim's prediction by hand from the candidate directory
    model = models.QuantileModel.load(candidate / "model")
    assert model.prep.nums == features.BASE_NUMS
    assert (tab.candidate_q10 <= tab.candidate_q50).all() and (tab.candidate_q50 <= tab.candidate_q90).all()
    # a second attempt is refused before any read
    with pytest.raises(H.Refused, match="already has attempt"):
        _run(repo, tmp_path, world, candidate, out="out2")
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 1


def test_scores_reproduce_byte_for_byte(world, candidate, tmp_path):
    repo = _repo(tmp_path, world["labels"], candidate)
    a = _run(repo, tmp_path, world, candidate)
    P = yaml.safe_load(repo.yaml.read_text())
    ctx = H.Context(P, "a0", P["candidates"]["a0"], candidate, world["labels"], repo.root, None)
    pre = C.preflight(ctx)
    rows = H.partition(split.read_split(world["labels"], "heldout", final_evaluation=True, purpose="test",
                                        log_path=tmp_path / "access2.jsonl"), P)
    b = C.score(rows, H.Context(ctx.protocol, "a0", ctx.candidate, candidate, world["labels"], repo.root, pre["state"]), n_boot=40)
    assert json.dumps(b["metrics"], sort_keys=True, default=str) == json.dumps(a["metrics"], sort_keys=True, default=str)


# ---- preflight refusals: nothing reserved, nothing read -------------------------------------------------------------------------------

def _refused(repo, tmp_path, world, cand, match):
    with pytest.raises(H.Refused, match=match):
        _run(repo, tmp_path, world, cand)
    assert not (tmp_path / "access.jsonl").exists() and not (tmp_path / "ledger").exists()


def test_a_model_trained_on_another_label_run_is_refused(world, candidate, tmp_path):
    run = json.loads((candidate / "run.json").read_text())
    run["inputs"]["labels_sha256"] = "0" * 64
    (candidate / "run.json").write_text(json.dumps(run))
    _refused(_repo(tmp_path, world["labels"], candidate), tmp_path, world, candidate, "trained on labels")


def test_changed_inputs_are_refused(world, candidate, tmp_path):
    repo = _repo(tmp_path, world["labels"], candidate)
    with open(world["records"], "a") as fh:
        fh.write("\n")
    _refused(repo, tmp_path, world, candidate, "extraction records")


def test_an_unpinned_or_extra_model_file_is_refused(world, candidate, tmp_path):
    repo = _repo(tmp_path, world["labels"], candidate)
    P = yaml.safe_load(repo.yaml.read_text())
    del P["candidates"]["a0"]["artifacts"]["model/q0.50.txt"]
    repo.write(P)
    _refused(repo, tmp_path, world, candidate, "q0.50.txt is used but not listed")
    P["candidates"]["a0"]["artifacts"] = H.dir_hashes(candidate)
    (candidate / "model" / "notes.txt").write_text("x")
    P["candidates"]["a0"]["artifacts"]["model/notes.txt"] = H.sha256(candidate / "model" / "notes.txt")
    repo.write(P)
    _refused(repo, tmp_path, world, candidate, "unexpected files")


def test_records_found_elsewhere_by_their_hashes(world, candidate, tmp_path):
    moved = tmp_path / "moved"
    moved.mkdir()
    shutil.copy(world["records"], moved / "x.records.jsonl")
    world["records"].unlink()
    repo = _repo(tmp_path, world["labels"], candidate)
    P = yaml.safe_load(repo.yaml.read_text())
    _refused(repo, tmp_path, world, candidate, "not found")
    P["candidates"]["a0"]["inputs"] = {"records": [str(moved / "*.jsonl")]}
    repo.write(P)
    assert _run(repo, tmp_path, world, candidate)["status"] == "ok"


# ---- point in time -------------------------------------------------------------------------------------------------------------------

def test_a_feature_dated_after_t0_fails_the_attempt_and_the_attempt_counts(world, candidate, tmp_path, monkeypatch):
    repo = _repo(tmp_path, world["labels"], candidate)
    real = features.build

    def leaking(claims, *a, **k):
        X = real(claims, *a, **k)
        X["known_leak"] = X.t0_date + pd.Timedelta(days=1)
        return X
    monkeypatch.setattr(C.features, "build", leaking)
    with pytest.raises(AssertionError, match="dated after t0"):
        _run(repo, tmp_path, world, candidate)
    names = H.LocalLedger(tmp_path / "ledger").names("test_v1", "a0")
    assert names == ["attempt_1.result.json", "attempt_1.start.json"]
    assert json.loads((tmp_path / "ledger" / "test_v1" / "a0" / "attempt_1.result.json").read_text())["status"] == "failed"


def test_b4_uses_development_history_only():
    dev = pd.DataFrame({"cik": ["a"] * 3, "quantity": ["level"] * 3, "target": [1.0, 3.0, 100.0],
                        "resolved_at": pd.to_datetime(["2023-01-01", "2024-01-01", "2024-12-31"])})
    claims = pd.DataFrame({"cik": ["a", "a", "b"], "quantity": ["level", "yoy_pct", "level"],
                           "t0_date": pd.to_datetime(["2024-06-01", "2025-02-01", "2025-02-01"])})
    pred, fb = C.b4_prediction(claims, dev)
    assert pred.tolist() == [2.0, 0.0, 0.0] and fb.tolist() == [False, True, True]
    with pytest.raises(AssertionError, match="2025-01-01"):
        C.b4_prediction(claims, dev.assign(resolved_at=pd.to_datetime(["2025-03-01"] * 3)))


def test_b4_ignores_development_claims_without_a_value_target():
    dev = pd.DataFrame({"cik": ["a"] * 3, "quantity": ["level"] * 3, "target": [0.1, np.nan, 0.3],
                        "resolved_at": pd.to_datetime(["2023-01-01", "2023-06-01", "2024-01-01"])})
    claims = pd.DataFrame({"cik": ["a", "a"], "quantity": ["level"] * 2, "t0_date": pd.to_datetime(["2023-07-01", "2025-02-01"])})
    pred, fb = C.b4_prediction(claims, dev)
    assert fb.tolist() == [True, False] and np.isclose(pred[1], 0.2)      # one target before July 2023: too few; then 0.1 and 0.3


def test_withdrawn_handling_comes_from_the_run_record():
    assert C.withdrawn_handling({}) == "drop"
    assert C.withdrawn_handling({"withdrawn": {"handling": "reported_value"}}) == "reported_value"
    with pytest.raises(H.Refused, match="unknown withdrawn handling"):
        C.withdrawn_handling({"withdrawn": {"handling": "keep"}})


def test_history_b2_and_b4_follow_the_training_runs_withdrawn_handling(world, tmp_path, monkeypatch):
    """A0 of M4-01 was trained with `--withdrawn reported_value`: the held-out track record, B2 and B4 use the development claims built
    the same way. With the default `drop` the withdrawn development claims would vanish from the company's track record."""
    c2 = CIKS[2]
    extra = [  # withdrawn development claims of one company: one with a reported value public after the withdrawal, one without
        dict(_row("dwd1", c2, D(2020, 2, 3), "FY2020Q3", "withdrawn", 99.0, D(2020, 5, 1), lo=102.0, hi=112.0, tol=None),
             verdict_without_withdrawal="not_fulfilled", resolved_at_without_withdrawal=D(2020, 10, 20)),
        dict(_row("dwd2", c2, D(2021, 2, 3), "FY2021Q3", "withdrawn", None, D(2021, 5, 1), lo=102.0, hi=112.0, tol=None),
             verdict_without_withdrawal=None, resolved_at_without_withdrawal=None)]
    rows = [dict(r, verdict_without_withdrawal=None, resolved_at_without_withdrawal=None) for r in world["rows"]] + extra
    schema = SCHEMA.append(pa.field("verdict_without_withdrawal", pa.string())).append(
        pa.field("resolved_at_without_withdrawal", pa.date32()))
    labels = tmp_path / "labels_wd.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), labels)
    records = tmp_path / "ext_wd" / "fixture.records.jsonl"
    records.parent.mkdir()
    records.write_text(world["records"].read_text() + "".join(json.dumps(
        {"proposition_id": r["proposition_id"], "direction": "increase", "conditionality": "unconditional",
         "source": {"sent_id": "s-" + r["proposition_id"]},
         "magnitude": {"op": "between", "low": r["guided_low"], "high": r["guided_high"], "value": None}}) + "\n" for r in extra))
    proc = tmp_path / "proc_wd"
    shutil.copytree(world["proc"], proc)
    s, f = pd.read_parquet(proc / "sentences.parquet"), pd.read_parquet(proc / "filing_context.parquet")
    pd.concat([s, s.head(2).assign(sent_id=["s-dwd1", "s-dwd2"], t0_date=[r["t0_date"] for r in extra])],
              ignore_index=True).to_parquet(proc / "sentences.parquet")
    pd.concat([f, f.head(2).assign(accession=["a-dwd1", "a-dwd2"],
                                   asof_max_known_date=[r["t0_date"] - dt.timedelta(days=10) for r in extra])],
              ignore_index=True).to_parquet(proc / "filing_context.parquet")

    monkeypatch.setattr(models, "CONFIG", FAST)
    out = tmp_path / "train_wd"
    assert predictor.main(["--labels", str(labels), "--processed-dir", str(proc), "--records", str(records), "--out", str(out),
                           "--bootstrap", "20", "--withdrawn", "reported_value"]) == 0
    cand = tmp_path / "cand_wd"
    shutil.copytree(out / "model", cand / "model")
    shutil.copy(out / "run.json", cand / "run.json")

    histories = []
    build = features.build
    monkeypatch.setattr(features, "build", lambda *a, **k: histories.append(k.get("history")) or build(*a, **k))
    repo = _repo(tmp_path, labels, cand)
    rec = H.run(repo.yaml, "a0", labels, tmp_path / "out", candidate_dir=cand, scorers=_scorers(),
                access_log=tmp_path / "access.jsonl", ledger=H.LocalLedger(tmp_path / "ledger"))
    assert rec["status"] == "ok"
    dev = dataset.development_claims(str(labels), [str(records)], "reported_value")[0]
    dropped = dataset.development_claims(str(labels), [str(records)])[0]
    assert {"dwd1", "dwd2"} <= set(dev.proposition_id) and not {"dwd1", "dwd2"} & set(dropped.proposition_id)
    assert rec["preflight"]["development"]["withdrawn_handling"] == "reported_value"
    assert rec["preflight"]["candidate"]["withdrawn_handling"] == "reported_value"
    assert len(histories) == 1 and set(histories[0].proposition_id) == set(dev.proposition_id)      # the track record's history
    tab = pd.read_parquet(tmp_path / "out" / "claims.parquet").set_index("proposition_id")
    f25 = dataset.folds(dev, years=(2025,))[2025]
    assert tab.b2_p.iloc[0] == pytest.approx(dev.loc[f25["train"] | f25["calib"], "fulfilled"].mean())
    assert tab.b2_p.iloc[0] != pytest.approx(dropped.fulfilled.mean())
    lv = dev[(dev.cik == c2) & (dev.quantity == "level")].target.dropna()       # dwd1's surprise is in, dwd2 (no value) is not
    assert "dwd1" in set(dev.loc[lv.index, "proposition_id"]) and tab.loc[f"h25{c2[-1]}0", "b4_pred"] == pytest.approx(lv.mean())


# ---- the preflight rehearsal (before the freeze) ---------------------------------------------------------------------------------

def test_preflight_rehearsal_reads_no_heldout_row_and_prints_the_hashes(world, candidate, tmp_path, capsys):
    repo = _repo(tmp_path, world["labels"], candidate)
    P = yaml.safe_load(repo.yaml.read_text())
    P["status"], P["candidates"]["a0"]["artifacts"] = "draft", {k: None for k in H.dir_hashes(candidate)}
    repo.write(P)
    with pytest.raises(H.Refused, match="not listed"):          # nothing pinned yet: the scorer refuses unpinned files
        H.preflight(repo.yaml, "a0", world["labels"], candidate, scorers=_scorers())
    P["candidates"]["a0"]["artifacts"] = H.dir_hashes(candidate)
    repo.write(P)
    rep = H.preflight(repo.yaml, "a0", world["labels"], candidate, scorers=_scorers())
    assert rep["candidate_dir_sha256"] == H.dir_hashes(candidate) and rep["labels_sha256"] == H.sha256(world["labels"])
    assert rep["preflight"]["candidate"]["variant"] == "base" and rep["preflight"]["llm_responses"]["valid"] == 2
    assert not (tmp_path / "access.jsonl").exists()
    assert H.main(["preflight", "--protocol", str(repo.yaml), "--candidate", "a0", "--labels", str(world["labels"]),
                   "--candidate-dir", str(candidate)]) == 0
    assert json.loads(capsys.readouterr().out)["kind"] == "quantile_model"


def test_python_m_reports_a_scorer_refusal_as_refused(world, candidate, tmp_path):
    # Found in the 2026-11-20 rehearsal on A0's real files: under `python -m src.eval.heldout` a Refused raised by a scorer's preflight
    # escaped as a traceback with exit 1, because `__main__` and `src.eval.heldout` were two module objects with two Refused classes.
    repo = _repo(tmp_path, world["labels"], candidate)
    P = yaml.safe_load(repo.yaml.read_text())
    P["status"], P["candidates"]["a0"]["artifacts"] = "draft", {k: None for k in H.dir_hashes(candidate)}
    repo.write(P)
    r = subprocess.run([sys.executable, "-m", "src.eval.heldout", "preflight", "--protocol", str(repo.yaml), "--candidate", "a0",
                        "--labels", str(world["labels"]), "--candidate-dir", str(candidate)],
                       capture_output=True, text=True, cwd=REPO, env={**os.environ, "PYTHONPATH": str(REPO)})
    assert r.returncode == 2, r.stderr
    assert r.stderr.startswith("refused, nothing read:") and "not listed" in r.stderr and "Traceback" not in r.stderr


def test_the_quantile_model_kind_is_registered():
    assert "quantile_model" in H.all_scorers() and "manifest" in H.all_scorers()
    assert scoring.N_BOOT == 1000 and scoring.SEED == 20261104 and scoring.MIN_CELL == 30
