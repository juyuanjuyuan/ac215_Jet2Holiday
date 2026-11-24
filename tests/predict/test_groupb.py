"""Offline tests of the M4-01 group B report (src/predict/groupb.py) and the pooled context of src/predict/points.py: synthetic tables
and a stub classifier, no TabPFN weights, no licensed data."""
import json

import numpy as np
import pandas as pd
import pytest

from src.predict import dynamic, groupb, points
from tests.predict.test_points import QN, Stub, synthetic

B2, B2P = groupb.MODELS


def test_pooled_context_is_one_model_on_all_training_claims_with_the_kind_indicator():
    D, X = synthetic()
    tr, ca, te = points.tables(D, X, "30", 2019)
    sp = points.specs(QN)["tpfnt_both"]                                               # the synthetic snapshots have no xg columns
    feats = points.pooled_features(sp)
    assert feats[-1] == points.KIND and set(feats[:-1]) == set(sp[0]) | set(sp[1]) and len(feats) == len(set(feats))
    made = []

    def factory(cat_idx, seed):
        made.append(Stub(cat_idx, seed))
        return made[-1]

    pc, pt = points.fit_predict(sp, tr, ca, te, factory=factory, context="pooled")
    assert len(made) == 1 and len(made[0].Z) == len(tr)                               # one context: every training claim
    assert np.allclose(pt, tr.fulfilled.mean()) and np.allclose(pc, tr.fulfilled.mean())
    m = points.TabPFNKind(feats, factory=Stub).fit(tr)
    assert np.array_equal(m._design(tr)[:, m.nums.index(points.KIND)], tr.target_is_fy.astype(float).to_numpy())
    made.clear()
    points.fit_predict(sp, tr, ca, te, factory=factory)                                 # split: two contexts
    assert len(made) == 2 and len(made[0].Z) == tr.target_is_fy.astype(bool).sum() and len(made[1].Z) == len(tr)
    with pytest.raises(ValueError):
        points.fit_predict(sp, tr, ca, te, factory=Stub, context="other")


def test_run_with_the_pooled_context():
    D, X = synthetic()
    T = points.run(D, X, QN, years=(2019,), models=["tpfnt_both"], factory=Stub, b0=False, log=lambda m: None, context="pooled")
    assert T["p_tpfnt_both"].notna().all() and len(T) == 4 * (X.year == 2019).sum()


def test_cluster_ci_mean_matches_cluster_ci_and_averages_the_parts():
    rng = np.random.default_rng(1)
    d, c = rng.normal(size=300), np.array([f"{k % 23:04d}" for k in range(300)])
    assert groupb.cluster_ci_mean([(d, c)], 200, 7) == pytest.approx(dynamic.cluster_ci(d, c, 200, 7))
    assert groupb.cluster_ci_mean([(d, c)] * 4, 200, 7) == pytest.approx(dynamic.cluster_ci(d, c, 200, 7))
    e = d + 1.0
    r = groupb.cluster_ci_mean([(d, c), (e, c)], 200, 7)
    assert r[0] == pytest.approx((d.mean() + e.mean()) / 2) and r[1] < r[0] < r[2]


def test_reliability_table_and_ece_use_the_same_bins():
    rng = np.random.default_rng(2)
    p, y = rng.random(500), (rng.random(500) < 0.6).astype(int)
    R = groupb.reliability(p, y)
    assert sum(b["n"] for b in R) == 500 and all(b["bin"][0] <= b["mean_p"] <= b["bin"][1] for b in R)
    assert sum(abs(b["mean_p"] - b["observed"]) * b["n"] / 500 for b in R) == pytest.approx(dynamic.ece(p, y))


