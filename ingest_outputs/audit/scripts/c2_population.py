"""C2 population classification of every 8-K (header ACCEPTANCE-DATETIME is US Eastern, per referee) + C3 date-drift + 10-K/10-Q inference."""
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone, date
from zoneinfo import ZoneInfo

from common import AUDIT, load_inventory

ET = ZoneInfo("America/New_York")
inv = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("8-K-2.02", "10-K", "10-Q")]
d2 = {}
for l in open(f"{AUDIT}/fullpass_results.jsonl"):
    r = json.loads(l)
    if r["source_type"] == "8-K-2.02": d2[r["name"]] = r["d2"]
ref = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/c2_referee_classified.csv"))}


def et_to_utc(n): return n.replace(tzinfo=ET).astimezone(timezone.utc).replace(tzinfo=None)


rows = []
for m in inv:
    Pp = datetime.strptime(m["published_at"], "%Y-%m-%dT%H:%M:%S.000Z")
    cls = basis = ""
    if m["source_type"] == "8-K-2.02":
        H = datetime.strptime(d2[m["name"]]["hdr_acceptance"], "%Y%m%d%H%M%S")   # header == ET (referee-confirmed on 207 8-Ks)
        cls = "(a) correct UTC" if Pp == et_to_utc(H) else ("(b) ET wall-clock labelled Z" if Pp == H else "(c) other")
        basis = "header(ET) vs published_at, all 8-Ks"
    elif m["accession"] in ref:
        cls = ref[m["accession"]]["class"]; basis = "EDGAR index page (referee)"
    fd = date.fromisoformat(m["filing_date"]); drift = (Pp.date() - fd).days
    rows.append({"ticker": m["ticker"], "source_type": m["source_type"], "accession": m["accession"], "filing_date": m["filing_date"], "published_at": m["published_at"],
                 "class": cls, "basis": basis, "pub_date_minus_filing_date_days": drift})
with open(f"{AUDIT}/c2_published_at_classification.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# --- 8-K table by company
tab = defaultdict(Counter)
for r in rows:
    if r["source_type"] == "8-K-2.02": tab[r["ticker"]][r["class"]] += 1
print("8-K population:", Counter(r["class"] for r in rows if r["source_type"] == "8-K-2.02"))
nona = {t: dict(c) for t, c in sorted(tab.items()) if set(c) != {"(a) correct UTC"}}
print("companies with any non-(a) 8-K:", nona)
with open(f"{AUDIT}/c2_8k_by_company.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ticker", "n_8K", "(a) correct UTC", "(b) ET wall-clock labelled Z", "(c) other"])
    for t, c in sorted(tab.items()):
        w.writerow([t, sum(c.values()), c["(a) correct UTC"], c["(b) ET wall-clock labelled Z"], c["(c) other"]])

# --- 10-K/10-Q: referee sample per company + inference by time-of-day fingerprint
zero = set(nona)
p = defaultdict(list)
for r in rows:
    if r["source_type"] in ("10-K", "10-Q"): p[r["ticker"]].append(r)
print("\n10-K/10-Q referee-verified per company (verified/total, classes):")
inf = {}
for t in sorted(p):
    v = [r for r in p[t] if r["class"]]
    c = Counter(r["class"] for r in v)
    hrs = [int(r["published_at"][11:13]) for r in p[t]]
    early = sum(1 for h in hrs if h < 6) / len(hrs)   # true-UTC after-hours would show 0-5h; ET-wall-clock labelled Z never does (EDGAR accepts 6am-10pm ET mostly)
    inf[t] = (len(v), len(p[t]), dict(c), round(early, 3))
mixed = {t: x for t, x in inf.items() if len(x[2]) > 1}
print("companies with mixed classes among referee-verified 10-K/10-Q:", mixed)
print("verified 10-K/10-Q per company min/max:", min(x[0] for x in inf.values()), max(x[0] for x in inf.values()), " total verified:", sum(x[0] for x in inf.values()), "of", sum(x[1] for x in inf.values()))
print("share of 10-K/10-Q with published_at hour<6 UTC: (b)-group vs (a)-group:",
      round(sum(x[3] * x[1] for t, x in inf.items() if t in zero) / max(1, sum(x[1] for t, x in inf.items() if t in zero)), 4),
      round(sum(x[3] * x[1] for t, x in inf.items() if t not in zero) / sum(x[1] for t, x in inf.items() if t not in zero), 4))
# 8-K analogue of the fingerprint
h8 = defaultdict(list)
for r in rows:
    if r["source_type"] == "8-K-2.02": h8[r["ticker"] in zero].append(int(r["published_at"][11:13]))
print("8-K hour<6 share:  (b)-group", round(sum(1 for h in h8[True] if h < 6) / len(h8[True]), 4), " (a)-group", round(sum(1 for h in h8[False] if h < 6) / len(h8[False]), 4))

# --- C3 drift
drift = [r for r in rows if abs(r["pub_date_minus_filing_date_days"]) > 4]
print("\nC3: published_at date differs from filing_date by >4 days:", len(drift), Counter(r["pub_date_minus_filing_date_days"] for r in rows).most_common(8))
for r in drift[:20]: print("  ", r)
with open(f"{AUDIT}/c3_published_at_drift_gt4d.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(drift)
# also: published_at date earlier than filing_date (future-looking?) -- impossible for public availability
neg = [r for r in rows if r["pub_date_minus_filing_date_days"] < 0]
print("published_at (UTC date) earlier than filing_date:", len(neg), Counter(r["class"] for r in neg))
pos = [r for r in rows if r["pub_date_minus_filing_date_days"] > 0]
print("published_at (UTC date) later than filing_date:", len(pos), Counter(r["class"] for r in pos))
# t0 leakage direction for (b): labelled-Z wall clock is EARLIER than true UTC by 4/5h
print("(b) understates the true instant by 4h (EDT) / 5h (EST) => published_at is EARLIER than availability => look-ahead leak of 4-5h; e.g. a 16:05 ET release is stamped 16:05Z = 12:05 ET, i.e. ~4h before it was public")
