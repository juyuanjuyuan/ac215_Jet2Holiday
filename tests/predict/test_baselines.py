"""B1-B4: values, implied labels, and leakage (no baseline reads the claim's own or a later outcome)."""
import numpy as np
import pandas as pd

from src.predict import baselines, data


def _claims(resolved):
    claims, _ = data.build_claims(data.read_development(resolved))
    return claims


def test_always_fulfilled(resolved):
    c = _claims(resolved)
    b = baselines.always_fulfilled(c)
    assert (b["b1_p"] == 1.0).all() and (b["b1_label"] == 1).all()


def test_base_rate_uses_only_the_purged_training_set(resolved):
    c = _claims(resolved)
    b = baselines.base_rate(c)
    # 2018: training = claims issued and resolved before 2018-01-01 -> only a1 (resolved 2017-02); a2, b1 resolve in 2018-02
    y18 = c["year"] == 2018
    assert b.loc[y18, "b2_n_train"].eq(1).all() and b.loc[y18, "b2_p"].eq(1.0).all()
    # 2019: a1, a2, b1 (resolved 2017-02, 2018-02, 2018-02); a3 and b2 resolve in 2019 -> excluded
    y19 = c["year"] == 2019
    assert b.loc[y19, "b2_n_train"].eq(3).all()
    assert b.loc[~c["year"].isin(data.EVAL_YEARS), "b2_p"].isna().all()


def test_base_rate_ignores_outcomes_of_the_evaluated_and_later_claims(resolved):
    c = _claims(resolved)
    flipped = c.copy()
    later = flipped["resolved_at"] >= pd.Timestamp(2019, 1, 1)
    flipped.loc[later, "fulfilled"] = 1 - flipped.loc[later, "fulfilled"]
    a = baselines.base_rate(c)
    b = baselines.base_rate(flipped)
    y19 = c["year"] == 2019
    assert np.allclose(a.loc[y19, "b2_p"], b.loc[y19, "b2_p"])


def test_midpoint_and_its_implied_label(resolved):
    c = _claims(resolved)
    b = baselines.midpoint(c)
    assert np.allclose(b["b3_pred"], (c["guided_low"] + c["guided_high"]) / 2)
    assert (b["b3_label"] == 1).all()  # a midpoint always meets its own claim


def test_prior_surprise_uses_history_resolved_before_t0(resolved):
    c = _claims(resolved).set_index("proposition_id")
    b = baselines.prior_surprise(c.reset_index()).set_index(c.index)
    # a3 (t0 2018-03-01): history a1 (resolved 2017-02) and a2 (resolved 2018-02), both +5 % -> 105 * 1.05
    assert b.loc["a3", "b4_n_history"] == 2 and not b.loc["a3", "b4_fallback"]
    assert np.isclose(b.loc["a3", "b4_pred"], 105 * 1.05)
    # a2 (t0 2017-02-01): only a1, resolved exactly at t0 -> not strictly before -> no history -> midpoint
    assert b.loc["a2", "b4_n_history"] == 0 and b.loc["a2", "b4_fallback"]
    assert np.isclose(b.loc["a2", "b4_pred"], 105.0)
    # b3 growth (t0 2020-05-01): b1 (+2 pp), b2 (+1 pp) -> 4 + 1.5
    assert np.isclose(b.loc["b3", "b4_pred"], 4.0 + 1.5)


def test_prior_surprise_ignores_later_outcomes(resolved):
    c = _claims(resolved)
    changed = c.copy()
    later = changed["resolved_at"] > pd.Timestamp(2018, 3, 1)
    changed.loc[later, "realized"] = changed.loc[later, "realized"] * 10
    i = c.index[c["proposition_id"] == "a3"][0]
    assert np.isclose(baselines.prior_surprise(c).loc[i, "b4_pred"], baselines.prior_surprise(changed).loc[i, "b4_pred"])


def test_implied_label_follows_the_resolver_predicate(resolved):
    c = _claims(resolved).iloc[:1].copy()  # between 100 .. 110
    assert baselines.implied_label(c, pd.Series([99.0], index=c.index)).iloc[0] == 0
    assert baselines.implied_label(c, pd.Series([100.0], index=c.index)).iloc[0] == 1
    point = c.assign(op="=", guided_low=100.0, guided_high=100.0, tolerance=1.0)
    assert baselines.implied_label(point, pd.Series([99.0], index=c.index)).iloc[0] == 1