def tables(tmp_path, n=150, seed=0, pooled_gain=0.0):
    """A synthetic M4-11 run, split runs (two fold groups), seed runs and pooled runs; `pooled_gain` makes the pooled model sharper."""
    rng = np.random.default_rng(seed)
    y = rng.random(n) < 0.75
    rows = [{"i": i, "point": pt, "cik": f"{i % 25:010d}", "fold": 2019 + i % 6, "target_is_fy": i % 2 == 0, "g_n_update": 0,
             "fulfilled": bool(y[i]), "b2_p": 0.75, "b2_kind_p": 0.7 + 0.1 * (i % 2), "p_dynamic": 0.75,
             "quantity": ["level", "yoy_pct"][i % 3 == 0], "proposition_id": f"p{i}#1"} for pt in points.POINTS for i in range(n)]
    M = pd.DataFrame(rows)
    (tmp_path / "m411").mkdir()
    M.to_parquet(tmp_path / "m411" / "rolling_dynamic.parquet")
    (tmp_path / "m411" / "run.json").write_text(json.dumps({"config": {}}))     # a dynamic run of before 2026-11-21: withdrawn drop
    yy = M.fulfilled.astype(float).to_numpy()

    def sharp(k, s):
        return np.clip(0.75 + k * (yy - 0.75) + 0.05 * np.random.default_rng(s).normal(size=len(M)), 0.01, 0.99)

    def write(name, cols, seed_, context="split"):
        for part, keep in (("a", M.fold < 2022), ("b", M.fold >= 2022)):
            d = tmp_path / f"{name}_{part}"
            d.mkdir()
            M.loc[keep, ["i", "point", "fulfilled"]].assign(p_base=M.b2_kind_p[keep], **{k: v[keep.to_numpy()] for k, v in cols.items()}) \
                .to_parquet(d / "points_predictions.parquet")
            (d / "run.json").write_text(json.dumps({"config": {"seed": seed_, "context": context}}))
    write("split", {f"p_{B2}": sharp(0.6, 1), f"p_{B2P}": sharp(0.4, 2)}, 20261104)
    for s in (20261105, 20261106):
        write(f"seed{s}", {f"p_{B2}": sharp(0.6, s), f"p_{B2P}": sharp(0.4, s + 7)}, s)
    write("pooled", {f"p_{B2}": sharp(0.6 + pooled_gain, 3), f"p_{B2P}": sharp(0.4, 4)}, 20261104, "pooled")
    return M


def dirs(tmp_path, name):
    return [str(tmp_path / f"{name}_a"), str(tmp_path / f"{name}_b")]


def test_report_metrics_breakdowns_seed_check_and_pooled_rule(tmp_path):
    tables(tmp_path, pooled_gain=0.3)
    T = groupb.load(dirs(tmp_path, "split"), str(tmp_path / "m411"), dirs(tmp_path, "pooled"))
    T["company_group"] = np.where(T.i % 5 == 0, "original_50", "added_300")
    M = groupb.evaluate(T, n_boot=50)
    r = M["points"]["30"]
    assert r["n_claims"] == 150 and set(r) >= {"B0", "B2", "B2p"}
    for k in ("B0", "B2", "B2p"):
        mu = r[k]["murphy"]
        assert mu["brier"] == pytest.approx(r[k]["brier"]) and set(mu) == {"brier", "rel", "res", "unc"}
        assert sum(b["n"] for b in r[k]["reliability"]) == 150
    assert r["B2"]["d_vs_b0"][0] == pytest.approx(r["B2"]["brier"] - r["B0"]["brier"])
    assert M["mean4_brier"]["B2"] == pytest.approx(np.mean([M["points"][pt]["B2"]["brier"] for pt in points.POINTS]))
    G = groupb.breakdowns(T, n_boot=20)
    assert set(G) == {"quantity", "test_year", "company_group", "claim_kind"}
    assert sum(G["quantity"][q]["t0"]["n_claims"] for q in ("level", "yoy_pct")) == 150
    assert set(G["test_year"]) <= {str(y) for y in range(2019, 2025)}                 # cells under 30 claims are left out
    seeds = dirs(tmp_path, "split") + dirs(tmp_path, "seed20261105") + dirs(tmp_path, "seed20261106")
    from src.predict import b2select
    S = b2select.seed_check(T, B2, seeds, n_boot=20)
    assert set(S["seeds"]) == {"20261104", "20261105", "20261106"}
    P = groupb.pooled_vs_split(T, n_boot=50)
    assert P["B2"]["verdict"] == "pooled" and P["B2"]["mean4"]["d_pooled_minus_split"][2] < 0      # much sharper pooled model
    assert P["B2p"]["verdict"] == "split"                                                           # no gain: the split stays
    d = P["B2"]["mean4"]
    assert d["d_pooled_minus_split"][0] == pytest.approx(d["brier_pooled"] - d["brier_split"])


