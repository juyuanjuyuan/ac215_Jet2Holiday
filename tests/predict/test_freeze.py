"""Offline tests of the frozen dynamic probability (src/predict/freeze.py) with the stub classifier: no TabPFN weights, no licensed
data, no network."""
import json

import numpy as np
import pandas as pd
import pytest

from src.predict import consensus, dynamic, freeze, points, xguide

from tests.predict.test_points import QN, Stub, synthetic


def development(seed=0):
    """The synthetic claims of test_points, shifted so that every claim is a development claim (issued 2018-2024)."""
    D, X = synthetic(seed=seed)
    shift = pd.DateOffset(years=4)
    X = X.assign(t0_date=X.t0_date + shift, resolved_at=X.resolved_at + shift)
    X["year"] = X.t0_date.dt.year
    D = D.assign(tau=D.tau + shift, year=X.year.reindex(D.i).to_numpy())
    rng = np.random.default_rng(seed + 1)
    for c in xguide.XG:                                                  # the guidance block
        D[c] = rng.normal(size=len(D))
    return D, X


def test_context_follows_the_fold_rule_with_development_labels_only():
    D, X = development()
    f = freeze.Frozen("B2", QN, factory=Stub).fit(D, X)
    assert f.model == "tpfnt_dyn_xg_px_cons" and set(f.context.context_year) == {2025, 2026}
    for y, c in f.context.groupby("context_year"):
        assert (X.loc[c.i, "resolved_at"] < pd.Timestamp(y - 1, 1, 1)).all()
    n2026 = f.context[(f.context.context_year == 2026) & (f.context.point == "30")].i.nunique()
    public = X.index[X.resolved_at < pd.Timestamp(2025, 1, 1)]          # real development claims all are (the purge)
    assert n2026 == D[(D.point == "30") & D.i.isin(public)].i.nunique()  # 2026 and later: every development label
    late = X[X.resolved_at >= pd.Timestamp(2024, 1, 1)].index
    assert not f.context[f.context.context_year == 2025].i.isin(late).any()


def test_a_development_year_gives_the_predictions_of_points_run():
    D, X = development()
    y = 2023
    run = points.run(D, X, QN, years=(y,), models=("tpfnt_dyn_xg",), factory=Stub, b0=False, log=lambda m: None)
    te = D[D.i.isin(X.index[X.year == y]) & D.point.isin(points.POINTS)]
    p = freeze.Frozen("B2p", QN, years=(y,), factory=Stub).fit(D, X).predict(te)
    ref = run.set_index(["i", "point"]).p_tpfnt_dyn_xg
    assert np.array_equal(ref.loc[list(zip(te.i, te.point))].to_numpy(), p)


def test_issue_years_map_to_their_context():
    D, X = development()
    f = freeze.Frozen("B2p", QN, factory=Stub).fit(D, X)
    assert f.context_year([2025, 2026, 2027]).tolist() == [2025, 2026, 2026]
    with pytest.raises(ValueError, match="no context"):
        f.context_year([2024])
    S = D[D.point.isin(["t0", "7"])].head(30).assign(year=[2025, 2026, 2027] * 10)
    p = f.predict(S)
    fy = S.target_is_fy.astype(bool).to_numpy()
    for y, ctx in ((2025, 2025), (2026, 2026), (2027, 2026)):
        c = f.context[(f.context.context_year == ctx) & (f.context.point == "t0")]
        m = (S.year.to_numpy() == y) & (S.point.to_numpy() == "t0")
        assert np.allclose(p[m & fy], c[c.target_is_fy.astype(bool)].fulfilled.mean())
        assert np.allclose(p[m & ~fy], c.fulfilled.mean())


def test_save_and_load_give_the_same_predictions(tmp_path):
    D, X = development()
    f = freeze.Frozen("B2", QN, factory=Stub).fit(D, X)
    meta = f.save(tmp_path / "b2", {"note": "test"})
    g = freeze.Frozen.load(tmp_path / "b2", factory=Stub)
    S = D.head(80).assign(year=2025)
    assert np.array_equal(f.predict(S), g.predict(S)) and g.counts() == f.counts() == meta["context_rows"]
    assert meta["stable"] is True and g.stable is True                       # the bundle keeps how columns were settled
    for k, m in f.models.items():
        assert np.array_equal(m.clf.Z, g.models[k].clf.Z, equal_nan=True)     # same design matrices after the round trip
    assert not set(points.LICENSED) & set(freeze.Frozen("B2p", QN).nums[0])  # B2p holds no price or consensus column
    legacy = {k: v for k, v in meta.items() if k != "stable"}                 # bundles saved before 2026-11-18 PM: stable=False
    (tmp_path / "b2" / "bundle.json").write_text(json.dumps(legacy))
    assert freeze.Frozen.load(tmp_path / "b2", factory=Stub).stable is False
    meta["features"]["fy"] = meta["features"]["fy"][:-1]
    (tmp_path / "b2" / "bundle.json").write_text(json.dumps(meta))
    with pytest.raises(AssertionError, match="feature lists"):
        freeze.Frozen.load(tmp_path / "b2", factory=Stub)


