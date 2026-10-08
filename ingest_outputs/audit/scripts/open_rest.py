"""GCS-only follow-ups: DISH reduced-disclosure cover, all Altaba exhibits, PYPL body-only 8-Ks, per-document MD&A check for all 97 heuristic outliers."""
import csv, re, json
from concurrent.futures import ThreadPoolExecutor
import common
from common import AUDIT, load_inventory
from cd_fullpass import to_text, TITLE
common.check_account()
inv = {r["name"]: r for r in load_inventory() if r["prefix"] == "raw"}
def get(n): return b"".join(common.stream(n, generation=inv[n]["generation"]))
sus = list(csv.DictReader(open(f"{AUDIT}/d1_mdna_suspects.csv")))
print("MD&A outliers:", len(sus))
def chk(r):
    text = to_text(get(r["name"]).lower().decode("utf-8", "ignore")); n = len(text)
    liq = [m.start() for m in re.finditer(r"liquidity and capital resources", text) if m.start() > 0.03 * n]
    cmp_ = [m.start() for m in re.finditer(r"compared (?:to|with)|increased|decreased", text)]
    best = 0
    for p in (liq or [0]):
        c = sum(1 for x in cmp_ if p - 40000 <= x <= p + 40000); best = max(best, c)
    red = bool(re.search(r"reduced disclosure format|general instruction i\(1\)\(a\)|instruction i\(2\)", text[:60000]))
    narr = len(re.findall(r"management\W{0,3}s narrative analysis", text))
    return {"ticker": r["ticker"], "form": r["form"], "filing_date": r["filing_date"], "liq_headings": len(liq), "cmp_near_liq": best, "reduced_disclosure_cover": red, "narrative_title": narr, "name": r["name"]}
with ThreadPoolExecutor(6) as ex: out = list(ex.map(chk, sus))
with open(f"{AUDIT}/d1_outliers_perdoc.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
fail = [o for o in out if o["cmp_near_liq"] < 20 and not o["narrative_title"]]
print("outliers with <20 comparative phrases near a Liquidity heading and no narrative-analysis title:", len(fail), [(o["ticker"], o["form"], o["filing_date"], o["liq_headings"], o["cmp_near_liq"]) for o in fail][:12])
d = [o for o in out if o["ticker"] == "DISH"]
print("DISH: reduced-disclosure cover text found in", sum(o["reduced_disclosure_cover"] for o in d), "of", len(d), "| liq headings", [o["liq_headings"] for o in d], "| narrative titles", [o["narrative_title"] for o in d])

# Altaba: all 18 post-conversion 8-Ks
ex = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/8k_exhibits.csv")) if r["ticker"] == "YHOO"}
y = sorted([r for r in inv.values() if r["ticker"] == "YHOO" and r["source_type"] == "8-K-2.02" and r["filing_date"] > "2017-06-15"], key=lambda r: r["filing_date"])
kinds = []
for r in y:
    s = get(r["name"]).decode("latin-1"); docs = s.split("<DOCUMENT>")[1:]
    e = next(d_ for d_ in docs if re.match(r"\s*<TYPE>EX-99", d_))
    t = to_text(e[e.find("<TEXT>"):].lower())[:600]
    fund = bool(re.search(r"statement of assets and liabilities|net asset value|altaba", t))
    earn = bool(re.search(r"revenue|net income|earnings per share|guidance|outlook", t[:600]))
    kinds.append((r["filing_date"], fund, earn, t[:110]))
print("Altaba post-conversion 8-Ks:", len(y), "| mention Altaba/statement-of-assets/NAV:", sum(1 for k in kinds if k[1]), "| earnings-like words in first 600 chars:", sum(1 for k in kinds if k[2]))
for k in kinds[:3] + kinds[-2:]: print("  ", k)
odd = [k for k in kinds if not k[1] or k[2]]
print("  non-fund-looking:", odd[:5])

# PYPL body-only 8-Ks: text after the standard furnished-not-filed boilerplate
p = sorted([r for r in inv.values() if r["ticker"] == "PYPL" and r["source_type"] == "8-K-2.02" and ex.get(r["accession"]) is None], key=lambda r: r["filing_date"])
cls = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/8k_exhibits.csv")) if r["ticker"] == "PYPL"}
for r in [x for x in p if cls[x["accession"]]["class"] == "no EX-99"]:
    s = get(r["name"]).decode("latin-1"); docs = s.split("<DOCUMENT>")[1:]
    body = to_text(docs[0][docs[0].find("<TEXT>"):].lower())
    i = body.find("section 18. "); j = body.find("regardless of any general incorporation language")
    seg = body[j + 60: j + 420] if j > 0 else body[300:650]
    print("PYPL", r["filing_date"], "|", seg.replace("\n", " "))
