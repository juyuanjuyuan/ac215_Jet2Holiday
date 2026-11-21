"""Withdrawn claims in the M4-01 reruns (docs/experiments/ms4-predictor-protocol.md, section 2, as changed on 2026-11-21): group A's
`reported_value` handling (decision D-2 changed), group B's snapshots of a withdrawn claim (placed against the period's release, ended
before the withdrawal), and B1 with its withdrawn claims kept. Offline: synthetic label stores in temp dirs, no gitignored input."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from src.predict import dataset, dynamic, features, groupb, models, predictor
from src.resolve import split
from src.resolve.rule import point_tolerance, predicate

from .test_m401 import SMALL, _store, _workbook
from .test_predictor import LABEL_SCHEMA, lrow, rec

D, TD, T = dt.date, dt.timedelta, pd.Timestamp
V3_SCHEMA = LABEL_SCHEMA.append(pa.field("verdict_without_withdrawal", pa.string())) \
    .append(pa.field("resolved_at_without_withdrawal", pa.date32()))


def _v3_store(root) -> dict:
    """`test_m401._store` with label_store_v3's withdrawal columns: a withdrawn claim with a reported value has the verdict that value
    gives and a date 300 days after its withdrawal; one more withdrawn claim's value became public in 2025 (`w_late_value`)."""
    s = _store(root)
    rows = []
    for r in pq.read_table(s["labels"]).to_pylist():
        if r["verdict"] != "withdrawn":
            r.update(verdict_without_withdrawal=r["verdict"], resolved_at_without_withdrawal=r["resolved_at"])
        elif r["realized"] is None:
            r.update(verdict_without_withdrawal="indeterminate", resolved_at_without_withdrawal=None)
        else:
            tol = r["tolerance"] if r["tolerance"] is not None else point_tolerance(r["op"], r["quantity"], r["guided_low"])
            r.update(verdict_without_withdrawal=predicate(r["op"], r["guided_low"], r["guided_high"], r["realized"], tol)["verdict"],
                     resolved_at_without_withdrawal=r["resolved_at"] + TD(days=300))
        rows.append(r)
    late = lrow("w_late_value", f"{4:010d}", "acc-w_late_value", D(2024, 3, 6), "FY2024", "withdrawn", 106.0, D(2024, 5, 1),
                lo=100.0, hi=110.0, tol=0.0)
    rows.append({**late, "verdict_without_withdrawal": "fulfilled", "resolved_at_without_withdrawal": D(2025, 2, 1)})
    path = root / "labels_v3.parquet"
    pq.write_table(pa.Table.from_pylist(rows, schema=V3_SCHEMA), path)
    with open(s["records"][0], "a") as f:
        f.write(json.dumps(rec("w_late_value", "between", 100.0, 110.0, sent="s-w_late_value")) + "\n")
    return {**s, "labels": str(path), "labels_without_withdrawal_columns": s["labels"]}


@pytest.fixture(scope="module")
def v3(tmp_path_factory):
    return _v3_store(tmp_path_factory.mktemp("withdrawn_v3"))


def test_reported_value_gives_a_withdrawn_claim_its_value_from_the_day_that_value_became_public(v3):
    dn, cn, _, _ = dataset.development_claims(v3["labels"], v3["records"], "not_fulfilled")
    dr, cr, _, _ = dataset.development_claims(v3["labels"], v3["records"], "reported_value")
    w, n = dr[dr.withdrawn].set_index("proposition_id"), dn[dn.withdrawn].set_index("proposition_id")
    v = w[w.target.notna()]
    assert len(v) == cr["withdrawn"]["modelled_with_value_target"] > 5 and "modelled_with_value_target" not in cn["withdrawn"]
    # resolved on the day the value became public (after the withdrawal), never in 2025 or later, always a miss
    assert (v.resolved_at == v.reported_at).all() and (v.reported_at < T(2025, 1, 1)).all() and (v.fulfilled == 0).all()
    assert (n.loc[v.index, "resolved_at"] + pd.Timedelta(days=300) == v.resolved_at).all() and n.target.isna().all()
    assert cr["withdrawn"]["value_target_met_by_reported_value"] == int((v.verdict_without_withdrawal == "fulfilled").sum()) > 0
    # no value target: a value public in 2025 (the withdrawal date stays), or no reported value
    assert np.isnan(w.loc["w_late_value", "target"]) and w.loc["w_late_value", "resolved_at"] == T(2024, 5, 1)
    assert w.loc["w_late_value", "reported_at"] == T(2025, 2, 1) and np.isnan(w.loc["w_open_point", "target"])
    # every other claim is unchanged, and its reported_at is its resolved_at
    pd.testing.assert_frame_equal(dr[~dr.withdrawn].reset_index(drop=True), dn[~dn.withdrawn].reset_index(drop=True))
    assert (dn.reported_at[~dn.withdrawn] == dn.resolved_at[~dn.withdrawn]).all()
    # a store without the withdrawal columns: no value target, reported_at unknown for a withdrawn claim
    d0, c0, _, _ = dataset.development_claims(v3["labels_without_withdrawal_columns"], v3["records"], "reported_value")
    assert d0[d0.withdrawn].target.isna().all() and d0[d0.withdrawn].reported_at.isna().all()
    assert c0["withdrawn"]["modelled_with_value_target"] == 0


