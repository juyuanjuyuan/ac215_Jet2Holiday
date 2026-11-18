"""Offline tests of the per-point models (src/predict/points.py) with a stub classifier: no TabPFN weights, no licensed data."""
import numpy as np
import pandas as pd

from src.predict import consensus, dynamic, points, price

QN = dynamic.q_nums("base")


class Stub:
    """Predicts the training base rate; remembers what it was fitted on."""

    def __init__(self, cat_idx, seed):
        self.cat_idx, self.seed = cat_idx, seed

    def fit(self, Z, y):
        self.Z, self.rate, self.classes_ = Z, float(np.mean(y)), np.array([0, 1])
        return self

    def predict_proba(self, Z):
        return np.column_stack([np.full(len(Z), 1 - self.rate), np.full(len(Z), self.rate)])


def synthetic(n_per_year=40, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for y in range(2014, 2021):
        for j in range(n_per_year):
            t0 = pd.Timestamp(y, 1, 10) + pd.Timedelta(days=int(j * 8))
            rows.append({"t0_date": t0, "resolved_at": t0 + pd.Timedelta(days=120), "year": t0.year, "cik": f"{j % 9:010d}",
                         "proposition_id": f"p{y}_{j}", "target_is_fy": bool(j % 3 == 0), "fulfilled": bool(rng.random() < 0.7 + 0.2 * (j % 3 == 0)),
                         "quantity": ["revenue", "growth"][j % 2], "op": ["between", "at_least"][j % 2], "doc_type": "8-K",
                         "conditionality": "none"})
    X = pd.DataFrame(rows)
    cols = sorted(set(dynamic.FY_NUMS) | set(QN) | set(consensus.CONS) | set(price.PX))
    D = []
    for pt, days in (("t0", 120), ("90", 90), ("30", 30), ("7", 7)):
        d = X[["proposition_id", "cik", "year", "target_is_fy", "fulfilled"] + dynamic.CATS].copy()
        d["i"], d["point"], d["tau"] = X.index, pt, X.resolved_at - pd.Timedelta(days=days)
        d["g_n_update"] = 0
        for c in cols:
            d[c] = rng.normal(size=len(d))
        d.loc[d.index % 11 == 0, "c_rel"] = np.nan
        D.append(d)
    D = pd.concat(D, ignore_index=True)
    return D, X


def test_no_analyst_models_hold_no_consensus_feature():
    sp = points.specs(QN)
    for m in points.NO_ANALYST:
        assert not set(consensus.CONS) & set(sp[m][0] + sp[m][1])
    for m in ("tpf_cons", "tpfnt_both"):
        assert set(consensus.CONS) <= set(sp[m][0]) and set(consensus.CONS) <= set(sp[m][1])
    assert set(price.PX) <= set(sp["tpfnt_dyn_px"][0]) and set(price.PX) <= set(sp["tpfnt_dyn_px"][1])
    for m in ("tpfnt_dyn_px", "tpfnt_both", "tpfnt_dyn"):
        assert not set(points.NT_DROP) & set(sp[m][1])


def test_fold_tables_use_labels_public_before_the_test_year():
    D, X = synthetic()
    tr, ca, te = points.tables(D, X, "30", 2019)
    assert (X.loc[tr.i, "resolved_at"] < pd.Timestamp(2018, 1, 1)).all()
    assert ((X.loc[ca.i, "resolved_at"] >= pd.Timestamp(2018, 1, 1)) & (X.loc[ca.i, "resolved_at"] < pd.Timestamp(2019, 1, 1))).all()
    assert (X.loc[te.i, "year"] == 2019).all()
    for t in (tr, ca, te):
        assert not t.i.duplicated().any() and (t.point == "30").all()


def test_full_year_claims_use_the_full_year_context():
    D, X = synthetic()
    tr, ca, te = points.tables(D, X, "30", 2019)
    pc, pt = points.fit_predict(points.specs(QN)["tpfnt_both"], tr, ca, te, factory=Stub)
    fy = te.target_is_fy.astype(bool).to_numpy()
    assert np.allclose(pt[fy], tr[tr.target_is_fy.astype(bool)].fulfilled.mean())    # full-year context only
    assert np.allclose(pt[~fy], tr.fulfilled.mean())                                    # all training claims
    assert np.allclose(pc[ca.target_is_fy.astype(bool).to_numpy()], tr[tr.target_is_fy.astype(bool)].fulfilled.mean())


def test_unseen_category_level_becomes_nan():
    D, X = synthetic()
    tr = D[(D.point == "30") & (D.year < 2018)]
    m = points.TabPFNKind(["c_rel"], factory=Stub).fit(tr)
    row = tr.iloc[[0]].assign(quantity="a level never seen")
    Z = m._design(row)
    assert np.isnan(Z[0, 1]) and not np.isnan(m._design(tr.iloc[[0]])[0, 1])
    assert m.clf.cat_idx == [1, 2]                                    # doc_type and conditionality are one level here: dropped
    assert points.TabPFNKind(["c_rel"], factory=Stub, stable=False).fit(tr).clf.cat_idx == [1, 2, 3, 4]


def test_columns_without_variation_in_the_context_are_settled_from_the_context_alone():
    D, X = synthetic()
    tr = D[(D.point == "30") & (D.year < 2018)].copy()
    tr["flat"], tr["gappy"], tr["empty"] = 2.0, np.where(np.arange(len(tr)) % 3 == 0, np.nan, 5.0), np.nan
    m = points.TabPFNKind(["c_rel", "flat", "gappy", "empty"], factory=Stub).fit(tr)
    assert m.nums == ["c_rel", "gappy"] and m.indicators == ["gappy"] and set(m.dropped) == {"flat", "empty", "doc_type", "conditionality"}
    new = tr.iloc[:4].assign(flat=7.0, gappy=[9.0, np.nan, 5.0, 1.0], empty=3.0, doc_type="10-Q")
    Z = m._design(new)
    assert Z.shape == (4, 4) and Z[:, 1].tolist() == [0.0, 1.0, 0.0, 0.0]            # the indicator: missing or not
    assert np.array_equal(m._design(new.iloc[[1]]), Z[[1]])                           # a row's design ignores the other rows
    old = points.TabPFNKind(["c_rel", "flat", "gappy", "empty"], factory=Stub, stable=False).fit(tr)
    assert old.nums == ["c_rel", "flat", "gappy", "empty"] and not old.indicators and not old.dropped


def test_run_and_headline_with_a_stub():
    D, X = synthetic()
    T = points.run(D, X, QN, years=(2019, 2020), factory=Stub, b0=False, log=lambda m: None)
    assert set(T.point) == set(points.POINTS) and T.filter(like="p_").notna().all().all()
    assert len(T) == 4 * X.year.isin([2019, 2020]).sum()
    T["p_consensus"] = np.clip(T.p_tpf_cons + 0.05, 0, 1)          # a worse B0, to exercise the comparison
    M = points.metrics(T, n_boot=50)
    h = M["headline"]
    assert {"P1 tpfnt_dyn_px - consensus", "P1 tpfnt_dyn_px - tpf_cons", "P2 tpfnt_both - consensus", "P2 tpfnt_both - tpf_cons"} <= set(h)
    assert set(h["beats"]) == {k for k, v in h.items() if isinstance(v, list)}
    assert M["all"]["30"]["n_claims"] == T[(T.point == "30") & T.c_rel.notna()].i.nunique()
