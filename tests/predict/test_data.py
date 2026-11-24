"""Development set: held-out rows never read, purge, first-issue de-duplication, conflict handling, counts."""
import pandas as pd
import pytest

from src.predict import data
from tests.predict.conftest import D, base_rows, row, write


def test_reader_never_loads_held_out_rows(resolved):
    rows = data.read_development(resolved)
    assert (rows["t0_date"] < pd.Timestamp(data.DEV_END)).all()
    assert "9999999999" not in set(rows["cik"])
    assert not rows["proposition_id"].isin(["t1", "t2"]).any()  # t2 has t0 exactly on the boundary
    assert rows["realized"].dropna().abs().max() < 1e6


def test_build_claims_counts_purge_and_dedup(resolved):
    claims, counts = data.build_claims(data.read_development(resolved))
    assert counts["rows_read"] == 11
    assert counts["indeterminate_by_reason"] == {"non_gaap_basis": 1}
    assert counts["scored_rows"] == 10 and counts["purged_rows"] == 1 and counts["kept_rows"] == 9
    assert counts["claims"] == 7
    assert not claims["proposition_id"].isin(["p1", "a4b", "a4c"]).any()
    assert (claims["resolved_at"] < pd.Timestamp(data.DEV_END)).all()


def test_first_issue_is_kept(resolved):
    claims, _ = data.build_claims(data.read_development(resolved))
    a4 = claims[(claims.cik == "0000000001") & (claims.target_label == "FY2019")]
    assert len(a4) == 1
    assert a4.iloc[0]["proposition_id"] == "a4" and a4.iloc[0]["t0_date"] == pd.Timestamp(2019, 3, 1)
    assert a4.iloc[0]["n_mentions"] == 3


def test_conflicting_duplicates_are_dropped_and_counted(tmp_path):
    rows = base_rows() + [row("c1", "0000000003", "C-19-1", D(2019, 1, 1), "FY2019", "fulfilled", 106.0, D(2020, 1, 1)),
                          row("c2", "0000000003", "C-19-2", D(2019, 4, 1), "FY2019", "not_fulfilled", 99.0, D(2020, 1, 1))]
    claims, counts = data.build_claims(data.read_development(write(rows, tmp_path / "r.parquet")))
    assert counts["conflicting_rows"] == 2 and counts["conflicting_claims"] == 1
    assert "0000000003" not in set(claims["cik"])


def test_scored_rows_without_a_quantity_are_counted_and_left_out(tmp_path):
    """label_store_v5 scores non-numeric statements too (no quantity, no bounds): counted, never a claim, no failure."""
    nn = dict(quantity=None, op=None, lo=None, hi=None)
    rows = base_rows() + [row("n1", "0000000001", "A-19-3", D(2019, 7, 1), "FY2019", "fulfilled", None, D(2020, 2, 1), **nn),
                          row("n2", "0000000001", "A-19-4", D(2019, 8, 1), "FY2020", "not_fulfilled", None, D(2020, 3, 1), **nn)]
    claims, counts = data.build_claims(data.read_development(write(rows, tmp_path / "r.parquet")))
    assert counts["scored_rows"] == 12 and counts["scored_rows_without_quantity"] == 2
    assert counts["purged_rows"] == 1 and counts["kept_rows"] == 9 and counts["claims"] == 7 and counts["conflicting_rows"] == 0
    assert not claims["proposition_id"].isin(["n1", "n2"]).any() and claims["quantity"].notna().all()


def test_build_claims_refuses_held_out_rows(resolved):
    rows = data.read_development(resolved)
    bad = pd.concat([rows, rows.iloc[[0]].assign(t0_date=pd.Timestamp(2025, 2, 1))])
    with pytest.raises(AssertionError):
        data.build_claims(bad)


def test_training_mask_is_purged_at_the_fold_start(resolved):
    claims, _ = data.build_claims(data.read_development(resolved))
    for y in data.EVAL_YEARS:
        train = claims[data.training_mask(claims, y)]
        start = pd.Timestamp(year=y, month=1, day=1)
        assert (train["t0_date"] < start).all() and (train["resolved_at"] < start).all()
    # a2 is issued in 2017 but resolved in 2018-02: not in the 2018 training set
    assert "a2" not in set(claims[data.training_mask(claims, 2018)]["proposition_id"])
