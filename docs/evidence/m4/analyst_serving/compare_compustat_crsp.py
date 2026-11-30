"""M4-11.6: Compustat daily returns (src/predict/compustat.py) against CRSP's, both read by price.load_returns. Aggregates only
(no licensed row leaves the machine).

    PYTHONPATH=. uv run --project src/predict python docs/evidence/m4/analyst_serving/compare_compustat_crsp.py <crsp dir> <compustat dir>
"""
import sys

import numpy as np

from src.predict import price

C, P = price.load_returns(sys.argv[1]), price.load_returns(sys.argv[2])
print(f"CRSP: {C.cik.nunique()} companies, {len(C):,} rows, last {C.date.max().date()}")
print(f"Compustat: {P.cik.nunique()} companies, {len(P):,} rows, last {P.date.max().date()}")
M = C.merge(P, on=["cik", "date"], suffixes=("_c", "_p"))
M = M[M.ret_c.notna() & M.ret_p.notna()]
d = (M.ret_c - M.ret_p).abs()
print(f"overlap: {len(M):,} company-days, {M.cik.nunique()} companies")
print(f"|return difference|: median {d.median():.2e}; share < 1e-4 {(d < 1e-4).mean():.4f}; share < 1e-3 {(d < 1e-3).mean():.4f}; "
      f"correlation {np.corrcoef(M.ret_c, M.ret_p)[0, 1]:.5f}")
by = M.assign(d=d).groupby("cik").d.apply(lambda x: (x < 1e-3).mean()).sort_values()
print(f"companies with under 95% of days within 1e-3: {int((by < 0.95).sum())} {by[by < 0.95].round(3).to_dict()}")
print(f"companies in CRSP without Compustat rows: {sorted(set(C.cik) - set(P.cik))}")