def test_a_reported_value_that_does_not_give_its_stored_verdict_stops_the_build(v3, tmp_path):
    t = pq.read_table(v3["labels"]).to_pylist()
    dr, _, _, _ = dataset.development_claims(v3["labels"], v3["records"], "reported_value")
    pid = dr[dr.withdrawn & dr.target.notna()].proposition_id.iloc[0]
    for r in t:
        if r["proposition_id"] == pid:
            r["verdict_without_withdrawal"] = {"fulfilled": "not_fulfilled", "not_fulfilled": "fulfilled"}[r["verdict_without_withdrawal"]]
    pq.write_table(pa.Table.from_pylist(t, schema=V3_SCHEMA), tmp_path / "bad.parquet")
    with pytest.raises(AssertionError, match="without the withdrawal"):
        dataset.development_claims(str(tmp_path / "bad.parquet"), v3["records"], "reported_value")
    dataset.development_claims(str(tmp_path / "bad.parquet"), v3["records"], "not_fulfilled")     # not read under not_fulfilled


def test_a_reported_value_run_fits_withdrawn_claims_with_a_value_and_scores_every_withdrawn_claim_as_a_miss(v3, tmp_path):
    out = {}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(models, "CONFIG", SMALL)
        mp.setattr(split, "ACCESS_LOG", tmp_path / "heldout_access.jsonl")
        mp.setattr(features.pd, "read_excel", lambda path, engine=None: _workbook())
        for mode in ("not_fulfilled", "reported_value"):
            out[mode] = tmp_path / mode
            assert predictor.main(["--labels", v3["labels"], "--processed-dir", v3["processed"], "--records", *v3["records"],
                                   "--bootstrap", "50", "--withdrawn", mode, "--out", str(out[mode])]) == 0
    rn, rr = (json.loads((out[m] / "run.json").read_text()) for m in ("not_fulfilled", "reported_value"))
    assert rr["withdrawn"] == {"handling": "reported_value", "rule": predictor.WITHDRAWN_RULE["reported_value"]}
    assert rr["final_model"]["n_train"] + rr["final_model"]["n_calibrate"] > rn["final_model"]["n_train"] + rn["final_model"]["n_calibrate"]
    mn, mr = (json.loads((out[m] / "metrics.json").read_text())["pooled"] for m in ("not_fulfilled", "reported_value"))
    assert mr["n"] == mn["n"] and mr["n_withdrawn"] == mn["n_withdrawn"] > 0 and mr["n_value"] > mn["n_value"] == mn["n"] - mn["n_withdrawn"]
    assert mr["share_fulfilled"] == mn["share_fulfilled"]                         # the binary labels do not change
    R = pd.read_parquet(out["reported_value"] / "rolling.parquet")
    assert (R.fulfilled[R.withdrawn] == 0).all() and R.target[R.withdrawn].notna().any() and R.target[R.withdrawn].isna().any()
    n = rr["counts"]["development"]["withdrawn"]["modelled_with_value_target"]
    assert f"({n} claims; decision D-2 as changed on 2026-11-21)" in (out["reported_value"] / "model_card.md").read_text()
    rules = sorted(set(pd.read_parquet(v3["labels"]).rule_version.dropna()))   # the card names the label rows' rule, not a constant
    assert rr["inputs"]["rule_version"] == rules
    assert f"(rule `{', '.join(rules)}`)" in (out["reported_value"] / "model_card.md").read_text()


# ---- group B: a withdrawn claim's snapshots -----------------------------------------------------------------------------------------

A = "0000000001"


def _claims():
    """c0 decided; w1 withdrawn on 2019-04-15, its value public 2020-02-20 and an earnings 8-K on 2020-02-03; w2 withdrawn on
    2019-09-30, value public 2019-11-05, no 8-K; w3 withdrawn on 2019-05-01, no reported value and no 8-K."""
    X = pd.DataFrame({
        "proposition_id": ["c0", "w1", "w2", "w3"], "cik": [A] * 4, "target_label": ["FY2019", "FY2019", "FY2019Q3", "FY2019Q2"],
        "t0_date": [T("2019-02-01"), T("2019-02-01"), T("2019-08-01"), T("2019-02-15")],
        "resolved_at": [T("2020-02-20"), T("2019-04-15"), T("2019-09-30"), T("2019-05-01")],
        "reported_at": [T("2020-02-20"), T("2020-02-20"), T("2019-11-05"), pd.NaT],
        "withdrawn": [False, True, True, True], "fulfilled": [1, 0, 0, 0]})
    dim = pd.DataFrame({"cik": [A], "fye_month": [12]})
    return X, dynamic.calendar(X, dim, {(A, 2019, 4): T("2020-02-03")})


