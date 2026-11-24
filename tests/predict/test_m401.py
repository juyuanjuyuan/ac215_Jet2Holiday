"""M4-01.2 (docs/experiments/ms4-predictor-protocol.md): the group A candidates A0-A7, withdrawn claims (section 2; ADR-0035, decision
D-2's default), the Murphy decomposition (section 5), the seed check (section 3) and the run record (section 8), in src/predict
features.py, models.py, data.py, dataset.py, predictor.py and seedcheck.py. Offline: synthetic claims, and a synthetic label store with
its extraction records and processed tables written in a temp dir (no gitignored input, no network, no held-out read)."""
import datetime as dt
import json
import math

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.predict import dataset, features, models, predictor, seedcheck, variants
from src.resolve import split
from src.resolve.rule import predicate

from .test_predictor import LABEL_SCHEMA, _b4_claims, lrow, rec
from .test_variants import _claims

D, TD = dt.date, dt.timedelta
SMALL = {"num_leaves": 4, "learning_rate": 0.1, "n_estimators": 20, "min_child_samples": 10}
NUMS = ["x1", "x2"]


# ---- feature variants A2, A3 and the candidate table ---------------------------------------------------------------------------------

def test_the_ablation_variants_drop_exactly_the_protocol_columns():
    a2 = ["last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8", "n_quarters_history"]
    a3 = ["track_n", "track_mean_surprise", "track_hit_rate"]
    assert features.VARIANTS["base_no_xbrl_history"] == [c for c in features.BASE_NUMS if c not in a2]
    assert features.VARIANTS["base_no_track_record"] == [c for c in features.BASE_NUMS if c not in a3]
    assert set(a2 + a3) <= set(features.BASE_NUMS) and features.XBRL_HISTORY_NUMS == a2 and features.TRACK_NUMS == a3
    assert [len(features.VARIANTS[v]) for v in ("base_no_xbrl_history", "base_no_track_record")] == [9, 13]
    assert features.VARIANTS["base"] == features.BASE_NUMS and features.VARIANTS["base+macro"] == features.BASE_NUMS + features.MACRO_NUMS


def test_the_candidate_table_is_the_protocols_group_a():
    C, a0 = predictor.CANDIDATES, predictor.CANDIDATES["A0"]
    assert list(C) == [f"A{i}" for i in range(8)] and a0 == {"model": "lightgbm", "features": "base", "calibration": "per_kind"}
    changed = {k: {f for f in a0 if C[k][f] != a0[f]} for k in C}   # protocol section 4, column "Changes"
    assert changed == {"A0": set(), "A1": {"features"}, "A2": {"features"}, "A3": {"features"}, "A4": {"calibration"},
                       "A5": {"calibration"}, "A6": {"model"}, "A7": {"model", "features"}}
    assert (C["A1"]["features"], C["A2"]["features"], C["A3"]["features"]) == ("base+macro", "base_no_xbrl_history", "base_no_track_record")
    assert (C["A4"]["calibration"], C["A5"]["calibration"], C["A6"]["model"]) == ("pooled", "none", "linear")
    assert C["A7"] == {"model": "empirical", "features": None, "calibration": "per_kind"}
    assert all(predictor.candidate_id(v) == k for k, v in C.items())
    assert predictor.candidate_id({**a0, "model": "linear", "features": "base+macro"}) is None and predictor.FULL_RUN == ("A0", "A1")


# ---- A7: the empirical model ---------------------------------------------------------------------------------------------------------

def test_the_empirical_model_is_the_training_quantiles_of_the_claims_kind():
    X = pd.DataFrame({"quantity": ["level"] * 50 + ["yoy_pct"] * 30, "x": np.arange(80.0)})
    y = np.concatenate([np.arange(50.0), 100 + np.arange(30.0)])
    m = models.EmpiricalQuantileModel().fit(X, y)
    q = m.predict(pd.DataFrame({"quantity": ["yoy_pct", "level", "qoq_pct"], "x": [1e9, -1e9, 0.0]}))   # x plays no part
    assert q.shape == (3, 19) and (np.diff(q, axis=1) >= 0).all()
    assert q[0] == pytest.approx(np.quantile(y[50:], models.QUANTILES)) and q[1] == pytest.approx(np.quantile(y[:50], models.QUANTILES))
    assert q[2] == pytest.approx(np.quantile(y, models.QUANTILES))            # a kind without training claims: all training claims
    assert m.predict(X.iloc[:0]).shape == (0, 19)
    with pytest.raises(ValueError):
        models.EmpiricalQuantileModel().fit(X, np.where(np.arange(80) == 3, np.nan, y))


# ---- A0 unchanged; A4, A5, A6, A7 on the rolling folds -------------------------------------------------------------------------------

