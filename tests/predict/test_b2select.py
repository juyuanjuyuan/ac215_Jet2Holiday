"""Offline tests of the B2 choice (src/predict/b2select.py) on synthetic prediction tables."""
import json

import numpy as np
import pandas as pd
import pytest

from src.predict import b2select, points


def tables(tmp_path, n=120, seed=0):
    rng = np.random.default_rng(seed)
    y = rng.random(n) < 0.75
    rows = []
    for pt in points.POINTS:
        for i in range(n):
            rows.append({"i": i, "point": pt, "cik": f"{i % 15:010d}", "fold": 2019 + i % 6, "target_is_fy": i % 2 == 0,
                         "g_n_update": int(i % 3 == 0), "fulfilled": bool(y[i]), "b2_p": 0.75, "b2_kind_p": 0.7 + 0.1 * (i % 2)})
    M = pd.DataFrame(rows)
    yy = M.fulfilled.astype(float).to_numpy()
    noise = rng.normal(0, 1, len(M))
    sharp = lambda k: np.clip(0.75 + k * (yy - 0.75) + 0.05 * noise, 0.01, 0.99)
    M["p_dynamic"] = sharp(0.3)
    (tmp_path / "m411").mkdir()
    M.to_parquet(tmp_path / "m411" / "rolling_dynamic.parquet")
    P = M[["i", "point", "fulfilled"]].assign(p_base=M.b2_kind_p, p_tpfnt_dyn=sharp(0.4), p_tpfnt_both=sharp(0.6),
                                             p_tpf_cons=sharp(0.9), p_consensus=sharp(0.1))
    (tmp_path / "pts").mkdir()
    P.to_parquet(tmp_path / "pts" / "points_predictions.parquet")
    M[["i", "point", "fulfilled"]].assign(p_stack_x=sharp(0.5)).to_parquet(tmp_path / "stack.parquet")
    return M


def test_rule_picks_the_lowest_mean_brier_and_the_best_public_model(tmp_path):
    tables(tmp_path)
    T = b2select.load([str(tmp_path / "pts")], str(tmp_path / "m411"), str(tmp_path / "stack.parquet"))
    assert sorted(c for c in T.columns if c.startswith("p_")) == ["p_lgbm_dyn", "p_stack_x", "p_tpfnt_both", "p_tpfnt_dyn"]  # B1 is no candidate
    M = b2select.evaluate(T, n_boot=50)
    assert M["B2"] == "tpfnt_both" and M["B2p"] == "tpfnt_dyn"
    assert M["ranking"] == sorted(M["mean4"], key=M["mean4"].get)
    r = M["points"]["30"]["models"]["tpfnt_both"]
    assert r["display"] == (r["d_vs_b0"][2] < 0 and r["ece"] <= M["points"]["30"]["ece_b0"] + b2select.DISPLAY_ECE_MARGIN)
    G = b2select.by_group(T, ["tpfnt_both"], n_boot=20)
    assert G["full_year"]["30"]["n_claims"] == T[(T.point == "30") & T.target_is_fy].i.nunique()
    assert G["not_revised"]["30"]["n_claims"] == T[(T.point == "30") & (T.g_n_update == 0)].i.nunique()


def test_sources_must_agree(tmp_path):
    tables(tmp_path)
    P = pd.read_parquet(tmp_path / "pts" / "points_predictions.parquet")
    P.loc[0, "fulfilled"] = not P.loc[0, "fulfilled"]
    P.to_parquet(tmp_path / "pts" / "points_predictions.parquet")
    with pytest.raises(AssertionError, match="differ"):
        b2select.load([str(tmp_path / "pts")], str(tmp_path / "m411"), None)


def test_seed_check(tmp_path):
    M = tables(tmp_path)
    T = b2select.load([str(tmp_path / "pts")], str(tmp_path / "m411"), None)
    yy = M.fulfilled.astype(float).to_numpy()
    dirs = []
    for s, k in ((20261104, 0.6), (20261105, 0.58)):
        d = tmp_path / f"seed{s}"
        d.mkdir()
        M[["i", "point"]].assign(p_tpfnt_both=np.clip(0.75 + k * (yy - 0.75), 0.01, 0.99)).to_parquet(d / "points_predictions.parquet")
        (d / "run.json").write_text(json.dumps({"config": {"seed": s}}))
        dirs.append(str(d))
    S = b2select.seed_check(T, "tpfnt_both", dirs, n_boot=50)
    assert set(S["seeds"]) == {"20261104", "20261105"} and S["stable"]
    half = tmp_path / "seed20261106"                  # one seed split over two runs is pooled
    for k, part in enumerate((M.i < 60, M.i >= 60)):
        d = tmp_path / f"seed20261106_{k}"
        d.mkdir()
        M.loc[part, ["i", "point"]].assign(p_tpfnt_both=np.clip(0.75 + 0.6 * (yy[part] - 0.75), 0.01, 0.99)).to_parquet(d / "points_predictions.parquet")
        (d / "run.json").write_text(json.dumps({"config": {"seed": 20261106}}))
    S3 = b2select.seed_check(T, "tpfnt_both", [str(tmp_path / "seed20261106_0"), str(tmp_path / "seed20261106_1")], n_boot=50)
    assert set(S3["seeds"]) == {"20261106"} and not half.exists()
    assert S3["seeds"]["20261106"]["mean4"] == pytest.approx(S["seeds"]["20261104"]["mean4"])
    assert all(v >= 0 for v in S["brier_spread"].values())
