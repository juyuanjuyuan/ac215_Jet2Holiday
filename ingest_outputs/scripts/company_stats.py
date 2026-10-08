"""Per-company stored-filing statistics from manifest.csv + universe.csv. Writes ingest_outputs/full/company_stats.csv"""
import csv, datetime as dt
from collections import Counter, defaultdict
TODAY = dt.date(2026, 9, 28)
man = [r for r in csv.DictReader(open("ingest_outputs/full/manifest.csv")) if r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
uni = {r["ticker_2015"]: r for r in csv.DictReader(open("data/universe/universe.csv")) if r["included"] == "true"}
by = defaultdict(list)
for r in man: by[r["ticker"]].append(r)
out = []
for t, rows in by.items():
    c = Counter(r["source_type"] for r in rows)
    years = sorted({r["filing_date"][:4] for r in rows})
    per = [r for r in rows if r["source_type"] in ("10-K", "10-Q")]
    last_per = max(r["filing_date"] for r in per); first_per = min(r["filing_date"] for r in per)
    last_any = max(r["filing_date"] for r in rows)
    last8k = max((r["filing_date"] for r in rows if r["source_type"] == "8-K-2.02"), default="")
    gap = (TODAY - dt.date.fromisoformat(last_per)).days
    u = uni[t]
    out.append({"ticker": t, "cik": rows[0]["cik"], "n_10K": c["10-K"], "n_10Q": c["10-Q"], "n_8K_202": c["8-K-2.02"], "n_total": len(rows),
                "first_periodic": first_per, "last_periodic_10K_10Q": last_per, "last_8K_202": last8k, "years_covered": f"{years[0]}-{years[-1]}",
                "n_years": len(years), "days_since_last_10K10Q": gap,
                "stopped_by_manifest(>135d since last 10-K/10-Q)": gap > 135,
                "universe_stopped_reporting": u["stopped_sec_reporting"], "universe_stopped_date": u["stopped_sec_reporting_date"],
                "universe_delisted_from_nasdaq": u["delisted_from_nasdaq"], "universe_last_10k_10q": u["last_10k_10q"]})
out.sort(key=lambda d: d["ticker"])
with open("ingest_outputs/full/company_stats.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(f"{'tkr':5} {'10K':>3} {'10Q':>3} {'8K':>3} {'tot':>4} {'first':10} {'last10K/Q':10} {'last8K':10} {'yrs':9} stopped(manifest/universe/date)  last_periodic_matches_universe")
mism = []
for d in out:
    ok = d["last_periodic_10K_10Q"] == d["universe_last_10k_10q"]
    if not ok: mism.append((d["ticker"], d["last_periodic_10K_10Q"], d["universe_last_10k_10q"]))
    print(f"{d['ticker']:5} {d['n_10K']:3} {d['n_10Q']:3} {d['n_8K_202']:3} {d['n_total']:4} {d['first_periodic']:10} {d['last_periodic_10K_10Q']:10} {d['last_8K_202']:10} {d['years_covered']:9} {str(d['stopped_by_manifest(>135d since last 10-K/10-Q)'])[0]}/{d['universe_stopped_reporting'][0]}/{d['universe_stopped_date']:10} {'ok' if ok else 'DIFF'}")
print("stopped per manifest:", sorted(d["ticker"] for d in out if d["stopped_by_manifest(>135d since last 10-K/10-Q)"]))
print("stopped per universe.csv:", sorted(d["ticker"] for d in out if d["universe_stopped_reporting"] == "true"))
print("last_10k_10q differs from universe.csv:", mism)
print("totals: 10-K", sum(d["n_10K"] for d in out), "10-Q", sum(d["n_10Q"] for d in out), "8-K-2.02", sum(d["n_8K_202"] for d in out), "all", sum(d["n_total"] for d in out))
