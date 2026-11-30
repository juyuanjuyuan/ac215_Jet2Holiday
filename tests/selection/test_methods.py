"""M4-03.5: the three paths on synthetic data whose truth is known."""
import math

import numpy as np
import pandas as pd
import pytest

from src.selection import bounds, ipw, ladder


def _counts(df):
    return len(df), int(df["R"].sum()), float(df["Y"].sum(skipna=True))


# ---- IPW --------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("learner", ipw.LEARNERS)
def test_ipw_recovers_the_truth_under_missing_at_random(mar, learner):
    df, truth = mar
    naive = df["Y"].mean()
    assert naive - truth > 0.04                     # the scored claims overstate the rate: the selection is real
    pi = ipw.propensity(df, learner)
    est = ipw.hajek(df["R"].to_numpy(), df["Y"].to_numpy(), pi)
    assert abs(est - truth) < 0.02                  # and IPW removes it when R depends on X only
    assert abs(est - truth) < abs(naive - truth) / 3


def test_ipw_misses_visibly_when_missingness_depends_on_the_outcome(mnar):
    df, truth = mnar
    pi = ipw.propensity(df, "logistic")
    est = ipw.hajek(df["R"].to_numpy(), df["Y"].to_numpy(), pi)
    assert est - truth > 0.05                       # no X explains the selection, so IPW stays biased


def test_company_bootstrap_interval_covers_the_ipw_estimate_and_the_truth(mar):
    df, truth = mar
    pi = ipw.propensity(df, "logistic")
    est = ipw.hajek(df["R"].to_numpy(), df["Y"].to_numpy(), pi)
    lo, hi = ipw.company_bootstrap(df, pi, reps=120)
    assert lo < est < hi and lo < truth < hi and hi - lo < 0.1


def test_estimates_table_and_overlap_diagnostics(mar):
    df, _ = mar
    tab, diag, pis = ipw.estimates(df, reps=40)
    assert set(tab["learner"]) == set(ipw.LEARNERS) and len(tab) == 2
    assert {"ipw_clip_0.01", "ipw_clip_0.05", "ipw_low", "ipw_high"} <= set(tab.columns)
    d = diag["logistic"]["revenue"]
    assert 0 < d["effective_n"] <= df["R"].sum() and 0 < d["max_weight_share"] < 0.05
    assert len(pis["logistic"]) == len(df) and np.isfinite(pis["boosting"]).all()


def test_hajek_clips_small_propensities():
    r, y, pi = np.array([1, 1, 0]), np.array([1.0, 0.0, np.nan]), np.array([1e-6, 0.5, 0.5])
    assert ipw.hajek(r, y, pi, clip=0.01) == pytest.approx((1 / 0.01) / (1 / 0.01 + 1 / 0.5))
    assert math.isnan(ipw.hajek(np.zeros(2), np.full(2, np.nan), np.full(2, 0.5)))


def test_unknown_learner_is_refused(mar):
    with pytest.raises(ValueError):
        ipw.propensity(mar[0], "forest")


# ---- bounds -----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fixture", ["mar", "mnar"])
def test_worst_case_bounds_contain_the_truth_whatever_the_mechanism(request, fixture):
    df, truth = request.getfixturevalue(fixture)
    lo, hi = bounds.manski(*_counts(df))
    assert lo <= truth <= hi


def test_monotone_bounds_hold_when_their_assumption_does(mar):
    df, truth = mar                                 # here missing claims are less often true (lower tiers), as assumed
    lo, hi = bounds.monotone(*_counts(df))
    assert lo <= truth <= hi


def test_bounds_by_hand():
    assert bounds.manski(100, 20, 18) == (0.18, 0.98)
    assert bounds.monotone(100, 20, 18) == (0.18, 0.9)
    assert all(math.isnan(v) for v in bounds.manski(0, 0, 0) + bounds.monotone(10, 0, 0))


def test_gamma_sensitivity():
    assert bounds.rate_under_gamma(100, 20, 18, 1.0) == pytest.approx(0.9)          # Gamma = 1: missing at random
    rates = [bounds.rate_under_gamma(100, 20, 18, g) for g in (1, 2, 5, 50)]
    assert rates == sorted(rates, reverse=True)
    g = bounds.gamma_for(100, 20, 18, 0.5)
    assert bounds.rate_under_gamma(100, 20, 18, g) == pytest.approx(0.5, abs=1e-6)
    assert math.isnan(bounds.gamma_for(100, 20, 5, 0.5))                             # already below
    assert math.isinf(bounds.gamma_for(100, 99, 99, 0.5))                            # one missing claim cannot move it
    assert bounds.rate_under_gamma(10, 5, 5, 3.0) == 1.0                             # a rate of 1 has no odds to shrink


def test_bounds_table(mar):
    t = bounds.table(mar[0])
    assert t.loc[0, "manski_low"] <= t.loc[0, "gamma_5"] <= t.loc[0, "gamma_1"] <= t.loc[0, "manski_high"]


# ---- ladder -----------------------------------------------------------------------------------------------------------------------
def test_wilson_matches_a_known_value():
    lo, hi = ladder.wilson(15, 17)
    assert (round(lo, 3), round(hi, 3)) == (0.657, 0.967)
    assert all(math.isnan(v) for v in ladder.wilson(0, 0))


def test_trend_has_the_sign_of_the_gradient(mar):
    df, _ = mar
    assert ladder.trend_test(df)["z"] > 3            # more specific tiers come true more often in the synthetic truth
    flipped = df.assign(tier=4 - df["tier"])
    assert ladder.trend_test(flipped)["z"] < -3
    assert math.isnan(ladder.trend_test(df[df["tier"] == 1])["z"])


def test_isotonic_pools_violators():
    assert ladder.isotonic([0.8, 0.7, 0.9], [10, 10, 10]) == pytest.approx([0.75, 0.75, 0.9])
    assert ladder.isotonic([0.5, 0.6], [1, 1]) == [0.5, 0.6]


def test_ladder_extrapolation_recovers_the_truth_when_selection_is_by_tier_only():
    rng = np.random.default_rng(3)
    n = 20000
    tier = rng.choice([1, 2, 3], size=n)
    y = rng.random(n) < np.array([0.0, 0.55, 0.7, 0.9])[tier]
    r = rng.random(n) < np.array([0.0, 0.05, 0.2, 0.6])[tier]
    df = pd.DataFrame({"tier": tier, "R": r.astype(int), "Y": np.where(r, y.astype(float), np.nan)})
    ex = ladder.extrapolate(df)
    assert abs(ex["rate"] - y.mean()) < 0.02 and ex["rows_not_covered"] == 0
    assert df["Y"].mean() - y.mean() > 0.08
    t = ladder.by_tier(df)
    assert list(t["tier"]) == [1, 2, 3] and (t["low"] <= t["rate"]).all() and (t["rate"] <= t["high"]).all()


def test_ladder_reports_tiers_it_cannot_extrapolate():
    df = pd.DataFrame({"tier": [1, 1, 3, 3], "R": [0, 0, 1, 1], "Y": [np.nan, np.nan, 1.0, 0.0]})
    ex = ladder.extrapolate(df)
    assert ex["rows_not_covered"] == 2 and ex["rate"] == 0.5
    assert math.isnan(ladder.extrapolate(df.assign(R=0, Y=np.nan))["rate"])
