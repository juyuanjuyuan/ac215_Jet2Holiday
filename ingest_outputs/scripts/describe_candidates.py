"""Stream only the flagged candidate 8-Ks and derive a headline + lead sentences for each (bytes discarded)."""
import csv, re, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, "ingest_outputs/scripts")
import analyze_8k_exhibits as A
from google.cloud import storage
bucket = storage.Client().bucket("claimledger")
rows = [r for r in csv.DictReader(open("ingest_outputs/full/candidate_revisions_raw.csv")) if r["to_describe"] == "1"]
KEEP = ("ticker", "filing_date", "accession", "fiscal_year", "n_in_fy", "days_since_prev_202", "prev_202_date", "flags", "cluster_id", "cluster_size", "text_chars", "items", "guidance_flag", "revision_words")
SKIP = re.compile(r"^(contact|investor|media|for immediate|exhibit|press release|news release|source:|www\.|https?:|email|e-mail|tel|phone|\(|nasdaq|\d{1,2}/\d{1,2}|[a-z]+ \d{1,2}, 20\d\d$|.{0,24}$)", re.I)
KEY = re.compile(r"\b(reports?|announces?|updates?|revises?|expects?|raises?|provides?|results|guidance|outlook|preliminary|estimated|exceeds?|issues?|recast|realign\w*|email|e-mail|transcript|presentation|conference)\b", re.I)
JUNK = re.compile(r"@|\(?\d{3}\)?[ -.]\d{3}[ -.]\d{4}|media relations|investor relations:|for more information|contact|^for release|^source", re.I)
def clean(l):
    l = re.sub(r"\S+@\S+", " ", l); l = re.sub(r"\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}", " ", l)
    return re.sub(r"\s+", " ", l).strip()
def headline(text):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    cand = [(i, clean(l)) for i, l in enumerate(lines[:40])]
    for i, l in cand:
        if len(l) >= 25 and KEY.search(l) and not JUNK.search(l) and not re.search(r"^[A-Z][a-z]+ [A-Z][a-z]+ (Vice|Corporate|Senior)", l):
            rest = " ".join(clean(x) for x in lines[i + 1:i + 5])
            return l[:230], re.sub(r"\s+", " ", rest)[:380]
    for i, l in cand:
        if len(l) >= 25 and not JUNK.search(l): return l[:230], " ".join(lines[i + 1:i + 4])[:380]
    return (lines[0][:230] if lines else ""), ""
def one(r):
    try:
        txt = bucket.blob(r["path"]).download_as_bytes().decode("latin-1")
        ex99, main = A.extract(txt)
        if ex99: h, lead = headline(ex99[0][1]); src = ex99[0][0]
        else:
            body = re.sub(r"(?is)^.*?item\s*2\.02[^\n]*\n", "", main, count=1); h, lead = headline(body); src = "8-K body"
        return {**{k: r[k] for k in KEEP}, "exhibit": src, "headline": h, "lead": lead, "error": ""}
    except Exception as e:
        return {**{k: r[k] for k in KEEP}, "exhibit": "", "headline": "", "lead": "", "error": repr(e)}
with ThreadPoolExecutor(12) as ex: res = list(ex.map(one, rows))
res.sort(key=lambda d: (d["ticker"], d["filing_date"]))
with open("ingest_outputs/full/candidate_revisions_described.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res[0])); w.writeheader(); w.writerows(res)
print("described", len(res), "errors", sum(1 for r in res if r["error"]))
