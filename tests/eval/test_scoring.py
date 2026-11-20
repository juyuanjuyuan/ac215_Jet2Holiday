"""src/eval/scoring.py (M4-02.6/.7): the held-out metrics are the development metrics of src/predict/predictor.py (same pinball, ECE,
reliability table and company-clustered interval), plus the Murphy decomposition, weighted cells and the sparse-cell rule of protocol
section 6. Offline, hand-checked arrays only."""
import numpy as np
import pandas as pd
import pytest

from src.eval import scoring
from src.predict import models, predictor


def _frame(n=60, seed=0, companies=12):
    rng = np.random.default_rng(seed)
    y = rng.normal(0, 3, n)
    q = np.sort(rng.normal(0, 3, (n, len(models.QUANTILES))), axis=1)
    p = rng.uniform(0.025, 0.975, n)
    f = (rng.random(n) < 0.8).astype(float)
    d = pd.DataFrame({"cik": [f"c{i % companies:02d}" for i in range(n)], "quantity": np.where(np.arange(n) % 3, "level", "yoy_pct"),
                      "year": np.where(np.arange(n) % 4, 2025, 2026),
                      "company_group": np.where(np.arange(n) % companies < companies // 2, "original_50", "added_300"),
                      "w": np.where(np.arange(n) % companies < companies // 2, 1.0, 4.0), "f": f, "withdrawn": False, "value_ok": True})
    for k, v in scoring.quantile_losses(q, y).items():
        d[f"m.{k}"] = v
    d["m.p"] = p
    d["b2.p"] = 0.8
    for k, v in scoring.point_losses(np.zeros(n), y).items():
        d[f"b3.{k}"] = v
    return d, q, y


def test_quantile_losses_by_hand_and_a_row_without_prediction():
    taus = np.array(models.QUANTILES)
    q = np.vstack([taus * 10 - 5, np.full(len(taus), np.nan)])          # q_tau = 10 tau - 5: median 0, q10 -4, q90 4
    out = scoring.quantile_losses(q, np.array([1.0, 1.0]))
    assert out["ae"][0] == pytest.approx(1.0) and out["se"][0] == pytest.approx(1.0)
    assert out["cov"][0] == 1.0 and out["width"][0] == pytest.approx(8.0)
    assert out["pinball"][0] == pytest.approx(models.pinball(q[:1], np.array([1.0]))[0])
    assert all(np.isnan(v[1]) for v in out.values())                    # no prediction -> NaN, left out of every metric


def test_murphy_terms_add_up_when_p_is_constant_within_bins():
    p = np.repeat([0.05, 0.35, 0.65, 0.95], 25)
    f = np.r_[np.zeros(23), np.ones(2), np.zeros(10), np.ones(15), np.zeros(5), np.ones(20), np.ones(25)]
    s = scoring.probability_stats(p, f)
    assert s["brier"] == pytest.approx(np.mean((p - f) ** 2))
    assert s["within_bin"] == pytest.approx(0.0, abs=1e-12)
    assert s["brier"] == pytest.approx(s["reliability"] - s["resolution"] + s["uncertainty"])
    assert s["uncertainty"] == pytest.approx(f.mean() * (1 - f.mean()))


def test_ece_and_reliability_table_equal_the_development_code():
    rng = np.random.default_rng(3)
    p, f = rng.uniform(0, 1, 400), (rng.random(400) < 0.7).astype(float)
    ece, rows = predictor.reliability(p, f)
    assert round(scoring.probability_stats(p, f)["ece"], 4) == ece
    assert scoring.reliability_table(p, f) == rows


def test_integer_weights_equal_repeated_rows():
    rng = np.random.default_rng(5)
    p, f, w = rng.uniform(0, 1, 50), (rng.random(50) < 0.6).astype(float), rng.integers(1, 4, 50).astype(float)
    rep = np.repeat(np.arange(50), w.astype(int))
    a, b = scoring.probability_stats(p, f, w), scoring.probability_stats(p[rep], f[rep])
    assert a == pytest.approx(b)


def test_an_unweighted_mean_gets_exactly_the_development_interval():
    d, q, y = _frame()
    out = scoring.cell(d, n_boot=300)
    dev = predictor.cluster_ci(d.assign(x=d["m.ae"]), "x", 300, scoring.SEED)
    assert out["m.mae"] == dev
    assert out["m.pinball"][0] == round(float(models.pinball(q, y).mean()), 4)
    assert out["m.rmse"][0] == round(float(np.sqrt(d["m.se"].mean())), 4)


def test_paired_difference_is_the_mean_of_per_claim_differences_with_its_interval():
    d, _, _ = _frame()
    out = scoring.cell(d, pairs=[("m", "b3", "mae"), ("m", "b2", "brier")], n_boot=200)
    assert out["m-b3.mae"][0] == round(float((d["m.ae"] - d["b3.ae"]).mean()), 4)
    assert out["m-b2.brier"][0] == round(float(((d["m.p"] - d.f) ** 2 - (0.8 - d.f) ** 2).mean()), 4)
    lo, hi = out["m-b3.mae"][1:]
    assert lo <= out["m-b3.mae"][0] <= hi


def test_sparse_cells_show_counts_only():
    d, _, _ = _frame(n=40)
    small = scoring.cell(d.iloc[:29], n_boot=10)
    assert small["sparse"] and small["n"] == 29 and "m.brier" not in small and "m.mae" not in small
    d.loc[d.index[:15], "value_ok"] = False                          # 25 claims in the value metrics, 40 in the probability metrics
    mixed = scoring.cell(d, n_boot=10)
    assert mixed["value_sparse"] and mixed["n_value"] == 25 and "m.mae" not in mixed and "m.brier" in mixed


def test_value_metrics_use_value_rows_only_and_probability_metrics_use_all():
    d, _, _ = _frame()
    d.loc[d.index[:10], "value_ok"] = False                          # e.g. withdrawn claims under D-2's default
    out = scoring.cell(d, n_boot=10)
    assert out["m.mae"][0] == round(float(d["m.ae"].iloc[10:].mean()), 4)
    assert out["m.brier"][0] == round(float(((d["m.p"] - d.f) ** 2).mean()), 4)


def test_breakdowns_and_the_weighted_company_group_column():
    d, _, _ = _frame(n=120)
    ev = scoring.evaluate(d, n_boot=20)
    g = ev["by_company_group"]
    assert g["all_350_unweighted"] == ev["pooled"]
    added = d[d.company_group == "added_300"]
    assert g["added_300_weighted"]["weighted"] and g["added_300_weighted"]["n"] == len(added)
    assert g["added_300_weighted"]["m.mae"][0] == round(float(added["m.ae"].mean()), 4)       # equal weights inside the 300 here
    assert set(ev["by_quantity"]) == {"level", "yoy_pct"} and set(ev["by_year"]) == {2025, 2026}
    assert ev["reliability"]["m"] == scoring.reliability_table(d["m.p"], d.f)
    assert ev["settings"]["bootstrap_draws"] == 20 and ev["other_company_group_claims"] == 0


def test_weights_change_a_weighted_cell():
    d, _, _ = _frame(n=60)
    d.loc[d.index[:30], "w"] = 10.0
    out = scoring.cell(d, weighted=True, n_boot=10)
    w = d.w.to_numpy()
    assert out["m.mae"][0] == round(float((w * d["m.ae"]).sum() / w.sum()), 4)


def test_company_draws_are_reproducible_and_keep_companies_whole():
    cik = pd.Series(["b", "a", "b", "c", "a"])
    C1, C2 = scoring.company_draws(cik, 5, 7), scoring.company_draws(cik, 5, 7)
    assert (C1 == C2).all() and C1.shape == (5, 5)
    assert (C1[:, 0] == C1[:, 2]).all() and (C1[:, 1] == C1[:, 4]).all()     # rows of one company share its multiplicity
