"""List the filings of a few tickers that the SEC index shows but the local raw inventory lacks (reads sec.gov: ~1-2 requests per ticker)."""
import csv, json, os, sys
sys.path.insert(0, "src/ingest")
import ingest_edgar as ie

START = "2016-01-01"
tickers = sys.argv[1:]
have = {json.loads(l)["name"] for l in open("ingest_outputs/raw_cache/_inventory_raw.jsonl")}
ciks = {r["ticker"].strip().upper(): r["cik"].strip().zfill(10) for r in csv.DictReader(open("data/universe/universe_ingest.csv"))}
sec = ie.SecClient(os.environ["SEC_USER_AGENT"], max_rps=2.0)
for t in tickers:
    cik = ciks[t]
    pages = ie.load_submission_pages(sec, cik, START)
    n = miss = 0
    for _, _, table in pages:
        for row in ie.iter_rows(table):
            kind = ie.classify(row, START)
            if kind is None:
                continue
            n += 1
            tgt = ie.filing_target(cik, row, kind)
            if tgt is None:
                print(f"{t}: primary document missing for {row['accessionNumber']}"); continue
            if "raw/" + tgt[0] not in have:
                miss += 1
                print(f"{t}: NOT IN RAW  accession={row['accessionNumber']} form={row['form']} items={row['items']!r} "
                      f"filingDate={row['filingDate']} acceptance={row['acceptanceDateTime']} reportDate={row['reportDate']} kind={kind}")
    print(f"{t}: {n} selected filings in the SEC index since {START}, {miss} not in the local raw inventory; {len(pages)} submissions pages; {sec.n_requests} requests so far")