def _m304_rolling(X: pd.DataFrame, nums: list[str]) -> pd.DataFrame:
    """The M3-04 v0 rolling evaluation as merged before M4-01.2 (`predictor.fit_calibrated`, `predict_block` and `rolling` at f73e634),
    kept here as the reference the default path must reproduce exactly."""
    parts = []
    for y, f in dataset.folds(X).items():
        tr, ca, te = X[f["train"]], X[f["calib"]], X[f["test"]]
        m = models.QuantileModel(features.CATEGORICAL, nums).fit(tr, tr.target.to_numpy())
        cal = models.calibrate(m.predict(ca), ca.target.to_numpy(), ca.quantity.to_numpy())
        q, src = models.apply_calibration(m.predict(te), te.quantity.to_numpy(), cal)
        P = pd.DataFrame(q, columns=predictor.QCOLS, index=te.index)
        P["calibration"] = src
        P["p_fulfilled"] = models.prob_fulfilled(q, te.threshold.to_numpy(), te.side.to_numpy())
        P["fold"] = y
        P["b2_p"] = float(X.loc[f["train"] | f["calib"], "fulfilled"].mean())
        parts.append(P)
    return pd.concat(parts)


def test_the_default_path_is_m3_04s_rolling_evaluation(monkeypatch):
    monkeypatch.setattr(models, "CONFIG", SMALL)
    X = _claims()
    ref = _m304_rolling(X, NUMS)
    pd.testing.assert_frame_equal(predictor.rolling(X, NUMS), ref, check_exact=True)
    pd.testing.assert_frame_equal(predictor.rolling(X, NUMS, "lightgbm", "per_kind", models.SEED), ref, check_exact=True)


def test_pooled_calibration_is_one_group_and_no_calibration_sorts_the_raw_quantiles(monkeypatch):
    monkeypatch.setattr(models, "CONFIG", SMALL)
    X = _claims()
    a0, a4, a5 = (predictor.rolling(X, NUMS, calibration=c) for c in ("per_kind", "pooled", "none"))
    assert a4.index.equals(a0.index) and a5.index.equals(a0.index)
    assert set(a4.calibration) == {"pooled"} and set(a5.calibration) == {"none"} and set(a0.calibration) <= {"level", "yoy_pct", "pooled"}
    f = dataset.folds(X)[2021]
    tr, ca, te = X[f["train"]], X[f["calib"]], X[f["test"]]
    m = models.QuantileModel(features.CATEGORICAL, NUMS).fit(tr, tr.target.to_numpy())
    one = models.calibrate(m.predict(ca), ca.target.to_numpy(), np.full(len(ca), "all"))["pooled"]
    assert np.array_equal(a4.loc[te.index, predictor.QCOLS].to_numpy(), np.sort(m.predict(te) + one, axis=1))
    assert np.array_equal(a5.loc[te.index, predictor.QCOLS].to_numpy(), np.sort(m.predict(te), axis=1))
    assert (np.diff(a5[predictor.QCOLS].to_numpy(), axis=1) >= 0).all() and a5.p_fulfilled.between(0.025, 0.975).all()


def test_a6_through_the_predictor_is_the_linear_variant_of_m3_04_3(monkeypatch):
    monkeypatch.setattr(models, "CONFIG", SMALL)
    X = _claims()
    assert variants.same_predictions(predictor.rolling(X, NUMS, model="linear"), variants.stack(variants.fold_parts(X, NUMS), "linear"))


def test_a7_uses_no_feature_and_one_distribution_per_kind_and_fold():
    X = _claims()
    P = predictor.rolling(X, [], model="empirical")
    noisy = X.assign(x1=np.random.default_rng(9).normal(size=len(X)) * 100, sic2="99", doc_type="10-K")
    assert variants.same_predictions(predictor.rolling(noisy, [], model="empirical"), P)
    assert (P.groupby([P.fold, X.loc[P.index, "quantity"]])[predictor.QCOLS].nunique() == 1).all().all()


def test_the_seed_reaches_lightgbm_and_changes_nothing_under_config_c1(monkeypatch, tmp_path):
    X = _claims()
    f = dataset.folds(X)[2021]
    tr, ca, te = X[f["train"]], X[f["calib"]], X[f["test"]]
    run = lambda s: predictor.predict_block(*predictor.fit_calibrated(tr, ca, NUMS, seed=s), te)
    assert variants.same_predictions(run(models.SEED), run(20261105))          # c1 has no bagging and no feature subsampling
    monkeypatch.setattr(models, "CONFIG", {**SMALL, "subsample": 0.5, "subsample_freq": 1})
    assert not variants.same_predictions(run(models.SEED), run(20261105))      # with bagging it matters: the seed reaches LightGBM
    m = predictor.make_model("lightgbm", NUMS, seed=7).fit(tr, tr.target.to_numpy())
    m.save(tmp_path / "m")
    assert json.loads((tmp_path / "m" / "config.json").read_text())["seed"] == 7
    with pytest.raises(ValueError):
        predictor.make_model("forest", NUMS)


# ---- withdrawn claims (ADR-0035; decision D-2's default) ------------------------------------------------------------------------------

