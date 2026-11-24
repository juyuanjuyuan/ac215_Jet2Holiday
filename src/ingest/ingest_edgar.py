#!/usr/bin/env python3
"""
Claim Ledger -- raw-layer ingest: SEC EDGAR -> GCS (append-only).

Single-bucket layout (layers are prefixes):  raw/  processed/  annotations/  runs/
Objects this script writes under raw/ (cik10 = zero-padded 10-digit CIK):
  raw/edgar-index/submissions/{cik10}/{YYYY-MM-DD}/{name}.json  submissions snapshot (defines the expected-document list)
  raw/edgar-index/filing-index/{cik10}/{accession}-index.htm    EDGAR filing-index page of a 10-K / 10-Q: its "Accepted" time
                                                                 is SEC's acceptance time, the t0 source (edgar-v0.5, ADR-0019)
  raw/edgar-xbrl/companyfacts/{cik10}/{YYYY-MM-DD}.json         companyfacts snapshot (a live view, so stored by date)
  raw/edgar/{cik10}/{accession}/{primaryDocument}               10-K / 10-Q primary document (contains MD&A)
  raw/edgar/{cik10}/{accession}/{accession}.txt                 8-K full submission (contains the EX-99* release): source
                                                                 type 8-K-2.02 (Item 2.02), or 8-K-earnings / 8-K-guidance
                                                                 (no Item 2.02; see releases.py, D14, ADR-0018)
and one run report per run under runs/, which also lists every non-2.02 8-K that was read and why it was or was not kept.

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

Release scan (edgar-v0.4): an 8-K without Item 2.02 but with Item 7.01, 8.01 or 9.01 is a candidate. Its full submission is
fetched and its press-release exhibit classified (releases.py); an earnings release or a guidance update is stored, anything
else is only listed in the run report. This costs one SEC request per candidate on every run (about 3,100 for the 50
companies since 2016), also in --dry-run, which therefore reads candidates from SEC but still writes nothing.
--release-scan-since limits the scan to recent filings (incremental runs); --no-release-scan restores the v0.3 selection;
--release-scan-only runs the scan alone (no snapshots, no other filings): the D14 backfill.

Filing-index pages (edgar-v0.5, ADR-0019): every selected 10-K / 10-Q also gets its EDGAR filing-index page stored, whether or not
its document is already stored, so a normal run fills in missing pages. One SEC request per page not yet stored. A page is stored
only if it shows the accession and an "Accepted" time; anything else is a failure in the run report, because raw/ is write-once.
--filing-index-only stores these pages alone (no snapshots, no other filings, no release scan): the ADR-0019 backfill.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import mimetypes
import os
import re
import sys
import time
import uuid
from collections import Counter, defaultdict

import requests
from google.api_core.exceptions import PreconditionFailed
from google.cloud import storage

import releases

FETCHER_VERSION = "edgar-v0.5"
ARCHIVES = "https://www.sec.gov/Archives/edgar/data"
DATA_API = "https://data.sec.gov"
TICKER_MAP_URL = "https://www.sec.gov/files/company_tickers.json"
ROW_FIELDS = ("accessionNumber", "filingDate", "acceptanceDateTime", "reportDate",
              "form", "items", "primaryDocument")
RELEASE_CANDIDATE = "8-K-release-candidate"  # not a source type: a candidate becomes 8-K-earnings, 8-K-guidance or nothing
CANDIDATE_ITEMS = {"7.01", "8.01", "9.01"}
RELEASE_SOURCE_TYPES = {"earnings": "8-K-earnings", "guidance": "8-K-guidance"}
PERIODIC_FORMS = ("10-K", "10-Q")
FILING_INDEX = "filing-index"  # source type of a stored EDGAR filing-index page (ADR-0019)
ACCEPTED_FIELD = re.compile(rb'Accepted</div>\s*<div class="info">\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}<')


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

    def metadata(self, path: str) -> dict | None:
        """The stored object's metadata, or None if there is no object at path."""
        blob = self.bucket.get_blob(self._full(path))
        return None if blob is None else (blob.metadata or {})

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


def items_of(row: dict) -> set[str]:
    return {x.strip() for x in (row["items"] or "").split(",") if x.strip()}


