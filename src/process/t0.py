"""A3: t0 is the America/New_York calendar day of SEC's acceptance time, per filing (ADR-0019 Decision 1).

Source of the acceptance time (both are Eastern wall clock, so no time-zone conversion is made):
  * 8-K (all three raw source types): the SGML header's `<ACCEPTANCE-DATETIME>`              t0_rule = 'sgml_header'
  * 10-K / 10-Q: the "Accepted" field of the filing's EDGAR filing-index page, stored by ingest
    edgar-v0.5 under raw/edgar-index/filing-index/{cik10}/{accession}-index.htm               t0_rule = 'filing_index'
`published_at` stays in filings.parquet verbatim as a diagnostic; it no longer sets t0 (the per-CIK override list of audit F1 is
retired, because SEC corrected the field for filings fetched after 2026-10 and served two values late: STATUS caveat 1).
A filing whose acceptance time cannot be read gets none, and gate A3 stops the run.
Only the date is used downstream, so DST-ambiguous hours do not matter.
"""
from __future__ import annotations

import datetime as dt
import re

FILING_INDEX_PREFIX = "raw/edgar-index/filing-index/"
ACCEPTED = re.compile(r'Accepted</div>\s*<div class="info">([^<]+)')
FILING_DATE = re.compile(r'Filing Date</div>\s*<div class="info">([^<]+)')


def filing_index_object(cik: str, accession: str) -> str:
    """Object name of a 10-K/10-Q's stored filing-index page (src/ingest/README.md, edgar-v0.5)."""
    return f"{FILING_INDEX_PREFIX}{cik}/{accession}-index.htm"


def parse_filing_index(html: str) -> tuple[dt.datetime | None, dt.date | None]:
    """("Accepted" as a naive Eastern datetime, "Filing Date") of an EDGAR filing-index page; None where the field is absent."""
    a, f = ACCEPTED.search(html), FILING_DATE.search(html)
    accepted = dt.datetime.strptime(a.group(1).strip(), "%Y-%m-%d %H:%M:%S") if a else None
    filed = dt.date.fromisoformat(f.group(1).strip()) if f else None
    return accepted, filed


def header_acceptance_date(acceptance_datetime: str) -> dt.date:
    """SGML header `<ACCEPTANCE-DATETIME>20180125073024` is US-Eastern wall clock (audit C2)."""
    return dt.datetime.strptime(acceptance_datetime[:14], "%Y%m%d%H%M%S").date()


def header_acceptance_et(acceptance_datetime: str) -> dt.datetime:
    return dt.datetime.strptime(acceptance_datetime[:14], "%Y%m%d%H%M%S")


def acceptance(is_8k: bool, hdr_acceptance_datetime: str | None, index_html: str | None) -> tuple[dt.datetime | None, str]:
    """Eastern wall-clock acceptance time of one filing and the rule that gave it (None when it cannot be read)."""
    if is_8k:
        return (header_acceptance_et(hdr_acceptance_datetime) if hdr_acceptance_datetime else None), "sgml_header"
    return (parse_filing_index(index_html)[0] if index_html else None), "filing_index"