def test_the_track_record_counts_a_withdrawn_claim_as_a_miss_without_its_value():
    hist = pd.DataFrame({"cik": "c1", "t0_date": pd.to_datetime(["2018-01-01", "2018-02-01", "2018-03-01"]),
                         "resolved_at": pd.to_datetime(["2018-06-01", "2018-04-01", "2018-07-01"]),   # the second: withdrawn 2018-04-01
                         "target": [2.0, np.nan, 4.0], "fulfilled": [1, 0, 1]})
    t = features.track(pd.DataFrame({"cik": ["c1", "c1"], "t0_date": pd.to_datetime(["2018-05-01", "2018-08-01"])}), history=hist)
    assert t.track_n.tolist() == [1, 3] and t.track_hit_rate.tolist() == pytest.approx([0.0, 2 / 3])
    assert math.isnan(t.track_mean_surprise.iloc[0]) and t.track_mean_surprise.iloc[1] == 3.0


def test_rolling_never_fits_or_calibrates_on_a_withdrawn_claim_but_predicts_it(monkeypatch):
    monkeypatch.setattr(models, "CONFIG", SMALL)
    X = _claims()
    w = X.index[X.year.between(2017, 2023)][::7]
    X.loc[w, "target"], X.loc[w, "fulfilled"] = np.nan, 0
    X["withdrawn"] = X.index.isin(w)
    seen, real = [], predictor.fit_calibrated
    monkeypatch.setattr(predictor, "fit_calibrated", lambda tr, ca, *a, **k: seen.append(set(tr.index) | set(ca.index)) or real(tr, ca, *a, **k))
    P = predictor.rolling(X, NUMS)
    assert len(seen) == 6 and not any(s & set(w) for s in seen)
    tested = P.index.intersection(w)
    assert len(tested) > 20 and P.loc[tested, "p_fulfilled"].notna().all()
    f = dataset.folds(X)[2021]
    assert P[P.fold == 2021].b2_p.iloc[0] == pytest.approx(X.loc[f["train"] | f["calib"], "fulfilled"].mean())   # counted as misses


def _scored_frame():
    X = _b4_claims()
    X["fulfilled"], X["company_group"] = [1, 0, 1, 1, 1, 0, 1, 1], "original_50"
    med = X.target.to_numpy() + np.array([1.0, -2.0, 0.5, 0.0, 1.0, -1.0, 2.0, -3.0])
    P = pd.DataFrame({c: med + (t - 0.5) * 8 for c, t in zip(predictor.QCOLS, models.QUANTILES)}, index=X.index)
    P["calibration"], P["fold"], P["b2_p"] = "level", 2019, 0.75
    P["p_fulfilled"] = [0.95, 0.35, 0.85, 0.65, 0.9, 0.15, 0.7, 0.55]
    return X, P


def test_metrics_keep_every_earlier_key_first_and_add_the_m4_01_keys():
    X, P = _scored_frame()
    M = predictor.metrics(X, P, n_boot=50)
    p = M["pooled"]
    m304 = ["n", "companies", "share_fulfilled", "pinball", "ae", "ae_b3", "cov", "width", "brier", "brier_b1", "brier_b2",
            "mae_minus_b3 [mean, 95% low, high]", "brier_minus_b2 [mean, 95% low, high]", "ae_b4", "b4_fallback_share", "rmse", "rmse_b3",
            "rmse_b4", "ece", "ece_b1", "ece_b2", "mae_minus_b4 [mean, 95% low, high]"]
    assert list(p) == m304 + ["n_value", "n_withdrawn", "murphy", "murphy_b2"]
    assert (p["n_value"], p["n_withdrawn"]) == (8, 0)
    assert p["murphy"] == {k: round(v, 6) for k, v in predictor.murphy(P.p_fulfilled, X.fulfilled).items()}
    assert p["murphy_b2"]["resolution"] == 0.0 and p["murphy_b2"]["within_bin"] == 0.0     # B2 is one constant here
    assert list(M["by_year"][2019])[-4:] == ["n_value", "n_withdrawn", "murphy", "murphy_b2"]


def test_a_withdrawn_claim_enters_the_probability_metrics_only():
    X, P = _scored_frame()
    w = X.index[[1, 4]]
    X.loc[w, "target"], X.loc[w, "fulfilled"] = np.nan, 0
    X["withdrawn"] = X.index.isin(w)
    p = predictor.metrics(X, P, n_boot=50)["pooled"]
    ref = predictor.metrics(X[~X.withdrawn], P[~X.withdrawn], n_boot=50)["pooled"]
    assert (p["n"], p["n_value"], p["n_withdrawn"]) == (8, 6, 2)
    for k in ("pinball", "ae", "ae_b3", "cov", "width", "ae_b4", "b4_fallback_share", "rmse", "rmse_b3", "rmse_b4",
              "mae_minus_b3 [mean, 95% low, high]", "mae_minus_b4 [mean, 95% low, high]"):
        assert p[k] == ref[k], k
    f = X.fulfilled.to_numpy(float)
    assert p["share_fulfilled"] == round(f.mean(), 4) and p["brier"] == round(float(np.mean((P.p_fulfilled - f) ** 2)), 4)
    assert p["murphy"] == {k: round(v, 6) for k, v in predictor.murphy(P.p_fulfilled, f).items()}


