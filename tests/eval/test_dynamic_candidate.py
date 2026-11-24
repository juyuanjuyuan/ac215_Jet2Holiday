"""src/eval/dynamic_candidate.py (M4-02.6/.7, group B) through src/eval/heldout.py, end to end and offline: a synthetic label store
(development 2016-2024, held-out 2025-2026), processed run (quarters, earnings releases) and extraction records; a B2p bundle fitted by
the real `freeze.Frozen` on `points.development_tables` with a stub classifier (no TabPFN, no torch); a reference A0 written by the real
`predictor.py`; a frozen protocol in a temporary git repository, a local ledger and a temporary access log."""
import datetime as dt
import json
import shutil

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.eval import candidates as C
from src.eval import dynamic_candidate as DC
from src.eval import heldout as H
from src.predict import dataset, freeze, models, points, predictor
from src.resolve import split

from .conftest import Repo, git

D = dt.date
CIKS = [f"{i:010d}" for i in range(1, 7)]
GROUP = {c: ("original_50" if i < 3 else "added_300") for i, c in enumerate(CIKS)}
PROB = {c: (1.0 if i < 3 else 0.25) for i, c in enumerate(CIKS)}
SCHEMA = pa.schema([
    ("processed_run", pa.string()), ("rule_version", pa.string()), ("proposition_id", pa.string()), ("cik", pa.string()),
    ("accession", pa.string()), ("doc_type", pa.string()), ("t0_date", pa.date32()), ("target_label", pa.string()),
    ("op", pa.string()), ("verdict", pa.string()), ("reason", pa.string()), ("quantity", pa.string()), ("guided_low", pa.float64()),
    ("guided_high", pa.float64()), ("tolerance", pa.float64()), ("realized", pa.float64()), ("resolved_at", pa.date32()),
    ("unit", pa.string()), ("label_run_id", pa.string()), ("company_group", pa.string()), ("inclusion_prob", pa.float64()),
    ("metric_family", pa.string()), ("verdict_without_withdrawal", pa.string()), ("resolved_at_without_withdrawal", pa.date32()),
])
CUTOFF = D(2026, 9, 30)
FAST = {"num_leaves": 4, "learning_rate": 0.1, "n_estimators": 25, "min_child_samples": 5}


class Stub:
    """The classifier of `points.TabPFNKind` in tests: the training base rate, nudged by the first feature so p varies."""

    def __init__(self, cat_idx, seed):
        self.cat_idx, self.seed = cat_idx, seed

    def fit(self, Z, y):
        self.rate, self.classes_ = float(np.mean(y)), np.array([0, 1])
        return self

    def predict_proba(self, Z):
        z = np.nan_to_num(np.asarray(Z, dtype=float)[:, 0]) if Z.shape[1] else np.zeros(len(Z))
        p = np.clip(self.rate + 0.01 * np.tanh(z), 0.01, 0.99)
        return np.column_stack([1 - p, p])


def q_end(y: int, q: int) -> D:
    return (pd.Timestamp(y, 3 * q, 1) + pd.offsets.MonthEnd(0)).date()


def release(y: int, q: int) -> D:
    return q_end(y, q) + dt.timedelta(days=25)                     # the earnings 8-K


def report(y: int, q: int) -> D:
    return q_end(y, q) + dt.timedelta(days=50 if q == 4 else 35)   # the 10-Q / 10-K (first-reported XBRL)


def _row(pid, cik, t0, label, verdict, realized, resolved, quantity="level", lo=100.0, hi=110.0, tol=0.0, reason=None, family="revenue",
         vww=None, rww=None):
    return {"processed_run": "fixture-r1", "rule_version": "resolve_v5", "proposition_id": pid, "cik": cik, "accession": f"a-{pid}",
            "doc_type": "8-K", "t0_date": t0, "target_label": label, "op": "between", "verdict": verdict, "reason": reason,
            "quantity": quantity, "guided_low": lo, "guided_high": hi, "tolerance": tol, "realized": realized, "resolved_at": resolved,
            "unit": "usd", "label_run_id": "labels_fixture_r1", "company_group": GROUP[cik], "inclusion_prob": PROB[cik],
            "metric_family": family, "verdict_without_withdrawal": vww, "resolved_at_without_withdrawal": rww}


