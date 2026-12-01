"""M4-04.7: is day 0 of the event table the day the price moves? For the development events of each family, the mean absolute
market-adjusted return by session relative to day 0. Development rows only; prints aggregates (no per-company value).

    PYTHONPATH=. uv run --project src/eval --frozen python docs/evidence/ms4/trading/tests/event_day_check.py \
        ingest_outputs/raw_cache/raw/crsp ingest_outputs/raw_cache/raw/kenfrench/factors-daily > docs/evidence/ms4/trading/tests/event_day_check.txt
"""
import sys

import numpy as np

from src.eval import sessions
from src.eval import trading_tests as tt

EVENTS = "docs/evidence/ms4/trading/events.parquet"
OFFSETS = list(range(-3, 5))
MIN_EVENTS = 30

ev, _ = tt.read_events(EVENTS, "docs/evidence/ms4/trading/manifest.json")
cal = sessions.Sessions()
dev = tt.rows_of(ev, "development")
dev = dev[dev.t1_cov == "covered"]
prices, _ = tt.read_returns(sys.argv[1], dev.cik.unique())
F, folder = tt.read_factors(sys.argv[2])
market = F.mktrf + F.rf
print(f"development events (company x day 0) with Test 1 coverage; factor snapshot {folder}")
print("mean |return - market return|, %, by session relative to day 0")
print(f"{'family':14s}{'release_basis':18s}{'events':>7s}  " + "  ".join(f"{k:+5d}" for k in OFFSETS))
for (family, basis), g in dev.groupby(["family", "release_basis"]):
    g = g.drop_duplicates(["cik", "day0"])
    if len(g) < MIN_EVENTS:
        continue
    rows = []
    for r in g.itertuples(index=False):
        days = cal.days[[cal.position(r.day0) + k for k in OFFSETS]]
        rows.append(prices[r.cik][r.permno][0].reindex(days).to_numpy(float) - market.reindex(days).to_numpy())
    a = np.abs(np.array(rows))
    print(f"{family:14s}{basis:18s}{len(g):7d}  " + "  ".join(f"{100 * np.nanmean(a[:, j]):5.2f}" for j in range(len(OFFSETS))))
