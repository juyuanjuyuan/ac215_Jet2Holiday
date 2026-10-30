#!/usr/bin/env python3
"""
Claim Ledger -- raw-layer ingest of market and industry data -> GCS (append-only). Sources and license: ADR-0003.

Objects this script writes under raw/ (cik10 = zero-padded 10-digit CIK; date = UTC retrieval day):
  raw/kenfrench/{dataset}/{YYYY-MM-DD}/{file}.zip     Ken French Data Library file as downloaded
                                                      (dataset: siccodes = SIC -> FF12/48/49 industries; factors-daily = FF3, FF5 2x3, momentum)
  raw/crsp/{cik10}/{YYYY-MM-DD}/daily.csv             CRSP daily stock file rows of every PERMNO linked to the CIK, from window_start on
  raw/crsp/{cik10}/{YYYY-MM-DD}/secinfo.csv           CRSP security-info history of those PERMNOs (point-in-time ticker, name, SIC)
  raw/crsp/{cik10}/{YYYY-MM-DD}/delist.csv            CRSP delisting rows of those PERMNOs (may be header-only)
  raw/crsp/_links/{YYYY-MM-DD}/crsp_links.csv         the reviewed CIK -> PERMNO link table used for the fetch
and one run report per run under runs/ (run_report_market_*.json).

Guarantees (same as ingest_edgar.py, whose RawStore is reused):
  - create-only uploads (if_generation_match=0): an existing object is never overwritten
  - dated snapshots; a file whose content equals the latest earlier snapshot is not stored again ("unchanged")
  - every object carries source_type, source_url, license, sha256, retrieved_at, fetcher (+ cik for company objects)
  - CSVs are serialised deterministically (sorted queries, fixed value formatting), so an unchanged CRSP vintage gives identical bytes

Subcommands (run from the repository root):
  uv run --project src/ingest python src/ingest/ingest_market.py kenfrench  --bucket claimledger [--dry-run]
  uv run --project src/ingest python src/ingest/ingest_market.py crsp-probe [--wrds-user U] [--out probe.json]   read-only
  uv run --project src/ingest python src/ingest/ingest_market.py crsp-link  [--wrds-user U]   -> src/ingest/config/crsp_links.csv (review it)
  uv run --project src/ingest python src/ingest/ingest_market.py crsp-fetch --bucket claimledger [--wrds-user U] [--dry-run]

WRDS: the username comes from --wrds-user or $WRDS_USERNAME; the password from ~/.pgpass (libpq). Nothing secret is read from the repo.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import decimal
import hashlib
import io
import json
import os
import re
import sys
import time
import uuid
import zipfile
from collections import Counter
from pathlib import Path

import requests
import yaml

from ingest_edgar import RawStore

FETCHER_VERSION = "market-v0.2"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_CONFIG = HERE / "config" / "market.yaml"
DEFAULT_UNIVERSE = REPO / "data" / "universe" / "universe.csv"
DEFAULT_LINKS = HERE / "config" / "crsp_links.csv"
HTTP_UA = "ClaimLedger AC215 ingest_market"  # Ken French's server needs no contact; SEC is not called here
TICKER_ASOF = dt.date(2015, 12, 31)
LINK_COLUMNS = ["cik10", "ticker_2015", "gvkey", "permno", "permco", "primary", "link_start", "link_end",
                "crsp_ticker_2015_12_31", "crsp_name_2015_12_31", "crsp_siccd_2015_12_31", "status", "reviewed", "review_note"]
_IDENT = re.compile(r"^[a-z][a-z0-9_]*$")


# --------------------------------------------------------------------------- config and universe
def load_config(path: Path = DEFAULT_CONFIG) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def load_universe(path: Path = DEFAULT_UNIVERSE) -> list[dict]:
    """Included companies only: cik10, ticker_2015 and the set of 2015 tickers of all its share classes.

    Reads data/universe/universe.csv, or a list without `included` / `other_classes` (data/universe/d25/added.csv), where every row is included.
    """
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r.get("included", "true") != "true":
                continue
            other = r.get("other_classes", "")
            others = [] if other in ("", "NA") else re.split(r"[;,]\s*", other)
            out.append({"cik10": r["cik"].zfill(10), "ticker_2015": r["ticker_2015"],
                        "tickers_2015": {r["ticker_2015"], *others}})
    return out


def utc_today() -> str:
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def repo_relative(path: Path) -> str:
    path = path.resolve()
    return str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)


def ident(name: str) -> str:
    """Schema/table/column names come from config and are put into SQL text: allow plain identifiers only."""
    if not _IDENT.match(name):
        raise ValueError(f"not a plain SQL identifier: {name!r}")
    return name


# --------------------------------------------------------------------------- serialisation
def fmt_value(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return format(v, "f")
    if isinstance(v, float):
        return repr(v)
    return str(v)


def rows_to_csv(columns: list[str], rows: list[tuple]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([fmt_value(v) for v in r])
    return buf.getvalue().encode("utf-8")


# --------------------------------------------------------------------------- snapshots
def latest_snapshot(store: RawStore, base: str, name: str) -> tuple[str, dict] | None:
    """The newest existing {base}/{YYYY-MM-DD}/{name} object (path relative to the store prefix) and its metadata."""
    best = None
    for b in store.bucket.list_blobs(prefix=store.prefix + base + "/"):
        rel = b.name[len(store.prefix):]
        parts = rel[len(base) + 1:].split("/")
        if len(parts) == 2 and parts[1] == name and re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[0]):
            if best is None or parts[0] > best[0]:
                best = (parts[0], rel, b.metadata or {})
    return None if best is None else (best[1], best[2])


def put_snapshot(store: RawStore, base: str, name: str, day: str, data: bytes, content_type: str, meta: dict) -> str:
    """Store data at {base}/{day}/{name} unless the latest earlier snapshot has the same sha256."""
    digest = hashlib.sha256(data).hexdigest()
    prev = latest_snapshot(store, base, name)
    if prev is not None and prev[1].get("sha256") == digest and not prev[0].startswith(f"{base}/{day}/"):
        store.stats["unchanged"] += 1
        return f"unchanged:{prev[0]}"
    return store.put(f"{base}/{day}/{name}", data, content_type, meta, snapshot=True)


def write_report(store: RawStore, report: dict, dry_run: bool) -> str:
    stamp = report["run_at"].replace(":", "").replace("+0000", "Z")
    out = f"run_report_market_{stamp}_{uuid.uuid4().hex[:6]}.json"
    with open(out, "w") as f:
        json.dump(report, f, indent=2, default=str)
    if not dry_run:
        store.bucket.blob(f"runs/{out}").upload_from_filename(out, content_type="application/json")
    return out


# --------------------------------------------------------------------------- Ken French
def http_get(url: str, tries: int = 4) -> requests.Response:
    for attempt in range(tries):
        try:
            r = requests.get(url, headers={"User-Agent": HTTP_UA}, timeout=60)
            if r.status_code == 200:
                return r
            err = f"status={r.status_code}"
        except requests.RequestException as e:
            err = repr(e)
        wait = 5 * 2 ** attempt
        print(f"  [retry {attempt + 1}/{tries}] {url} {err} sleep={wait}s", file=sys.stderr)
        time.sleep(wait)
    raise RuntimeError(f"giving up on {url}")


def zip_members(data: bytes) -> list[str]:
    """Names in a valid, non-empty zip; raises ValueError otherwise (an HTML error page is not a zip)."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            bad = z.testzip()
            names = z.namelist()
    except zipfile.BadZipFile as e:
        raise ValueError(f"not a zip file: {e}") from e
    if bad is not None or not names:
        raise ValueError(f"corrupt or empty zip (bad member: {bad})")
    return names


