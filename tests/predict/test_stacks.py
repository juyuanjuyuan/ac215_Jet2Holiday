"""Offline tests of the ported logit stack (src/predict/stacks.py) on synthetic snapshots: no licensed data, no network."""
import numpy as np
import pandas as pd

from src.predict import stacks, xguide

from tests.predict.test_points import QN, synthetic


def with_blocks(seed=0):
    D, X = synthetic(seed=seed)
    rng = np.random.default_rng(seed + 1)
    for c in xguide.XG:
        D[c] = rng.normal(size=len(D))
    D["days_to_release"] = (X.resolved_at.reindex(D.i).to_numpy() - D.tau.to_numpy()) / np.timedelta64(1, "D")
    return D, X


def test_design_zeroes_a_missing_consensus():
    d = pd.DataFrame({"c_rel": [0.1, np.nan]})
    Z = stacks.design(d, {"dx_xg": np.array([0.8, 0.8]), "consensus": np.array([0.6, 0.6])})
    assert Z.shape == (2, 3) and Z[1, 1] == 0.0 and Z[1, 2] == 0.0 and Z[0, 2] == 1.0
    assert np.isclose(Z[0, 1], np.log(0.6 / 0.4))


def test_run_gives_out_of_fold_probabilities():
    D, X = with_blocks()
    T = stacks.run(D, X, QN, years=(2019, 2020), log=lambda m: None)
    assert set(T.fold) == {2019, 2020} and (X.loc[T.i, "year"].to_numpy() == T.fold.to_numpy()).all()
    assert T[["p_stack_x", "p_dx_xg", "p_consensus", "p_base"]].notna().all().all()
    assert ((T.p_stack_x > 0) & (T.p_stack_x < 1)).all()
    assert len(T) == D[D.i.isin(X.index[X.year.isin([2019, 2020])]) & D.point.notna()].shape[0]
