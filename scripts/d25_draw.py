"""D25: draw the added companies from a rule fixed in advance (decided by longtimenos on 2026-10-28; docs/worklog/longtimenos/1028.md).

    SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/ingest python scripts/d25_draw.py --wrds-user <user> [--n 300]

Rule:
1. Frame, as of 2015-12-31, from CRSP (crsp_q_stock.dsf_v2) on that day:
   - US-incorporated (usincflg Y) ordinary common stock (securitytype EQTY, securitysubtype COM, sharetype NS);
   - primary listing NYSE, Nasdaq or NYSE American (primaryexch N, Q, A);
   - one row per company (permco); company market cap = the sum over its eligible share classes; kept if it is >= USD 100M (lowered from 500M by longtimenos on 2026-10-29).
   Delisted companies are kept, because the frame is the state on 2015-12-31.
2. Eligibility:
   - a CIK from the CRSP/Compustat link (LU/LC, primary P/C, valid on 2015-12-31);
   - a 10-K or 10-Q filed in calendar 2016 (SEC submissions JSON);
   - not one of the 50 current companies (data/universe/universe_ingest.csv).
3. Allocation: n companies across the Fama-French 12 industries (Ken French Siccodes12, CRSP siccd on 2015-12-31; unmatched = Other),
   in proportion to each industry's total eligible market cap (largest remainder, capped at the industry's size).
4. Draw: within each industry, a simple random sample without replacement (every eligible company equally likely), with
   random.Random(f"{SEED}:{industry}").sample over the industry's companies sorted by CIK. Changed from a cap-weighted draw by
   longtimenos on 2026-10-29, so that smaller companies are not crowded out (docs/worklog/longtimenos/1029.md).
5. Inclusion probability of a company = its industry's places / its industry's eligible companies (exact), for inverse-probability weighting.
6. CIK corrections (ADR-0020 amendment, longtimenos 2026-10-29): after the draw, a drawn company listed by PERMNO in
   data/universe/d25/cik_corrections.csv gets the corrected CIK. comp.company.cik is today's CIK, and for TCB and DCOM it is the filer
   that later took the name (Chemical Financial, Bridge Bancorp). Applied after the draw, so the drawn companies and their inclusion
   probabilities are those of the adopted list.

Outputs (identifiers and derived numbers only; CRSP values never go into git, ADR-0003):
data/universe/d25/added.csv and data/universe/d25/frame_summary.json.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import re
import sys
import time
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/ingest"))

AS_OF = "2015-12-31"
MIN_CAP_USD = 100e6
SEED = 20261028
KF_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Siccodes12.zip"
OUT = ROOT / "data/universe/d25"
CORRECTIONS = OUT / "cik_corrections.csv"


def ff12_map(path: Path | None) -> tuple[list, str]:
    """[(lo, hi, code, name)] from Ken French's Siccodes12 (downloaded if no path)."""
    if path and path.exists():
        txt = path.read_text(errors="replace")
    else:
        raw = urllib.request.urlopen(urllib.request.Request(KF_URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        txt = zipfile.ZipFile(io.BytesIO(raw)).read("Siccodes12.txt").decode(errors="replace")
    ranges, cur = [], None
    for line in txt.splitlines():
        m = re.match(r"\s*(\d+)\s+(\w+)\s", line)
        if m:
            cur = (int(m.group(1)), m.group(2))
            continue
        m = re.match(r"\s*(\d{4})-(\d{4})", line)
        if m and cur:
            ranges.append((int(m.group(1)), int(m.group(2)), cur[0], cur[1]))
    return ranges, txt


def ff12(sic, ranges) -> str:
    try:
        s = int(sic)
    except (TypeError, ValueError):
        return "Other"
    for lo, hi, _, name in ranges:
        if lo <= s <= hi:
            return name
    return "Other"


def crsp_frame(user: str) -> tuple[list[dict], dict]:
    import ingest_market as m
    cfg = yaml.safe_load(open(ROOT / "src/ingest/config/market.yaml"))
    import psycopg
    w = cfg["wrds"]
    con = psycopg.connect(host=w["host"], port=w["port"], dbname=w["dbname"], user=user, sslmode="require", connect_timeout=180)
    cols, rows = m.query(con, f"""
        select permno, permco, siccd, primaryexch, dlycap, ticker
        from crsp_q_stock.dsf_v2
        where dlycaldt = '{AS_OF}' and usincflg = 'Y' and securitytype = 'EQTY' and securitysubtype = 'COM' and sharetype = 'NS'
          and primaryexch in ('N', 'Q', 'A') and dlycap is not null""")
    _, aapl = m.query(con, f"select dlycap from crsp_q_stock.dsf_v2 where dlycaldt = '{AS_OF}' and ticker = 'AAPL'")
    _, links = m.query(con, f"""
        select l.lpermno, c.cik, c.conm from crsp.ccmxpf_lnkhist l join comp.company c on c.gvkey = l.gvkey
        where l.linktype in ('LU', 'LC') and l.linkprim in ('P', 'C') and l.linkdt <= '{AS_OF}'
          and (l.linkenddt is null or l.linkenddt >= '{AS_OF}')""")
    con.close()
    scale = 1000.0 if aapl and float(aapl[0][0]) < 1e10 else 1.0   # CIZ dlycap is in USD thousands; checked on AAPL (~584 bn)
    lk = {}
    for permno, cik, conm in links:
        if cik:
            lk.setdefault(int(permno), (str(int(cik)).zfill(10), conm))
    return [dict(zip(cols, r)) | {"cap_usd": float(r[4]) * scale} for r in rows], lk


def filed_10k_10q_2016(cik: str, ua: str, session, cache: dict) -> bool:
    if cik in cache:
        return cache[cik]

    def get(url):
        for k in range(6):
            time.sleep(0.21)  # <= 5 requests/second (SEC fair access allows 10)
            r = session.get(url, headers={"User-Agent": ua}, timeout=30)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 404:
                return None
            time.sleep(2 ** k)
        r.raise_for_status()

    def hit(f):
        return any(d.startswith("2016") and t in ("10-K", "10-Q", "10-K405", "10-KT", "10-QT") for d, t in zip(f.get("filingDate", []), f.get("form", [])))

    sub = get(f"https://data.sec.gov/submissions/CIK{cik}.json")
    ok = False
    if sub:
        ok = hit(sub["filings"]["recent"])
        for f in sub["filings"].get("files", []):
            if ok or not (f.get("filingFrom", "") <= "2016-12-31" and f.get("filingTo", "") >= "2016-01-01"):
                continue
            page = get(f"https://data.sec.gov/submissions/{f['name']}")
            ok = bool(page) and hit(page)
    cache[cik] = ok
    return ok


def largest_remainder(weights: dict, n: int, caps: dict) -> dict:
    tot = sum(weights.values())
    raw = {k: n * w / tot for k, w in weights.items()}
    alloc = {k: min(int(v), caps[k]) for k, v in raw.items()}
    while sum(alloc.values()) < n:
        k = max((k for k in raw if alloc[k] < caps[k]), key=lambda k: (raw[k] - alloc[k], k))
        alloc[k] += 1
    return alloc


def draw(ind: dict, alloc: dict) -> tuple[list, dict]:
    """Simple random sample of alloc[k] companies per industry k; returns the picks and every eligible company's inclusion probability."""
    picked, prob = [], {}
    for k in sorted(ind):
        items = sorted(ind[k], key=lambda e: e["cik"])
        picked += random.Random(f"{SEED}:{k}").sample(items, alloc[k])
        prob.update({e["cik"]: alloc[k] / len(items) for e in items})
    return picked, prob


def correct_ciks(rows: list[dict], corrections: list[dict]) -> list[dict]:
    """Replace the CIK of drawn rows listed in cik_corrections.csv (matched by PERMNO). Stops if a correction does not fit the draw."""
    fix = {int(c["permno"]): c for c in corrections}
    out = []
    for r in rows:
        c = fix.pop(int(r["permno"]), None)
        if c:
            if r["cik"] != c["cik_drawn"]:
                sys.exit(f"STOP: PERMNO {c['permno']} was drawn with CIK {r['cik']}, the correction expects {c['cik_drawn']}")
            r = r | {"cik": c["cik"]}
        out.append(r)
    if fix:
        sys.exit(f"STOP: corrections for PERMNOs that were not drawn: {sorted(fix)}")
    if len({r["cik"] for r in out}) != len(out):
        sys.exit("STOP: a corrected CIK is already in the list")
    return out


def cap_quartiles(caps: list) -> str:
    """USD bn quartiles; printed to the terminal only (CRSP-derived, never written to a file)."""
    c = sorted(caps)
    return " / ".join(f"{c[int(q * (len(c) - 1))] / 1e9:.1f}" for q in (0.25, 0.5, 0.75))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wrds-user", default=os.environ.get("WRDS_USERNAME"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--siccodes", type=Path)
    ap.add_argument("--sec-cache", type=Path, default=ROOT / "ingest_outputs/d25_sec_2016_cache.json")
    a = ap.parse_args()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua or not a.wrds_user:
        sys.exit("set SEC_USER_AGENT and --wrds-user (password from ~/.pgpass)")
    ranges, _ = ff12_map(a.siccodes)
    rows, links = crsp_frame(a.wrds_user)
    by_co = defaultdict(list)
    for r in rows:
        by_co[int(r["permco"])].append(r)
    frame = []
    for permco, secs in by_co.items():
        cap = sum(s["cap_usd"] for s in secs)
        top = max(secs, key=lambda s: s["cap_usd"])
        if cap >= MIN_CAP_USD:
            frame.append({"permco": permco, "permno": int(top["permno"]), "ticker": top["ticker"], "sic": top["siccd"],
                          "exch": top["primaryexch"], "cap": cap, "ff12": ff12(top["siccd"], ranges)})
    allcaps = [sum(s["cap_usd"] for s in secs) for secs in by_co.values()]
    bands = [0, 100e6, 250e6, 500e6, 2e9, 10e9, float("inf")]
    print("companies by market cap band before the threshold (terminal only):",
          ", ".join(f">={lo / 1e6:.0f}M: {sum(lo <= c < hi for c in allcaps)}" for lo, hi in zip(bands, bands[1:])), flush=True)
    current = {r["cik"].zfill(10) for r in csv.DictReader(open(ROOT / "data/universe/universe_ingest.csv"))}
    cache = json.loads(a.sec_cache.read_text()) if a.sec_cache.exists() else {}
    import requests  # here, so the helpers import without it (tests/scripts runs with pytest and pyyaml only)
    sess = requests.Session()
    counts = Counter()
    elig = []
    for i, f in enumerate(sorted(frame, key=lambda f: f["permco"])):
        cik, conm = links.get(f["permno"], (None, None))
        if not cik:
            counts["no_cik"] += 1
            continue
        if cik in current:
            counts["current_50"] += 1
            continue
        if not filed_10k_10q_2016(cik, ua, sess, cache):
            counts["no_10k_10q_2016"] += 1
            continue
        elig.append(f | {"cik": cik, "name": conm})
        if i % 200 == 0:
            a.sec_cache.write_text(json.dumps(cache))
            print(f"  checked {i}/{len(frame)}", flush=True)
    a.sec_cache.write_text(json.dumps(cache))
    dup = [c for c, k in Counter(e["cik"] for e in elig).items() if k > 1]
    elig = [e for e in elig if e["cik"] not in dup] + [max((e for e in elig if e["cik"] == c), key=lambda e: e["cap"]) for c in dup]
    ind = defaultdict(list)
    for e in elig:
        ind[e["ff12"]].append(e)
    alloc = largest_remainder({k: sum(e["cap"] for e in v) for k, v in ind.items()}, a.n, {k: len(v) for k, v in ind.items()})
    picked, prob = draw(ind, alloc)
    picked.sort(key=lambda e: (e["ff12"], -e["cap"]))
    cap_of = {e["cik"]: e["cap"] for e in elig}
    picked = [e | {"prob": prob[e["cik"]]} for e in picked]
    corrections = list(csv.DictReader(open(CORRECTIONS))) if CORRECTIONS.exists() else []
    picked = correct_ciks(picked, corrections)
    if {e["cik"] for e in picked} & current:
        sys.exit("STOP: a corrected CIK is one of the 50")
    print("market cap quartiles, USD bn (terminal only): eligible", cap_quartiles(list(cap_of.values())),
          "| drawn", cap_quartiles([e["cap"] for e in picked]), flush=True)
    if (OUT / "added.csv").exists():
        prev = [cap_of[r["cik"]] for r in csv.DictReader(open(OUT / "added.csv")) if r["cik"] in cap_of]
        print("  the list this run replaces:", cap_quartiles(prev), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "added.csv", "w", newline="") as fh:
        wtr = csv.writer(fh, lineterminator="\n")
        wtr.writerow(["cik", "ticker_2015", "name", "ff12", "primary_exchange", "permno", "inclusion_prob"])
        for e in picked:
            wtr.writerow([e["cik"], e["ticker"], e["name"], e["ff12"], {"N": "NYSE", "Q": "Nasdaq", "A": "NYSE American"}[e["exch"]],
                          e["permno"], f"{e['prob']:.4f}"])
    summary = {"as_of": AS_OF, "min_cap_usd": MIN_CAP_USD, "seed": SEED, "n": a.n,
               "allocation": "FF12 places in proportion to eligible market cap (largest remainder)",
               "draw": "simple random sample within each industry",
               "frame_companies": len(frame), "excluded": dict(counts), "eligible": len(elig),
               "eligible_by_ff12": {k: len(v) for k, v in sorted(ind.items())}, "allocation_by_ff12": dict(sorted(alloc.items())),
               "drawn_by_exchange": dict(Counter(e["exch"] for e in picked))}
    (OUT / "frame_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