def cmd_kenfrench(args, cfg: dict) -> int:
    kf = cfg["kenfrench"]
    store = RawStore(args.bucket, dry_run=args.dry_run, fetcher=FETCHER_VERSION)
    day, results, failures = utc_today(), [], []
    for item in kf["files"]:
        url = f"{kf['base_url'].rstrip('/')}/{item['file']}"
        try:
            r = http_get(url)
            members = zip_members(r.content)
            meta = {"source_type": f"kenfrench-{item['dataset']}", "source_url": url, "license": kf["license"],
                    "dataset": item["dataset"], "http_last_modified": r.headers.get("Last-Modified", ""),
                    "zip_members": ";".join(members), "bytes": len(r.content)}
            outcome = put_snapshot(store, f"kenfrench/{item['dataset']}", item["file"], day, r.content, "application/zip", meta)
            results.append({"file": item["file"], "bytes": len(r.content), "sha256": hashlib.sha256(r.content).hexdigest(),
                            "last_modified": meta["http_last_modified"], "outcome": outcome})
            print(f"  {item['file']:50s} {len(r.content):>8d} B  {outcome}")
        except Exception as e:  # keep going; the report lists what failed
            store.stats["error"] += 1
            failures.append({"file": item["file"], "url": url, "reason": repr(e)})
            print(f"  {item['file']}: FAILED {e!r}", file=sys.stderr)
    report = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "fetcher": FETCHER_VERSION,
              "command": "kenfrench", "args": {k: v for k, v in vars(args).items() if k != "func"}, "stats": dict(store.stats), "files": results, "failures": failures}
    out = write_report(store, report, args.dry_run)
    print(f"\nstats: {dict(store.stats)}\nfailures: {len(failures)}\nreport: {out}" + ("" if args.dry_run else f" (also runs/{out})"))
    return 1 if failures or store.stats.get("conflict") else 0