def _claim(pid, cik, t0, label, resolved, rng, quantity="level"):
    lo, hi = (100.0, 110.0) if quantity == "level" else (3.0, 5.0)
    mid = (lo + hi) / 2
    realized = mid * (1 + rng.normal(0.01, 0.06)) if quantity == "level" else mid + rng.normal(0.2, 1.5)
    return _row(pid, cik, t0, label, "fulfilled" if realized >= lo else "not_fulfilled", realized, resolved, quantity, lo, hi)


@pytest.fixture
def world(tmp_path):
    rng = np.random.default_rng(5)
    rows = []
    for c in CIKS:
        n = c[-1]
        for y in range(2016, 2027):
            for q in range(1, 5):
                if (y, q) > (2026, 2):
                    break
                prev = release(y, q - 1) if q > 1 else release(y - 1, 4)
                split_name = "h" if y >= 2025 else "d"
                rows.append(_claim(f"{split_name}{y}{n}q{q}", c, prev - dt.timedelta(days=9), f"FY{y}Q{q}", report(y, q), rng))
            if y <= 2025:
                rows.append(_claim(f"{'h' if y >= 2025 else 'd'}{y}{n}fy", c, D(y, 2, 1), f"FY{y}", report(y, 4), rng, "yoy_pct"))
    c0, c1 = CIKS[0], CIKS[1]
    rows += [
        # withdrawn on 2025-06-01; its reported value became public with the Q3 10-Q: open (and scored) only before the withdrawal
        _row("hwd", c1, D(2025, 2, 3), "FY2025Q3", "withdrawn", 104.0, D(2025, 6, 1), lo=102.0, hi=112.0, tol=None, vww="fulfilled", rww=report(2025, 3)),
        _row("dwd", c1, D(2020, 2, 3), "FY2020Q3", "withdrawn", 99.0, D(2020, 5, 1), lo=102.0, hi=112.0, tol=None, vww="not_fulfilled", rww=report(2020, 3)),
        _row("hind", c1, D(2025, 3, 2), "FY2025", "indeterminate", None, None, reason="no_fact"),
        _row("hlate", c0, D(2025, 6, 1), "FY2026Q3", "fulfilled", 105.0, report(2026, 3)),           # after the cut-off
        _row("hgm", c1, D(2025, 3, 5), "FY2025", "fulfilled", 40.0, report(2025, 4), quantity="gm_level_pct", family="gross_margin"),
        _row("hnorec", c1, D(2025, 3, 4), "FY2025Q2", "fulfilled", 106.0, report(2025, 2), lo=101.0, hi=111.0),
        _row("live1", c0, D(2026, 6, 1), "FY2026Q4", "indeterminate", None, None, reason="not_yet_reported", tol=None),   # live
    ]
    first = next(r for r in rows if r["proposition_id"] == f"h2025{c0[-1]}q2")              # a later mention: one claim, two mentions
    rows.append({**first, "proposition_id": "hagain", "accession": "a-hagain", "t0_date": first["t0_date"] + dt.timedelta(days=20)})
    labels = tmp_path / "labels.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), labels)

    recs = [{"proposition_id": r["proposition_id"], "direction": "increase", "conditionality": "unconditional",
             "source": {"sent_id": "s-" + r["proposition_id"]},
             "magnitude": {"op": "between", "low": r["guided_low"], "high": r["guided_high"], "value": None}}
            for r in rows if r["proposition_id"] not in ("hnorec", "hgm")]
    rec_path = tmp_path / "ext" / "fixture.records.jsonl"
    rec_path.parent.mkdir()
    rec_path.write_text("\n".join(json.dumps(r) for r in recs) + "\n")

    proc = tmp_path / "proc"
    proc.mkdir()
    pd.DataFrame({"cik": CIKS, "fye_month": 12, "sic2": ["35", "35", "73", "73", "28", "28"]}).to_parquet(proc / "dim_company.parquet")
    pd.DataFrame({"sent_id": ["s-" + r["proposition_id"] for r in rows], "t0_date": [r["t0_date"] for r in rows],
                  "n_hedge_hits": rng.integers(0, 3, len(rows)), "hedge_proxy": rng.uniform(0, 1, len(rows)),
                  "is_conditional_heuristic": rng.random(len(rows)) < 0.2}).to_parquet(proc / "sentences.parquet")
    ctx_cols = ["last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8",
                "n_quarters_history"]
    pd.DataFrame({"accession": [r["accession"] for r in rows], **{c: rng.normal(0, 1, len(rows)) for c in ctx_cols},
                  "asof_max_known_date": [r["t0_date"] - dt.timedelta(days=10) for r in rows]}).to_parquet(proc / "filing_context.parquet")
    fin, fil = [], []
    for c in CIKS:
        rev = 100.0
        for y in range(2014, 2027):
            for q in range(1, 5):
                if (y, q) > (2026, 2):
                    break
                rev *= 1 + rng.normal(0.01, 0.03)
                fin.append({"cik": c, "period_type": "Q", "period_status": "ok", "revenue_concept_suspect": False, "fiscal_year": y,
                            "fiscal_quarter": q, "period_end": q_end(y, q), "known_date_revenue": report(y, q),
                            "revenue_first_reported": rev, "revenue_first_accn": f"x-{c}-{y}{q}"})
                fil.append({"cik": c, "source_type": "8-K-2.02", "fiscal_year": y, "fiscal_quarter": q, "period_basis": "periodic_match",
                            "t0_date": release(y, q)})
    pd.DataFrame(fin).to_parquet(proc / "fin_periods.parquet")
    pd.DataFrame(fil).astype({"fiscal_year": "Int64", "fiscal_quarter": "Int64"}).to_parquet(proc / "filings.parquet")
    return {"labels": labels, "records": rec_path, "proc": proc, "rows": rows}


