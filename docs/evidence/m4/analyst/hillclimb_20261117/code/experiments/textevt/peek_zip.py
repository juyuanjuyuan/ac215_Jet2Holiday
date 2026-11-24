"""Peek at the SEC bulk submissions zip structure (zipfile/json only; untrusted data, read as data)."""
import json, sys, zipfile
zpath, cik = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(zpath) as z:
    names = z.namelist()
    print("members", len(names), names[:3])
    mine = [n for n in names if n.startswith(f"CIK{cik}")]
    print("for cik", cik, mine)
    d = json.loads(z.read(f"CIK{cik}.json"))
    print("top keys", list(d.keys()))
    print("filings keys", list(d["filings"].keys()))
    r = d["filings"]["recent"]
    print("recent keys", list(r.keys()), "n", len(r["accessionNumber"]))
    for k in ("accessionNumber", "form", "acceptanceDateTime", "filingDate", "items"):
        print(k, r[k][:4])
    print("files", d["filings"].get("files"))
    for f in d["filings"].get("files", [])[:1]:
        o = json.loads(z.read(f["name"]))
        print("older keys", list(o.keys()), "n", len(o["accessionNumber"]), o["filingDate"][:2], o["filingDate"][-2:])
