"""Compare a manifest.csv with the `created` outcome of run reports.
usage: check_manifest_vs_reports.py manifest.csv report1.json [report2.json ...]
Expected (per ticker, source_type) filing counts come from each report's `expected` (last report wins per ticker
for expected-of-record; stored counts are compared to the SUM of created filings across reports is not derivable
per ticker from stats alone, so we compare stored filings with the report `expected` and total created with total rows)."""
import csv, json, sys, re
from collections import Counter
man = list(csv.DictReader(open(sys.argv[1])))
reports = [json.load(open(p)) for p in sys.argv[2:]]
stored = Counter((r["ticker"], r["source_type"]) for r in man)
exp = Counter()
for rep in reports:
    for t, d in rep["expected"].items():
        for k, v in d.items():
            exp[(t, k)] = max(exp[(t, k)], v)   # same universe each run; runs later in time can only see more filings
bad = 0
for key in sorted(set(exp) | {k for k in stored if k[1] in ("10-K", "10-Q", "8-K-2.02")}):
    s, e = stored.get(key, 0), exp.get(key, 0)
    if s != e:
        bad += 1; print("MISMATCH", key, "stored", s, "expected", e)
print("filing (ticker,form) cells compared:", len(set(exp)), "mismatches:", bad)
created = sum(r["stats"].get("created", 0) for r in reports)
print("sum(created) across reports:", created, " manifest rows:", len(man))
# content sanity
filings = [r for r in man if r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
print("filings:", len(filings), "| empty published_at:", sum(1 for r in filings if not r["published_at"]),
      "| empty accession:", sum(1 for r in filings if not r["accession"]),
      "| zero size:", sum(1 for r in man if int(r["size"]) == 0),
      "| fetcher values:", dict(Counter(r["fetcher"] for r in man)),
      "| license values:", dict(Counter(r["license"] for r in man)))
badfmt = [r["path"] for r in filings if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", r["published_at"])]
print("published_at not matching YYYY-MM-DDTHH:MM:SS.mmmZ:", len(badfmt), badfmt[:3])
print("cik/ticker pairs:", sorted({(r["ticker"], r["cik"]) for r in man}))
print("8-K-2.02 not .txt:", [r["path"] for r in filings if r["source_type"] == "8-K-2.02" and not r["path"].endswith(".txt")][:3])
tot = {k: sum(int(r["size"]) for r in man if r["source_type"] == k) for k in sorted({r["source_type"] for r in man})}
print("total bytes by source_type:", tot)
