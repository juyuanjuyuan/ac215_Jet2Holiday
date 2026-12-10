"""Read-only: fetch live SEC submissions for a few CIKs (rate-limited via the ingest SecClient) and characterise 8-K rows."""
import importlib.util, os, sys, json
from collections import Counter
spec = importlib.util.spec_from_file_location("ie", "src/ingest/ingest_edgar.py"); ie = importlib.util.module_from_spec(spec); spec.loader.exec_module(ie)
sec = ie.SecClient(os.environ.get("SEC_USER_AGENT") or sys.exit("set SEC_USER_AGENT (ADR-0017 B2)"))
targets = dict(a.split("=") for a in sys.argv[1:])
for t, cik in targets.items():
    rows = [r for _, _, tb in ie.load_submission_pages(sec, cik, "2016-01-01") for r in ie.iter_rows(tb) if r["filingDate"] >= "2016-01-01"]
    k8 = [r for r in rows if r["form"] == "8-K"]
    sel = [r for r in k8 if "2.02" in [x.strip() for x in (r["items"] or "").split(",")]]
    print(f"\n=== {t} {cik}: rows since 2016 = {len(rows)}, forms = {dict(Counter(r['form'] for r in rows).most_common(8))}")
    print(f"8-K total {len(k8)}, with 2.02: {len(sel)}, 8-K/A: {sum(1 for r in rows if r['form']=='8-K/A')}")
    print("2.02 by year:", dict(sorted(Counter(r['filingDate'][:4] for r in sel).items())))
    print("item combos on 2.02 filings:", dict(Counter(r['items'] for r in sel).most_common(6)))
    print("most common item combos on ALL 8-Ks:", dict(Counter(r['items'] for r in k8).most_common(6)))
    if t in ("DISH",):
        print("DISH 8-Ks (date, items):", [(r['filingDate'], r['items']) for r in k8 if r['filingDate'][5:7] in ('02','05','08','11')][:40])