def test_a_withdrawn_claims_release_is_the_periods_not_its_withdrawal():
    X, cal = _claims()
    assert cal.loc[0, ["release", "release_basis"]].tolist() == [T("2020-02-03"), "release"]
    assert cal.loc[1, ["release", "release_basis"]].tolist() == [T("2020-02-03"), "release"]     # not 2019-04-15
    assert cal.loc[2, ["release", "release_basis"]].tolist() == [T("2019-11-05"), "xbrl"]        # its reported value, not 2019-09-30
    assert pd.isna(cal.loc[3, "release"]) and pd.isna(cal.loc[3, "release_basis"])
    X2 = X.drop(columns="reported_at")                                                        # claims without the column: as before
    assert dynamic.calendar(X2, pd.DataFrame({"cik": [A], "fye_month": [12]}), {(A, 2019, 4): T("2020-02-03")}).loc[1, "release"] \
        == T("2019-04-15")


def test_a_withdrawn_claim_is_open_only_before_its_withdrawal_and_one_without_a_release_is_left_out():
    X, cal = _claims()
    X1, cal1, n = dynamic.drop_without_release(X, cal)
    assert n == 1 and list(X1.proposition_id) == ["c0", "w1", "w2"] and list(cal1.index) == list(X1.index)
    S = dynamic.snapshots(X1, cal1)
    w1, w2, c0 = (S[S.i == i] for i in (1, 2, 0))
    assert (w1.tau < T("2019-04-15")).all() and w1.is_t0.any() and set(w1.point.dropna()) == {"t0"}
    assert (w2.tau < T("2019-09-30")).all() and "90" in set(w2.point.dropna()) and "30" not in set(w2.point.dropna())
    assert set(c0.point.dropna()) >= {"t0", "90", "30", "7"}
    # the snapshots that remain are the ones the claim would have without the withdrawal, up to the day before it
    full = dynamic.snapshot_dates(X1.t0_date[2], cal1.release[2])
    assert list(w2.tau) == [t for t, _ in full if t < T("2019-09-30")]
    bad = cal.copy()
    bad.loc[0, "release"] = pd.NaT
    with pytest.raises(AssertionError, match="not withdrawn"):
        dynamic.drop_without_release(X, bad)


# ---- group B: B1 and the runs' withdrawn handling --------------------------------------------------------------------------------------

def test_b1_keeps_its_withdrawn_claims_when_the_group_b_runs_keep_them(tmp_path):
    Tt = pd.DataFrame({"i": [0, 1, 2, 0], "point": ["t0", "t0", "t0", "30"], "proposition_id": ["a", "b", "w", "a"],
                       "fold": [2020] * 4, "fulfilled": [1, 0, 0, 1], "cik": ["1", "2", "3", "1"]})
    pd.DataFrame({"proposition_id": ["a", "b", "w"], "fold": [2020] * 3, "fulfilled": [1, 0, 0], "withdrawn": [False, False, True],
                  "p_fulfilled": [0.9, 0.4, 0.3]}).to_parquet(tmp_path / "b1.parquet")
    kept, ck = groupb.add_b1(Tt, str(tmp_path / "b1.parquet"), keep_withdrawn=True)
    left, cl = groupb.add_b1(Tt, str(tmp_path / "b1.parquet"))
    assert kept.p_B1.tolist()[:3] == [0.9, 0.4, 0.3] and np.isnan(left.p_B1.iloc[2]) and np.isnan(kept.p_B1.iloc[3])
    assert (ck["shared"], ck["b1_withdrawn"], ck["b1_withdrawn_left_out"]) == (3, 1, 0)
    assert (cl["shared"], cl["b1_withdrawn"], cl["b1_withdrawn_left_out"], cl["b2_only"]) == (2, 1, 1, 1)
    for name, handling in (("old", None), ("new", "not_fulfilled")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "run.json").write_text(json.dumps({"config": {} if handling is None else {"withdrawn": handling}}))
    groupb.check_withdrawn([str(tmp_path / "old")], "drop")
    groupb.check_withdrawn([str(tmp_path / "new")], "not_fulfilled")
    with pytest.raises(AssertionError, match="withdrawn handling"):
        groupb.check_withdrawn([str(tmp_path / "old"), str(tmp_path / "new")], "not_fulfilled")
