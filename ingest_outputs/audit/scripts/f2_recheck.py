import csv, html, re, time
import common
from common import AUDIT
sec = common.sec()
rows = [r for r in csv.DictReader(open(f"{AUDIT}/f2_sweep_results.csv")) if r["fetched"] in ("&nbsp;", "GRAPHIC", "")]
idx = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/b1_index_rows_8k_10x.csv"))}
print("recheck", len(rows), flush=True)
def text_of(b):
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", b); t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()
VERB = re.compile(r"\b(reports?|reported|announces?|announced|releases?|posts?)\b"); RES = re.compile(r"\b(results|earnings)\b")
PER = re.compile(r"(first|second|third|fourth)[- ]quarter|\bq[1-4]\b|full[- ]year|fiscal (?:year|quarter|\d{4})|three months ended|year ended|quarter ended")
out = []
for r in rows:
    a = r["accession"]; c = idx[a]; cik = str(int(c["cik"])); nd = a.replace("-", "")
    pg = sec.get(f"https://www.sec.gov/Archives/edgar/data/{cik}/{nd}/{a}-index.htm").decode("utf-8", "ignore")
    hrefs = [h for h in re.findall(r'href="(/Archives/edgar/data/[^"]+\.(?:htm|txt))"', pg) if "-index" not in h]
    pref = sorted(hrefs, key=lambda h: (not re.search(r"99|ex|press|release", h.rsplit("/", 1)[-1], re.I), hrefs.index(h)))
    best = ""; like = False
    for h in pref[:2]:
        t = text_of(sec.get("https://www.sec.gov" + h).decode("utf-8", "ignore"))[:3000]
        head = t[:700].lower()
        if VERB.search(head) and RES.search(head) and PER.search(t[:2000].lower()): like = True
        best = best or t[:200]
        if like: break
    out.append((r["ticker"], r["filing_date"], a, r["items"], like, best))
print("rechecked; earnings_like:", sum(1 for o in out if o[4]))
for o in out:
    if o[4]: print(o)
from collections import Counter
print(Counter(o[0] for o in out).most_common(8))
import json; json.dump(out, open(f"{AUDIT}/f2_recheck.json", "w"))
print("SEC requests", sec.n_requests)