# --------------------------------------------------------------------------- CRSP link selection (pure, unit-tested)
def _overlaps(start: dt.date | None, end: dt.date | None, on_or_after: dt.date) -> bool:
    return end is None or end >= on_or_after


def _at(rows: list[dict], day: dt.date) -> dict | None:
    for r in rows:
        if (r["start"] is None or r["start"] <= day) and (r["end"] is None or r["end"] >= day):
            return r
    return None


def _merge_link_segments(rows: list[dict], primary_flags: tuple[str, ...]) -> list[dict]:
    """Union overlapping/adjacent inclusive intervals; keep gaps and per-segment metadata.

    A missing start is unbounded in the past; a missing end is still open.
    """
    segments = []
    ordered = sorted(rows, key=lambda r: (r["linkdt"] is not None, r["linkdt"] or dt.date.min,
                                          r["linkenddt"] or dt.date.max, str(r["gvkey"]),
                                          r["lpermco"] or 0, r.get("linkprim") or ""))
    for r in ordered:
        start, end = r["linkdt"], r["linkenddt"]
        if segments and (segments[-1]["end"] is None or start is None
                         or (start - segments[-1]["end"]).days <= 1):
            p = segments[-1]
            p["end"] = None if p["end"] is None or end is None else max(p["end"], end)
        else:
            p = {"start": start, "end": end, "gvkeys": set(), "permco": r["lpermco"], "primary": False}
            segments.append(p)
        p["gvkeys"].add(str(r["gvkey"]))
        p["primary"] |= (r.get("linkprim") or "") in primary_flags
    return segments


