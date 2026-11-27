"""M4-11.6: Compustat daily rows -> price.py's layout (src/predict/compustat.py), offline."""
import numpy as np
import pandas as pd
import pytest

from src.predict import compustat, price


def rows():
    return pd.DataFrame({"cik": "0000320193", "gvkey": "001690", "iid": "01",
                         "datadate": pd.to_datetime(["2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20"]),
                         "prccd": [100.0, 50.0, 55.0, 55.0], "ajexdi": [2.0, 1.0, 1.0, 1.0],      # a 2-for-1 split on 11-18 (the factor is larger before it)
                         "trfd": [1.0, None, 1.0, 1.01], "cshoc": [10.0, 20.0, 20.0, 20.0], "sic": "3663"})


def test_returns_use_the_total_return_index():
    out = compustat.returns(rows())
    assert list(out.columns) == ["cik10", "permno", "dlycaldt", "dlyret", "siccd", "dlycap"]
    r = out.dlyret.to_numpy()
    assert np.isnan(r[0])                                  # no previous day
    assert r[1] == pytest.approx(0.0)                      # the split is not a return (price / ajexdi); trfd carried forward
    assert r[2] == pytest.approx(0.10) and r[3] == pytest.approx(0.01)   # a price move, then the total return factor alone
    assert out.permno.iloc[0] == 169001 and out.dlycap.iloc[1] == 1000.0 and out.siccd.iloc[0] == 3663


def test_layout_is_read_by_price_py(tmp_path):
    counts = compustat.write_layout(compustat.returns(rows()), tmp_path, "2026-11-24")
    assert counts == {"companies": 1, "rows": 4, "first": "2026-11-17", "last": "2026-11-20"}
    R = price.load_returns(tmp_path)
    assert list(R.columns) == ["cik", "date", "ret", "siccd"] and len(R) == 4
    assert R.set_index("date").ret[pd.Timestamp("2026-11-19")] == pytest.approx(0.10)
