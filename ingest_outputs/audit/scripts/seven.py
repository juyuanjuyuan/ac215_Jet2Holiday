import csv, re
import common
from common import AUDIT, load_inventory
from cd_fullpass import to_text, TITLE
common.check_account()
inv = {r["name"]: r for r in load_inventory() if r["prefix"] == "raw"}
rows = [r for r in csv.DictReader(open(f"{AUDIT}/d1_outliers_perdoc.csv")) if int(r["cmp_near_liq"]) < 20 and not int(r["narrative_title"])]
BOUND = re.compile(r"quantitative\s+and\s+qualitative\s+disclosures?\s+about\s+market\s+risk")
for r in rows:
    text = to_text(b"".join(common.stream(r["name"], generation=inv[r["name"]]["generation"])).lower().decode("utf-8", "ignore")); n = len(text)
    b = [m.start() for m in BOUND.finditer(text)]
    out = []
    for m in TITLE.finditer(text):
        p = m.start(); q = next((x for x in b if x > p), n); seg = text[p:q]
        out.append((100 * p // n, q - p, len(re.findall(r"compared (?:to|with)|increased|decreased", seg)), len(re.findall(r"results of operations", seg))))
    best = max(out, key=lambda x: x[1]) if out else None
    print(r["ticker"], r["form"], r["filing_date"], "text", n, "| titles(pos%,span,cmp,ROO):", out[:5], "| longest:", best)
