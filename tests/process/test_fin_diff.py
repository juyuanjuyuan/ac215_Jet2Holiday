"""src/process/qc_fin_diff.py (ADR-0030 gate 2, ADR-0044 G3), offline on small synthetic fin_periods tables."""
import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from src.process import qc_fin_diff as fd

D = dt.date


def table(rows):
    base = {"period_type": "Q", "revenue_concept": "Revenues", "gross_margin": 0.4, "revenue_yoy": np.nan, "gm_note": None}
    return pd.DataFrame([{**base, **r} for r in rows])


OLD = [
    {"cik": "A", "period_start": D(2018, 1, 1), "period_end": D(2018, 3, 31), "revenue_first_reported": 100.0},
    {"cik": "A", "period_start": D(2019, 1, 1), "period_end": D(2019, 3, 31), "revenue_first_reported": 110.0, "revenue_yoy": 0.1},
    {"cik": "B", "period_start": D(2018, 1, 1), "period_end": D(2018, 3, 31), "revenue_first_reported": 50.0},
]


def test_new_columns_only_is_g3_ok_and_missing_equals_missing():
    old = table(OLD)
    new = old.assign(capex_first_reported=1.0)
    res = fd.diff(new, old)
    assert res["changes"] == [] and res["g3_violations"] == [] and res["revenue_rows"] == []


def test_revenue_change_and_its_cascade_are_allowed_in_that_company():
    old = table(OLD)
    new = old.copy()
    new.loc[0, "revenue_first_reported"] = 102.0          # the R2 guard picked another concept in A
    new.loc[0, "revenue_concept"] = "RevenueFromContractWithCustomerExcludingAssessedTax"
    new.loc[1, "revenue_yoy"] = 110 / 102 - 1             # cascades to A's next year
    res = fd.diff(new, old)
    assert res["revenue_companies"] == ["A"] and len(res["revenue_rows"]) == 1
    assert res["g3_violations"] == []


@pytest.mark.parametrize("edit", ["gm_change", "row_added", "row_removed"])
def test_any_other_change_is_a_g3_violation(edit):
    old = table(OLD)
    new = old.copy()
    if edit == "gm_change":
        new.loc[2, "gross_margin"] = 0.41
    elif edit == "row_added":
        new = pd.concat([new, table([{"cik": "B", "period_start": D(2019, 1, 1), "period_end": D(2019, 3, 31),
                                      "revenue_first_reported": 55.0}])], ignore_index=True)
    else:
        new = new.drop(index=2).reset_index(drop=True)
        new = pd.concat([new, table([{"cik": "B", "period_start": D(2017, 1, 1), "period_end": D(2017, 3, 31),
                                      "revenue_first_reported": 45.0}])], ignore_index=True)
    assert fd.diff(new, old)["g3_violations"] == ["B"]


def test_a_company_present_in_one_run_only_is_a_hold_change_not_a_violation():
    old = table(OLD)
    new = pd.concat([old, table([{"cik": "C", "period_start": D(2018, 1, 1), "period_end": D(2018, 3, 31),
                                  "revenue_first_reported": 9.0}])], ignore_index=True)
    res = fd.diff(new, old)
    assert res["only_in_new_companies"] == ["C"] and res["g3_violations"] == []


def test_cli_writes_the_lists_and_exits_1_on_a_violation(tmp_path):
    old = table(OLD)
    new = old.copy()
    new.loc[2, "gross_margin"] = 0.5
    (tmp_path / "old").mkdir()
    (tmp_path / "new").mkdir()
    old.to_parquet(tmp_path / "old" / "fin_periods.parquet")
    new.to_parquet(tmp_path / "new" / "fin_periods.parquet")
    pd.DataFrame([{"cik": "B", "ticker_2015": "BBB"}]).to_parquet(tmp_path / "new" / "dim_company.parquet")
    out = tmp_path / "out"
    assert fd.main(["--new", str(tmp_path / "new"), "--old", str(tmp_path / "old"), "--out", str(out)]) == 1
    s = json.loads((out / "summary.json").read_text())
    assert s["adr_0044_g3"] == {"ok": False, "violating_companies": ["BBB"]}
    assert s["changed_cells_by_column"] == {"gross_margin": 1}
    assert "gross_margin" in (out / "column_changes.csv").read_text()


def test_the_new_run_must_keep_every_old_column():
    old = table(OLD)
    with pytest.raises(SystemExit, match="lacks columns"):
        fd.diff(old.drop(columns=["gross_margin"]), old)
