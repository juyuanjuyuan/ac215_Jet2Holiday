"""F2 extended sweep: for 644 candidate non-2.02 8-Ks (items subset of 7.01/8.01/9.01/2.01, within [F-45,F+3] of a stored 10-K/10-Q):
fetch the EDGAR index page (documents + types), then the first EX-99.x (or the 8-K body if none) and test for earnings-release language. <=5 req/s, sequential."""
import csv, html, json, os, re, time
import common
from common import AUDIT
acc = json.load(open(f"{AUDIT}/f2_candidates.json"))
idx = {r["accession"]: r for r in csv.DictReader(open(f"{AUDIT}/b1_index_rows_8k_10x.csv"))}
OUT = f"{AUDIT}/f2_sweep_results.csv"
FIELDS = ["ticker", "accession", "filing_date", "items", "ex99_types", "fetched", "earnings_like", "opening_text"]
done = {r["accession"]: r for r in csv.DictReader(open(OUT))} if os.path.exists(OUT) else {}
sec = common.sec(); rows = list(done.values()); t0 = time.time()
VERB = re.compile(r"\b(reports?|reported|announces?|announced|releases?|posts?)\b")
RES = re.compile(r"\b(results|earnings)\b")
PER = re.compile(r"(first|second|third|fourth)[- ]quarter|\bq[1-4]\b|full[- ]year|fiscal (?:year|quarter|\d{4})|three months ended|year ended|quarter ended|\bqtr\b")
def text_of(b):
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", b); t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()
def flush():
    with open(OUT + ".tmp", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    os.replace(OUT + ".tmp", OUT)
for i, a in enumerate([x for x in acc if x not in done], 1):
    r = idx[a]; cik = str(int(r["cik"])); nd = a.replace("-", ""); base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{nd}/"
    try:
        pg = sec.get(base + f"{a}-index.htm").decode("utf-8", "ignore")
        docs = []
        for tr in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", pg):
            cells = re.findall(r"(?is)<td[^>]*>(.*?)</td>", tr)
            href = re.search(r'href="(/Archives/[^"]+)"', tr)
            if len(cells) >= 4 and href:
                docs.append((re.sub(r"<[^>]+>", "", cells[3]).strip(), href.group(1)))
        ex = [d for d in docs if d[0].upper().startswith(("EX-99", "EX-1"))  and not d[0].upper().startswith("EX-10")]
        main = next((d for d in docs if d[0].upper() == "8-K"), docs[0] if docs else None)
        tgt = ex[0] if ex else main
        txt = ""
        if tgt:
            txt = text_of(sec.get("https://www.sec.gov" + tgt[1]).decode("utf-8", "ignore"))[:3000]
        head = txt[:700].lower()
        like = bool(VERB.search(head) and RES.search(head) and PER.search(txt[:2000].lower()))
        rows.append({"ticker": r["ticker"], "accession": a, "filing_date": r["filingDate"], "items": r["items"], "ex99_types": "|".join(d[0] for d in ex), "fetched": tgt[0] if tgt else "", "earnings_like": like, "opening_text": txt[:260]})
    except Exception as e:
        rows.append({"ticker": r["ticker"], "accession": a, "filing_date": r["filingDate"], "items": r["items"], "ex99_types": "", "fetched": "ERR", "earnings_like": "", "opening_text": repr(e)[:120]})
    if i % 100 == 0: flush(); print(f"{i}  {time.time()-t0:.0f}s  sec_requests={sec.n_requests}", flush=True)
flush(); print("DONE", len(rows), "earnings_like:", sum(1 for r in rows if r["earnings_like"] in (True, "True")), "errors:", sum(1 for r in rows if r["fetched"] == "ERR"), "sec_requests", sec.n_requests, flush=True)
