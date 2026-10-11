"""Add named filings to gs://claimledger/raw/ with the fetcher's own code (M2-01.6, 2026-10-10). Filings only: no snapshots.

    SEC_USER_AGENT="<declared contact>" uv run --project src/ingest python docs/evidence/ms2/add_missing_filings.py COST=0000909832-26-000093 ...          # preview
    SEC_USER_AGENT=... uv run --project src/ingest python docs/evidence/ms2/add_missing_filings.py --write COST=0000909832-26-000093 ...                 # upload

Reuses SecClient, RawStore.put (create-only, if_generation_match=0), classify and filing_target of src/ingest/ingest_edgar.py, and builds the object
metadata exactly as ingest_company does, so the objects are what `ingest_edgar.py` would have stored. Only the accessions named on the command line are
touched; each must be found in the SEC submissions index, selected by classify() and absent from raw/. Nothing is deleted or replaced.
"""
import argparse, csv, datetime as dt, hashlib, os, sys

sys.path.insert(0, "src/ingest")
import ingest_edgar as ie

ap = argparse.ArgumentParser()
ap.add_argument("pairs", nargs="+", help="TICKER=ACCESSION")
ap.add_argument("--write", action="store_true")
ap.add_argument("--start", default="2016-01-01")
args = ap.parse_args()

wanted = {}
for p in args.pairs:
    t, acc = p.split("=")
    wanted.setdefault(t.upper(), set()).add(acc)
ciks = {r["ticker"].strip().upper(): r["cik"].strip().zfill(10) for r in csv.DictReader(open("data/universe/universe_ingest.csv"))}
sec = ie.SecClient(os.environ["SEC_USER_AGENT"], max_rps=2.0)
store = ie.RawStore("claimledger", prefix="raw/", dry_run=False)

plan = []
for t, accs in wanted.items():
    cik = ciks[t]
    common = {"cik": cik, "ticker": t, "license": "sec_public"}
    found = set()
    for _, _, table in ie.load_submission_pages(sec, cik, args.start):
        for row in ie.iter_rows(table):
            if row["accessionNumber"] not in accs:
                continue
            kind = ie.classify(row, args.start)
            assert kind, f"{t} {row['accessionNumber']}: not a selected kind"
            path, url, ctype = ie.filing_target(cik, row, kind)
            assert not store.exists(path), f"{path} already exists in raw/"
            meta = {**common, "source_type": kind, "source_url": url, "accession": row["accessionNumber"], "form": row["form"],
                    "items": row["items"], "filing_date": row["filingDate"], "published_at": row["acceptanceDateTime"],
                    "report_date": row["reportDate"]}
            plan.append((t, path, url, ctype, meta))
            found.add(row["accessionNumber"])
    assert found == accs, f"{t}: not found in the SEC index: {accs - found}"

for t, path, url, ctype, meta in plan:
    print(f"{'WRITE' if args.write else 'PREVIEW'} {t} raw/{path}\n    {url}\n    {ctype} published_at={meta['published_at']} items={meta['items']!r}")
if args.write:
    for t, path, url, ctype, meta in plan:
        data = sec.get(url)
        outcome = store.put(path, data, ctype, meta)
        print(f"{t}: {outcome} raw/{path} bytes={len(data)} sha256={hashlib.sha256(data).hexdigest()} at {dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}")
    print("stats:", dict(store.stats))
