"""Offline tests of the development checks A and B (src/predict/between.py) with stub classifiers: no TabPFN weights, no licensed
data, no network."""
import numpy as np
import pandas as pd

from src.predict import between, points, xguide

from tests.predict.test_points import QN, Stub, synthetic


class MeanStub(Stub):
    """Predicts a constant set by its context: the logistic of the mean of the first feature it was fitted on."""

    def fit(self, Z, y):
        super().fit(Z, y)
        self.rate = float(1 / (1 + np.exp(-np.nanmean(Z[:, 0]))))
        return self


def with_between(seed=0):
    """test_points' synthetic snapshots plus the 180, 60, 14 and 1-day snapshots, with the guidance block."""
    D, X = synthetic(seed=seed)
    rng = np.random.default_rng(seed + 2)
    extra = []
    for pt, days in (("180", 180), ("60", 60), ("14", 14), ("1", 1)):
        d = D[D.point == "30"].copy()
        d["point"], d["tau"] = pt, X.resolved_at.reindex(d.i).to_numpy() - pd.Timedelta(days=days)
        num = [c for c in d.columns if d[c].dtype == float and c not in ("c_rel",)]
        d[num] = rng.normal(size=(len(d), len(num)))
        extra.append(d)
    D = pd.concat([D] + extra, ignore_index=True)
    for c in xguide.XG:
        D[c] = rng.normal(size=len(D))
    return D, X


def test_rules_route_each_between_snapshot_to_its_point_model():
    D, X = with_between()
    y = 2019
    B, T = between.run_fold(D, X, QN, y, models=("tpfnt_dyn_xg",), factory=MeanStub, log=lambda m: None)
    nums = points.specs(QN)["tpfnt_dyn_xg"]
    train = X.index[X.resolved_at < pd.Timestamp(y - 1, 1, 1)]

    def const(P, fy):
        tr = D[(D.point == P) & D.i.isin(train)]
        tr = tr[tr.target_is_fy.astype(bool)] if fy else tr
        return 1 / (1 + np.exp(-tr[(nums[0] if fy else nums[1])[0]].mean()))
    for rule, route in between.RULES.items():
        for b, P in route.items():
            for fy in (True, False):
                s = B[(B.point == b) & (B.target_is_fy.astype(bool) == fy)]
                assert np.allclose(s[f"p_tpfnt_dyn_xg_{rule}"], const(P, fy))
    assert set(B.point) == set(between.BETWEEN) and (X.loc[B.i, "year"] == y).all()
    assert np.allclose(T.p_tpfnt_dyn_xg_none[T.target_is_fy.astype(bool)], const("t0", True))
    assert (T.n_calib_tpfnt_dyn_xg == X[(X.resolved_at >= pd.Timestamp(y - 1, 1, 1)) & (X.resolved_at < pd.Timestamp(y, 1, 1))].shape[0]).all()


def test_calibrators():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.05, 0.95, 4000)
    y = (rng.random(4000) < p).astype(int)
    q = np.array([0.1, 0.5, 0.9])
    assert np.allclose(between.calibrate(p, y, q, "platt"), q, atol=0.05)            # calibrated input: about the identity
    skew = np.clip(p + 0.15, 0, 1)                                                     # over-confident in fulfilment
    assert between.calibrate(skew, y, np.array([0.65]), "platt")[0] < 0.6
    iso = between.calibrate(p, y, np.array([0.0, 1.0]), "isotonic")
    assert iso.min() >= between.ISO_RANGE[0] and iso.max() <= between.ISO_RANGE[1]
    assert np.array_equal(between.calibrate(p, y, q, "none"), q)


def test_a_small_kind_uses_the_pooled_calibration():
    rng = np.random.default_rng(1)
    pc, yc = rng.uniform(0.2, 0.9, 200), (rng.random(200) < 0.6).astype(int)
    fyc = np.zeros(200, dtype=bool)
    fyc[:10] = True                                                                     # 10 full-year calibration claims < 30
    pt, fyt = np.array([0.7, 0.7]), np.array([True, False])
    got = between.calibrate_by_kind(pc, yc, fyc, pt, fyt, "platt")
    assert np.isclose(got[0], between.calibrate(pc, yc, pt[:1], "platt")[0])          # pooled fit
    assert np.isclose(got[1], between.calibrate(pc[~fyc], yc[~fyc], pt[1:], "platt")[0])


def test_release_error_uses_only_releases_public_at_t0():
    X = pd.DataFrame({"cik": ["1"] * 6, "target_is_fy": [False] * 6,
                      "t0_date": pd.to_datetime(["2020-01-05", "2020-04-05", "2020-07-05", "2020-10-05", "2021-01-05", "2021-01-06"])})
    pe = pd.to_datetime(["2019-12-31", "2020-03-31", "2020-06-30", "2020-09-30", "2020-12-31", "2020-12-31"])
    rel = pe + pd.to_timedelta([30, 40, 30, 40, 35, 35], unit="D")
    cal = pd.DataFrame({"period_end": pe, "release": rel}, index=X.index)
    r = between.release_error(X, cal)
    # claim 1 (t0 2020-04-05) sees the release of 2020-01-30 (lag 30): estimate 2020-04-30, actual 2020-05-10 -> 10 days
    assert r["claims"] == 6 and r["with_history"] == 5 and r["single_quarter"]["n"] == 5
    assert r["all"]["within_14_days"] == 1.0 and r["full_year"]["n"] == 0


def test_metrics_choose_by_the_fixed_rules():
    rng = np.random.default_rng(3)
    n = 300
    y = rng.random(n) < 0.75
    base = {"i": np.arange(n), "cik": [f"{k % 20}" for k in range(n)], "fulfilled": y, "b0": 0.75, "fold": 2019 + np.arange(n) % 6}
    B = pd.concat([pd.DataFrame({**base, "point": b}) for b in between.BETWEEN], ignore_index=True)
    yy = B.fulfilled.astype(float).to_numpy()
    for m in between.MODELS:
        B[f"p_{m}_R1"] = np.clip(0.75 + 0.5 * (yy - 0.75), 0.01, 0.99)
        B[f"p_{m}_R2"] = np.clip(0.75 + 0.2 * (yy - 0.75), 0.01, 0.99)                 # less sharp: higher Brier
    true = rng.uniform(0.5, 0.95, n)                                                    # t0: outcomes drawn from these
    T = pd.DataFrame({**base, "fulfilled": rng.random(n) < true})
    for m in between.MODELS:
        T[f"p_{m}_none"] = np.clip(true + 0.08, 0, 0.99)                                # biased up
        T[f"p_{m}_platt"] = true                                                        # calibrated
        T[f"p_{m}_isotonic"] = np.clip(true - 0.3, 0.01, 1)                             # worse Brier: not eligible
    M = between.metrics(B, T, n_boot=20)
    assert M["rule"] == "R1"
    assert all(M["t0"]["models"][m]["choice"] == "platt" for m in between.MODELS)
    assert M["between"]["60"]["n_claims"] == n and "tpfnt_dyn_xg/R1-R2" in M["between"]["60"]["models"]