def select_links(company: dict, link_rows: list[dict], secinfo: dict[int, list[dict]], claim_start: dt.date,
                 primary_flags: tuple[str, ...] = ("P", "C"), asof: dt.date = TICKER_ASOF) -> list[dict]:
    """CIK -> PERMNO rows for one universe company.

    link_rows: CCM link rows of this CIK (gvkey, lpermno, lpermco, linkprim, linkdt, linkenddt; linkenddt None = still open).
    secinfo:   permno -> [{start, end, ticker, name, sic}] (CRSP security-info history).
    Every PERMNO whose link reaches into the claim window is kept (all share classes, e.g. GOOG and GOOGL).
    One row per connected validity interval; overlapping/adjacent segments merge, gaps stay separate. status:
      ok                  the CRSP ticker at 2015-12-31 is one of the company's 2015 tickers
      ticker_mismatch     CRSP has another ticker at 2015-12-31 (review: ticker change, or a wrong link)
      no_secinfo_at_asof  the security did not trade at 2015-12-31 (review: e.g. issued later)
      no_link             nothing links this CIK into the window (review: fall back to a manual PERMNO)
    """
    # The claim window selects PERMNOs. Keep their full link history, including earlier segments, without filling gaps.
    keep = {int(r["lpermno"]) for r in link_rows if r["lpermno"] is not None and _overlaps(r["linkdt"], r["linkenddt"], claim_start)}
    by_permno: dict[int, list[dict]] = {}
    for r in link_rows:
        if r["lpermno"] is None or int(r["lpermno"]) not in keep:
            continue
        by_permno.setdefault(int(r["lpermno"]), []).append(r)
    if not by_permno:
        return [{**_blank_link(company), "status": "no_link"}]
    out = []
    for permno, segments in sorted(by_permno.items()):
        hit = _at(secinfo.get(permno, []), asof)
        if hit is None:
            status = "no_secinfo_at_asof"
        elif (hit["ticker"] or "") in company["tickers_2015"]:
            status = "ok"
        else:
            status = "ticker_mismatch"
        for p in _merge_link_segments(segments, primary_flags):
            out.append({**_blank_link(company), "gvkey": ";".join(sorted(p["gvkeys"])), "permno": str(permno),
                        "permco": fmt_value(p["permco"]), "primary": "true" if p["primary"] else "false",
                        "link_start": fmt_value(p["start"]), "link_end": fmt_value(p["end"]),
                        "crsp_ticker_2015_12_31": fmt_value(hit and hit["ticker"]), "crsp_name_2015_12_31": fmt_value(hit and hit["name"]),
                        "crsp_siccd_2015_12_31": fmt_value(hit and hit["sic"]), "status": status})
    return out


def _blank_link(company: dict) -> dict:
    return {c: "" for c in LINK_COLUMNS} | {"cik10": company["cik10"], "ticker_2015": company["ticker_2015"]}


def merge_reviews(new_rows: list[dict], old_rows: list[dict]) -> list[dict]:
    """Keep a human's review (reviewed, review_note) when crsp-link is rerun and the row's link is unchanged."""
    def key(r):
        return r["cik10"], r["permno"], r.get("link_start", ""), r.get("link_end", "")

    old = {key(r): r for r in old_rows}
    out = []
    for r in new_rows:
        o = old.get(key(r))
        same = o is not None and all(o.get(k, "") == r[k] for k in LINK_COLUMNS if k not in ("reviewed", "review_note"))
        out.append(r | ({"reviewed": o.get("reviewed", ""), "review_note": o.get("review_note", "")} if same else {}))
    return out


def read_links(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def links_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=LINK_COLUMNS, lineterminator="\n")
    w.writeheader()
    for r in sorted(rows, key=lambda r: (r["cik10"], int(r["permno"]) if r["permno"] else -1,
                                        r.get("link_start", ""), r.get("link_end", "") or "9999-12-31")):
        w.writerow({k: r.get(k, "") for k in LINK_COLUMNS})
    return buf.getvalue().encode("utf-8")


def review_problems(rows: list[dict], universe: list[dict]) -> list[str]:
    """Why crsp-fetch must not run yet. Empty list = every company has at least one reviewed PERMNO."""
    probs = []
    by_cik: dict[str, list[dict]] = {}
    for r in rows:
        by_cik.setdefault(r["cik10"], []).append(r)
        if r.get("reviewed") not in ("yes", "no", ""):
            probs.append(f"{r['cik10']} permno {r['permno']}: reviewed must be yes, no or empty, not {r.get('reviewed')!r}")
        if r.get("reviewed") == "yes" and not r.get("permno"):
            probs.append(f"{r['cik10']}: a row marked reviewed=yes has no permno")
        if r.get("reviewed") == "yes" and r.get("status") != "ok" and not r.get("review_note"):
            probs.append(f"{r['cik10']} permno {r['permno']}: status {r['status']} accepted without a review_note")
    for c in universe:
        if not any(r.get("reviewed") == "yes" for r in by_cik.get(c["cik10"], [])):
            probs.append(f"{c['cik10']} ({c['ticker_2015']}): no row with reviewed=yes")
    return probs