def classify(row: dict, start: str) -> str | None:
    """Which filings belong in the raw layer, from the index row alone. Amendments (/A) are excluded for now.
    RELEASE_CANDIDATE means the content decides (releases.py)."""
    if (row["filingDate"] or "") < start:
        return None
    form = row["form"]
    if form in ("10-K", "10-Q"):
        return form
    if form == "8-K":
        items = items_of(row)
        if "2.02" in items:
            return "8-K-2.02"
        if items & CANDIDATE_ITEMS:
            return RELEASE_CANDIDATE
    return None


def filing_target(cik10: str, row: dict, kind: str) -> tuple[str, str, str] | None:
    """(gcs_path, url, content_type) for a selected filing, or None if the primary document is missing."""
    acc = row["accessionNumber"]
    base = f"{ARCHIVES}/{int(cik10)}/{acc.replace('-', '')}"
    if kind.startswith("8-K"):
        fname = f"{acc}.txt"  # full submission: contains EX-99.1 with its <TYPE> header
    else:
        fname = row["primaryDocument"]
        if not fname:
            return None
    ctype = mimetypes.guess_type(fname)[0] or "application/octet-stream"
    return f"edgar/{cik10}/{acc}/{fname}", f"{base}/{fname}", ctype


def filing_index_target(cik10: str, row: dict) -> tuple[str, str]:
    """(gcs_path, url) of a filing's EDGAR filing-index page."""
    acc = row["accessionNumber"]
    return (f"edgar-index/filing-index/{cik10}/{acc}-index.htm",
            f"{ARCHIVES}/{int(cik10)}/{acc.replace('-', '')}/{acc}-index.htm")


def is_filing_index_page(data: bytes, accession: str) -> bool:
    """The page names the accession and has an "Accepted" time (US Eastern wall clock, YYYY-MM-DD HH:MM:SS)."""
    return accession.encode() in data and ACCEPTED_FIELD.search(data) is not None


# --------------------------------------------------------------------------- per-company ingest
def filing_meta(common: dict, kind: str, url: str, row: dict) -> dict:
    return {**common, "source_type": kind, "source_url": url,
            "accession": row["accessionNumber"], "form": row["form"], "items": row["items"],
            "filing_date": row["filingDate"],
            "published_at": row["acceptanceDateTime"],  # t0: dissemination time, not filing date
            "report_date": row["reportDate"]}


def scan_release(sec: SecClient, store: RawStore, ticker: str, cik10: str, row: dict, common: dict,
                 expected: dict, failures: list, scan: list) -> None:
    """A non-2.02 8-K with Item 7.01/8.01/9.01: keep it if its exhibit is an earnings release or a guidance update."""
    path, url, ctype = filing_target(cik10, row, RELEASE_CANDIDATE)
    rec = {"ticker": ticker, "cik": cik10, "accession": row["accessionNumber"], "filing_date": row["filingDate"],
           "items": row["items"], "source_type": "", "release_doc": "", "release_match": "", "outcome": ""}
    scan.append(rec)
    stored = store.metadata(path)
    if stored is not None:  # kept by an earlier run: the stored decision stands (raw is write-once)
        rec.update(source_type=stored.get("source_type", ""), release_doc=stored.get("release_doc", ""),
                   release_match=stored.get("release_match", ""), outcome="skipped_existing")
        expected[ticker][rec["source_type"]] += 1
        store.stats["skipped_existing"] += 1
        return
    try:
        data = sec.get(url)
    except FileNotFoundError:
        rec["outcome"] = "not_found"
        store.stats["not_found"] += 1
        failures.append({"ticker": ticker, "url": url, "reason": "not_found"})
        return
    except Exception as e:  # keep going; the report lists what failed
        rec["outcome"] = "error"
        store.stats["error"] += 1
        failures.append({"ticker": ticker, "url": url, "reason": repr(e)})
        return
    decision = releases.classify_submission(data)
    if decision["release_class"] is None:
        rec["outcome"] = "not_a_release"
        store.stats["release_scan_rejected"] += 1
        return
    kind = RELEASE_SOURCE_TYPES[decision["release_class"]]
    rec.update(source_type=kind, release_doc=decision["release_doc"], release_match=decision["release_match"])
    expected[ticker][kind] += 1
    meta = {**filing_meta(common, kind, url, row), "release_rule": releases.RULE_VERSION,
            "release_doc": decision["release_doc"], "release_match": decision["release_match"]}
    rec["outcome"] = store.put(path, data, ctype, meta)


