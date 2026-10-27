"""The t0 referee: SEC's EDGAR filing-index page states when a filing was accepted ("Accepted", US Eastern wall clock) and its
filing date. The 2026-09-29 audit read it for all 4,059 stored filings (c2_referee_full.py); this module keeps those readings in
a tracked cache (ingest_outputs/audit/sec_cache/edgar_index_accepted.csv) and asks SEC only for filings the cache lacks.

SEC fair access (AGENTS.md section 5): at most `max_rps` requests per second from this one sequential client (5 by default, below
the limit of 10), a declared User-Agent read from $SEC_USER_AGENT (ADR-0017 B2), exponential backoff on errors.
"""
from __future__ import annotations

import csv
import re
import sys
import time
from pathlib import Path

ACCEPTED = re.compile(r'Accepted</div>\s*<div class="info">([^<]+)')
FILING_DATE = re.compile(r'Filing Date</div>\s*<div class="info">([^<]+)')
FIELDS = ["accession", "cik", "index_accepted_et", "index_filing_date", "source"]


def index_url(cik: str, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{accession}-index.htm"


def parse_index(html: str) -> tuple[str, str]:
    """("YYYY-MM-DD HH:MM:SS" accepted, "YYYY-MM-DD" filing date) from an EDGAR filing-index page; "" when absent."""
    a = (ACCEPTED.findall(html) or [""])[0].strip()
    fd = (FILING_DATE.findall(html) or [""])[0].strip()
    return a, fd


class SecClient:
    """Sequential, rate-limited GET with exponential backoff."""

    def __init__(self, user_agent: str, max_rps: float = 5.0, max_retries: int = 6):
        import requests

        if not user_agent or "@" not in user_agent:
            raise SystemExit("STOP: SEC fair access needs a User-Agent with a contact: set SEC_USER_AGENT (ADR-0017 B2)")
        self._requests = requests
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
            except self._requests.RequestException as e:
                err = e
            backoff = min(5 * 2 ** attempt, 300)
            print(f"  [retry {attempt + 1}/{self.max_retries}] {url} status={status} err={err} sleep={backoff}s", file=sys.stderr)
            time.sleep(backoff)
        raise RuntimeError(f"giving up on {url}")


class RefereeCache:
    """accession -> {accession, cik, index_accepted_et, index_filing_date, source}. Saved sorted by accession."""

    def __init__(self, path: Path):
        self.path = path
        self.rows: dict[str, dict] = {}
        if path.exists():
            with open(path, newline="") as f:
                self.rows = {r["accession"]: r for r in csv.DictReader(f)}
        self.added = 0

    def get(self, accession: str) -> dict | None:
        r = self.rows.get(accession)
        return r if r and r["index_accepted_et"] else None

    def put(self, accession: str, cik: str, accepted: str, filing_date: str, source: str) -> None:
        self.rows[accession] = {"accession": accession, "cik": cik, "index_accepted_et": accepted,
                                "index_filing_date": filing_date, "source": source}
        self.added += 1

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        with open(tmp, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(self.rows[a] for a in sorted(self.rows))
        tmp.replace(self.path)

    def fill(self, filings: list[dict], client: SecClient | None, source: str, log=print) -> list[str]:
        """Read the index page of every filing the cache lacks. Returns the accessions still without a reading."""
        todo = [f for f in filings if self.get(f["accession"]) is None]
        if todo and client is None:
            return [f["accession"] for f in todo]
        failed = []
        for i, f in enumerate(todo, 1):
            try:
                a, fd = parse_index(client.get(index_url(f["cik"], f["accession"])).decode("utf-8", "ignore"))
            except Exception as e:  # noqa: BLE001 - recorded and reported, the run then stops on the missing reading
                log(f"  referee {f['accession']}: {type(e).__name__}: {e}")
                a, fd = "", ""
            if a:
                self.put(f["accession"], f["cik"], a, fd, source)
            else:
                failed.append(f["accession"])
            if i % 50 == 0 or i == len(todo):
                log(f"  referee {i}/{len(todo)} (SEC requests {client.n_requests})")
                self.save()
        return failed


def seed_from_audit(results_csv: Path, cache: RefereeCache, source: str) -> int:
    """One-time import of the 2026-09-29/30 audit's referee readings (its local c2_referee_results.csv)."""
    n = 0
    with open(results_csv, newline="") as f:
        for r in csv.DictReader(f):
            if r["index_accepted_ET"] and not r.get("error"):
                cik = re.search(r"/edgar/data/(\d+)/", r["url"]).group(1).zfill(10)
                cache.put(r["accession"], cik, r["index_accepted_ET"], r["index_filing_date"], source)
                n += 1
    return n
