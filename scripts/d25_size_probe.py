#!/usr/bin/env python3
"""D25 probe: revenue volatility and earnings-release supply by market-cap quantile, from information available at 2015-12-31.

Read-only evidence for the D25 company-selection rule (docs/plans/README.md, decision register; ADR-0017 F1). It does NOT choose companies,
does NOT read any claim outcome (no extraction, verdict, label or held-out claim) and does NOT change data/universe/.

Frame (one of):
  * default: the 2015-12-09 Nasdaq company list, the snapshot the current 50 were ranked on (data/universe/README.md);
  * --frame-csv: a local per-company table `id,name,market_cap_usd[,cik][,ticker]`, e.g. the draft D25 rule R1 (CRSP US common stocks,
    `shrcd` 10/11, NYSE/AMEX/Nasdaq, 2015-12-31, one row per `permco`). CRSP rows are licensed: the file and the per-company outputs stay
    local (ingest_outputs/ is gitignored); only aggregates go into the report.
Optional draft-rule steps: --certainty takes a list of CIKs (the current 50, rule R4) out before the quantile cut; --min-mcap is the floor
(R3). Quantiles are cut on the eligible companies at or above the floor, without the certainty stratum (quantile 1 = smallest). A second
table groups ALL eligible companies, below the floor too, by fixed market-cap bands (--bands): the evidence for choosing the floor.

Per eligible company:
  * quarterly revenue from SEC companyfacts, first-reported values of facts FILED ON OR BEFORE 2015-12-31, concept priority and duration
    classes as in src/process/xbrl.py, Q4 = FY minus 9M YTD where no quarterly Q4 fact exists;
  * sd_yoy_pp:      standard deviation of year-over-year quarterly revenue growth, quarters ending 2012-2015 (percentage points);
  * persist_err_pp: median |g_t - g_{t-1}| over consecutive quarters: the error of the naive forecast "growth stays what it was";
  * share_decline:  share of those quarters with negative year-over-year growth;
  * n_202_2016:     number of 8-K filings with Item 2.02 in 2016, from SEC submissions. Claim supply, used for sizing only, never as a filter.

Eligibility approximates data/universe/README.md: on the Nasdaq frame, funds, ETFs, warrants, units, rights and preferreds are dropped by
symbol suffix and name; the CIK is the frame's own `cik` column when given, else from the SEC ticker map when the SEC current or former
name matches, else a unique exact match in the SEC name file; US state of incorporation from the CURRENT submissions record (the universe
used the 2016 header); a 10-K or 10-Q filed in 2016.

SEC fair access (AGENTS.md section 5): $SEC_USER_AGENT with a contact, at most --max-rps requests per second (5 by default), exponential
backoff. Every response is cached under --cache-dir, so a rerun makes no request (--offline enforces that). Standard library only.

    SEC_USER_AGENT="Claim Ledger research you@example.edu" python3 scripts/d25_size_probe.py
    python3 scripts/d25_size_probe.py --frame-csv frame.csv --certainty data/universe/universe_ingest.csv --min-mcap 3e8
    python3 scripts/d25_size_probe.py --offline          # rerun from the cache; must make 0 requests
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import hashlib
import html
import io
import json
import math
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

NASDAQ_URLS = [
    "https://web.archive.org/web/20151209183746id_/http://www.nasdaq.com:80/screening/companies-by-name.aspx?exchange=NASDAQ&render=download",
    "https://web.archive.org/web/20151209183746/http://www.nasdaq.com:80/screening/companies-by-name.aspx?exchange=NASDAQ&render=download",
]
NASDAQ_EXPECTED_ROWS = 3110  # data/universe/README.md
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
NAMES_URL = "https://www.sec.gov/Archives/edgar/cik-lookup-data.txt"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/{name}"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
WAYBACK_UA = "claim-ledger-d25-probe (Harvard AC215 course project)"  # no personal contact goes to the Wayback Machine

CUTOFF = "2015-12-31"          # universe date: facts filed after it are not used
FACT_END_MIN = "2010-10-01"    # earliest period end read (baseline quarters for 2012 growth)
GROWTH_END_MIN = "2012-01-01"  # growth measured on quarters ending 2012-01-01 .. CUTOFF
YIELD_YEAR = "2016"
MIN_GROWTH, MIN_PAIRS = 4, 3
FUZZY_MIN = 0.85       # name similarity that confirms a ticker-map CIK (ticker reuse: today's FOX is Fox Corp, not 21st Century Fox)
MAX_NAME_CANDIDATES = 5

# src/process/xbrl.py REVENUE_CONCEPTS and DUR_CLASSES (copied: this script must run with the standard library only)
REVENUE_CONCEPTS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
    "SalesRevenueServicesNet",
]
DUR_CLASSES = [("Q", 84, 98), ("H1_YTD", 176, 191), ("M9_YTD", 266, 283), ("FY", 363, 372)]
PERIODIC_FORMS = {"10-K", "10-Q", "10-KT", "10-QT"}
US_STATES = set(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX "
    "UT VT VA WA WV WI WY".split()
)

# Nasdaq fifth-letter codes that mark something other than a common share of a US issuer: preferreds (M N O P), warrants (W),
# rights (R), units (U), when-issued (V), bankruptcy (Q), foreign (F), ADR (Y), mutual fund (X). L, T and Z are left out: real common
# shares use them (GOOGL).
NON_COMMON_5TH = set("MNOPWRUVQFYX")
FUND_NAME = re.compile(
    r"\b(ETF|ETN|FUND|INDEX|ISHARES|POWERSHARES|PROSHARES|DIREXION|WISDOMTREE|GLOBAL X|SPDR|"
    r"DEPOSITARY|WARRANTS?|RIGHTS?|UNITS?|NOTES? DUE|PREFERRED|DEBENTURES?|SENIOR NOTES)\b",
    re.I,
)
NAME_DROP = {"INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "LLC", "LP", "PLC", "THE", "NV", "SA",
             "AG", "DE", "NEW", "L", "P"}


# --------------------------------------------------------------------------------------------------------------------------- fetching

class NotFound(Exception):
    pass


class Fetcher:
    """GET with an on-disk cache. Network calls are rate-limited and retried; a 404 is cached too."""

    def __init__(self, cache_dir: Path, user_agent: str | None, max_rps: float = 5.0, offline: bool = False, max_retries: int = 6,
                 log=lambda m: print(m, file=sys.stderr)):
        self.cache_dir = cache_dir
        self.user_agent = user_agent
        self.min_interval = 1.0 / max_rps
        self.offline = offline
        self.max_retries = max_retries
        self.log = log
        self._last = 0.0
        self.n_requests = 0
        self.n_cache = 0

    def _path(self, url: str) -> Path:
        h = hashlib.sha256(url.encode()).hexdigest()
        return self.cache_dir / h[:2] / h

    def get(self, url: str, user_agent: str | None = None) -> bytes:
        p = self._path(url)
        if p.exists():
            self.n_cache += 1
            return p.read_bytes()
        if p.with_suffix(".404").exists():
            self.n_cache += 1
            raise NotFound(url)
        if self.offline:
            raise SystemExit(f"STOP: --offline and not cached: {url}")
        ua = user_agent or self.user_agent
        if not ua:
            raise SystemExit("STOP: SEC fair access needs a User-Agent with a contact: set SEC_USER_AGENT")
        for attempt in range(self.max_retries):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.n_requests += 1
            status, err = None, None
            try:
                req = urllib.request.Request(url, headers={"User-Agent": ua})
                with urllib.request.urlopen(req, timeout=120) as r:
                    body = r.read()
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_suffix(".tmp")
                tmp.write_bytes(body)
                tmp.replace(p)
                return body
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.with_suffix(".404").write_bytes(b"")
                    raise NotFound(url) from None
                status = e.code
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                err = e
            backoff = min(5 * 2 ** attempt, 300)
            self.log(f"  [retry {attempt + 1}/{self.max_retries}] {url} status={status} err={err} sleep={backoff}s")
            time.sleep(backoff)
        raise RuntimeError(f"giving up on {url}")


# ----------------------------------------------------------------------------------------------------------------- the Nasdaq frame

def parse_market_cap(s: str) -> float | None:
    """'$659.17B' -> 659.17e9; '$85.3M' -> 85.3e6; plain numbers as they are; 'n/a', '' or 0 -> None."""
    s = (s or "").strip().replace(",", "")
    if not s or s.lower() in {"n/a", "na", "nan"}:
        return None
    m = re.fullmatch(r"\$?([0-9]*\.?[0-9]+)([KMBT]?)", s, re.I)
    if not m:
        return None
    v = float(m.group(1)) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}[m.group(2).upper()]
    return v if v > 0 else None


def parse_nasdaq_list(raw: bytes) -> list[dict]:
    text = raw.decode("utf-8-sig", "replace")
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        r = {(k or "").strip(): (v or "").strip() for k, v in r.items() if k}
        if not r.get("Symbol"):
            continue
        rows.append({
            "symbol": r["Symbol"].strip(),
            "name": html.unescape(r.get("Name", "")).strip(),
            "market_cap_usd": parse_market_cap(r.get("MarketCap", "")),
            "sector": r.get("Sector", ""),
        })
    return rows


def security_exclusion(symbol: str, name: str) -> str | None:
    """Why a Nasdaq row is not a common share of an operating company, or None."""
    if re.search(r"[^A-Za-z]", symbol):
        return "security_type"
    if len(symbol) == 5 and symbol[-1].upper() in NON_COMMON_5TH:
        return "security_type"
    if FUND_NAME.search(name):
        return "security_type"
    return None


def norm_name(s: str) -> str:
    s = html.unescape(s or "").upper().replace("&", " AND ")
    s = re.sub(r"/[A-Z]{2,3}/?\s*$", " ", s)  # SEC state tags such as "/DE/"
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return " ".join(t for t in s.split() if t not in NAME_DROP)


# ------------------------------------------------------------------------------------------------------------------------ SEC records

def parse_ticker_map(raw: bytes) -> dict[str, str]:
    """ticker -> 10-digit CIK from company_tickers.json."""
    out: dict[str, str] = {}
    for v in json.loads(raw).values():
        out.setdefault(str(v["ticker"]).upper(), str(v["cik_str"]).zfill(10))
    return out


def parse_name_file(raw: bytes) -> dict[str, set[str]]:
    """normalised name -> CIKs, from cik-lookup-data.txt ('NAME:0000123456:' per line)."""
    out: dict[str, set[str]] = {}
    for line in raw.decode("latin-1").splitlines():
        parts = line.rstrip().rsplit(":", 2)
        if len(parts) < 3 or not parts[1].isdigit():
            continue
        out.setdefault(norm_name(parts[0]), set()).add(parts[1].zfill(10))
    return out


def _columns(block: dict) -> list[dict]:
    keys = ["filingDate", "form", "items"]
    n = len(block.get("form", []))
    return [{k: (block.get(k) or [""] * n)[i] for k in keys} for i in range(n)]


def load_submissions(fetch: Fetcher, cik: str) -> dict | None:
    """Current SEC record plus every filing of YIELD_YEAR (paged files fetched only when they cover it)."""
    try:
        sub = json.loads(fetch.get(SUBMISSIONS_URL.format(name=f"CIK{cik}.json")))
    except NotFound:
        return None
    filings = _columns(sub.get("filings", {}).get("recent", {}))
    for page in sub.get("filings", {}).get("files", []):
        if page.get("filingFrom", "9999") <= f"{YIELD_YEAR}-12-31" and page.get("filingTo", "0000") >= f"{YIELD_YEAR}-01-01":
            try:
                filings += _columns(json.loads(fetch.get(SUBMISSIONS_URL.format(name=page["name"]))))
            except NotFound:
                pass
    return {
        "cik": cik,
        "name": sub.get("name", ""),
        "former_names": [f.get("name", "") for f in sub.get("formerNames", []) or []],
        "state_of_incorporation": (sub.get("stateOfIncorporation") or "").upper(),
        "filings": filings,
    }


def filing_stats(sub: dict) -> dict:
    yr = [f for f in sub["filings"] if str(f["filingDate"]).startswith(YIELD_YEAR)]
    n202 = sum(1 for f in yr if f["form"] == "8-K" and "2.02" in str(f["items"]).split(","))
    return {"periodic_2016": any(f["form"] in PERIODIC_FORMS for f in yr), "n_202_2016": n202}


def names_match(snapshot_name: str, sub: dict) -> str | None:
    """'exact' or 'fuzzy' when the snapshot name matches the SEC current or a former name, else None."""
    target = norm_name(snapshot_name)
    if not target:
        return None
    sec = [norm_name(n) for n in [sub["name"], *sub["former_names"]]]
    if target in sec:
        return "exact"
    if any(difflib.SequenceMatcher(None, target, n).ratio() >= FUZZY_MIN for n in sec if n):
        return "fuzzy"
    return None


# ------------------------------------------------------------------------------------------------------------------- revenue metrics

def _date(s: str) -> dt.date:
    return dt.date.fromisoformat(s)


def classify_duration(start: str, end: str) -> str | None:
    days = (_date(end) - _date(start)).days + 1
    for name, lo, hi in DUR_CLASSES:
        if lo <= days <= hi:
            return name
    return None


def first_reported(facts: dict) -> dict[str, dict[tuple[str, str, str], float]]:
    """concept -> {(class, start, end): value of the EARLIEST filing on or before CUTOFF}."""
    out: dict[str, dict[tuple[str, str, str], float]] = {}
    gaap = facts.get("facts", {}).get("us-gaap", {})
    for concept in REVENUE_CONCEPTS:
        best: dict[tuple[str, str, str], tuple[str, str, float]] = {}
        for f in gaap.get(concept, {}).get("units", {}).get("USD", []):
            start, end, filed = f.get("start"), f.get("end"), f.get("filed", "")
            if not start or not end or not filed or filed > CUTOFF or end < FACT_END_MIN or end > CUTOFF:
                continue
            cls = classify_duration(start, end)
            if cls is None:
                continue
            key = (cls, start, end)
            cand = (filed, str(f.get("accn", "")), float(f["val"]))
            if key not in best or cand[:2] < best[key][:2]:
                best[key] = cand
        if best:
            out[concept] = {k: v[2] for k, v in best.items()}
    return out


def quarterly_series(by_concept: dict[str, dict[tuple[str, str, str], float]]) -> tuple[str | None, dict[str, float], int]:
    """One concept per company (the one with the most quarterly periods, priority order breaking ties): end date -> quarterly revenue,
    with Q4 = FY - 9M YTD (same start date) where no quarterly fact ends within 3 days of the FY end. Returns (concept, series, n_derived)."""
    def n_q(c):
        return sum(1 for k in by_concept[c] if k[0] == "Q")

    cands = [c for c in REVENUE_CONCEPTS if c in by_concept]
    if not cands:
        return None, {}, 0
    concept = max(cands, key=lambda c: (n_q(c), -REVENUE_CONCEPTS.index(c)))
    facts = by_concept[concept]
    series = {end: v for (cls, _s, end), v in facts.items() if cls == "Q"}
    n_derived = 0
    m9 = {(s, e): v for (cls, s, e), v in facts.items() if cls == "M9_YTD"}
    for (cls, s, e), fy in sorted(facts.items()):
        if cls != "FY":
            continue
        if any(abs((_date(e) - _date(q)).days) <= 3 for q in series):
            continue
        ytd = [(e9, v) for (s9, e9), v in m9.items() if s9 == s and 77 <= (_date(e) - _date(e9)).days <= 105]
        if len(ytd) == 1:
            series[e] = fy - ytd[0][1]
            n_derived += 1
    return concept, dict(sorted(series.items())), n_derived


def growth_metrics(series: dict[str, float]) -> dict:
    """Year-over-year growth (percent) on quarters ending GROWTH_END_MIN..CUTOFF, and the metrics derived from it."""
    ends = sorted(series)
    growth: dict[str, float] = {}
    for e in ends:
        if e < GROWTH_END_MIN:
            continue
        prior = [p for p in ends if 351 <= (_date(e) - _date(p)).days <= 379]
        if not prior:
            continue
        p = min(prior, key=lambda p: abs((_date(e) - _date(p)).days - 365))
        if series[p] > 0:
            growth[e] = 100.0 * (series[e] / series[p] - 1.0)
    g_ends = sorted(growth)
    pairs = [abs(growth[b] - growth[a]) for a, b in zip(g_ends, g_ends[1:]) if 77 <= (_date(b) - _date(a)).days <= 105]
    vals = [growth[e] for e in g_ends]
    return {
        "n_yoy": len(vals),
        "sd_yoy_pp": statistics.stdev(vals) if len(vals) >= MIN_GROWTH else None,
        "share_decline": sum(v < 0 for v in vals) / len(vals) if len(vals) >= MIN_GROWTH else None,
        "n_pairs": len(pairs),
        "persist_err_pp": statistics.median(pairs) if len(pairs) >= MIN_PAIRS else None,
    }


# ----------------------------------------------------------------------------------------------------------------------- aggregation

def assign_quantiles(companies: list[dict], k: int) -> list[float]:
    """Sets c['quantile'] (1 = smallest market cap) on equal-count groups; ties broken by CIK. Returns the k upper bounds."""
    order = sorted(companies, key=lambda c: (c["market_cap_usd"], c["cik"]))
    n = len(order)
    uppers = []
    for i, c in enumerate(order):
        c["quantile"] = i * k // n + 1
    for q in range(1, k + 1):
        members = [c["market_cap_usd"] for c in order if c["quantile"] == q]
        uppers.append(max(members) if members else float("nan"))
    return uppers


def quantile_of(mcap: float, uppers: list[float]) -> int:
    for q, u in enumerate(uppers, 1):
        if mcap <= u:
            return q
    return len(uppers)


def _q(vals: list[float], p: float) -> float | None:
    """Linear-interpolation percentile, p in [0, 1]."""
    if not vals:
        return None
    v = sorted(vals)
    x = p * (len(v) - 1)
    lo = math.floor(x)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (x - lo)


def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 3:
        return None

    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for t in range(i, j + 1):
                r[order[t]] = (i + j) / 2 + 1
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    return sxy / math.sqrt(sxx * syy) if sxx and syy else None




METRICS = ["sd_yoy_pp", "persist_err_pp", "share_decline"]
DEFAULT_BANDS = [50e6, 300e6, 2e9, 10e9, 200e9]  # nano | micro | small | mid | large | mega, the usual conventions
UNMAPPED = {"unmapped", "ambiguous_cik"}


def group_stats(cs: list[dict], rs: list[dict]) -> dict:
    """Aggregates over companies `cs` and the frame rows `rs` that fall in the same group."""
    rec = {
        "frame_rows": len(rs),
        "eligible": len(cs),
        "mcap_min_usd": min((c["market_cap_usd"] for c in cs), default=None),
        "mcap_max_usd": max((c["market_cap_usd"] for c in cs), default=None),
        "unmapped_rows": sum(r["status"] in UNMAPPED for r in rs),
        "current_50": sum(bool(c["in_current_50"]) for c in cs),
        "with_revenue_metrics": sum(c["sd_yoy_pp"] is not None for c in cs),
        "share_202_2016": (sum(c["n_202_2016"] > 0 for c in cs) / len(cs)) if cs else None,
        "median_n_202_2016": _q([c["n_202_2016"] for c in cs], 0.5),
    }
    for m in METRICS:
        v = [c[m] for c in cs if c[m] is not None]
        rec[f"{m}_p25"], rec[f"{m}_median"], rec[f"{m}_p75"] = _q(v, 0.25), _q(v, 0.5), _q(v, 0.75)
    return rec


def summarise(rows: list[dict], companies: list[dict], k: int) -> list[dict]:
    """One record per quantile of the sampling frame (eligible, at or above the floor, not in the certainty stratum)."""
    return [{"group": f"q{q}", **group_stats([c for c in companies if c.get("quantile") == q],
                                             [r for r in rows if r.get("quantile") == q])} for q in range(1, k + 1)]


def band_labels(edges: list[float]) -> list[str]:
    def f(v):
        return f"${v / 1e9:g}B" if v >= 1e9 else f"${v / 1e6:g}M"
    return [f"< {f(edges[0])}"] + [f"{f(a)} - {f(b)}" for a, b in zip(edges, edges[1:])] + [f">= {f(edges[-1])}"]


def band_of(mcap: float, edges: list[float]) -> str:
    labels = band_labels(edges)
    for i, e in enumerate(edges):
        if mcap < e:
            return labels[i]
    return labels[-1]


def summarise_bands(rows: list[dict], companies: list[dict], edges: list[float]) -> list[dict]:
    """One record per fixed market-cap band over all eligible companies outside the certainty stratum (below the floor too), plus one
    record for the certainty stratum."""
    out = [{"group": lab, **group_stats([c for c in companies if c["group"] != "certainty" and c["band"] == lab],
                                        [r for r in rows if r.get("band") == lab])} for lab in band_labels(edges)]
    cert = [c for c in companies if c["group"] == "certainty"]
    if cert:
        out.append({"group": "certainty stratum", **group_stats(cert, [r for r in rows if r.get("band") == "certainty"])})
    return out


# ---------------------------------------------------------------------------------------------------------------------------- run

def load_cik_list(path: Path) -> set[str]:
    with open(path, newline="") as f:
        return {r["cik"].strip().zfill(10) for r in csv.DictReader(f) if r.get("cik", "").strip()}


load_current_50 = load_cik_list


def fetch_nasdaq(fetch: Fetcher, log) -> tuple[list[dict], str]:
    for url in NASDAQ_URLS:
        try:
            raw = fetch.get(url, user_agent=WAYBACK_UA)
        except NotFound:
            continue
        rows = parse_nasdaq_list(raw)
        if rows:
            sha = hashlib.sha256(raw).hexdigest()
            if len(rows) != NASDAQ_EXPECTED_ROWS:
                log(f"WARNING: Nasdaq list has {len(rows)} rows, data/universe/README.md recorded {NASDAQ_EXPECTED_ROWS}")
            return rows, sha
    raise SystemExit("STOP: the 2015-12-09 Nasdaq list could not be read from the Wayback Machine")


FRAME_COLUMNS = {"id", "name", "market_cap_usd"}


def load_frame_csv(path: Path) -> tuple[list[dict], str]:
    """A per-company frame `id,name,market_cap_usd[,cik][,ticker]` (market cap in US dollars, one row per company)."""
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    missing = FRAME_COLUMNS - set(reader.fieldnames or [])
    if missing:
        raise SystemExit(f"STOP: --frame-csv lacks columns {sorted(missing)}")
    rows, seen = [], set()
    for r in reader:
        rid = (r.get("id") or "").strip()
        if not rid or rid in seen:
            raise SystemExit(f"STOP: --frame-csv needs a unique, non-empty id per row (row id {rid!r})")
        seen.add(rid)
        cik = (r.get("cik") or "").strip()
        rows.append({"id": rid, "symbol": (r.get("ticker") or "").strip().upper(), "name": (r.get("name") or "").strip(),
                     "market_cap_usd": _frame_number(r.get("market_cap_usd", "")), "frame_cik": cik.zfill(10) if cik.isdigit() else ""})
    return rows, hashlib.sha256(raw).hexdigest()


def _frame_number(s: str) -> float | None:
    """Market cap in a frame CSV: plain or scientific notation (5e11, 5.0E+11) or the Nasdaq style ($659.17B); <= 0 or blank -> None."""
    try:
        v = float((s or "").strip())
    except ValueError:
        return parse_market_cap(s)
    return v if v > 0 and math.isfinite(v) else None


class Lazy:
    """Loads an SEC reference file on first use, so a frame with its own CIKs never asks for it."""

    def __init__(self, load):
        self._load, self._v = load, None

    def __call__(self):
        if self._v is None:
            self._v = self._load()
        return self._v


def map_cik(row: dict, tickers, names, fetch: Fetcher, subs: dict) -> tuple[str | None, str]:
    """(cik, method) with method in frame_cik, ticker_map, ticker_map_fuzzy, name_match, unmapped, ambiguous_cik.
    `tickers` and `names` are callables returning the parsed SEC files."""
    def sub(cik):
        if cik not in subs:
            subs[cik] = load_submissions(fetch, cik)
        return subs[cik]

    if row.get("frame_cik"):
        return row["frame_cik"], "frame_cik"
    cik = tickers().get(row["symbol"].upper()) if row["symbol"] else None
    if cik and sub(cik):
        how = names_match(row["name"], sub(cik))
        if how:
            return cik, "ticker_map" if how == "exact" else "ticker_map_fuzzy"
    cands = sorted(names().get(norm_name(row["name"]), set()))
    if len(cands) == 1:
        return cands[0], "name_match"
    if len(cands) > MAX_NAME_CANDIDATES:
        return None, "ambiguous_cik"
    if len(cands) > 1:
        active = [c for c in cands if sub(c) and filing_stats(sub(c))["periodic_2016"]]
        if len(active) == 1:
            return active[0], "name_match"
        return None, "ambiguous_cik"
    return None, "unmapped"


def run(fetch: Fetcher, out_dir: Path, k: int, current_50: set[str], limit: int | None = None, log=print, frame_csv: Path | None = None,
        certainty: set[str] | None = None, min_mcap: float = 0.0, bands: list[float] | None = None) -> dict:
    certainty = certainty or set()
    bands = sorted(bands or DEFAULT_BANDS)
    if frame_csv:
        frame, frame_sha = load_frame_csv(frame_csv)
        source = "frame_csv"
        log(f"frame CSV: {len(frame)} rows (sha256 {frame_sha[:12]}). If it holds CRSP rows (licensed), frame_rows.csv and companies.csv "
            f"must stay local; report aggregates only.")
    else:
        frame, frame_sha = fetch_nasdaq(fetch, log)
        source = "nasdaq_2015-12-09_wayback"
        log(f"Nasdaq list: {len(frame)} rows (sha256 {frame_sha[:12]})")
    tickers = Lazy(lambda: parse_ticker_map(fetch.get(TICKERS_URL)))
    names = Lazy(lambda: parse_name_file(fetch.get(NAMES_URL)))

    rows = sorted(frame, key=lambda r: (-(r["market_cap_usd"] or 0), r["symbol"], r.get("id", "")))
    if limit:
        rows = rows[:limit]
    subs: dict[str, dict | None] = {}
    by_cik: dict[str, dict] = {}
    for i, r in enumerate(rows, 1):
        if i % 100 == 0:
            log(f"  frame {i}/{len(rows)} (requests {fetch.n_requests}, cache hits {fetch.n_cache})")
        r.update({"cik": "", "map_method": "", "status": ""})
        if r["market_cap_usd"] is None:
            r["status"] = "no_market_cap"
            continue
        reason = None if frame_csv else security_exclusion(r["symbol"], r["name"])
        if reason:
            r["status"] = reason
            continue
        cik, method = map_cik(r, tickers, names, fetch, subs)
        r["map_method"] = method
        if cik is None:
            r["status"] = method
            continue
        r["cik"] = cik
        if cik not in subs:
            subs[cik] = load_submissions(fetch, cik)
        s = subs[cik]
        if s is None:
            r["status"] = "unmapped"
            continue
        if cik in by_cik:  # another share class (or a second frame row) of a company already seen; the largest row is kept
            r["status"] = "other_class"
            by_cik[cik]["symbols"].append(r["symbol"] or r.get("id", ""))
            continue
        st = filing_stats(s)
        if s["state_of_incorporation"] not in US_STATES:
            r["status"] = "not_us_incorporated"
        elif not st["periodic_2016"]:
            r["status"] = "no_10k_10q_in_2016"
        else:
            r["status"] = "eligible"
        group = "certainty" if cik in certainty else ("below_floor" if r["market_cap_usd"] < min_mcap else "sample_frame")
        by_cik[cik] = {"cik": cik, "symbols": [r["symbol"] or r.get("id", "")], "frame_id": r.get("id", ""), "name_frame": r["name"],
                       "sec_name": s["name"], "market_cap_usd": r["market_cap_usd"], "map_method": method,
                       "state_of_incorporation": s["state_of_incorporation"], "status": r["status"], "n_202_2016": st["n_202_2016"],
                       "in_current_50": cik in current_50, "group": group}

    companies = [c for c in by_cik.values() if c["status"] == "eligible"]
    for j, c in enumerate(sorted(companies, key=lambda c: c["cik"]), 1):
        try:
            facts = json.loads(fetch.get(FACTS_URL.format(cik=c["cik"])))
        except NotFound:
            facts = {}
        concept, series, n_derived = quarterly_series(first_reported(facts))
        c.update({"revenue_concept": concept or "", "n_quarters": len(series), "n_q4_derived": n_derived, **growth_metrics(series)})
        c["band"] = band_of(c["market_cap_usd"], bands) if c["group"] != "certainty" else "certainty"
        if j % 100 == 0:
            log(f"  companyfacts {j}/{len(companies)} (requests {fetch.n_requests}, cache hits {fetch.n_cache})")

    sampling = [c for c in companies if c["group"] == "sample_frame"]
    uppers = assign_quantiles(sampling, k) if sampling else []
    for r in rows:
        if r["market_cap_usd"] is None or r["status"] == "security_type":
            continue
        if r["cik"] in certainty:
            r["band"] = "certainty"
            continue
        r["band"] = band_of(r["market_cap_usd"], bands)
        if uppers and r["market_cap_usd"] >= min_mcap:
            r["quantile"] = quantile_of(r["market_cap_usd"], uppers)
    summary = summarise(rows, sampling, k) if sampling else []
    band_summary = summarise_bands(rows, companies, bands)

    non_cert = [c for c in companies if c["group"] != "certainty"]
    rho = {m: spearman([math.log(c["market_cap_usd"]) for c in non_cert if c[m] is not None],
                       [c[m] for c in non_cert if c[m] is not None]) for m in METRICS}
    rho["n_202_2016"] = spearman([math.log(c["market_cap_usd"]) for c in non_cert], [c["n_202_2016"] for c in non_cert])
    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
    group_counts: dict[str, int] = {}
    for c in companies:
        group_counts[c["group"]] = group_counts.get(c["group"], 0) + 1
    found_50 = set(by_cik) & current_50
    eligible_50 = {c["cik"] for c in companies} & current_50
    meta = {
        "cutoff_filed_on_or_before": CUTOFF,
        "growth_quarters_end": [GROWTH_END_MIN, CUTOFF],
        "yield_year": YIELD_YEAR,
        "quantiles": k,
        "frame_source": source,
        "frame_sha256": frame_sha,
        "frame_rows_total": len(frame),
        "frame_rows_used": len(rows),
        "row_status_counts": dict(sorted(status_counts.items())),
        "eligible_companies": len(companies),
        "eligible_by_group": dict(sorted(group_counts.items())),
        "min_mcap_usd": min_mcap,
        "certainty_listed": len(certainty),
        "certainty_eligible": len({c["cik"] for c in companies} & certainty),
        "band_edges_usd": bands,
        "quantile_upper_bounds_usd": [None if math.isnan(u) else u for u in uppers],
        "spearman_log_mcap": rho,
        "spearman_scope": "eligible companies outside the certainty stratum, below the floor included",
        "current_50_mapped": len(found_50),
        "current_50_eligible": len(eligible_50),
        "current_50_missing": sorted(current_50 - eligible_50),
        "limit": limit,
    }
    write_outputs(out_dir, rows, companies, summary, band_summary, meta)
    return meta


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return "" if math.isnan(v) else f"{v:.6g}"
    if isinstance(v, list):
        return ";".join(map(str, v))
    return str(v)


def _write_csv(path: Path, recs: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        for r in recs:
            w.writerow([_fmt(r.get(k)) for k in fields])


SUMMARY_FIELDS = ["group", "frame_rows", "eligible", "mcap_min_usd", "mcap_max_usd", "unmapped_rows", "current_50", "with_revenue_metrics",
                  *[f"{m}_{s}" for m in METRICS for s in ("p25", "median", "p75")], "share_202_2016", "median_n_202_2016"]


def write_outputs(out_dir: Path, rows, companies, summary, band_summary, meta) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(out_dir / "frame_rows.csv", sorted(rows, key=lambda r: (r["symbol"], r.get("id", ""))),
               ["symbol", "id", "name", "market_cap_usd", "status", "map_method", "cik", "band", "quantile"])
    _write_csv(out_dir / "companies.csv", sorted(companies, key=lambda c: c["cik"]),
               ["cik", "symbols", "frame_id", "name_frame", "sec_name", "market_cap_usd", "group", "band", "quantile", "in_current_50",
                "map_method", "state_of_incorporation", "revenue_concept", "n_quarters", "n_q4_derived", "n_yoy", "sd_yoy_pp",
                "share_decline", "n_pairs", "persist_err_pp", "n_202_2016"])
    _write_csv(out_dir / "quantile_summary.csv", summary, SUMMARY_FIELDS)
    _write_csv(out_dir / "band_summary.csv", band_summary, SUMMARY_FIELDS)
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True, default=_fmt) + "\n")
    (out_dir / "quantile_summary.md").write_text(summary_markdown(summary, band_summary, meta))


def _usd(v):
    if v is None:
        return "-"
    for unit, d in (("B", 1e9), ("M", 1e6)):
        if v >= d:
            return f"${v / d:.3g}{unit}"
    return f"${v:,.0f}"


def _n(v, fmt="{:.1f}"):
    return "-" if v is None else fmt.format(v)


def _table(recs: list[dict], first: str) -> list[str]:
    lines = [f"| {first} | market cap | eligible | with revenue metrics | current 50 | sd of YoY growth (pp) | naive-forecast error (pp) | "
             "share of declining quarters | with Item 2.02 8-K in 2016 | median 2.02 8-Ks in 2016 | unmapped rows |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in recs:
        cell = {m: f"{_n(s[f'{m}_median'])} [{_n(s[f'{m}_p25'])}, {_n(s[f'{m}_p75'])}]" for m in ("sd_yoy_pp", "persist_err_pp")}
        cell["share_decline"] = (f"{_n(s['share_decline_median'], '{:.2f}')} [{_n(s['share_decline_p25'], '{:.2f}')}, "
                                 f"{_n(s['share_decline_p75'], '{:.2f}')}]")
        lines.append(
            f"| {s['group']} | {_usd(s['mcap_min_usd'])} - {_usd(s['mcap_max_usd'])} | {s['eligible']} | {s['with_revenue_metrics']} | "
            f"{s['current_50']} | {cell['sd_yoy_pp']} | {cell['persist_err_pp']} | {cell['share_decline']} | "
            f"{_n(s['share_202_2016'], '{:.0%}')} | {_n(s['median_n_202_2016'], '{:.0f}')} | {s['unmapped_rows']} |")
    return lines


def summary_markdown(summary: list[dict], band_summary: list[dict], meta: dict) -> str:
    head = (f"Frame `{meta['frame_source']}` (sha256 `{meta['frame_sha256'][:12]}`). Revenue facts filed on or before "
            f"{meta['cutoff_filed_on_or_before']}; growth on quarters ending {meta['growth_quarters_end'][0]} to {meta['growth_quarters_end'][1]}. "
            f"Median [p25, p75].")
    lines = [head, "", f"Quantiles of the sampling frame (eligible, market cap >= {_usd(meta['min_mcap_usd'] or None) if meta['min_mcap_usd'] else '$0'}, "
             f"certainty stratum of {meta['certainty_eligible']} companies excluded; 1 = smallest):", ""]
    lines += _table(summary, "quantile")
    lines += ["", "Fixed market-cap bands over all eligible companies outside the certainty stratum, below the floor included:", ""]
    lines += _table(band_summary, "band")
    rho = meta["spearman_log_mcap"]
    lines += ["", f"Spearman correlation with log market cap ({meta['spearman_scope']}): "
              + ", ".join(f"{k} {_n(v, '{:+.2f}')}" for k, v in sorted(rho.items())) + ".", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quantiles", type=int, default=10)
    ap.add_argument("--frame-csv", type=Path, help="local per-company frame id,name,market_cap_usd[,cik][,ticker] instead of the Nasdaq list")
    ap.add_argument("--certainty", type=Path, help="CSV with a cik column: certainty stratum, taken out before the quantile cut (rule R4)")
    ap.add_argument("--min-mcap", type=float, default=0.0, help="floor in US dollars (rule R3); companies below it are only in the band table")
    ap.add_argument("--bands", default=",".join(f"{b:g}" for b in DEFAULT_BANDS), help="fixed band edges in US dollars, comma-separated")
    ap.add_argument("--cache-dir", type=Path, default=REPO / "ingest_outputs" / "d25_probe" / "cache")
    ap.add_argument("--out-dir", type=Path, default=REPO / "ingest_outputs" / "d25_probe" / "out")
    ap.add_argument("--current-50", type=Path, default=REPO / "data" / "universe" / "universe_ingest.csv")
    ap.add_argument("--max-rps", type=float, default=5.0, help="SEC requests per second (fair access limit is 10 across all workers)")
    ap.add_argument("--offline", action="store_true", help="use the cache only; stop on anything not cached")
    ap.add_argument("--limit", type=int, help="smoke run on the N largest rows of the frame (quantiles are then meaningless)")
    a = ap.parse_args(argv)
    if a.max_rps > 10:
        ap.error("--max-rps above 10 breaks SEC fair access")
    log = lambda m: print(m, file=sys.stderr)  # noqa: E731
    fetch = Fetcher(a.cache_dir, os.environ.get("SEC_USER_AGENT"), max_rps=a.max_rps, offline=a.offline, log=log)
    if not a.offline and "@" not in (fetch.user_agent or ""):
        raise SystemExit("STOP: SEC fair access needs a User-Agent with a contact: set SEC_USER_AGENT (ADR-0017 B2)")
    t = time.monotonic()
    meta = run(fetch, a.out_dir, a.quantiles, load_cik_list(a.current_50), a.limit, log, frame_csv=a.frame_csv,
               certainty=load_cik_list(a.certainty) if a.certainty else set(), min_mcap=a.min_mcap,
               bands=[float(x) for x in a.bands.split(",") if x.strip()])
    log(f"done: {meta['eligible_companies']} eligible companies {meta['eligible_by_group']}; network requests {fetch.n_requests}, "
        f"cache hits {fetch.n_cache}, {time.monotonic() - t:.0f}s; outputs in {a.out_dir}")
    log(f"current 50: {meta['current_50_mapped']} mapped, {meta['current_50_eligible']} eligible; missing {meta['current_50_missing']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