def test_a_changed_context_file_is_refused(tmp_path):
    D, X = development()
    freeze.Frozen("B2p", QN, factory=Stub).fit(D, X).save(tmp_path / "b2p")
    c = pd.read_parquet(tmp_path / "b2p" / "context.parquet")
    c.loc[0, "fulfilled"] = not c.loc[0, "fulfilled"]
    c.to_parquet(tmp_path / "b2p" / "context.parquet", index=False)
    with pytest.raises(AssertionError, match="changed"):
        freeze.Frozen.load(tmp_path / "b2p", factory=Stub)


def test_held_out_claims_never_enter_the_context():
    D, X = development()
    X.loc[X.index[-1], "t0_date"] = pd.Timestamp(2025, 1, 2)
    with pytest.raises(AssertionError, match="held-out"):
        freeze.Frozen("B2p", QN, factory=Stub).fit(D, X)


def test_check_compares_with_saved_runs(tmp_path):
    D, X = development()
    run = points.run(D, X, QN, years=(2023,), models=("tpfnt_dyn_xg",), factory=Stub, b0=False, log=lambda m: None)
    (tmp_path / "r").mkdir()
    run.to_parquet(tmp_path / "r" / "points_predictions.parquet")
    (tmp_path / "r" / "run.json").write_text(json.dumps({"config": {"seed": 0}}))
    out = freeze.check(D, X, QN, "B2p", (2023,), [str(tmp_path / "r")], factory=Stub, log=lambda m: None)
    assert out[2023]["max_abs_diff"] == 0.0 and out[2023]["unmatched"] == 0 and out[2023]["rows"] == len(run)
    assert out[2023]["seed"] == 0 and freeze.Frozen("B2", QN).seed == freeze.SEED == 20261104


def test_consensus_only_model_uses_the_2025_fold_and_round_trips(tmp_path):
    D, X = development()
    f = freeze.FrozenConsensus(QN).fit(D, X)
    late = set(X.index[X.resolved_at >= pd.Timestamp(2024, 1, 1)])
    assert f.year == 2025 and f.nums == consensus.model_features("consensus", QN)
    for k, m in f.models.items():                                         # train: resolved before 2024; calibration: during 2024
        assert m.n_train > 0 and m.n_calib > 0 and not set(m.prep.nums) - set(dynamic.TIME + consensus.CONS)
    meta = f.save(tmp_path / "cons", {"note": "test"})
    assert set(meta["files_sha256"]) == {f"{k}/{k}_seed{s}.txt" for k in ("fy", "q") for s in dynamic.SEEDS}
    g = freeze.FrozenConsensus.load(tmp_path / "cons")
    S = D.head(120)
    assert np.array_equal(f.predict(S), g.predict(S)) and g.counts() == f.counts() == meta["fit_claims"]
    assert late and f.counts()["q"]["calib_claims"] == int(((X.resolved_at >= pd.Timestamp(2024, 1, 1))
                                                            & (X.resolved_at < pd.Timestamp(2025, 1, 1))).sum())
    (tmp_path / "cons" / "fy" / "fy_seed1.txt").write_text("changed")
    with pytest.raises(AssertionError, match="changed after the bundle was saved"):
        freeze.FrozenConsensus.load(tmp_path / "cons")


def test_consensus_only_model_refuses_held_out_claims_and_reproduces_points_b0(tmp_path):
    D, X = development()
    run = points.run(D, X, QN, years=(2023,), models=("tpfnt_dyn_xg",), factory=Stub, b0=True, log=lambda m: None)
    (tmp_path / "r").mkdir()
    run.to_parquet(tmp_path / "r" / "points_predictions.parquet")
    out = freeze.check_consensus(D, X, QN, (2023,), [str(tmp_path / "r")], log=lambda m: None)
    assert out[2023] == {"rows": len(run), "unmatched": 0, "max_abs_diff": 0.0, "rows_with_diff_over_1e-9": 0}
    X.loc[X.index[-1], "t0_date"] = pd.Timestamp(2025, 1, 2)
    with pytest.raises(AssertionError, match="held-out"):
        freeze.FrozenConsensus(QN).fit(D, X)
