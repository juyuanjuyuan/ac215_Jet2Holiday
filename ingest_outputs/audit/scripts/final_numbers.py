import csv, json
from collections import Counter
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from common import AUDIT, load_inventory
ET = ZoneInfo("America/New_York")
NINE = {"ALXN", "ATVI", "CELG", "CERN", "DISH", "ESRX", "FOXA", "SIRI", "WBA"}
raw = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
amb = []; off = Counter(); wk = Counter(); n = Counter()
for r in raw:
    p = datetime.strptime(r["published_at"], "%Y-%m-%dT%H:%M:%S.000Z")
    if r["ticker"] in NINE:
        a0 = p.replace(tzinfo=ET, fold=0).astimezone(timezone.utc); a1 = p.replace(tzinfo=ET, fold=1).astimezone(timezone.utc)
        if a0 != a1 or a0.astimezone(ET).replace(tzinfo=None) != p: amb.append((r["ticker"], r["accession"], r["published_at"]))
        et = p  # already ET wall clock
    else:
        et = p.replace(tzinfo=timezone.utc).astimezone(ET).replace(tzinfo=None)
    n[r["source_type"]] += 1
    if not (6 <= et.hour < 22): off[r["source_type"]] += 1
    if et.weekday() >= 5: wk[r["source_type"]] += 1
print("DST ambiguous/non-existent local times among the nine's filings (all 457):", amb)
print("accepted outside 06:00-22:00 ET (corrected):", dict(off), "of", dict(n))
print("accepted on Sat/Sun (corrected):", dict(wk))
