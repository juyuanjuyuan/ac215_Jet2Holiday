"""For every stored 8-K-2.02 .txt, read only the first 4KB (SGML header) and compare <ACCEPTANCE-DATETIME> (EDGAR, Eastern)
with the stored published_at (SEC submissions API `acceptanceDateTime`, labelled Z). Output: hour offset per filing.
usage: check_acceptance_tz.py --bucket B --manifest M --out O.csv"""
import argparse, csv, re, datetime as dt
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from google.cloud import storage
ap = argparse.ArgumentParser(); ap.add_argument("--bucket"); ap.add_argument("--manifest"); ap.add_argument("--out"); a = ap.parse_args()
rows = [r for r in csv.DictReader(open(a.manifest)) if r["source_type"] == "8-K-2.02"]
bucket = storage.Client().bucket(a.bucket)
def one(r):
    head = bucket.blob(r["path"]).download_as_bytes(start=0, end=4095).decode("latin-1")
    m = re.search(r"<ACCEPTANCE-DATETIME>(\d{14})", head)
    pub = dt.datetime.strptime(r["published_at"][:19], "%Y-%m-%dT%H:%M:%S")
    if not m: return {**{k: r[k] for k in ("ticker", "accession", "filing_date", "published_at")}, "header_acceptance": "", "offset_hours": ""}
    hd = dt.datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    return {**{k: r[k] for k in ("ticker", "accession", "filing_date", "published_at")}, "header_acceptance": hd.isoformat(), "offset_hours": round((pub - hd).total_seconds() / 3600, 2)}
with ThreadPoolExecutor(12) as ex: res = list(ex.map(one, rows))
res.sort(key=lambda d: d["published_at"])
with open(a.out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
print("filings:", len(res), "| no header found:", sum(1 for d in res if d["offset_hours"] == ""))
print("offset (stored published_at minus header ACCEPTANCE-DATETIME) overall:", dict(Counter(d["offset_hours"] for d in res)))
by = defaultdict(Counter)
for d in res:
    if d["offset_hours"] != "": by[d["published_at"][:7]][d["offset_hours"]] += 1
print("by month (first/last month of each regime):")
prev = None
for mth in sorted(by):
    key = tuple(sorted(by[mth]))
    if key != prev: print("  ", mth, dict(by[mth]))
    prev = key
zero = [d for d in res if d["offset_hours"] == 0]; nz = [d for d in res if d["offset_hours"] not in (0, "")]
if zero: print("offset 0: filings", len(zero), "range", zero[0]["published_at"][:10], "->", zero[-1]["published_at"][:10])
if nz: print("offset !=0: filings", len(nz), "range", nz[0]["published_at"][:10], "->", nz[-1]["published_at"][:10])
