#!/usr/bin/env python3
"""
Claim Ledger -- raw-layer ingest: SEC EDGAR -> GCS (append-only).

Single-bucket layout (layers are prefixes):  raw/  processed/  annotations/  runs/
Objects this script writes under raw/ (cik10 = zero-padded 10-digit CIK):
  raw/edgar-index/submissions/{cik10}/{YYYY-MM-DD}/{name}.json  submissions snapshot (defines the expected-document list)
  raw/edgar-xbrl/companyfacts/{cik10}/{YYYY-MM-DD}.json         companyfacts snapshot (a live view, so stored by date)
  raw/edgar/{cik10}/{accession}/{primaryDocument}               10-K / 10-Q primary document (contains MD&A)
  raw/edgar/{cik10}/{accession}/{accession}.txt                 8-K Item 2.02 full submission (contains EX-99.1)
and one run report per run under runs/.

Guarantees:
  - create-only uploads (if_generation_match=0): an existing object is never overwritten
  - skip-before-fetch: a rerun does not re-download filings that are already stored,
    so an interrupted run can simply be restarted
  - every object carries self-describing metadata; rebuild_manifest.py reconstructs the manifest from the bucket alone

Usage:
  python ingest_edgar.py --bucket claimledger-xxxx \
      --tickers AAPL MSFT NVDA META GOOGL --start 2018-01-01 \
      --user-agent "ClaimLedger AC215 you@g.harvard.edu" [--dry-run]
  python ingest_edgar.py --bucket claimledger-xxxx --universe-csv data/universe/universe_ingest.csv ...
      (CIK-based: the csv has a `cik,ticker` header; needed for delisted companies that are no longer in
       SEC's current ticker map, and where a 2015 ticker now belongs to a different company)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import mimetypes
import sys
import time
import uuid
from collections import Counter, defaultdict

import requests
from google.api_core.exceptions import PreconditionFailed
from google.cloud import storage

FETCHER_VERSION = "edgar-v0.3"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data"
DATA_API = "https://data.sec.gov"
TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
ROW_FIELDS = ("accessionNumber", "filingDate", "acceptanceDateTime", "reportDate",
              "form", "items", "primaryDocument")


# --------------------------------------------------------------------------- SEC client
class SecClient:
    """Rate-limited GET with exponential backoff. SEC fair access: <= 10 req/s and a declared User-Agent."""

    def __init__(self, user_agent: str, max_rps: float = 5.0, max_retries: int = 6):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.min_interval = 1.0 / max_rps
        self.max_retries = max_retries
        self._last = 0.0
        self.n_requests = 0

    def get(self, url: str) -> bytes:
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.n_requests += 1
            status, err = None, None
            try:
                r = self.session.get(url, timeout=60)
                if r.status_code == 200:
                    return r.content
                if r.status_code == 404:
                    raise FileNotFoundError(url)
                status = r.status_code
            except requests.RequestException as e:
                err = e
            backoff = min(5 * 2 ** attempt, 300)
            hint = "  (persistent 403 at startup usually means a bad User-Agent)" if status == 403 else ""
            print(f"  [retry {attempt + 1}/{self.max_retries}] {url} status={status} err={err} "
                  f"sleep={backoff}s{hint}", file=sys.stderr)
            time.sleep(backoff)
        raise RuntimeError(f"giving up on {url}")


# --------------------------------------------------------------------------- raw store
class RawStore:
    """Append-only writer for the raw layer. Paths passed in are relative to `prefix`."""

    def __init__(self, bucket_name: str, prefix: str = "raw/", dry_run: bool = False,
                 client: storage.Client | None = None, fetcher: str = FETCHER_VERSION):
        self.bucket = (client or storage.Client()).bucket(bucket_name.removeprefix("gs://").strip("/"))
        self.fetcher = fetcher  # recorded in every object's metadata (ingest_market.py passes its own version)
        self.prefix = prefix.strip("/") + "/" if prefix.strip("/") else ""
        self.dry_run = dry_run
        self.stats: Counter = Counter()

    def _full(self, path: str) -> str:
        return self.prefix + path

    def exists(self, path: str) -> bool:
        return self.bucket.blob(self._full(path)).exists()

    def put(self, path: str, data: bytes, content_type: str, meta: dict, snapshot: bool = False) -> str:
        """Create-only upload. Outcome: created | exists | snapshot_kept_first | conflict | would_create."""
        if self.dry_run:
            self.stats["would_create"] += 1
            return "would_create"
        full = self._full(path)
        digest = hashlib.sha256(data).hexdigest()
        blob = self.bucket.blob(full)
        blob.metadata = {**{k: "" if v is None else str(v) for k, v in meta.items()},
                         "sha256": digest,
                         "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                         "fetcher": self.fetcher}
        try:
            blob.upload_from_string(data, content_type=content_type, if_generation_match=0)
            outcome = "created"
        except PreconditionFailed:
            existing = self.bucket.get_blob(full)
            same = existing is not None and (existing.metadata or {}).get("sha256") == digest
            if same:
                outcome = "exists"
            elif snapshot:
                # Same-day snapshot whose live source changed since the first fetch: keep the first one.
                outcome = "snapshot_kept_first"
            else:
                outcome = "conflict"
                print(f"  [CONFLICT] {full}: stored object differs from fetched content", file=sys.stderr)
        self.stats[outcome] += 1
        return outcome


# --------------------------------------------------------------------------- EDGAR helpers
def load_ticker_map(sec: SecClient) -> dict[str, str]:
    data = json.loads(sec.get(TICKER_MAP_URL))
    return {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in data.values()}


def load_universe(path: str) -> list[tuple[str, str]]:
    """(ticker, cik10) pairs from a `cik,ticker` csv. The CIK is the key; the ticker is only a label."""
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or {"cik", "ticker"} - set(reader.fieldnames):
            sys.exit(f"{path}: expected a header with columns cik,ticker (got {reader.fieldnames})")
        rows = [(r["ticker"].strip().upper(), r["cik"].strip().zfill(10)) for r in reader if r["cik"].strip()]
    for label, vals in (("cik", [c for _, c in rows]), ("ticker", [t for t, _ in rows])):
        dupes = sorted(v for v, n in Counter(vals).items() if n > 1)
        if dupes:
            sys.exit(f"{path}: duplicate {label} values: {dupes}")
    return rows


def load_submission_pages(sec: SecClient, cik10: str, start: str) -> list[tuple[str, bytes, dict]]:
    """Main submissions file plus the paged history files that overlap [start, now]."""
    name = f"CIK{cik10}.json"
    raw = sec.get(f"{DATA_API}/submissions/{name}")
    main = json.loads(raw)
    pages = [(name, raw, main["filings"]["recent"])]
    for f in main["filings"].get("files", []):
        if f.get("filingTo", "9999-12-31") < start:
            continue
        praw = sec.get(f"{DATA_API}/submissions/{f['name']}")
        pages.append((f["name"], praw, json.loads(praw)))
    return pages


def iter_rows(table: dict):
    n = len(table.get("accessionNumber", []))
    cols = {k: (table.get(k) or [""] * n) for k in ROW_FIELDS}
    for i in range(n):
        yield {k: cols[k][i] for k in ROW_FIELDS}


def classify(row: dict, start: str) -> str | None:
    """Which filings belong in the raw layer. Amendments (/A) are excluded for now."""
    if (row["filingDate"] or "") < start:
        return None
    form = row["form"]
    if form in ("10-K", "10-Q"):
        return form
    if form == "8-K" and "2.02" in [x.strip() for x in (row["items"] or "").split(",")]:
        return "8-K-2.02"
    return None


def filing_target(cik10: str, row: dict, kind: str) -> tuple[str, str, str] | None:
    """(gcs_path, url, content_type) for a selected filing, or None if the primary document is missing."""
    acc = row["accessionNumber"]
    base = f"{ARCHIVES}/{int(cik10)}/{acc.replace('-', '')}"
    if kind == "8-K-2.02":
        fname = f"{acc}.txt"  # full submission: contains EX-99.1 with its <TYPE> header
    else:
        fname = row["primaryDocument"]
        if not fname:
            return None
    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    return f"edgar/{cik10}/{acc}/{fname}", f"{base}/{fname}", ctype


# --------------------------------------------------------------------------- per-company ingest
def ingest_company(sec: SecClient, store: RawStore, ticker: str, cik10: str, start: str, today: str,
                   expected: dict, failures: list) -> None:
    common = {"cik": cik10, "ticker": ticker, "license": "sec_public"}

    # 1) submissions snapshot (also the source of the expected-document list)
    pages = load_submission_pages(sec, cik10, start)
    for name, raw, _ in pages:
        store.put(f"edgar-index/submissions/{cik10}/{today}/{name}", raw, "application/json",
                  {**common, "source_type": "submissions", "source_url": f"{DATA_API}/submissions/{name}",
                   "published_at": ""}, snapshot=True)

    # 2) companyfacts snapshot
    cf_path = f"edgar-xbrl/companyfacts/{cik10}/{today}.json"
    cf_url = f"{DATA_API}/api/xbrl/companyfacts/CIK{cik10}.json"
    if store.exists(cf_path):
        store.stats["skipped_existing"] += 1
    elif store.dry_run:
        store.stats["would_create"] += 1
    else:
        try:
            store.put(cf_path, sec.get(cf_url), "application/json",
                      {**common, "source_type": "companyfacts", "source_url": cf_url, "published_at": ""},
                      snapshot=True)
        except FileNotFoundError:
            store.stats["not_found"] += 1
            failures.append({"ticker": ticker, "url": cf_url, "reason": "not_found"})

    # 3) filings
    for _, _, table in pages:
        for row in iter_rows(table):
            kind = classify(row, start)
            if kind is None:
                continue
            expected[ticker][kind] += 1
            target = filing_target(cik10, row, kind)
            if target is None:
                store.stats["missing_primary_doc"] += 1
                failures.append({"ticker": ticker, "accession": row["accessionNumber"],
                                 "reason": "missing_primary_doc"})
                continue
            path, url, ctype = target
            if store.exists(path):
                store.stats["skipped_existing"] += 1
                continue
            if store.dry_run:
                store.stats["would_create"] += 1
                continue
            meta = {**common, "source_type": kind, "source_url": url,
                    "accession": row["accessionNumber"], "form": row["form"], "items": row["items"],
                    "filing_date": row["filingDate"],
                    "published_at": row["acceptanceDateTime"],  # t0: dissemination time, not filing date
                    "report_date": row["reportDate"]}
            try:
                store.put(path, sec.get(url), ctype, meta)
            except FileNotFoundError:
                store.stats["not_found"] += 1
                failures.append({"ticker": ticker, "url": url, "reason": "not_found"})
            except Exception as e:  # keep going; the report lists what failed
                store.stats["error"] += 1
                failures.append({"ticker": ticker, "url": url, "reason": repr(e)})


# --------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description="Claim Ledger raw-layer ingest: EDGAR -> GCS")
    ap.add_argument("--bucket", required=True, help="bucket name (with or without gs://)")
    ap.add_argument("--prefix", default="raw/", help="layer prefix for raw objects (default raw/)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--tickers", nargs="+")
    src.add_argument("--tickers-file", help="one ticker per line")
    src.add_argument("--universe-csv", help="csv with a `cik,ticker` header; companies are looked up by CIK")
    ap.add_argument("--start", default="2018-01-01", help="earliest filing date, YYYY-MM-DD")
    ap.add_argument("--user-agent", required=True, help='e.g. "ClaimLedger AC215 you@g.harvard.edu"')
    ap.add_argument("--max-rps", type=float, default=5.0)
    ap.add_argument("--dry-run", action="store_true", help="plan only: fetch indexes, write nothing")
    args = ap.parse_args()

    if args.max_rps > 10:
        sys.exit("SEC fair access limit is 10 requests/second")
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()

    sec = SecClient(args.user_agent, max_rps=args.max_rps)
    store = RawStore(args.bucket, prefix=args.prefix, dry_run=args.dry_run)
    if args.universe_csv:
        targets = load_universe(args.universe_csv)  # (ticker, cik10); no ticker-map lookup
    else:
        tickers = args.tickers or [t.strip() for t in open(args.tickers_file) if t.strip()]
        tmap = load_ticker_map(sec)
        targets = [(t, tmap.get(t.upper())) for t in tickers]
    expected: dict = defaultdict(Counter)
    failures: list = []

    for t, cik10 in targets:
        if cik10 is None:
            failures.append({"ticker": t, "reason": "ticker_not_in_sec_map"})
            print(f"== {t}: not found in SEC ticker map", file=sys.stderr)
            continue
        print(f"== {t} (CIK {cik10})")
        try:
            ingest_company(sec, store, t.upper(), cik10, args.start, today, expected, failures)
        except Exception as e:
            failures.append({"ticker": t, "reason": f"company_level_error: {e!r}"})
            print(f"   company-level error: {e!r}", file=sys.stderr)
        print(f"   expected: {dict(expected[t.upper()])}  running stats: {dict(store.stats)}")

    report = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "fetcher": FETCHER_VERSION, "args": vars(args), "sec_requests": sec.n_requests,
              "stats": dict(store.stats), "expected": {k: dict(v) for k, v in expected.items()},
              "failures": failures}
    stamp = report["run_at"].replace(":", "").replace("+0000", "Z")
    out = f"run_report_{stamp}_{uuid.uuid4().hex[:6]}.json"
    with open(out, "w") as f:
        json.dump(report, f, indent=2)
    if not args.dry_run:
        # Collect every teammate's report in one place: the coverage table is built from runs/.
        store.bucket.blob(f"runs/{out}").upload_from_filename(out, content_type="application/json")
    print(f"\nstats: {dict(store.stats)}\nfailures: {len(failures)}\nreport: {out}"
          + ("" if args.dry_run else f" (also uploaded to runs/{out})"))


if __name__ == "__main__":
    main()
