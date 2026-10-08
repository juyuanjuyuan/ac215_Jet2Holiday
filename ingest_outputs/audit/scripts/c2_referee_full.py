"""Extend the EDGAR-index-page referee to EVERY stored filing (10-K, 10-Q, 8-K-2.02). Resumable; <=5 req/s via SecClient; sequential."""
import csv, os, re, sys, time
import common
from common import AUDIT, load_inventory

OUT = f"{AUDIT}/c2_referee_results.csv"
FIELDS = ["ticker", "accession", "source_type", "filing_date", "published_at", "hdr_acceptance", "index_accepted_ET", "index_filing_date", "url", "error"]
import json
d2 = {}
for l in open(f"{AUDIT}/fullpass_results.jsonl"):
    r = json.loads(l)
    if r["source_type"] == "8-K-2.02": d2[r["name"]] = r["d2"]["hdr_acceptance"]
inv = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
done = {}
if os.path.exists(OUT):
    for r in csv.DictReader(open(OUT)):
        if not r["error"] and r["index_accepted_ET"]: done[r["accession"]] = r
todo = sorted([m for m in inv if m["accession"] not in done], key=lambda m: (m["source_type"] == "8-K-2.02", m["ticker"], m["filing_date"]))
print("already verified:", len(done), " todo:", len(todo), flush=True)
sec = common.sec()
rows = list(done.values()); t0 = time.time()
def flush():
    with open(OUT + ".tmp", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    os.replace(OUT + ".tmp", OUT)
for i, m in enumerate(todo, 1):
    url = f"https://www.sec.gov/Archives/edgar/data/{int(m['cik'])}/{m['accession'].replace('-','')}/{m['accession']}-index.htm"
    try:
        h = sec.get(url).decode("utf-8", "ignore")
        a = (re.findall(r'Accepted</div>\s*<div class="info">([^<]+)', h) or [""])[0].strip()
        fd = (re.findall(r'Filing Date</div>\s*<div class="info">([^<]+)', h) or [""])[0].strip(); err = ""
    except Exception as e:
        a = fd = ""; err = repr(e)[:100]
    rows.append({"ticker": m["ticker"], "accession": m["accession"], "source_type": m["source_type"], "filing_date": m["filing_date"], "published_at": m["published_at"],
                 "hdr_acceptance": d2.get(m["name"], ""), "index_accepted_ET": a, "index_filing_date": fd, "url": url, "error": err})
    if i % 200 == 0:
        flush(); print(f"{i}/{len(todo)}  {time.time()-t0:.0f}s  sec_requests={sec.n_requests}", flush=True)
flush(); print("DONE", len(rows), "errors", sum(1 for r in rows if r["error"]), "sec_requests", sec.n_requests, flush=True)
