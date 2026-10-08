"""Phase B3 — independent completeness sample against SEC quarterly full-index form.gz (8 quarters). Streams, keeps only our 50 CIKs, discards."""
import csv
import gzip
import re
from collections import Counter, defaultdict

import common
from common import AUDIT, ROOT, load_inventory

QUARTERS = [(2016, 1), (2017, 3), (2018, 4), (2019, 2), (2020, 4), (2022, 1), (2024, 3), (2026, 2)]
label = {r["cik"]: r["ticker"] for r in csv.DictReader(open(f"{ROOT}/data/universe/universe_ingest.csv"))}
ciks = {str(int(c)): c for c in label}                  # unpadded -> padded
inv = [r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] in ("10-K", "10-Q", "8-K-2.02")]
stored = defaultdict(list)
for r in inv: stored[r["filing_date"][:7]].append(r)
idx = defaultdict(list)                                 # our-CIK submissions-index rows for 8-K/10-K/10-Q families
for r in csv.DictReader(open(f"{AUDIT}/b1_index_rows_8k_10x.csv")): idx[r["filingDate"]].append(r)


def qrange(y, q):
    ms = {1: ("01", "03"), 2: ("04", "06"), 3: ("07", "09"), 4: ("10", "12")}[q]
    return f"{y}-{ms[0]}", f"{y}-{ms[1]}"


sec = common.sec()
out_rows, mismatches, notes = [], [], []
for y, q in QUARTERS:
    url = f"https://www.sec.gov/Archives/edgar/full-index/{y}/QTR{q}/form.gz"
    raw = sec.get(url)
    txt = gzip.decompress(raw).decode("latin-1")
    lines = txt.splitlines()
    hi = next(i for i, l in enumerate(lines) if l.startswith("Form Type"))
    h = lines[hi]
    pn, pc, pd, pf = h.index("Company Name"), h.index("CIK"), h.index("Date Filed"), h.index("File Name")
    rows = []
    for l in lines[hi + 2:]:
        if len(l) < pf: continue
        cik = l[pc:pd].strip()
        if cik in ciks:
            fn = l[pf:].strip()
            acc = re.search(r"(\d{10}-\d{2}-\d{6})\.txt", fn)
            rows.append({"form": l[:pn].strip(), "cik": ciks[cik], "date": l[pd:pf].strip(), "acc": acc.group(1) if acc else fn})
    n_comp = len(raw)
    del txt, lines, raw
    lo, hi_m = qrange(y, q)
    months = [m for m in {f"{y}-{mm:02d}" for mm in range(int(lo[-2:]), int(hi_m[-2:]) + 1)}]
    st = [r for m in months for r in stored[m]]
    sec_k = Counter((r["cik"], r["form"]) for r in rows if r["form"] in ("10-K", "10-Q"))
    st_k = Counter((r["cik"], r["form"]) for r in st if r["form"] in ("10-K", "10-Q"))
    bad = []
    for key in sorted(set(sec_k) | set(st_k)):
        if sec_k[key] != st_k[key]:
            bad.append((label[key[0]], key[1], sec_k[key], st_k[key]))
    sec_8k = {r["acc"] for r in rows if r["form"] == "8-K"}
    st_8k = {r["accession"] for r in st if r["form"] == "8-K"}
    st_not_in_sec = sorted(st_8k - sec_8k)
    # submissions-API vs form.gz cross-check (8-K / 10-K / 10-Q exact forms) for our CIKs
    api = [r for m in months for d, rs in idx.items() if d.startswith(m) for r in rs]
    for form in ("8-K", "10-K", "10-Q"):
        a = {r["accession"] for r in api if r["form"] == form}
        s_ = {r["acc"] for r in rows if r["form"] == form}
        if a != s_:
            mismatches.append((f"{y}Q{q}", form, sorted(a - s_)[:5], sorted(s_ - a)[:5]))
    out_rows.append({"quarter": f"{y}Q{q}", "sec_rows_our_ciks": len(rows), "sec_10K": sum(v for (c, f), v in sec_k.items() if f == "10-K"), "stored_10K": sum(v for (c, f), v in st_k.items() if f == "10-K"),
                     "sec_10Q": sum(v for (c, f), v in sec_k.items() if f == "10-Q"), "stored_10Q": sum(v for (c, f), v in st_k.items() if f == "10-Q"),
                     "10K10Q_count_mismatch_cik_form": len(bad), "sec_8K_rows": len(sec_8k), "stored_8K_202": len(st_8k), "stored_8K_not_in_sec_8K_rows": len(st_not_in_sec),
                     "form_gz_url": url, "compressed_MB": round(n_comp / 1e6, 2)})
    if bad: notes.append((f"{y}Q{q}", bad))
    if st_not_in_sec: notes.append((f"{y}Q{q} stored 8-K missing in SEC index", st_not_in_sec))
    print(f"{y}Q{q}: SEC rows(our CIKs)={len(rows)}  10-K sec/stored={out_rows[-1]['sec_10K']}/{out_rows[-1]['stored_10K']}  10-Q sec/stored={out_rows[-1]['sec_10Q']}/{out_rows[-1]['stored_10Q']}  "
          f"count mismatches={len(bad)}  8-K rows sec/stored(2.02)={len(sec_8k)}/{len(st_8k)}  stored 8-K not in SEC={len(st_not_in_sec)}", flush=True)
with open(f"{AUDIT}/b3_sec_quarterly.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out_rows[0])); w.writeheader(); w.writerows(out_rows)
print("count mismatches / missing details:", notes)
print("submissions-API vs form.gz mismatches (accession sets, exact forms):", mismatches)
print("SEC requests this process:", sec.n_requests)