def _bundle(world, out, model="B2p", withdrawn="not_fulfilled"):
    """A bundle as `freeze.py fit` writes it, fitted with the stub classifier on the development path."""
    tb = points.development_tables(str(world["labels"]), str(world["proc"]), [str(world["records"])], None, None, xg=True,
                                   xguide_verify=5, withdrawn="not_fulfilled")
    f = freeze.Frozen(model, tb["qn"], factory=Stub).fit(tb["D"], tb["X"])
    m = freeze.SERVED.get(model, model)
    info = {"model": m, "stable": True, "withdrawn": withdrawn,
            "inputs": {"labels": str(world["labels"]), "processed_dir": str(world["proc"]), "records": [str(world["records"])]},
            "inputs_sha256": {"labels": predictor.sha256(world["labels"]), "records": {str(world["records"]): predictor.sha256(world["records"])},
                              **{t: predictor.sha256(world["proc"] / t) for t in DC.RECORDED}},
            "code_commit": "fixture", "uncommitted_changes_in_src": False}
    f.save(out, info)
    (out / "run.json").write_text(json.dumps({**info, "bundle": str(out)}))
    return tb


@pytest.fixture
def cand(world, tmp_path, monkeypatch):
    monkeypatch.setattr(DC, "FACTORY", Stub)
    d = tmp_path / "cand"
    tb = _bundle(world, d / "bundle")
    return {"dir": d, "tables": tb}


