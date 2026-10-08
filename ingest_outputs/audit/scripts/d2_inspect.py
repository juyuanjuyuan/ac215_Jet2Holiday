"""Inspect the 27 8-Ks with no EX-99 attachment: stream (small), print body text after the Item 2.02 heading. Read-only."""
import csv
import re
import sys

import common
from common import AUDIT, load_inventory
from cd_fullpass import to_text

common.check_account()
inv = {r["accession"]: r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] == "8-K-2.02"}
rows = [r for r in csv.DictReader(open(f"{AUDIT}/8k_exhibits.csv")) if r["class"] == "no EX-99"]
out = []
for r in sorted(rows, key=lambda r: (r["ticker"], r["filing_date"])):
    m = inv[r["accession"]]
    data = b"".join(common.stream(m["name"], generation=m["generation"])).decode("latin-1")
    docs = data.split("<DOCUMENT>")[1:]
    info = []
    body = ""
    for d in docs:
        t = re.match(r"\s*<TYPE>([^\r\n<]+)", d).group(1).strip()
        fn = (re.search(r"<FILENAME>([^\r\n<]+)", d) or [None, ""])[1].strip()
        if t == "8-K":
            body = to_text(d[d.find("<TEXT>"):].lower())
        elif t.startswith("EX-1") and not t.startswith("EX-101"):
            info.append((t, fn, len(d), to_text(d[d.find("<TEXT>"):].lower())[:220]))
    i = body.find("item 2.02")
    seg = body[i:i + 900] if i >= 0 else body[:900]
    out.append((r["ticker"], r["filing_date"], r["accession"], len(body), seg, info))
    print(f"### {r['ticker']} {r['filing_date']} {r['accession']} body_len={len(body)} non-XBRL exhibits={[(t, f, n) for t, f, n, _ in info]}")
    print("   ", seg[:650].replace("\n", " "))
    for t, f, n, s in info:
        print("    EXHIBIT", t, f, ":", s)