# --------------------------------------------------------------------------- WRDS
def wrds_connect(cfg: dict, user: str | None):
    if not user:
        sys.exit("WRDS username missing: pass --wrds-user or set WRDS_USERNAME (password comes from ~/.pgpass)")
    import psycopg  # imported here so kenfrench and the unit tests do not need libpq
    w = cfg["wrds"]
    return psycopg.connect(host=w["host"], port=w["port"], dbname=w["dbname"], user=user, sslmode="require", connect_timeout=30)


def query(conn, sql: str, params: tuple = ()) -> tuple[list[str], list[tuple]]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return [d.name for d in cur.description], cur.fetchall()


def cmd_crsp_probe(args, cfg: dict) -> int:
    """Read-only: which schemas/tables/columns this WRDS account can see and read, and the latest CRSP daily date."""
    c = cfg["crsp"]
    conn = wrds_connect(cfg, args.wrds_user)
    conn.autocommit = True
    report: dict = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "fetcher": FETCHER_VERSION, "schemas": {}}
    wanted = {c["daily"]["table"], c["secinfo"]["table"], c["delist"]["table"], c["link"]["table"], c["link"]["company_table"],
              "dsf", "dsedelist", "stocknames", "msf_v2", "wciklink_gvkey", "wciklink_cusip"}
    for schema in c["probe_schemas"]:
        _, rows = query(conn, "select table_name, column_name from information_schema.columns where table_schema = %s "
                              "order by table_name, ordinal_position", (ident(schema),))
        tables: dict[str, list[str]] = {}
        for t, col in rows:
            tables.setdefault(t, []).append(col)
        entry = {"n_tables": len(tables), "tables": {}}
        for t in sorted(set(tables) & wanted):
            try:
                query(conn, f"select 1 from {ident(schema)}.{ident(t)} limit 1")
                readable = True
            except Exception as e:  # permission denied etc.
                readable = f"no: {type(e).__name__}: {str(e).strip().splitlines()[0][:200]}"
            entry["tables"][t] = {"readable": readable, "columns": tables[t]}
        report["schemas"][schema] = entry
    d = c["daily"]
    try:
        _, rows = query(conn, f"select min({ident(d['date_col'])}), max({ident(d['date_col'])}) from {ident(c['schema'])}.{ident(d['table'])}")
        report["daily_date_range"] = [fmt_value(rows[0][0]), fmt_value(rows[0][1])]
    except Exception as e:
        report["daily_date_range"] = f"error: {e!r}"[:300]
    conn.close()
    text = json.dumps(report, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text)
    return 0


def fetch_link_inputs(conn, cfg: dict, ciks: list[str]) -> tuple[list[dict], dict[int, list[dict]]]:
    c, lk = cfg["crsp"], cfg["crsp"]["link"]
    _, rows = query(conn, f"""
        select c.gvkey, c.cik, l.lpermno, l.lpermco, l.linktype, l.linkprim, l.linkdt, l.linkenddt
        from {ident(lk['company_schema'])}.{ident(lk['company_table'])} c
        join {ident(lk['schema'])}.{ident(lk['table'])} l on l.gvkey = c.gvkey
        where ltrim(c.cik, '0') = any(%s) and l.linktype = any(%s)
        order by c.cik, l.lpermno, l.linkdt""", ([x.lstrip("0") for x in ciks], list(lk["link_types"])))
    links = [dict(zip(["gvkey", "cik", "lpermno", "lpermco", "linktype", "linkprim", "linkdt", "linkenddt"], r)) for r in rows]
    for r in links:
        r["cik"] = str(r["cik"]).zfill(10)
    permnos = sorted({int(r["lpermno"]) for r in links if r["lpermno"] is not None})
    s = c["secinfo"]
    secinfo: dict[int, list[dict]] = {}
    if permnos:
        _, rows = query(conn, f"""
            select {ident(s['permno_col'])}, {ident(s['start_col'])}, {ident(s['end_col'])}, {ident(s['ticker_col'])},
                   {ident(s['name_col'])}, {ident(s['sic_col'])}
            from {ident(c['schema'])}.{ident(s['table'])} where {ident(s['permno_col'])} = any(%s)
            order by 1, 2""", (permnos,))
        for p, start, end, ticker, name, sic in rows:
            secinfo.setdefault(int(p), []).append({"start": start, "end": end, "ticker": ticker, "name": name, "sic": sic})
    return links, secinfo