def _reference(world, cand_dir, tmp_path, monkeypatch):
    """A0 as `predictor.py` writes it (fast LightGBM settings), with D-2 as changed (`reported_value`), as reference/."""
    monkeypatch.setattr(models, "CONFIG", FAST)
    out = tmp_path / "train"
    assert predictor.main(["--labels", str(world["labels"]), "--processed-dir", str(world["proc"]), "--records", str(world["records"]),
                           "--out", str(out), "--bootstrap", "20", "--withdrawn", "reported_value"]) == 0
    (cand_dir / "reference" / "model").mkdir(parents=True)
    shutil.copy(out / "run.json", cand_dir / "reference" / "run.json")
    for f in (out / "model").iterdir():
        shutil.copy(f, cand_dir / "reference" / "model" / f.name)


def _repo(tmp_path, labels, cand_dir, inputs=None) -> Repo:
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
    entry = {"kind": "dynamic_model", "role": "B2p", "artifacts": H.dir_hashes(cand_dir)}
    if inputs is not None:
        entry["inputs"] = inputs
    P = r.protocol(outcome_cutoff=CUTOFF, claims={"metric_family": "revenue", "quantities": ["level", "yoy_pct"],
                                                  "withdrawn_in_value_metrics": True},
                   candidates={"b2p": entry})
    r.write(P)
    return r


def _scorers(n_boot=30):
    return {"dynamic_model": H.Scorer(columns=DC.COLUMNS, score=lambda rows, ctx: DC.score(rows, ctx, n_boot=n_boot),
                                      preflight=DC.preflight)}


def _unrecorded(world):
    return {"processed_sha256": {t: H.sha256(world["proc"] / t) for t in DC.UNRECORDED}}


def _run(repo, tmp_path, world, cand_dir, out="out"):
    return H.run(repo.yaml, "b2p", world["labels"], tmp_path / out, candidate_dir=cand_dir, scorers=_scorers(),
                 access_log=tmp_path / "access.jsonl", ledger=H.LocalLedger(tmp_path / "ledger"))


# ---- end to end --------------------------------------------------------------------------------------------------------------------