def store_filing_index(sec: SecClient, store: RawStore, ticker: str, cik10: str, row: dict, common: dict,
                       expected: dict, failures: list) -> None:
    """The EDGAR filing-index page of a selected 10-K / 10-Q: create-only, skipped when stored, checked before it is stored."""
    path, url = filing_index_target(cik10, row)
    acc = row["accessionNumber"]
    expected[ticker][FILING_INDEX] += 1
    if store.exists(path):
        store.stats["skipped_existing"] += 1
        return
    if store.dry_run:
        store.stats["would_create"] += 1
        return
    try:
        data = sec.get(url)
    except FileNotFoundError:
        store.stats["not_found"] += 1
        failures.append({"ticker": ticker, "url": url, "reason": "not_found"})
        return
    except Exception as e:  # keep going; the report lists what failed
        store.stats["error"] += 1
        failures.append({"ticker": ticker, "url": url, "reason": repr(e)})
        return
    if not is_filing_index_page(data, acc):
        store.stats["filing_index_unreadable"] += 1
        failures.append({"ticker": ticker, "url": url, "accession": acc, "reason": "filing_index_unreadable"})
        return
    store.put(path, data, "text/html", {**common, "source_type": FILING_INDEX, "source_url": url, "accession": acc,
                                        "form": row["form"], "filing_date": row["filingDate"]})


def ingest_company(sec: SecClient, store: RawStore, ticker: str, cik10: str, start: str, today: str,
                   expected: dict, failures: list, scan: list | None = None, scan_since: str | None = None,
                   release_scan_only: bool = False, filing_index_only: bool = False) -> None:
    """scan=None skips the release scan (the v0.3 selection); otherwise every candidate's decision is appended to scan.
    release_scan_only: read the submissions index but store no snapshot and no other filing (a backfill that leaves
    what process reads for existing filings unchanged, as for the three filings added on 2026-10-10).
    filing_index_only: the same, storing only the filing-index pages of the selected 10-K / 10-Q (ADR-0019 backfill)."""
    if release_scan_only and filing_index_only:
        raise ValueError("release_scan_only and filing_index_only exclude each other")
    common = {"cik": cik10, "ticker": ticker, "license": "sec_public"}
    backfill = release_scan_only or filing_index_only

    # 1) submissions snapshot (also the source of the expected-document list)
    pages = load_submission_pages(sec, cik10, start)
    for name, raw, _ in ([] if backfill else pages):
        store.put(f"edgar-index/submissions/{cik10}/{today}/{name}", raw, "application/json",
                  {**common, "source_type": "submissions", "source_url": f"{DATA_API}/submissions/{name}",
                   "published_at": ""}, snapshot=True)

    # 2) companyfacts snapshot
    cf_path = f"edgar-xbrl/companyfacts/{cik10}/{today}.json"
    cf_url = f"{DATA_API}/api/xbrl/companyfacts/CIK{cik10}.json"
    if backfill:
        pass  # backfill: a new companyfacts snapshot would change what process reads (it takes the latest per CIK)
    elif store.exists(cf_path):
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
            if kind == RELEASE_CANDIDATE:
                if scan is not None and not filing_index_only and row["filingDate"] >= (scan_since or start):
                    scan_release(sec, store, ticker, cik10, row, common, expected, failures, scan)
                continue
            if release_scan_only:
                continue
            if kind in PERIODIC_FORMS:
                store_filing_index(sec, store, ticker, cik10, row, common, expected, failures)
            if filing_index_only:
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
            try:
                store.put(path, sec.get(url), ctype, filing_meta(common, kind, url, row))
            except FileNotFoundError:
                store.stats["not_found"] += 1
                failures.append({"ticker": ticker, "url": url, "reason": "not_found"})
            except Exception as e:  # keep going; the report lists what failed
                store.stats["error"] += 1
                failures.append({"ticker": ticker, "url": url, "reason": repr(e)})


# --------------------------------------------------------------------------- main
def report_args(args: argparse.Namespace) -> dict:
    """The run's arguments as its report records them. The SEC contact (`--user-agent` or `$SEC_USER_AGENT`) is left out, so it is
    not stored in the local report or in `runs/` (ADR-0001: the contact comes from the command line or the environment)."""
    rec = dict(vars(args))
    if rec.get("user_agent"):
        rec["user_agent"] = "<not recorded>"
    return rec


