"""Phase C2/C3 — published_at (t0) classification with the SEC EDGAR filing-index 'Accepted' field (US Eastern) as referee.

SEC requests: 1 per sampled filing (<=5 req/s via SecClient). Seed 20260929.
"""
import csv
import json
import os
import random
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import common
from common import AUDIT, load_inventory

SEED = 20260929
ET = ZoneInfo("America/New_York")
OUT = f"{AUDIT}/c2_referee_results.csv"
inv = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("8-K-2.02", "10-K", "10-Q")]
d2 = {}
for l in open(f"{AUDIT}/fullpass_results.jsonl"):
    r = json.loads(l)
    if r["source_type"] == "8-K-2.02":
        d2[r["name"]] = r["d2"]


def P(m): return datetime.strptime(m["published_at"], "%Y-%m-%dT%H:%M:%S.000Z")
def Hh(m): return datetime.strptime(d2[m["name"]]["hdr_acceptance"], "%Y%m%d%H%M%S")
def et_to_utc(naive): return naive.replace(tzinfo=ET).astimezone(timezone.utc).replace(tzinfo=None)
def season(m):
    mo = int(m["filing_date"][5:7])
    return "EDT" if 4 <= mo <= 10 else ("EST" if mo in (12, 1, 2) else None)   # avoid DST-switch months


# ------------------------------------------------ 8-K group by offset pattern (own computation from header vs published_at)
by_co = defaultdict(list)
for m in inv:
    by_co[m["ticker"]].append(m)
zero_group = set()
for t, ms in by_co.items():
    ks = [m for m in ms if m["source_type"] == "8-K-2.02"]
    if ks and all(P(m) == Hh(m) for m in ks):
        zero_group.add(t)
print("companies where every 8-K has published_at digits == header digits:", sorted(zero_group))

rng = random.Random(SEED)
sample = []
for t in sorted(by_co):
    ks = sorted([m for m in by_co[t] if m["source_type"] == "8-K-2.02"], key=lambda m: m["accession"])
    for s_ in ("EDT", "EST"):
        pool = [m for m in ks if season(m) == s_]
        k = 2 if t in zero_group else 1
        sample += rng.sample(pool, min(k, len(pool)))
    ps = sorted([m for m in by_co[t] if m["source_type"] in ("10-K", "10-Q")], key=lambda m: m["accession"])
    sample += rng.sample(ps, min(3, len(ps)))
# era coverage: earliest and latest stored filing of each kind per company (deterministic, no randomness)
have = {m["accession"] for m in sample}
for t in sorted(by_co):
    for kinds in (("10-K", "10-Q"), ("8-K-2.02",)):
        ms = sorted([m for m in by_co[t] if m["source_type"] in kinds], key=lambda m: (m["filing_date"], m["accession"]))
        for m in (ms[0], ms[-1]) if ms else ():
            if m["accession"] not in have:
                sample.append(m); have.add(m["accession"])
print("referee sample:", len(sample), Counter(m["source_type"] for m in sample))

done = {}
if os.path.exists(OUT):
    for r in csv.DictReader(open(OUT)):
        done[r["accession"]] = r
sec = common.sec()
rows = list(done.values())
for m in sample:
    if m["accession"] in done:
        continue
    cik = str(int(m["cik"])); nd = m["accession"].replace("-", "")
    url = f"https://www.sec.gov/Archives/edgar/data/{cik}/{nd}/{m['accession']}-index.htm"
    try:
        h = sec.get(url).decode("utf-8", "ignore")
        acc_t = (re.findall(r'Accepted</div>\s*<div class="info">([^<]+)', h) or [""])[0].strip()
        fdt = (re.findall(r'Filing Date</div>\s*<div class="info">([^<]+)', h) or [""])[0].strip()
        err = ""
    except Exception as e:
        acc_t = fdt = ""; err = repr(e)[:100]
    rows.append({"ticker": m["ticker"], "accession": m["accession"], "source_type": m["source_type"], "filing_date": m["filing_date"], "published_at": m["published_at"],
                 "hdr_acceptance": d2[m["name"]]["hdr_acceptance"] if m["source_type"] == "8-K-2.02" else "", "index_accepted_ET": acc_t, "index_filing_date": fdt, "url": url, "error": err})
with open(OUT, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# ------------------------------------------------ classify the referee sample
def classify(r):
    if not r["index_accepted_ET"]:
        return "no_referee"
    A = datetime.strptime(r["index_accepted_ET"], "%Y-%m-%d %H:%M:%S")
    Pp = datetime.strptime(r["published_at"], "%Y-%m-%dT%H:%M:%S.000Z")
    if Pp == et_to_utc(A): return "(a) correct UTC"
    if Pp == A: return "(b) ET wall-clock labelled Z"
    return "(c) other"
res = []
for r in rows:
    c = classify(r)
    hdr = ""
    if r["hdr_acceptance"] and r["index_accepted_ET"]:
        A = datetime.strptime(r["index_accepted_ET"], "%Y-%m-%d %H:%M:%S"); H = datetime.strptime(r["hdr_acceptance"], "%Y%m%d%H%M%S")
        hdr = "header==ET(Accepted)" if H == A else ("header==UTC" if H == et_to_utc(A) else "header other")
    res.append({**r, "class": c, "header_tz": hdr})
with open(f"{AUDIT}/c2_referee_classified.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
print("errors:", sum(1 for r in res if r["error"]))
print("header timezone verdict (8-K referee rows):", Counter(r["header_tz"] for r in res if r["header_tz"]))
print("index Filing Date == stored filing_date:", sum(1 for r in res if r["index_filing_date"] == r["filing_date"]), "/", len(res))
print("referee class by source_type:", Counter((r["source_type"], r["class"]) for r in res))
tab = defaultdict(Counter)
for r in res: tab[r["ticker"]][r["class"]] += 1
print("companies with any non-(a):", {t: dict(c) for t, c in sorted(tab.items()) if set(c) != {"(a) correct UTC"}})
print("SEC requests so far (this process):", sec.n_requests)