def test_the_frozen_dynamic_probability_is_scored_at_each_point_against_b0_and_b1(world, cand, tmp_path, monkeypatch):
    _reference(world, cand["dir"], tmp_path, monkeypatch)
    monkeypatch.setenv("OMP_NUM_THREADS", "4")                  # restored after the test
    real_log = split.ACCESS_LOG.read_text() if split.ACCESS_LOG.exists() else None
    repo = _repo(tmp_path, world["labels"], cand["dir"])          # filing_context and sentences: from reference/run.json
    rec = _run(repo, tmp_path, world, cand["dir"])
    assert rec["status"] == "ok" and rec["attempt"] == 1
    assert len((tmp_path / "access.jsonl").read_text().splitlines()) == 1
    assert (split.ACCESS_LOG.read_text() if split.ACCESS_LOG.exists() else None) == real_log
    pre = rec["preflight"]
    assert pre["bundle"]["model"] == "tpfnt_dyn_xg" and pre["bundle"]["protocol_id"] == "B2p"
    assert pre["reference"]["withdrawn_handling"] == "reported_value"
    # LightGBM (B1) and torch share the process: one OpenMP thread, set before either runtime starts, and recorded
    assert pre["openmp"]["OMP_NUM_THREADS"] == "1" and pre["openmp"]["before"] == "4"
    m, c = rec["metrics"], rec["metrics"]["counts"]
    assert c["excluded_by_reason"] == {"no_extraction_record": 1}
    assert rec["counts"]["by_group"]["after_cutoff"] == 1 and rec["counts"]["by_group"]["out_of_scope"] == 1
    assert c["modelled_by_verdict"]["withdrawn"] == 1 and c["withdrawn_without_release"] == 0
    assert set(m["points"]) == set(points.POINTS)
    t0 = m["points"]["t0"]
    assert t0["pooled"]["n"] == c["claims"] == c["claims_by_point"]["t0"]
    for k in ("b2p.brier", "b2p.ece", "b0.brier", "b2p-b0.brier", "b1.brier", "b2p-b1.brier"):
        assert len(t0["pooled"][k]) == 3 and t0["pooled"][k][1] <= t0["pooled"][k][0] <= t0["pooled"][k][2], k
    assert "b2p-b1.brier" not in m["points"]["30"]["pooled"]                 # B1 is a t0 model
    assert set(t0["by_claim_kind"]) == {"full_year", "single_quarter"}
    assert t0["by_company_group"]["added_300_weighted"]["weighted"]
    assert m["mean_brier_over_points"]["b2p"] is not None

    S = pd.read_parquet(tmp_path / "out" / "snapshots.parquet")
    assert set(S.point) == set(points.POINTS) and not S.p.isna().any()
    assert (S.groupby(["proposition_id", "point"]).size() == 1).all()
    assert "hagain" not in set(S.proposition_id) and "hnorec" not in set(S.proposition_id) and "hlate" not in set(S.proposition_id)
    wd = S[S.proposition_id == "hwd"]   # open only before the withdrawal (2025-06-01); 90 days before its release (2025-10-25) is later
    assert set(wd.point) == {"t0"} and (pd.to_datetime(wd.tau) < pd.Timestamp(2025, 6, 1)).all() and (wd.fulfilled == 0).all()
    assert (S.context_year == np.minimum(S.year, 2026)).all()
    # B0: the development base rate by claim kind of the context year's fold, after claims without a release are left out
    dev, *_ = dataset.development_claims(str(world["labels"]), [str(world["records"])], "not_fulfilled")
    fy = ~dev.target_label.str.contains("Q")
    assert np.allclose(S[S.target_is_fy.astype(bool)].b0, dev[fy].fulfilled.mean())
    assert np.allclose(S[~S.target_is_fy.astype(bool)].b0, dev[~fy].fulfilled.mean())
    assert S[S.point != "t0"].b1.isna().all() and S[S.point == "t0"].b1.notna().all()
    # no snapshot on or after its release or outcome; every held-out snapshot from the held-out period
    assert (pd.to_datetime(S.tau) >= pd.Timestamp(2025, 1, 1)).all()


def test_held_out_snapshots_equal_the_development_path_for_the_same_claims(world, cand):
    """The builder the score uses, applied to development claims of 2023, reproduces `points.development_tables` row for row."""
    tb = cand["tables"]
    dev, _, drecs, drows = dataset.development_claims(str(world["labels"]), [str(world["records"])], "not_fulfilled")
    H23 = dev[dev.year == 2023]
    X, Dm, counts = DC.snapshot_table(H23, drecs, drows[DC.MENTION_COLUMNS], world["proc"], dev, DC.processed_tables(world["proc"]),
                                      tb["qn"], verify=5)
    ref = tb["D"][tb["D"].proposition_id.isin(set(H23.proposition_id))]
    cols = freeze.Frozen("B2p", tb["qn"]).columns + ["point", "days_to_release", "fulfilled"]
    A = Dm.set_index(["proposition_id", "tau"]).sort_index()[cols]
    R = ref.set_index(["proposition_id", "tau"]).sort_index()[cols]
    assert len(A) == counts["snapshots"] > 0
    pd.testing.assert_frame_equal(A, R, check_dtype=False)


# ---- refusals before the attempt ---------------------------------------------------------------------------------------------------

def _pre(repo, world, cand_dir):
    return H.preflight(repo.yaml, "b2p", world["labels"], cand_dir, scorers=_scorers())


