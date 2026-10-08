"""B2c — verify (via SEC) whether 8-Ks filed under non-2.02 item codes near periodic filings are earnings releases. Seeded/explicit list; 2 SEC requests each."""
import csv, re, html
import common
from common import AUDIT
sec = common.sec()
idx = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/b1_index_rows_8k_10x.csv"))}
cand = ["0000908937-21-000019", "0000908937-21-000027", "0000908937-21-000033", "0000875045-19-000038", "0001104659-18-047181", "0000898173-19-000146", "0000006951-24-000017"]
dish = sorted([r for r in idx.values() if r["ticker"] == "DISH" and r["form"] == "8-K" and "7.01" in r["items"].split(",")], key=lambda r: r["filingDate"])
print("DISH 8-Ks with Item 7.01:", [(r["filingDate"], r["items"]) for r in dish])
cand += [dish[0]["accession"], dish[len(dish) // 2]["accession"]]
out = []
for a in cand:
    r = idx[a]; cik = str(int(r["cik"])); nd = a.replace("-", "")
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{nd}/"
    pg = sec.get(base + f"{a}-index.htm").decode("utf-8", "ignore")
    docs = re.findall(r'href="(/Archives/edgar/data/%s/%s/[^"]+\.(?:htm|txt))"' % (cik, nd), pg)
    docs = [d for d in docs if "-index" not in d]
    ex = next((d for d in docs if re.search(r"ex-?99|ex99|exhibit99|d\d+dex", d, re.I)), docs[0] if docs else None)
    txt = ""
    if ex:
        body = sec.get("https://www.sec.gov" + ex).decode("utf-8", "ignore")
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body)))[:420]
    print(f"{r['ticker']:5s} {r['filingDate']} {a} items={r['items']:<12s} ex={ex.rsplit('/',1)[-1] if ex else None}\n      {txt[:330]}")
    out.append([r["ticker"], r["filingDate"], a, r["items"], ex, txt[:330]])
with open(f"{AUDIT}/b2c_non202_earnings_check.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ticker", "filing_date", "accession", "index_items", "exhibit_fetched", "opening_text"]); w.writerows(out)
print("SEC requests:", sec.n_requests)
