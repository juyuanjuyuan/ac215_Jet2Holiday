import csv
from collections import defaultdict, Counter
d = list(csv.DictReader(open("ingest_outputs/full/ex99_analysis.csv")))
ex = [r for r in d if r["source"] == "ex99"]
def share(rows): return sum(r["guidance_flag"] == "True" for r in rows), len(rows)
k, n = share(ex)
print(f"ALL 8-K-2.02: {len(d)} | with EX-99.x: {n} | flagged (heuristic v2): {k} ({k/n:.1%}) | no EX-99.x (analysed on 8-K body, excluded from denominator): {len(d)-n}")
alt = [r for r in ex if r["ticker"] == "YHOO" and r["filing_date"] >= "2017-06-01"]
ex2 = [r for r in ex if r not in alt]
k2, n2 = share(ex2)
print(f"excluding YHOO/Altaba fund filings ({len(alt)}): {k2}/{n2} = {k2/n2:.1%}")
by = defaultdict(list)
for r in ex: by[r["ticker"]].append(r)
rows = []
for t, rs in sorted(by.items()):
    a, b = share(rs); yrs = sorted({r["filing_date"][:4] for r in rs if r["guidance_flag"] == "True"})
    rows.append({"ticker": t, "n_ex99_releases": b, "n_flagged": a, "share": round(a / b, 3), "years_with_flag": (yrs[0] + "-" + yrs[-1]) if yrs else ""})
with open("ingest_outputs/full/guidance_share_by_company.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print("companies at 0%:", [r["ticker"] for r in rows if r["n_flagged"] == 0], "| at >=98%:", [r["ticker"] for r in rows if r["share"] >= 0.98], "| median company share:", sorted(r["share"] for r in rows)[len(rows)//2])
print("companies <25%:", [(r["ticker"], r["share"]) for r in rows if r["share"] < 0.25])
byy = defaultdict(list)
for r in ex2: byy[r["filing_date"][:4]].append(r)
print("by filing year (excl. Altaba):", {y: f"{share(rs)[0]}/{share(rs)[1]} ({share(rs)[0]/share(rs)[1]:.0%})" for y, rs in sorted(byy.items())})
print("flag via heading:", sum(1 for r in ex if r["guidance_flag"] == "True" and r["heading"]), "| via forward sentences only:", sum(1 for r in ex if r["guidance_flag"] == "True" and not r["heading"]))
noex = [r for r in d if r["source"] != "ex99"]
print("non-EX-99 filings by ticker:", dict(Counter(r["ticker"] for r in noex)))