# ---- the Murphy decomposition --------------------------------------------------------------------------------------------------------

def test_the_murphy_decomposition_adds_up_and_equals_the_heldout_scorers():
    from src.eval import scoring          # M4-02's held-out metrics: development and held-out numbers must compare
    rng = np.random.default_rng(4)
    p = np.clip(rng.beta(2, 2, 700), 0.025, 0.975)
    f = (rng.random(700) < p).astype(float)
    m = predictor.murphy(p, f)
    assert m["brier"] == pytest.approx(np.mean((p - f) ** 2), abs=1e-15)
    assert m["reliability"] - m["resolution"] + m["uncertainty"] + m["within_bin"] == pytest.approx(m["brier"], abs=1e-12)
    s = scoring.probability_stats(p, f)
    assert all(m[k] == pytest.approx(s[k], abs=1e-12) for k in m)
    q = np.repeat([0.05, 0.35, 0.95], [100, 300, 300])                           # p constant within each bin: no within-bin term
    assert predictor.murphy(q, (rng.random(700) < q).astype(float))["within_bin"] == pytest.approx(0.0, abs=1e-12)
    b = predictor.murphy(np.full(700, f.mean()), f)                              # the sample's own base rate
    assert b["reliability"] == pytest.approx(0.0, abs=1e-12) and b["resolution"] == pytest.approx(0.0, abs=1e-12)
    assert b["brier"] == pytest.approx(b["uncertainty"]) and math.isnan(predictor.murphy([], [])["brier"])


# ---- a synthetic label store: development_claims and predictor.main end to end -------------------------------------------------------

