"""M3-04.3 and M3-04.5 (src/predict/models.py LinearPrep, LinearQuantileModel, ACI; src/predict/variants.py). Offline, synthetic data."""
import numpy as np
import pandas as pd
import pytest

from src.predict import models, predictor, variants

TAUS = np.array(models.QUANTILES)


def test_linear_prep_imputes_flags_one_hot_without_the_first_level_and_standardises():
    tr = pd.DataFrame({"c": ["a", "b", "a", None], "n1": [1.0, np.nan, 3.0, 5.0], "n2": [1.0, 2.0, 3.0, 4.0]})
    prep = models.LinearPrep(["c"], ["n1", "n2"]).fit(tr)
    assert prep.flags == ["n1"] and prep.median["n1"] == 3.0 and prep.levels["c"] == ["NA", "a", "b"]
    # columns: n1 (median imputed), n2, missing flag of n1, c == "a", c == "b" ("NA", the first level, is dropped)
    assert prep._raw(tr).tolist() == [[1, 1, 0, 1, 0], [3, 2, 1, 0, 1], [3, 3, 0, 1, 0], [5, 4, 0, 0, 0]]
    Z = prep.transform(tr)
    assert Z.mean(axis=0) == pytest.approx(np.zeros(5), abs=1e-12) and Z.std(axis=0) == pytest.approx(np.ones(5))
    te = pd.DataFrame({"c": ["z"], "n1": [np.nan], "n2": [2.5]})                 # an unseen level is coded as the first level
    assert prep._raw(te).tolist() == [[3, 2.5, 1, 0, 0]]


def test_linear_quantile_model_recovers_linear_quantiles():
    rng = np.random.default_rng(3)
    n = 600
    X = pd.DataFrame({"quantity": "level", "x": rng.random(n)})
    y = 3 * X.x.to_numpy() + rng.uniform(-1, 1, n)                              # quantile tau of y | x: 3x + 2 tau - 1
    m = models.LinearQuantileModel(["quantity"], ["x"]).fit(X, y)
    q = m.predict(pd.DataFrame({"quantity": ["level"], "x": [0.5]}))[0]
    assert q == pytest.approx(1.5 + 2 * TAUS - 1, abs=0.15)
    assert np.array_equal(m.predict(X), models.LinearQuantileModel(["quantity"], ["x"]).fit(X, y).predict(X))  # deterministic


def test_shifts_at_the_nominal_levels_are_calibrates_shifts():
    rng = np.random.default_rng(5)
    q, y, g = rng.normal(size=(200, 19)), rng.normal(size=200), np.array(["level"] * 150 + ["yoy_pct"] * 50)
    res, cal = models.calibration_residuals(q, y, g), models.calibrate(q, y, g)
    for k in ("pooled", "level", "yoy_pct"):
        assert np.array_equal(models.shifts_at(res[k], TAUS), cal[k])
    assert models.calibration_residuals(q[:10], y[:10], g[:10])["pooled"] is None    # below MIN_CALIB, as in calibrate


def _aci_case():
    q_cal = np.zeros((40, 19))
    res = models.calibration_residuals(q_cal, np.linspace(-1, 1, 40), np.array(["level"] * 40))
    q = np.zeros((3, 19))
    # A: issued day 1, outcome public day 2, far above every quantile. B: issued day 3. C: issued day 2, the day A becomes public.
    t0, resolved, y = np.array([1, 3, 2]), np.array([2, 10, 10]), np.array([100.0, 0.0, 0.0])
    return q, np.array(["level"] * 3), [res] * 3, t0, resolved, y, res


def test_aci_step_zero_is_split_conformal_and_a_miss_moves_only_later_claims():
    q, g, res, t0, resolved, y, r = _aci_case()
    out0, src0, used0 = models.aci_calibrate(q, g, res, t0, resolved, y, 0.0)
    ref, ref_src = models.apply_calibration(q, g, models.calibrate(np.zeros((40, 19)), np.linspace(-1, 1, 40), np.array(["level"] * 40)))
    assert np.array_equal(out0, ref) and list(src0) == list(ref_src) == ["level"] * 3 and (used0 == TAUS).all()
    out, _, used = models.aci_calibrate(q, g, res, t0, resolved, y, 0.02)
    assert (used[0] == TAUS).all() and (used[2] == TAUS).all()                   # C: A's outcome is not public before C's t0
    assert used[1] == pytest.approx(TAUS + 0.02 * TAUS)                          # B: A was above every quantile
    assert np.array_equal(out[2], ref[2]) and (out[1] >= out[2]).all() and (out[1] > out[2]).any()
    assert np.array_equal(out[1], np.sort(models.shifts_at(r["level"], TAUS + 0.02 * TAUS)))