def cmd_crsp_link(args, cfg: dict) -> int:
    universe = load_universe(Path(args.universe))
    conn = wrds_connect(cfg, args.wrds_user)
    links, secinfo = fetch_link_inputs(conn, cfg, [u["cik10"] for u in universe])
    conn.close()
    claim_start = dt.date.fromisoformat(cfg["claim_window_start"])
    flags = tuple(cfg["crsp"]["link"]["primary_flags"])
    rows = []
    for u in universe:
        rows += select_links(u, [r for r in links if r["cik"] == u["cik10"]], secinfo, claim_start, flags)
    out = Path(args.links)
    rows = merge_reviews(rows, read_links(out))
    out.write_bytes(links_csv(rows))
    print(f"{len(rows)} link rows for {len(universe)} companies -> {out}")
    print("status:", dict(Counter(r["status"] for r in rows)))
    print("Review every row (set reviewed=yes|no, explain any non-ok status in review_note) before crsp-fetch.")
    return 0


def check_daily(columns: list[str], rows: list[tuple], permno_col: str, date_col: str) -> dict:
    """Per-company facts recorded in the run report: row count, date range, duplicate (permno, date) keys."""
    ip, idate = columns.index(permno_col), columns.index(date_col)
    keys = Counter((r[ip], r[idate]) for r in rows)
    dates = [r[idate] for r in rows if r[idate] is not None]
    return {"rows": len(rows), "permnos": sorted({int(r[ip]) for r in rows}),
            "date_min": fmt_value(min(dates)) if dates else "", "date_max": fmt_value(max(dates)) if dates else "",
            "duplicate_keys": sum(1 for v in keys.values() if v > 1)}


