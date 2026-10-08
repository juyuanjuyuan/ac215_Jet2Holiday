"""Candidate guidance revisions = 8-K Item 2.02 filings that break the quarterly cadence:
  rule A: filed <= 45 days after the previous 8-K-2.02 of the same company (by filing_date)
  rule B: 5th (or later) 8-K-2.02 in the company's fiscal year
Fiscal year of a filing = FY of the latest fiscal-quarter-end strictly before the filing date; the company's FYE month is the
month of (10-K report_date - 7 days), taken as the mode over its stored 10-Ks.
usage: candidate_revisions.py  -> writes ingest_outputs/full/candidate_revisions_raw.csv (no descriptions yet)"""
import csv, datetime as dt, calendar
from collections import Counter, defaultdict
man = list(csv.DictReader(open("ingest_outputs/full/manifest.csv")))
an = {r["accession"]: r for r in csv.DictReader(open("ingest_outputs/full/ex99_analysis.csv"))}
fye = {}
for t in {r["ticker"] for r in man}:
    ms = Counter((dt.date.fromisoformat(r["report_date"]) - dt.timedelta(days=7)).month for r in man if r["ticker"] == t and r["source_type"] == "10-K" and r["report_date"])
    fye[t] = ms.most_common(1)[0][0]
def month_end(y, m): return dt.date(y, m, calendar.monthrange(y, m)[1])
def fiscal_year(t, d):
    qm = {((fye[t] + 3 * k - 1) % 12) + 1 for k in range(4)}            # quarter-end months
    cur = d - dt.timedelta(days=1)
    for back in range(0, 130):
        c = cur - dt.timedelta(days=back)
        if c.month in qm and c == month_end(c.year, c.month): break       # most recent quarter-end month-end strictly before d
    return c.year if c.month <= fye[t] else c.year + 1, c
rows = sorted([r for r in man if r["source_type"] == "8-K-2.02"], key=lambda r: (r["ticker"], r["filing_date"], r["published_at"]))
out, per_fy, prev = [], defaultdict(int), {}
for r in rows:
    t = r["ticker"]; d = dt.date.fromisoformat(r["filing_date"])
    fy, qe = fiscal_year(t, d); per_fy[(t, fy)] += 1; n = per_fy[(t, fy)]
    gap = (d - prev[t]).days if t in prev else None
    prev_row = prev.get(t + "_row")
    flags = []
    if gap is not None and gap <= 45: flags.append("A:<=45d_after_prev")
    if n >= 5: flags.append(f"B:{n}th_in_FY")
    a = an.get(r["accession"], {})
    out.append({"ticker": t, "filing_date": r["filing_date"], "published_at": r["published_at"], "accession": r["accession"], "fiscal_year": fy, "n_in_fy": n,
                "days_since_prev_202": gap if gap is not None else "", "prev_202_date": prev_row["filing_date"] if prev_row else "", "flags": "|".join(flags),
                "items": r["items"], "guidance_flag": a.get("guidance_flag", ""), "revision_words": a.get("revision_words", ""), "source": a.get("source", ""),
                "ex99_types": a.get("ex99_types", ""), "title_auto": a.get("title", "")[:200], "path": r["path"]})
    prev[t] = d; prev[t + "_row"] = r
# cluster = chain of one company's 8-K-2.02 filings each <=45 days after the previous one; a cluster of size>=2 contains one regular
# quarterly release plus >=1 off-cadence filings. Rule A flags only the later member, so mark every member of the cluster too.
cid, last_t, last_d = 0, None, None
for o in out:
    d = dt.date.fromisoformat(o["filing_date"])
    if o["ticker"] != last_t or (d - last_d).days > 45: cid += 1
    o["cluster_id"] = cid; last_t, last_d = o["ticker"], d
csize = Counter(o["cluster_id"] for o in out)
for o in out:
    o["cluster_size"] = csize[o["cluster_id"]]
    o["text_chars"] = an.get(o["accession"], {}).get("text_chars", "")
    o["to_describe"] = 1 if (o["flags"] or o["cluster_size"] >= 2) else 0
with open("ingest_outputs/full/candidate_revisions_raw.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("clusters of size>=2:", len({o["cluster_id"] for o in out if o["cluster_size"] >= 2}), "| filings in such clusters:", sum(1 for o in out if o["cluster_size"] >= 2), "| to_describe:", sum(o["to_describe"] for o in out))
fl = [o for o in out if o["flags"]]
print("8-K-2.02 total", len(out), "| flagged", len(fl), "| rule A", sum(1 for o in fl if "A:" in o["flags"]), "| rule B", sum(1 for o in fl if "B:" in o["flags"]), "| both", sum(1 for o in fl if "A:" in o["flags"] and "B:" in o["flags"]))
print("FYE month per ticker:", dict(sorted(fye.items())))
print("flagged by ticker:", dict(Counter(o["ticker"] for o in fl).most_common()))
print("regular filings per (ticker,FY) distribution:", dict(sorted(Counter(v for v in per_fy.values()).items())))