def test_the_paper_rule_keeps_levels_bounded_where_the_declared_rule_runs_away():
    q_cal = np.zeros((40, 19))
    res = models.calibration_residuals(q_cal, np.linspace(-1, 1, 40), np.array(["level"] * 40))
    n = 4
    t0, resolved = np.arange(n) * 2, np.arange(n) * 2 + 1          # each outcome is public before the next claim is issued
    args = (np.zeros((n, 19)), np.array(["level"] * n), [res] * n, t0, resolved, np.full(n, 100.0), 0.5)
    _, _, paper = models.aci_calibrate(*args, rule="paper")
    _, _, declared = models.aci_calibrate(*args, rule="declared")
    top = len(TAUS) - 1                                            # level 0.95
    assert paper[1, top] == pytest.approx(0.95 * 1.5)              # one miss: up by step * 0.95
    assert paper[3, top] < paper[1, top] <= 1 + 0.5               # at or above 1 the level stands for +inf, so it comes back down
    assert declared[3, top] > declared[1, top]                     # the declared rule keeps climbing
    with pytest.raises(ValueError):
        models.aci_calibrate(*args, rule="other")


def _claims(n=900, seed=0):
    rng = np.random.default_rng(seed)
    t0 = pd.Timestamp("2016-01-01") + pd.to_timedelta(rng.integers(0, 9 * 365, n), unit="D")
    X = pd.DataFrame({"quantity": rng.choice(["level", "yoy_pct"], n), "op": "between", "doc_type": rng.choice(["8-K", "10-Q"], n),
                      "target_is_fy": rng.random(n) < 0.5, "sic2": rng.choice(["35", "36", "73"], n), "conditionality": "unconditional",
                      "universe_source": "d25", "x1": rng.normal(size=n), "x2": np.where(rng.random(n) < 0.1, np.nan, rng.normal(size=n)),
                      "t0_date": t0, "resolved_at": t0 + pd.to_timedelta(rng.integers(40, 300, n), unit="D"),
                      "cik": rng.choice([f"c{i}" for i in range(30)], n), "company_group": "original_50"})
    X = X[X.resolved_at < pd.Timestamp("2025-01-01")].reset_index(drop=True)
    shock = np.where(X.t0_date.dt.year == 2020, 4.0, 1.0)                       # a regime shift in one test year
    X["target"] = 0.5 * X.x1 + rng.normal(0, 1, len(X)) * shock
    X["year"], X["threshold"], X["side"] = X.t0_date.dt.year, -0.5, "ge"
    X["fulfilled"] = (X.target >= X.threshold).astype(int)
    return X


def test_variants_reproduce_v0_and_aci_widens_after_a_shift(monkeypatch):
    monkeypatch.setattr(models, "CONFIG", {"num_leaves": 4, "learning_rate": 0.1, "n_estimators": 30, "min_child_samples": 20})
    X, nums = _claims(), ["x1", "x2"]
    parts = variants.fold_parts(X, nums)
    v0 = variants.stack(parts, "v0")
    assert variants.same_predictions(v0, predictor.rolling(X, nums))
    for rule in models.ACI_RULES:
        P0, used0 = variants.aci(X, parts, 0.0, rule)
        assert variants.same_predictions(P0, v0) and (used0 == TAUS).all()
    P, used = variants.aci(X, parts, 0.02)
    late20 = ((X.loc[P.index, "t0_date"] >= pd.Timestamp("2020-07-01")) & (X.loc[P.index, "year"] == 2020)).to_numpy()
    y = X.loc[P.index, "target"].to_numpy()
    cov = lambda D: ((y >= D["q0.10"].to_numpy()) & (y <= D["q0.90"].to_numpy()))[late20].mean()
    assert used[late20, models.I90].mean() > 0.9 and cov(P) > cov(v0)
    lin = variants.stack(parts, "linear")
    assert lin.index.equals(v0.index) and set(lin.calibration) <= {"level", "yoy_pct", "pooled"}
    assert (np.diff(lin[predictor.QCOLS].to_numpy(), axis=1) >= 0).all()