def cmd_crsp_fetch(args, cfg: dict) -> int:
    c, w = cfg["crsp"], cfg["wrds"]
    universe = load_universe(Path(args.universe))
    links = read_links(Path(args.links))
    probs = review_problems(links, universe)
    if probs:
        print("crsp-fetch refused: the link table is not fully reviewed\n  " + "\n  ".join(probs), file=sys.stderr)
        return 2
    store = RawStore(args.bucket, dry_run=args.dry_run, fetcher=FETCHER_VERSION)
    conn = wrds_connect(cfg, args.wrds_user)
    schema, d, s, dl = ident(c["schema"]), c["daily"], c["secinfo"], c["delist"]
    _, rng = query(conn, f"select max({ident(d['date_col'])}) from {schema}.{ident(d['table'])}")
    crsp_max = fmt_value(rng[0][0])
    day, per_company, failures = utc_today(), {}, []
    src = f"wrds-postgres://{w['host']}:{w['port']}/{w['dbname']}"
    for u in universe:
        permnos = sorted({int(r["permno"]) for r in links if r["cik10"] == u["cik10"] and r.get("reviewed") == "yes"})
        base = {"cik": u["cik10"], "ticker": u["ticker_2015"], "license": c["license"], "permnos": ";".join(map(str, permnos)),
                "crsp_daily_max_date": crsp_max}
        try:
            specs = [
                ("daily", d["table"], f"select * from {schema}.{ident(d['table'])} where {ident(d['permno_col'])} = any(%s) "
                                      f"and {ident(d['date_col'])} >= %s order by {ident(d['permno_col'])}, {ident(d['date_col'])}",
                 (permnos, dt.date.fromisoformat(cfg["window_start"]))),
                ("secinfo", s["table"], f"select * from {schema}.{ident(s['table'])} where {ident(s['permno_col'])} = any(%s) "
                                        f"order by {ident(s['permno_col'])}, {ident(s['start_col'])}", (permnos,)),
                ("delist", dl["table"], f"select * from {schema}.{ident(dl['table'])} where {ident(dl['permno_col'])} = any(%s) "
                                        f"order by 1", (permnos,)),
            ]
            facts = {}
            for name, table, sql, params in specs:
                cols, rows = query(conn, sql, params)
                data = rows_to_csv(cols, rows)
                meta = base | {"source_type": f"crsp-{name}", "source_url": f"{src}/{schema}.{table}", "rows": len(rows),
                               "query_sha256": hashlib.sha256(sql.encode()).hexdigest()}
                if name == "daily":
                    facts = check_daily(cols, rows, d["permno_col"], d["date_col"])
                    meta |= {"date_min": facts["date_min"], "date_max": facts["date_max"]}
                    if not rows or facts["duplicate_keys"]:
                        failures.append({"cik": u["cik10"], "ticker": u["ticker_2015"], "reason": f"daily rows={len(rows)} duplicate_keys={facts['duplicate_keys']}"})
                facts[f"{name}_outcome"] = put_snapshot(store, f"crsp/{u['cik10']}", f"{name}.csv", day, data, "text/csv", meta)
                facts[f"{name}_rows"] = len(rows)
            per_company[u["cik10"]] = {"ticker_2015": u["ticker_2015"], **facts}
            print(f"  {u['ticker_2015']:6s} {u['cik10']} permnos={permnos} daily={facts['daily_rows']} "
                  f"{facts['date_min']}..{facts['date_max']} delist={facts['delist_rows']} {facts['daily_outcome']}")
        except Exception as e:
            store.stats["error"] += 1
            failures.append({"cik": u["cik10"], "ticker": u["ticker_2015"], "reason": repr(e)})
            print(f"  {u['ticker_2015']}: FAILED {e!r}", file=sys.stderr)
            conn.rollback()
    conn.close()
    link_meta = {"source_type": "crsp-links", "source_url": f"{src}/{c['link']['schema']}.{c['link']['table']}",
                 "license": c["license"], "rows": len(links), "reviewed_file": repo_relative(Path(args.links))}
    # Named after the links file, so the D25 table (crsp_links_d25.csv) never becomes the latest crsp_links.csv of the 50.
    link_outcome = put_snapshot(store, "crsp/_links", Path(args.links).name, day, links_csv(links), "text/csv", link_meta)
    report = {"run_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "fetcher": FETCHER_VERSION,
              "command": "crsp-fetch", "args": {k: v for k, v in vars(args).items() if k != "func"}, "crsp_daily_max_date": crsp_max,
              "stats": dict(store.stats), "links_outcome": link_outcome, "companies": per_company, "failures": failures}
    out = write_report(store, report, args.dry_run)
    print(f"\nCRSP daily max date: {crsp_max}\nstats: {dict(store.stats)}\nfailures: {len(failures)}\nreport: {out}")
    return 1 if failures or store.stats.get("conflict") else 0


# --------------------------------------------------------------------------- main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Claim Ledger raw-layer ingest: market and industry data -> GCS (ADR-0003)")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    sub = ap.add_subparsers(dest="command", required=True)

    def add(name, func, bucket=False, wrds=False, links=False, help=""):
        p = sub.add_parser(name, help=help)
        p.set_defaults(func=func)
        if bucket:
            p.add_argument("--bucket", required=True, help="bucket name (with or without gs://)")
            p.add_argument("--dry-run", action="store_true", help="fetch and validate, write nothing")
        if wrds:
            p.add_argument("--wrds-user", default=os.environ.get("WRDS_USERNAME"))
        if links:
            p.add_argument("--universe", default=str(DEFAULT_UNIVERSE))
            p.add_argument("--links", default=str(DEFAULT_LINKS))
        return p

    add("kenfrench", cmd_kenfrench, bucket=True, help="Ken French industry definitions and daily factors -> raw/kenfrench/")
    add("crsp-probe", cmd_crsp_probe, wrds=True, help="read-only: CRSP tables, columns and coverage visible to this WRDS account").add_argument("--out")
    add("crsp-link", cmd_crsp_link, wrds=True, links=True, help="CIK -> PERMNO candidates -> src/ingest/config/crsp_links.csv")
    add("crsp-fetch", cmd_crsp_fetch, bucket=True, wrds=True, links=True, help="reviewed links -> raw/crsp/")
    args = ap.parse_args(argv)
    return args.func(args, load_config(Path(args.config)))


if __name__ == "__main__":
    sys.exit(main())
