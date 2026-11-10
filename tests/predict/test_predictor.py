"""M3-04 v0 (src/predict/dataset.py, features.py, models.py, predictor.py). Offline: a synthetic label store and records in a temp dir."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.predict import baselines, dataset, features, models, predictor
from src.resolve import split

from .conftest import SCHEMA, row

D = dt.date
LABEL_SCHEMA = SCHEMA.append(pa.field("unit", pa.string())).append(pa.field("label_run_id", pa.string())) \
    .append(pa.field("company_group", pa.string())).append(pa.field("inclusion_prob", pa.float64())) \
    .append(pa.field("metric_family", pa.string()))


def lrow(*a, **k):
    return {**row(*a, **k), "unit": "usd", "label_run_id": "labels_fixture_r1", "company_group": "original_50", "inclusion_prob": 1.0,
            "metric_family": "revenue"}


def rec(pid, op="between", lo=100.0, hi=110.0, v=None, direction="increase", sent="s1"):
    return {"proposition_id": pid, "direction": direction, "conditionality": "unconditional", "source": {"sent_id": sent},
            "magnitude": {"op": op, "low": lo, "high": hi, "value": v}}


def label_store(tmp_path):
    rows = [
        lrow("d1", "c1", "a1", D(2019, 2, 1), "FY2019", "fulfilled", 108.0, D(2020, 1, 20)),
        lrow("d1b", "c1", "a2", D(2019, 5, 1), "FY2019", "fulfilled", 108.0, D(2020, 1, 20)),           # restated: same claim as d1
        lrow("d2", "c1", "a3", D(2020, 2, 1), "FY2020", "not_fulfilled", 95.0, D(2021, 2, 1)),
        lrow("d3", "c2", "a4", D(2020, 3, 1), "FY2020", "fulfilled", 3.0, D(2021, 2, 10), quantity="yoy_pct", op="<=", lo=-5.0, hi=-5.0),
        # live: open claims issued from 2025 (the second is a restatement of the first; the third has a swapped op)
        lrow("l1", "c1", "a5", D(2025, 8, 1), "FY2026", "indeterminate", reason="not_yet_reported"),
        lrow("l1b", "c1", "a6", D(2025, 11, 1), "FY2026", "indeterminate", reason="not_yet_reported"),
        lrow("l2", "c2", "a7", D(2026, 2, 1), "FY2026", "indeterminate", reason="not_yet_reported", quantity="yoy_pct", op="<=", lo=-5.0, hi=-5.0),
        # an open point claim: resolver v0 leaves its tolerance empty until it resolves the claim
        lrow("l3", "c2", "a10", D(2026, 1, 15), "Q1FY2026", "indeterminate", reason="not_yet_reported", op="=", lo=200.0, hi=200.0, tol=None),
        # purged: issued before 2025, outcome public from 2025 (scored) or not yet (open); counted, never a claim
        lrow("p1", "c2", "a11", D(2024, 6, 1), "FY2024", "fulfilled", 108.0, D(2025, 2, 1)),
        lrow("p2", "c3", "a12", D(2024, 9, 1), "FY2025", "indeterminate", reason="not_yet_reported"),
        # held-out rows (resolved claims issued from 2025): sentinel values that must never be read
        lrow("h1", "c1", "a8", D(2025, 2, 1), "FY2025", "fulfilled", 1e12, D(2026, 2, 1)),
        lrow("h2", "c3", "a9", D(2025, 3, 1), "FY2025", "not_fulfilled", -1e9, D(2025, 9, 1)),
    ]
    p = tmp_path / "labels.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=LABEL_SCHEMA), p)
    recs = [rec("d1"), rec("d1b"), rec("d2"), rec("d3", op="<=", lo=None, hi=None, v=5.0, direction="decrease"), rec("l1"), rec("l1b"),
            rec("l2", op="<=", lo=None, hi=None, v=5.0, direction="decrease"), rec("l3", op="=", lo=None, hi=None, v=200.0),
            rec("h1"), rec("h2")]
    jp = tmp_path / "records.jsonl"
    jp.write_text("\n".join(json.dumps(r) for r in recs))
    return str(p), [str(jp)]


def test_only_the_development_purged_and_live_splits_are_requested(tmp_path, monkeypatch):
    path, recs = label_store(tmp_path)
    asked = []
    real = split.read_split
    monkeypatch.setattr(split, "read_split", lambda p, which, **k: asked.append(which) or real(p, which, **k))
    dev, _, _, drows = dataset.development_claims(path, recs)
    live, _, _, lrows = dataset.live_claims(path, recs)
    assert asked == ["development", "purged", "live"]                           # never "heldout"
    seen = set(drows.proposition_id) | set(lrows.proposition_id) | set(dev.proposition_id) | set(live.proposition_id)
    assert not seen & {"h1", "h2", "p1", "p2"}
    with pytest.raises(ValueError):
        dataset._read(path, "heldout")


def test_purged_rows_are_counted_not_reported_as_zero(tmp_path):
    _, counts, _, _ = dataset.development_claims(*label_store(tmp_path))
    assert counts["purged_rows"] == 1 and counts["purged_rows_not_scored"] == 1 and counts["purged_by"] == "read_split"


def test_development_claims_one_per_claim_with_target_threshold_and_signed_op(tmp_path):
    dev, counts, _, _ = dataset.development_claims(*label_store(tmp_path))
    c = dev.set_index("proposition_id")
    assert list(c.index) == ["d1", "d2", "d3"]                                    # d1b is the same claim restated
    assert c.loc["d1", "target"] == pytest.approx(100 * (108 / 105 - 1))
    assert c.loc["d3", "op_effective"] == ">=" and c.loc["d3", "side"] == "ge" and counts["op_swapped_by_sign"] == 1


def test_live_claims_are_open_claims_one_per_claim_and_every_mention_maps_to_its_claim(tmp_path):
    live, counts, _, lrows = dataset.live_claims(*label_store(tmp_path))
    assert list(live.proposition_id) == ["l1", "l3", "l2"] and counts["rows_read"] == 4
    c = live.set_index("proposition_id")
    assert c.loc["l2", "side"] == "ge"                                            # "a decline of at most 5%": >= -5 applied
    assert counts["tolerance_from_rule"] == 1 and c.loc["l3", "tolerance"] == pytest.approx(2.0)   # 1% of a $200 point claim
    assert c.loc["l3", "threshold"] == pytest.approx(-1.0) and c.loc["l3", "side"] == "ge"
    m = dataset.mentions(lrows, live).set_index("claim_id").first_issue_id.to_dict()
    assert m == {"l1": "l1", "l1b": "l1", "l2": "l2", "l3": "l3"}


def test_track_features_of_live_claims_use_development_outcomes_only(tmp_path):
    dev, _, _, _ = dataset.development_claims(*label_store(tmp_path))
    live, _, _, _ = dataset.live_claims(*label_store(tmp_path))
    t = features.track(live, history=dev).set_index(live.proposition_id)
    assert t.loc["l1", "track_n"] == 2 and t.loc["l1", "track_hit_rate"] == 0.5   # d1 and d2 of company c1
    leaked = dev.assign(resolved_at=dev.resolved_at.where(dev.proposition_id != "d1", pd.Timestamp(2025, 3, 1)))
    with pytest.raises(AssertionError, match="2025-01-01"):
        features.track(live, history=leaked)


def test_live_rows_must_be_open_and_feature_dates_must_not_follow_t0(tmp_path):
    live, _, _, _ = dataset.live_claims(*label_store(tmp_path))
    dataset.assert_point_in_time(live.assign(known_x=live.t0_date), ["known_x"], live=True)
    with pytest.raises(AssertionError, match="known_x"):
        dataset.assert_point_in_time(live.assign(known_x=live.t0_date + pd.Timedelta(days=1)), ["known_x"], live=True)
    with pytest.raises(AssertionError, match="open claim"):
        dataset.assert_point_in_time(live.assign(reason="out_of_scope_metric"), [], live=True)
    with pytest.raises(AssertionError, match="held-out"):
        dataset.assert_point_in_time(live, [])                                    # live rows are not development rows


def test_values_come_back_on_the_claims_own_scale():
    assert dataset.value_from_surprise("level", 2.0, 100.0) == pytest.approx(102.0)
    assert dataset.value_from_surprise("yoy_pct", 1.5, 6.0) == pytest.approx(7.5)
    for q, v, m in (("level", 108.0, 105.0), ("yoy_pct", 3.0, -5.0)):
        assert dataset.value_from_surprise(q, dataset.surprise_units(q, v, m), m) == pytest.approx(v)


def test_a_saved_model_predicts_exactly_what_the_fitted_model_predicts(tmp_path):
    rng = np.random.default_rng(1)
    n = 300
    X = pd.DataFrame({"quantity": rng.choice(["level", "yoy_pct"], n), "op": "between", "x1": rng.normal(size=n),
                      "x2": np.where(rng.random(n) < 0.1, np.nan, rng.normal(size=n))})
    y = X.x1 * 2 + rng.normal(size=n)
    m = models.QuantileModel(["quantity", "op"], ["x1", "x2"], {"num_leaves": 4, "n_estimators": 20, "min_child_samples": 10}).fit(X, y)
    m.save(tmp_path / "model")
    assert np.array_equal(models.QuantileModel.load(tmp_path / "model").predict(X), m.predict(X))


def test_conformal_shift_reaches_its_coverage_and_falls_back_when_support_is_small():
    rng = np.random.default_rng(0)
    y = rng.normal(0, 2, 2000)
    q = np.tile(np.array(models.QUANTILES) - 0.5, (2000, 1))                    # an overconfident raw model
    cal = models.calibrate(q[:1000], y[:1000], np.array(["level"] * 1000))
    qs, src = models.apply_calibration(q[1000:], np.array(["level"] * 1000), cal)
    cov = ((y[1000:] >= qs[:, models.I10]) & (y[1000:] <= qs[:, models.I90])).mean()
    assert 0.75 <= cov <= 0.85 and (np.diff(qs, axis=1) >= 0).all() and set(src) == {"level"}
    small = models.calibrate(q[:10], y[:10], np.array(["level"] * 10))
    out, src = models.apply_calibration(q[:1], np.array(["level"]), small)
    assert list(src) == ["insufficient_support"] and np.isnan(out).all()
    assert models.calibration_from_json(models.calibration_to_json(cal))["level"] == pytest.approx(cal["level"])


def _table():
    pred = pd.DataFrame({"first_issue_id": ["l1", "d1"], "cik": ["c1", "c1"], "split": ["live", "development"],
                         "as_of": ["2025-08-01", "2019-02-01"], "metric_family": "revenue", "quantity": "level", "unit": "usd",
                         "guided_low": 100.0, "guided_high": 110.0, "side": "ge", "value_q10": [99.0, 98.0], "value_q50": [105.0, 104.0],
                         "value_q90": [111.0, 110.0], "interval_level": 0.8, "p_fulfilled": [0.8, 0.7], "calibration": "level",
                         "model_source": ["final", "fold_2019"], "model_version": "m3-04-v0:test", "label_run_id": "labels_fixture_r1"})
    ments = pd.DataFrame({"claim_id": ["l1", "l1b", "d1", "d1b"], "first_issue_id": ["l1", "l1", "d1", "d1"]})
    return predictor.expand(pred, ments)


def test_every_mention_gets_its_claims_prediction_and_the_table_checks_pass():
    T = _table()
    assert list(T.columns) == predictor.PRED_COLUMNS and len(T) == 4
    assert T.set_index("claim_id").loc["l1b", "value_q50"] == 105.0 and T.set_index("claim_id").loc["l1b", "as_of"] == "2025-08-01"
    predictor.check_table(T)


@pytest.mark.parametrize("bad", [
    lambda T: T.assign(value_q10=T.value_q90 + 1),                                # quantiles out of order
    lambda T: T.assign(p_fulfilled=0.99),                                          # outside [0.025, 0.975]
    lambda T: T.assign(split="heldout"),                                           # a held-out row
    lambda T: pd.concat([T, T.iloc[:1]]),                                          # a duplicated claim_id
])
def test_the_table_checks_catch_a_bad_table(bad):
    with pytest.raises(AssertionError):
        predictor.check_table(bad(_table()))


def test_the_base_variant_reads_no_macro_file(tmp_path, monkeypatch):
    calls = []
    for name in ("claim", "wording", "company", "track", "macro"):
        monkeypatch.setattr(features, name, (lambda n: lambda c, *a, **k: calls.append(n) or pd.DataFrame(index=c.index))(name))
    monkeypatch.setattr(features.pd, "read_parquet", lambda p: pd.DataFrame())
    c = pd.DataFrame({"x": [1]})
    features.build(c, {}, str(tmp_path), None)
    assert calls == ["claim", "wording", "company", "track"]
    features.build(c, {}, str(tmp_path), "macro_dir")
    assert calls[-1] == "macro"
    assert features.VARIANTS["base"] == features.BASE_NUMS and features.VARIANTS["base+macro"] == features.BASE_NUMS + features.MACRO_NUMS


def test_a_claim_without_a_prediction_gets_no_row():
    X = pd.DataFrame({"proposition_id": ["a", "b"], "cik": "c1", "split": "live", "t0_date": pd.to_datetime(["2025-03-01"] * 2),
                      "metric_family": "revenue", "quantity": "level", "unit": "usd", "guided_low": 100.0, "guided_high": 110.0,
                      "side": "ge", "midpoint": 105.0, "label_run_id": "labels_fixture_r1"})
    P = pd.DataFrame({c: [0.0, np.nan] for c in predictor.QCOLS} | {"calibration": ["level", "insufficient_support"], "p_fulfilled": [0.6, np.nan]})
    out = predictor.claim_predictions(X, P, pd.Series("final", index=P.index), "m3-04-v0:test")
    assert list(out.first_issue_id) == ["a"] and out.value_q50.iloc[0] == pytest.approx(105.0)


# ---- M3-04.6: RMSE, reliability, ECE and B4 in the development metrics ----

def test_reliability_table_and_ece_by_hand():
    p, f = np.array([0.05, 0.15, 0.15, 0.95, 1.0]), np.array([0, 1, 0, 1, 1])
    ece, rows = predictor.reliability(p, f)
    assert [r["bin"] for r in rows] == [[0.0, 0.1], [0.1, 0.2], [0.9, 1.0]]   # empty bins are left out; 1.0 is in the last bin
    assert [r["n"] for r in rows] == [1, 2, 2] and rows[1]["share_fulfilled"] == 0.5 and rows[2]["mean_p"] == 0.975
    assert ece == pytest.approx(1 / 5 * 0.05 + 2 / 5 * 0.35 + 2 / 5 * 0.025)   # 0.16
    assert predictor.reliability(np.ones(4), np.array([1, 1, 1, 0]))[0] == pytest.approx(0.25)   # B1: 1 - share fulfilled


def _b4_claims() -> pd.DataFrame:
    """Two companies, level and growth claims; targets 10, -5, 4, 2 (level, percent) and 3, -1, 0 (growth, points)."""
    rows = [("A", "level", "2018-01-10", "2018-05-01", 100.0, 110.0), ("A", "level", "2018-02-10", "2018-08-01", 200.0, 190.0),
            ("A", "level", "2018-06-01", "2019-03-01", 100.0, 104.0), ("A", "level", "2019-01-15", "2019-09-01", 50.0, 51.0),
            ("A", "yoy_pct", "2018-01-10", "2018-04-01", 5.0, 8.0), ("A", "yoy_pct", "2018-02-01", "2018-05-01", 6.0, 5.0),
            ("A", "yoy_pct", "2018-07-01", "2019-01-01", 7.0, 7.0), ("B", "level", "2019-01-15", "2019-06-01", 80.0, 88.0)]
    X = pd.DataFrame(rows, columns=["cik", "quantity", "t0_date", "resolved_at", "midpoint", "realized"])
    X["t0_date"], X["resolved_at"] = pd.to_datetime(X.t0_date), pd.to_datetime(X.resolved_at)
    X["target"] = [dataset.surprise_units(q, r, m) for q, r, m in zip(X.quantity, X.realized, X.midpoint)]
    X["op"], X["guided_low"], X["guided_high"], X["tolerance"] = "between", X.midpoint * 0.98, X.midpoint * 1.02, 0.0
    return X


def test_b4_is_the_mean_past_target_and_equals_m2_09s_prior_surprise():
    X = _b4_claims()
    pred, fallback = predictor.b4_target(X)
    # A level 2019-01-15: claims resolved before t0 are the first two (10, -5); A growth 2018-07-01: the first two (3, -1)
    assert list(pred) == pytest.approx([0, 0, 0, 2.5, 0, 0, 1.0, 0])
    assert list(fallback) == [True, True, True, False, True, True, False, True]   # fewer than 2 resolved before t0 -> the midpoint
    m2 = baselines.prior_surprise(X)
    same = [dataset.surprise_units(q, v, m) for q, v, m in zip(X.quantity, m2.b4_pred, X.midpoint)]
    assert list(pred) == pytest.approx(same) and list(fallback) == list(m2.b4_fallback)


def test_metrics_add_rmse_ece_and_b4_after_the_v0_keys():
    X = _b4_claims()
    X["fulfilled"], X["company_group"] = [1, 0, 1, 1, 1, 0, 1, 1], "original_50"
    y = X.target.to_numpy()
    med = y + np.array([1.0, -2.0, 0.5, 0.0, 1.0, -1.0, 2.0, -3.0])
    P = pd.DataFrame({c: med + (t - 0.5) * 8 for c, t in zip(predictor.QCOLS, models.QUANTILES)}, index=X.index)
    P["calibration"], P["fold"], P["b2_p"] = "level", 2019, 0.75
    P["p_fulfilled"] = [0.95, 0.35, 0.85, 0.65, 0.9, 0.15, 0.7, 0.55]
    M = predictor.metrics(X, P, n_boot=50)
    p = M["pooled"]
    v0 = ["n", "companies", "share_fulfilled", "pinball", "ae", "ae_b3", "cov", "width", "brier", "brier_b1", "brier_b2",
          "mae_minus_b3 [mean, 95% low, high]", "brier_minus_b2 [mean, 95% low, high]"]
    assert list(p)[:len(v0)] == v0
    b4, _ = predictor.b4_target(X)
    assert p["rmse"] == pytest.approx(np.sqrt(np.mean((y - med) ** 2)), abs=1e-4)
    assert p["rmse_b3"] == pytest.approx(np.sqrt(np.mean(y ** 2)), abs=1e-4)
    assert p["rmse_b4"] == pytest.approx(np.sqrt(np.mean((y - b4) ** 2)), abs=1e-4)
    assert p["ae_b4"] == pytest.approx(np.mean(np.abs(y - b4)), abs=1e-4) and p["b4_fallback_share"] == 0.75
    assert p["ece"] == predictor.reliability(P.p_fulfilled, X.fulfilled)[0] and p["ece_b1"] == pytest.approx(1 - 6 / 8)
    assert p["ece_b2"] == pytest.approx(abs(0.75 - 6 / 8)) and len(p["mae_minus_b4 [mean, 95% low, high]"]) == 3
    assert M["reliability"]["bins"] == 10 and sum(r["n"] for r in M["reliability"]["predictor"]) == 8
