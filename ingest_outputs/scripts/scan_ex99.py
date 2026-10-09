"""Stream every stored 8-K-2.02 .txt from GCS, record which <TYPE> documents each full submission contains.
Bytes are hashed/parsed in memory and discarded; only the derived per-filing table is written.
usage: scan_ex99.py --bucket claimledger --manifest manifest.csv --out ex99_types.csv [--workers 8]"""
import argparse, csv, hashlib, re, sys
from concurrent.futures import ThreadPoolExecutor
from google.cloud import storage

ap = argparse.ArgumentParser()
ap.add_argument("--bucket", required=True); ap.add_argument("--manifest", required=True)
ap.add_argument("--out", required=True); ap.add_argument("--workers", type=int, default=8)
a = ap.parse_args()

rows = [r for r in csv.DictReader(open(a.manifest)) if r["source_type"] == "8-K-2.02"]
bucket = storage.Client().bucket(a.bucket)
TYPE = re.compile(r"^<TYPE>(\S+)", re.M)
DOC = re.compile(r"<DOCUMENT>\s*<TYPE>(\S+)(.*?)(?=</DOCUMENT>)", re.S)

def scan(r):
    try:
        data = bucket.blob(r["path"]).download_as_bytes()  # checksum-verified by the client (md5)
        sha_ok = hashlib.sha256(data).hexdigest() == r["sha256"]
        txt = data.decode("latin-1")
        docs = [(m.group(1), len(m.group(2))) for m in DOC.finditer(txt)]
        types = [t for t, _ in docs] or TYPE.findall(txt)
        ex99 = [t for t in types if t.upper().startswith("EX-99")]
        ex991 = [n for t, n in docs if t.upper() == "EX-99.1"]
        return {"ticker": r["ticker"], "cik": r["cik"], "accession": r["accession"], "filing_date": r["filing_date"],
                "published_at": r["published_at"], "items": r["items"], "path": r["path"], "bytes": len(data),
                "sha256_ok": sha_ok, "n_documents": len(types), "doc_types": "|".join(types),
                "ex99_types": "|".join(ex99), "has_ex99_1": bool(ex991), "ex99_1_chars": ex991[0] if ex991 else 0,
                "error": ""}
    except Exception as e:
        return {"ticker": r["ticker"], "cik": r["cik"], "accession": r["accession"], "filing_date": r["filing_date"],
                "published_at": r["published_at"], "items": r["items"], "path": r["path"], "bytes": 0, "sha256_ok": False,
                "n_documents": 0, "doc_types": "", "ex99_types": "", "has_ex99_1": False, "ex99_1_chars": 0, "error": repr(e)}

with ThreadPoolExecutor(a.workers) as ex:
    res = list(ex.map(scan, rows))
res.sort(key=lambda d: (d["ticker"], d["published_at"]))
with open(a.out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(res[0].keys())); w.writeheader(); w.writerows(res)

n = len(res); errs = [d for d in res if d["error"]]
has = [d for d in res if d["has_ex99_1"]]; no = [d for d in res if not d["has_ex99_1"] and not d["error"]]
print(f"8-K-2.02 files scanned: {n} | read errors: {len(errs)} | sha256 mismatches: {sum(1 for d in res if not d['sha256_ok'] and not d['error'])}")
print(f"with EX-99.1: {len(has)} | without EX-99.1: {len(no)} | total MB streamed: {sum(d['bytes'] for d in res)/1e6:.0f}")
for d in errs: print("ERROR", d["path"], d["error"])
for d in no:
    print(f"NO EX-99.1: {d['ticker']} {d['accession']} {d['filing_date']} items={d['items']} ex99_types=[{d['ex99_types']}] all_types=[{d['doc_types']}]")