def main() -> None:
    ap = argparse.ArgumentParser(description="Claim Ledger raw-layer ingest: EDGAR -> GCS")
    ap.add_argument("--bucket", required=True, help="bucket name (with or without gs://)")
    ap.add_argument("--prefix", default="raw/", help="layer prefix for raw objects (default raw/)")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--tickers", nargs="+")
    src.add_argument("--tickers-file", help="one ticker per line")
    src.add_argument("--universe-csv", help="csv with a `cik,ticker` header; companies are looked up by CIK")
    ap.add_argument("--start", default="2018-01-01", help="earliest filing date, YYYY-MM-DD")
    ap.add_argument("--user-agent", default=os.environ.get("SEC_USER_AGENT"),
                    help='e.g. "ClaimLedger AC215 you@g.harvard.edu" (default: $SEC_USER_AGENT, ADR-0017 B2)')
    ap.add_argument("--max-rps", type=float, default=5.0)
    ap.add_argument("--dry-run", action="store_true",
                    help="plan only: fetch indexes and release-scan candidates, write nothing")
    ap.add_argument("--no-release-scan", action="store_true",
                    help="v0.3 selection: 8-K only with Item 2.02, no non-2.02 candidates read")
    ap.add_argument("--release-scan-since", help="scan only non-2.02 8-Ks filed on or after this date (default: --start)")
    ap.add_argument("--release-scan-only", action="store_true",
                    help="backfill: run only the release scan; no snapshots, no 10-K/10-Q/8-K-2.02 (ADR-0018)")
    ap.add_argument("--filing-index-only", action="store_true",
                    help="backfill: store only the filing-index pages of the 10-K/10-Q; no snapshots, no filings, no release scan (ADR-0019)")
    args = ap.parse_args()

    if args.release_scan_only and args.no_release_scan:
        sys.exit("--release-scan-only and --no-release-scan exclude each other")
    if args.filing_index_only and args.release_scan_only:
        sys.exit("--filing-index-only and --release-scan-only exclude each other")
    if not args.user_agent:
        sys.exit("SEC fair access needs a contact: pass --user-agent or set SEC_USER_AGENT")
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
    scan: list | None = None if (args.no_release_scan or args.filing_index_only) else []

    for t, cik10 in targets:
        if cik10 is None:
            failures.append({"ticker": t, "reason": "ticker_not_in_sec_map"})
            print(f"== {t}: not found in SEC ticker map", file=sys.stderr)
            continue
        print(f"== {t} (CIK {cik10})")
        try:
            ingest_company(sec, store, t.upper(), cik10, args.start, today, expected, failures,
                           scan=scan, scan_since=args.release_scan_since, release_scan_only=args.release_scan_only,
                           filing_index_only=args.filing_index_only)
        except Exception as e:
            failures.append({"ticker": t, "reason": f"company_level_error: {e!r}"})
            print(f"   company-level error: {e!r}", file=sys.stderr)
        print(f"   expected: {dict(expected[t.upper()])}  running stats: {dict(store.stats)}")

    report = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
              "fetcher": FETCHER_VERSION, "args": report_args(args), "sec_requests": sec.n_requests,
              "stats": dict(store.stats), "expected": {k: dict(v) for k, v in expected.items()},
              "failures": failures, "release_rule": None if scan is None else releases.RULE_VERSION,
              "release_scan": scan}
    stamp = report["run_at"].replace(":", "").replace("+0000", "Z")
    out = f"run_report_{stamp}_{uuid.uuid4().hex[:6]}.json"
    with open(out, "w") as f:
        json.dump(report, f, indent=2)
    if not args.dry_run:
        # Collect every teammate's report in one place: the coverage table is built from runs/.
        store.bucket.blob(f"runs/{out}").upload_from_filename(out, content_type="application/json")
    if scan is not None:
        kept = Counter((r["ticker"], r["source_type"]) for r in scan if r["source_type"])
        print(f"\nrelease scan: {len(scan)} candidates read, {sum(kept.values())} kept")
        for (ticker, st), c in sorted(kept.items()):
            print(f"  {ticker:6s} {st:14s} {c}")
    print(f"\nstats: {dict(store.stats)}\nfailures: {len(failures)}\nreport: {out}"
          + ("" if args.dry_run else f" (also uploaded to runs/{out})"))


if __name__ == "__main__":
    main()