def test_preflight_needs_the_sha256_of_the_tables_freeze_does_not_record(world, cand, tmp_path):
    with pytest.raises(H.Refused, match="no sha256 for"):
        _pre(_repo(tmp_path, world["labels"], cand["dir"]), world, cand["dir"])
    shutil.rmtree(tmp_path / "repo")
    out = _pre(_repo(tmp_path, world["labels"], cand["dir"], _unrecorded(world)), world, cand["dir"])
    assert out["preflight"]["bundle"]["model"] == "tpfnt_dyn_xg" and out["preflight"]["development"]["withdrawn_claims"] == 1
    assert set(out["preflight"]["b0"]) >= {"2025", "2026"}


@pytest.mark.parametrize("change,match", [
    ("licensed", "licensed blocks"),
    ("withdrawn", "withdrawn"),
    ("labels", "fitted on labels"),
    ("context", "context.parquet differs"),
    ("extra", "unexpected files"),
])
def test_a_bundle_that_cannot_be_scored_is_refused(world, cand, tmp_path, change, match):
    d = cand["dir"]
    if change == "licensed":                                  # B2 needs held-out I/B/E/S and CRSP, which no loader provides
        shutil.rmtree(d / "bundle")
        tb = cand["tables"]
        tb["D"] = tb["D"].assign(**{c: 0.0 for c in ("c_rel", "c_vs_guide", "c_disp", "c_numest", "c_net_rev", "c_chg_1m", "c_age_days",
                                                      "px_car_t0", "px_iar_t0", "px_mkt_t0", "px_ind_t0", "px_car_20",
                                                      "px_car_pre60", "px_car_period", "px_vol_60")})
        f = freeze.Frozen("B2", tb["qn"], factory=Stub).fit(tb["D"], tb["X"])
        run = json.loads(json.dumps({"model": f.model, "withdrawn": "not_fulfilled", "inputs_sha256": {}}))
        f.save(d / "bundle", run)
        (d / "bundle" / "run.json").write_text(json.dumps(run))
    elif change == "withdrawn":
        r = json.loads((d / "bundle" / "run.json").read_text())
        (d / "bundle" / "run.json").write_text(json.dumps({**r, "withdrawn": "drop"}))
    elif change == "labels":
        r = json.loads((d / "bundle" / "run.json").read_text())
        r["inputs_sha256"]["labels"] = "0" * 64
        (d / "bundle" / "run.json").write_text(json.dumps(r))
    elif change == "context":
        meta = json.loads((d / "bundle" / "bundle.json").read_text())
        (d / "bundle" / "bundle.json").write_text(json.dumps({**meta, "context_sha256": "0" * 64}))
    else:
        (d / "bundle" / "notes.txt").write_text("x")
    repo = _repo(tmp_path, world["labels"], d, _unrecorded(world))
    with pytest.raises(H.Refused, match=match):
        _pre(repo, world, d)
    assert not (tmp_path / "ledger").exists()


# ---- the group A scorer uses the training run's withdrawn handling ----------------------------------------------------------------

def test_withdrawn_handling_comes_from_the_run_record():
    assert C.withdrawn_handling({}) == "drop"
    assert C.withdrawn_handling({"withdrawn": {"handling": "reported_value"}}) == "reported_value"
    with pytest.raises(H.Refused, match="unknown withdrawn handling"):
        C.withdrawn_handling({"withdrawn": {"handling": "keep"}})


def test_b4_ignores_development_claims_without_a_value_target():
    dev = pd.DataFrame({"cik": ["a"] * 3, "quantity": ["level"] * 3, "target": [0.1, np.nan, 0.3],
                        "resolved_at": pd.to_datetime(["2023-01-01", "2023-06-01", "2024-01-01"])})
    claims = pd.DataFrame({"cik": ["a", "a"], "quantity": ["level"] * 2, "t0_date": pd.to_datetime(["2023-07-01", "2025-02-01"])})
    pred, fb = C.b4_prediction(claims, dev)
    assert fb.tolist() == [True, False] and np.isclose(pred[1], 0.2)      # one target before July 2023: too few; then 0.1 and 0.3