def test_main_writes_aggregates_only(tmp_path, monkeypatch):
    M = tables(tmp_path)
    monkeypatch.setattr(groupb, "company_groups", lambda labels: pd.Series(
        np.where(np.arange(150) % 5 == 0, "original_50", "added_300"), index=[f"p{i}#1" for i in range(150)]))
    (tmp_path / "labels.parquet").write_bytes(b"stub")
    seeds = [f"{m}={d}" for m in ("B2", "B2p") for d in dirs(tmp_path, "split") + dirs(tmp_path, "seed20261105")
             + dirs(tmp_path, "seed20261106")]
    groupb.main(["--points-runs", *dirs(tmp_path, "split"), "--m411-run", str(tmp_path / "m411"), "--labels",
                 str(tmp_path / "labels.parquet"), "--seed-runs", *seeds, "--pooled-runs", *dirs(tmp_path, "pooled"),
                 "--bootstrap", "20", "--out", str(tmp_path / "out")])
    R = json.loads((tmp_path / "out" / "metrics.json").read_text())
    assert set(R["seed_check"]) == {"B2", "B2p"} and set(R["pooled_vs_split"]) == {"rule", "B2", "B2p"}
    assert R["counts"]["claims"] == 150 and R["counts"]["claims_by_company_group"] == {"added_300": 120, "original_50": 30}
    run = json.loads((tmp_path / "out" / "run.json").read_text())
    assert run["heldout_access_log_lines"]["before"] == run["heldout_access_log_lines"]["after"]
    assert not any(k in json.dumps(R) for k in M.proposition_id.unique())                             # no per-claim rows


def test_pooled_runs_must_be_pooled_and_cover_the_rows(tmp_path):
    tables(tmp_path)
    with pytest.raises(AssertionError, match="not a pooled run"):
        groupb.load(dirs(tmp_path, "split"), str(tmp_path / "m411"), dirs(tmp_path, "seed20261105"))
    with pytest.raises(AssertionError, match="exactly once"):
        groupb.load(dirs(tmp_path, "split"), str(tmp_path / "m411"), dirs(tmp_path, "pooled")[:1])


def test_b1_is_scored_at_t0_on_the_shared_claims_without_withdrawn_ones(tmp_path):
    tables(tmp_path)
    T = groupb.load(dirs(tmp_path, "split"), str(tmp_path / "m411"), [])
    t0 = T[T.point == "t0"].sort_values("i")
    B = t0[["proposition_id", "fold", "fulfilled"]].assign(withdrawn=False, p_fulfilled=0.8).iloc[:140].copy()
    B.loc[B.index[:10], "withdrawn"] = True                                     # left out, as group B leaves them out
    extra = pd.DataFrame({"proposition_id": ["only_in_b1#1"], "fold": [2019], "fulfilled": [1], "withdrawn": [False], "p_fulfilled": [0.5]})
    pd.concat([B, extra]).to_parquet(tmp_path / "b1.parquet")
    T1, cover = groupb.add_b1(T, str(tmp_path / "b1.parquet"))
    assert cover == {"b1_claims": 141, "b1_withdrawn": 10, "b1_withdrawn_left_out": 10, "b1_claims_kept": 131, "b2_t0_claims": 150,
                     "shared": 130, "b1_only": 1, "b2_only": 20}
    assert T1.loc[T1.point != "t0", "p_B1"].isna().all() and T1.p_B1.notna().sum() == 130
    R = groupb.b1_t0(T1, n_boot=20)
    assert R["n_claims"] == 130 and R["B1"]["brier"] == pytest.approx(np.mean((0.8 - T1[T1.p_B1.notna()].fulfilled.astype(int)) ** 2))
    assert set(R["B2"]) == {"brier", "d_vs_b0", "d_vs_b1"}
    B.loc[B.index[20], "fulfilled"] = not bool(B.loc[B.index[20], "fulfilled"])
    B.to_parquet(tmp_path / "b1_bad.parquet")
    with pytest.raises(AssertionError, match="outcome or fold"):
        groupb.add_b1(T, str(tmp_path / "b1_bad.parquet"))