def _store(root, n_companies=20, per_year=4, seed=11) -> dict:
    """Development, purged, live and held-out rows (held-out values are sentinels), withdrawn rows with and without a reported value,
    their extraction records and the four processed tables (no XBRL periods), all in `root`."""
    rng = np.random.default_rng(seed)
    rows, recs, ctx, sents = [], [], [], []

    def add(pid, cik, t0, verdict, realized, resolved, quantity="level", op="between", lo=100.0, hi=110.0, tol=0.0, reason=None,
            group="original_50"):
        rows.append({**lrow(pid, cik, f"acc-{pid}", t0, f"FY{t0.year}", verdict, realized, resolved, quantity=quantity, op=op, lo=lo,
                            hi=hi, tol=tol, reason=reason), "company_group": group})
        recs.append(rec(pid, op, lo, hi, sent=f"s-{pid}") if op == "between" else rec(pid, op, None, None, v=lo, sent=f"s-{pid}"))
        ctx.append({"accession": f"acc-{pid}", **{c: float(rng.normal()) for c in features.XBRL_HISTORY_NUMS},
                    "asof_max_known_date": t0 - TD(days=20)})
        sents.append({"sent_id": f"s-{pid}", "t0_date": t0, "n_hedge_hits": int(rng.integers(0, 4)), "hedge_proxy": float(rng.random()),
                      "is_conditional_heuristic": bool(rng.random() < 0.2)})

    k = 0
    for c in range(n_companies):
        cik, group, bias = f"{c + 1:010d}", ("original_50" if c % 2 == 0 else "added_300"), rng.normal(0, 1.5)
        for y in range(2016, 2025):
            for j in range(per_year):
                k += 1
                t0 = D(y, 1 + 3 * j, 5 + c % 20)
                op, tol = "between", 0.0
                if j % 2 == 0:
                    mid = round(float(rng.uniform(100, 1000)), 1)
                    lo, hi, quantity = round(mid * 0.98, 2), round(mid * 1.02, 2), "level"
                    if j == 2 and c % 3 == 0:              # point guidance ("about $X"), met within 1 % below (resolver v0)
                        lo, hi, op, tol = mid, mid, "=", 0.01 * mid
                    realized = (lo + hi) / 2 * (1 + (bias + rng.normal(0.5, 4.0)) / 100)
                else:
                    lo = round(float(rng.uniform(0, 8)), 2)
                    hi, quantity = lo + 2.0, "yoy_pct"
                    realized = lo + 1.0 + bias / 2 + rng.normal(0.2, 2.0)
                if 2017 <= y <= 2023 and k % 13 == 0:     # withdrawn 60 days after t0 (its resolved_at); half keep the reported value
                    add(f"p{k}", cik, t0, "withdrawn", realized if k % 2 == 0 else None, t0 + TD(days=60), quantity, op, lo, hi, tol,
                        group=group)
                    continue
                add(f"p{k}", cik, t0, predicate(op, lo, hi, realized, tol)["verdict"], realized,
                    t0 + TD(days=int(rng.integers(200, 420))), quantity, op, lo, hi, tol, group=group)
        add(f"x{c}", cik, D(2020, 6, 1), "indeterminate", None, None, reason="non_gaap_basis", group=group)
        add(f"l{c}", cik, D(2025, 3, 10), "indeterminate", None, None, tol=None, reason="not_yet_reported", group=group)
        add(f"h{c}", cik, D(2025, 2, 1), "fulfilled", 1e12, D(2025, 11, 1), group=group)          # held-out: never read
    # a withdrawn point claim that was still open (no tolerance yet), one with an implausible reported value, one purged
    add("w_open_point", f"{1:010d}", D(2020, 3, 6), "withdrawn", None, D(2020, 5, 1), op="=", lo=500.0, hi=500.0, tol=None)
    add("w_implausible", f"{2:010d}", D(2019, 4, 6), "withdrawn", 1000.0, D(2019, 6, 1))
    add("w_purged", f"{3:010d}", D(2024, 10, 6), "withdrawn", None, D(2025, 1, 15))
    pq.write_table(pa.Table.from_pylist(rows, schema=LABEL_SCHEMA), root / "labels.parquet")
    (root / "records.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    P = root / "processed"
    P.mkdir()
    pd.DataFrame({"cik": [f"{c + 1:010d}" for c in range(n_companies)], "fye_month": 12,
                  "sic2": [["35", "36", "73"][c % 3] for c in range(n_companies)]}).to_parquet(P / "dim_company.parquet")
    pd.DataFrame(ctx).to_parquet(P / "filing_context.parquet")
    pd.DataFrame(sents).to_parquet(P / "sentences.parquet")
    pd.DataFrame({"cik": pd.Series(dtype=str)}).to_parquet(P / "fin_periods.parquet")
    macro = root / "macro"
    macro.mkdir()
    for s in features.MACRO_FILES:
        (macro / f"{s}.xlsx").write_bytes(b"synthetic: read through a patched read_excel")
    df = pd.DataFrame(rows)
    dev_w = df[(df.verdict == "withdrawn") & (pd.to_datetime(df.resolved_at) < pd.Timestamp(2025, 1, 1))]
    return {"labels": str(root / "labels.parquet"), "records": [str(root / "records.jsonl")], "processed": str(P), "macro": str(macro),
            "withdrawn_dev_rows": len(dev_w), "withdrawn_modelled": len(dev_w) - 1}       # w_implausible is left out


def _workbook() -> pd.DataFrame:
    obs = [f"{y}:{m:02d}" for y in range(2010, 2027) for m in range(1, 13)]
    return pd.DataFrame({"DATE": obs, **{f"X{yy:02d}M{m}": [100.0 + i + yy for i in range(len(obs))] for yy in range(15, 27) for m in (3, 9)}})


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return _store(tmp_path_factory.mktemp("m401_store"))


def test_withdrawn_claims_are_dropped_by_default_and_kept_as_misses_without_a_value(store):
    labels, recs = store["labels"], store["records"]
    dd, cd, _, rows = dataset.development_claims(labels, recs)
    dw, cw, _, _ = dataset.development_claims(labels, recs, withdrawn="not_fulfilled")
    n = store["withdrawn_dev_rows"]
    assert n > 20 and int((rows.verdict == "withdrawn").sum()) == n
    assert cd["withdrawn"] == {"handling": "drop", "development_rows": n, "purged_rows": 1, "modelled_claims": 0,
                               "modelled_with_reported_value": 0, "tolerance_from_rule": 0}
    assert not dd.withdrawn.any() and set(cd["modelled_by_verdict"]) == {"fulfilled", "not_fulfilled"}
    w = dw[dw.withdrawn]
    assert len(w) == store["withdrawn_modelled"] == cw["withdrawn"]["modelled_claims"] == cw["modelled_by_verdict"]["withdrawn"]
    assert (w.fulfilled == 0).all() and w.target.isna().all() and w.threshold.notna().all()
    assert 0 < cw["withdrawn"]["modelled_with_reported_value"] < len(w) and cw["withdrawn"]["purged_rows"] == 1
    assert "w_implausible" in cw["implausible_excluded"] and "w_implausible" not in cd["implausible_excluded"]
    assert dw.set_index("proposition_id").loc["w_open_point", "tolerance"] == pytest.approx(5.0)   # 1 % of $500, as for a live claim
    assert cw["withdrawn"]["tolerance_from_rule"] == 1
    pd.testing.assert_frame_equal(dw[~dw.withdrawn].reset_index(drop=True), dd)                    # every other claim is unchanged
    assert (cw["purged_rows"], cw["purged_rows_not_scored"]) == (cd["purged_rows"], cd["purged_rows_not_scored"])
    with pytest.raises(ValueError):
        dataset.development_claims(labels, recs, withdrawn="include")


def test_scored_rows_without_a_quantity_are_left_out_before_claims_are_built_and_counted(tmp_path):
    # label_store_v5 (labels_20261120_r6) also scores statements with no quantity (M4-12 company releases, M4-13 filing text and web);
    # sorting their missing quantity made data.build_claims raise a TypeError (M4-01.3, docs/worklog/longtimenos/1120.md)
    s = _store(tmp_path, n_companies=6)
    extra = [{**lrow(f"n{i}", f"{1 + i:010d}", f"acc-n{i}", D(2019, 7, 1 + i), "FY2019", v, None, D(2020, 2, 1), quantity=None,
                     op=None, lo=None, hi=None, tol=None), "metric_family": "other"}
             for i, v in enumerate(["fulfilled", "not_fulfilled", "withdrawn"])]
    pq.write_table(pa.Table.from_pylist(pq.read_table(s["labels"]).to_pylist() + extra, schema=LABEL_SCHEMA), tmp_path / "v5.parquet")
    same = ["kept_rows", "conflicting_rows", "conflicting_claims", "claims", "claims_by_quantity", "claims_by_verdict", "purged_rows",
            "not_modelled_by_quantity", "implausible_excluded", "modelled_claims", "modelled_by_verdict"]
    for mode, n in (("drop", 2), ("not_fulfilled", 3)):
        d0, c0, _, _ = dataset.development_claims(s["labels"], s["records"], mode)       # a store without them: count 0 (as before v5)
        d1, c1, _, _ = dataset.development_claims(str(tmp_path / "v5.parquet"), s["records"], mode)
        assert (c0["scored_rows_without_quantity"], c1["scored_rows_without_quantity"]) == (0, n)
        assert (c1["rows_read"], c1["scored_rows"]) == (c0["rows_read"] + 3, c0["scored_rows"] + n)
        assert {k: c1[k] for k in same} == {k: c0[k] for k in same}
        # the development split holds no purged row (its count comes from read_split's purged split), so kept = scored - without quantity
        assert c1["kept_rows"] == c1["scored_rows"] - c1["scored_rows_without_quantity"] == c0["kept_rows"]
        pd.testing.assert_frame_equal(d1, d0)


@pytest.fixture(scope="module")
def runs(store, tmp_path_factory):
    """predictor.main on the store: the default run, every candidate with withdrawn claims as not fulfilled (evaluate only), and A0 and
    A2 at the seed check's other two seeds. Records every split requested and the held-out access log."""
    root = tmp_path_factory.mktemp("m401_runs")
    asked, out = [], {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(models, "CONFIG", SMALL)
        mp.setattr(split, "ACCESS_LOG", root / "heldout_access.jsonl")
        mp.setattr(features.pd, "read_excel", lambda path, engine=None: _workbook())
        real = split.read_split
        mp.setattr(split, "read_split", lambda p, which, **k: asked.append(which) or real(p, which, **k))
        base = ["--labels", store["labels"], "--processed-dir", store["processed"], "--records", *store["records"], "--bootstrap", "50"]

        def go(name, *flags):
            out[name] = root / name
            assert predictor.main([*base, "--out", str(out[name]), *flags]) == 0

        go("default")
        go("A0_full_withdrawn", "--withdrawn", "not_fulfilled")
        for c in predictor.CANDIDATES:
            go(c, "--candidate", c, "--withdrawn", "not_fulfilled", "--evaluate-only", "--macro-dir", store["macro"])
        for c in ("A0", "A2"):
            for s in seedcheck.SEEDS[1:]:
                go(f"{c}_s{s}", "--candidate", c, "--withdrawn", "not_fulfilled", "--evaluate-only", "--seed", str(s))
    return {"dirs": out, "asked": asked, "log": root / "heldout_access.jsonl"}


def _json(d, name):
    return json.loads((d / name).read_text())


def test_the_default_run_is_a0_with_withdrawn_claims_dropped_and_counted(runs, store):
    d = runs["dirs"]["default"]
    assert {p.name for p in d.iterdir()} == {"model", "predictions.parquet", "rolling.parquet", "metrics.json", "run.json", "model_card.md"}
    r = _json(d, "run.json")
    assert r["candidate"] == {"id": "A0", **predictor.CANDIDATES["A0"], "evaluate_only": False,
                              "protocol": "docs/experiments/ms4-predictor-protocol.md, section 4"}
    assert (r["seed"], r["withdrawn"]["handling"], r["bootstrap"]) == (models.SEED, "drop", {"draws": 50, "seed": models.SEED})
    assert r["model_version"] == "m3-04-v0:default" and r["final_model"]["n_train"] > 0 and r["counts"]["predictions"]["live_claims"] > 0
    assert r["counts"]["development"]["withdrawn"]["development_rows"] == store["withdrawn_dev_rows"]
    assert r["inputs"]["labels_sha256"] == predictor.sha256(store["labels"]) and set(r["inputs"]["processed_sha256"]) == {
        "dim_company.parquet", "fin_periods.parquet", "filing_context.parquet", "sentences.parquet"}
    assert r["heldout_access_log_lines"] == {"before": 0, "after": 0} and r["code_commit"]
    p = _json(d, "metrics.json")["pooled"]
    assert p["n_withdrawn"] == 0 and p["n_value"] == p["n"]
    assert abs(p["murphy"]["reliability"] - p["murphy"]["resolution"] + p["murphy"]["uncertainty"] + p["murphy"]["within_bin"]
               - p["murphy"]["brier"]) < 5e-6
    assert "verdict" not in pd.read_parquet(d / "rolling.parquet").columns                 # the M3-04 file, column for column
    assert f"seed {models.SEED}" in (d / "model_card.md").read_text()


def test_a_full_a0_run_with_withdrawn_claims_predicts_them_and_never_trains_on_them(runs):
    d, d0 = runs["dirs"]["A0_full_withdrawn"], runs["dirs"]["default"]
    r, r0 = _json(d, "run.json"), _json(d0, "run.json")
    assert (r["candidate"]["id"], r["candidate"]["evaluate_only"], r["withdrawn"]["handling"]) == ("A0", False, "not_fulfilled")
    # the final model's training and calibration claims are the default run's: withdrawn claims are never fitted or calibrated on
    assert (r["final_model"]["n_train"], r["final_model"]["n_calibrate"]) == (r0["final_model"]["n_train"], r0["final_model"]["n_calibrate"])
    R, T = pd.read_parquet(d / "rolling.parquet"), pd.read_parquet(d / "predictions.parquet")
    w = set(R.proposition_id[(R.verdict == "withdrawn") & (R.calibration != "insufficient_support")])
    assert w and w <= set(T.first_issue_id[T.split == "development"])            # they keep their prediction
    n = r["counts"]["development"]["withdrawn"]["modelled_claims"]
    assert f"{n} of them withdrawn" in (d / "model_card.md").read_text()
    assert R.withdrawn.dtype == bool and (R.withdrawn == (R.verdict == "withdrawn")).all() and R.withdrawn.sum() == len(w)  # B1's column


def test_every_candidate_runs_on_the_same_claims_with_its_own_spec_and_record(runs, store):
    ids = None
    for c, spec in predictor.CANDIDATES.items():
        d = runs["dirs"][c]
        assert {p.name for p in d.iterdir()} == {"rolling.parquet", "metrics.json", "run.json"}, c
        r, M = _json(d, "run.json"), _json(d, "metrics.json")
        assert r["candidate"] == {"id": c, **spec, "evaluate_only": True, "protocol": "docs/experiments/ms4-predictor-protocol.md, section 4"}
        assert (r["seed"], r["withdrawn"]["handling"], r["model_version"], r["final_model"]) == (models.SEED, "not_fulfilled", None, None)
        assert r["counts"]["live"] is None and r["counts"]["predictions"] is None
        assert r["features"]["numeric"] == (features.VARIANTS[spec["features"]] if spec["features"] else [])
        assert (r["inputs"]["macro_sha256"] is not None) == (c == "A1")
        assert r["counts"]["development"]["withdrawn"]["modelled_claims"] == store["withdrawn_modelled"]
        R = pd.read_parquet(d / "rolling.parquet")
        w = R.verdict == "withdrawn"
        assert w.sum() == r["counts"]["rolling"]["withdrawn"] == M["pooled"]["n_withdrawn"] > 0, c
        assert (R.fulfilled[w] == 0).all() and R.target[w].isna().all() and R.p_fulfilled[w].notna().all()
        assert M["pooled"]["n"] == M["pooled"]["n_value"] + M["pooled"]["n_withdrawn"]
        ids = set(R.proposition_id) if ids is None else ids
        assert set(R.proposition_id) == ids, c                       # protocol section 3: every candidate on the same test claims
        src = set(R.calibration)
        assert src == {"pooled"} if c == "A4" else src == {"none"} if c == "A5" else src <= {"level", "yoy_pct", "pooled"}, (c, src)
    assert _json(runs["dirs"]["A7"], "run.json")["features"] == {"variant": None, "categorical": [], "numeric": [], "group": "quantity"}
    assert set(runs["asked"]) == {"development", "purged", "live"} and not runs["log"].exists()   # never the held-out split


@pytest.mark.parametrize("flags", [["--candidate", "A4"], ["--features", "base_no_track_record"], ["--candidate", "A0", "--features", "base+macro"],
                                   ["--candidate", "A9", "--evaluate-only"], ["--withdrawn", "include"]])
def test_the_cli_refuses_a_served_run_of_an_ablation_and_contradicting_flags(flags, tmp_path):
    with pytest.raises(SystemExit):
        predictor.main(["--labels", "x", "--processed-dir", "x", "--records", "x", "--out", str(tmp_path / "o"), *flags])
    assert not (tmp_path / "o").exists()


def test_the_seed_check_on_real_runs_pairs_the_claims_and_reports_sign_and_spread(runs, tmp_path):
    d = runs["dirs"]
    cand = [d["A2"], d[f"A2_s{seedcheck.SEEDS[1]}"], d[f"A2_s{seedcheck.SEEDS[2]}"]]
    ref = [d["A0"], d[f"A0_s{seedcheck.SEEDS[1]}"], d[f"A0_s{seedcheck.SEEDS[2]}"]]
    assert seedcheck.main(["--candidate-runs", *map(str, cand), "--reference-runs", *map(str, ref), "--out", str(tmp_path),
                           "--bootstrap", "50"]) == 0
    s = _json(tmp_path, "seed_check.json")
    assert (s["candidate"], s["reference"], s["seeds"]) == ("A2", "A0", list(seedcheck.SEEDS))
    assert s["identical_predictions_across_seeds"] == {"candidate": True, "reference": True}   # the test config has no bagging either
    assert s["spread"]["difference"] == 0.0 and s["sign_kept"] == (s["signs"][0] != 0)
    one = s["per_seed"][str(models.SEED)]
    assert one["claims"] == _json(d["A2"], "metrics.json")["pooled"]["n_value"] and one["only_candidate"] == one["only_reference"] == 0
    assert s["inputs"]["withdrawn"] == "not_fulfilled" and s["heldout_access_log_lines"]["before"] == s["heldout_access_log_lines"]["after"]


# ---- the seed check on hand-made runs --------------------------------------------------------------------------------------------------

def _fake_run(d, cid, seed, err, labels="L", withdrawn="not_fulfilled", n=40):
    """A run directory with claims c0..c(n-1) of 8 companies, target 0, and quantiles target + err + a fixed spread; the last claim is
    withdrawn (no target)."""
    d.mkdir(parents=True)
    y = np.zeros(n)
    y[-1] = np.nan
    R = pd.DataFrame({"proposition_id": [f"c{i}" for i in range(n)], "cik": [f"k{i % 8}" for i in range(n)], "target": y})
    for c, t in zip(predictor.QCOLS, models.QUANTILES):
        R[c] = err + (t - 0.5) * 4
    R.to_parquet(d / "rolling.parquet")
    run = {"candidate": {"id": cid}, "seed": seed, "withdrawn": {"handling": withdrawn},
           "inputs": {"labels_sha256": labels, "processed_sha256": {"dim_company.parquet": "p"}, "records_sha256": {"r.jsonl": "r"}}}
    (d / "run.json").write_text(json.dumps(run))
    return str(d)


def _sides(tmp_path, cand_err, ref_err=1.0, cid="A6", **kw):
    cand = [_fake_run(tmp_path / f"c{s}", cid, s, e, **kw) for s, e in zip(seedcheck.SEEDS, cand_err)]
    ref = [_fake_run(tmp_path / f"r{s}", "A0", s, ref_err) for s in seedcheck.SEEDS]
    return cand, ref


def test_the_seed_check_reports_the_sign_under_each_seed_and_the_spread(tmp_path):
    cand, ref = _sides(tmp_path, (0.2, 0.5, 0.3))
    assert seedcheck.main(["--candidate-runs", *cand, "--reference-runs", *ref, "--out", str(tmp_path / "o"), "--bootstrap", "50"]) == 0
    s = _json(tmp_path / "o", "seed_check.json")
    loss = lambda e: float(models.pinball(np.tile([e + (t - 0.5) * 4 for t in models.QUANTILES], (1, 1)), np.zeros(1))[0])
    per = s["per_seed"][str(seedcheck.SEEDS[1])]
    assert per["claims"] == 39 and per["companies"] == 8 and per["difference"] == pytest.approx(loss(0.5) - loss(1.0), abs=1e-6)
    assert s["signs"] == [-1, -1, -1] and s["sign_kept"] is True
    assert s["spread"]["difference"] == pytest.approx((loss(0.5) - loss(0.2)), abs=2e-6)
    assert s["identical_predictions_across_seeds"] == {"candidate": False, "reference": True}
    flip, ref2 = _sides(tmp_path / "flip", (0.2, 1.5, 0.3))
    assert seedcheck.main(["--candidate-runs", *flip, "--reference-runs", *ref2, "--out", str(tmp_path / "o2"), "--bootstrap", "50"]) == 0
    s2 = _json(tmp_path / "o2", "seed_check.json")
    assert s2["signs"] == [-1, 1, -1] and s2["sign_kept"] is False


@pytest.mark.parametrize("case", ["wrong_seeds", "mixed_candidates", "reference_not_a0", "candidate_is_a0", "other_labels",
                                  "other_withdrawn", "not_a_run"])
def test_the_seed_check_refuses_runs_it_cannot_compare(tmp_path, case):
    cand, ref = _sides(tmp_path, (0.2, 0.5, 0.3))
    if case == "wrong_seeds":
        cand[2] = _fake_run(tmp_path / "dup", "A6", seedcheck.SEEDS[0], 0.3)
    elif case == "mixed_candidates":
        cand[2] = _fake_run(tmp_path / "a1", "A1", seedcheck.SEEDS[2], 0.3)
    elif case == "reference_not_a0":
        ref[0] = _fake_run(tmp_path / "a4", "A4", seedcheck.SEEDS[0], 1.0)
    elif case == "candidate_is_a0":
        cand = [_fake_run(tmp_path / f"z{s}", "A0", s, 0.2) for s in seedcheck.SEEDS]
    elif case == "other_labels":
        cand[1] = _fake_run(tmp_path / "lab", "A6", seedcheck.SEEDS[1], 0.5, labels="M")
    elif case == "other_withdrawn":
        cand[1] = _fake_run(tmp_path / "wd", "A6", seedcheck.SEEDS[1], 0.5, withdrawn="drop")
    else:
        cand[0] = str(tmp_path / "empty")
    assert seedcheck.main(["--candidate-runs", *cand, "--reference-runs", *ref, "--out", str(tmp_path / "o")]) == 2
    assert not (tmp_path / "o").exists()
