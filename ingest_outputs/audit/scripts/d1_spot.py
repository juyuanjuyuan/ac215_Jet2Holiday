"""Spot-check MD&A presence in one representative suspect doc per company: print each title occurrence with doc position and context,
plus 'liquidity and capital resources' and 'results of operations' heading-like occurrences. Read-only."""
import csv
import re

import common
from common import AUDIT, load_inventory
from cd_fullpass import to_text, TITLE

common.check_account()
inv = {r["name"]: r for r in load_inventory() if r["prefix"] == "raw"}
rows = list(csv.DictReader(open(f"{AUDIT}/d1_recheck.csv")))
pick = {}
for r in rows:
    pick.setdefault(r["ticker"], []).append(r)
targets = []
for t, v in sorted(pick.items()):
    v.sort(key=lambda r: r["filing_date"])
    targets.append(v[0])
    if t in ("INTC", "TSLA", "ILMN"):
        targets.append(v[len(v) // 2])
for r in targets:
    m = inv[r["name"]]
    text = to_text(b"".join(common.stream(m["name"], generation=m["generation"])).lower().decode("utf-8", "ignore"))
    n = len(text)
    print(f"### {r['ticker']} {r['form']} {r['filing_date']} text_len={n}")
    for x in TITLE.finditer(text):
        p = x.start()
        print(f"   title@{100*p//n:2d}%: ...{text[max(0,p-45):p]}|{text[p:p+35]}|{text[p+35:p+130]}")
    lc = [100 * y.start() // n for y in re.finditer(r"liquidity and capital resources", text)]
    ro = [100 * y.start() // n for y in re.finditer(r"results of operations", text)]
    print(f"   'liquidity and capital resources' at % of doc: {lc}   |  n 'results of operations'={len(ro)}")
