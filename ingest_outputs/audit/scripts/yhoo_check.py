import csv, re
import common
from common import AUDIT, load_inventory
from cd_fullpass import to_text
common.check_account()
inv = {r["accession"]: r for r in load_inventory() if r["prefix"] == "raw" and r["source_type"] == "8-K-2.02" and r["ticker"] == "YHOO"}
ex = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/8k_exhibits.csv")) if r["ticker"] == "YHOO"}
rows = sorted(inv.values(), key=lambda r: r["filing_date"])
print("YHOO 8-K-2.02:", len(rows), "| <=2017-06-15:", sum(1 for r in rows if r["filing_date"] <= "2017-06-15"), "| after:", sum(1 for r in rows if r["filing_date"] > "2017-06-15"))
for r in rows:
    print(r["filing_date"], r["accession"], "class", ex[r["accession"]]["class"], "size", r["size"])
for a in [rows[6]["accession"], rows[-1]["accession"]]:
    m = inv[a]
    s = b"".join(common.stream(m["name"], generation=m["generation"])).decode("latin-1")
    docs = s.split("<DOCUMENT>")[1:]
    ex99 = next((d for d in docs if re.match(r"\s*<TYPE>EX-99", d)), docs[0])
    print("###", m["filing_date"], "|", to_text(ex99[ex99.find("<TEXT>"):].lower())[:420])
