"""D25: draw the added companies from a rule fixed in advance (decided by longtimenos on 2026-10-28; docs/worklog/longtimenos/1028.md).

    SEC_USER_AGENT="ClaimLedger AC215 <contact>" uv run --project src/ingest python scripts/d25_draw.py --wrds-user <user> [--n 300]

Rule:
1. Frame, as of 2015-12-31, from CRSP (crsp_q_stock.dsf_v2) on that day:
   - US-incorporated (usincflg Y) ordinary common stock (securitytype EQTY, securitysubtype COM, sharetype NS);
   - primary listing NYSE, Nasdaq or NYSE American (primaryexch N, Q, A);
   - one row per company (permco); company market cap = the sum over its eligible share classes; kept if it is >= USD 100M (lowered from 500M by longtimenos on 2026-10-29).
   Delisted companies are kept, because the frame is the state on 2015-12-31.
2. Eligibility:
   - a CIK for the issuer of the security on 2015-12-31: the CUSIP -> CIK link of WRDS SEC Analytics (wrdssec.wciklink_cusip) for the
     security's CRSP CUSIP on that day, valid on that day, then the Compustat CIK (CRSP/Compustat link LU/LC, P/C, valid on
     2015-12-31, then comp.company.cik) as the last candidate (cik_candidates). The first candidate, in that order, that filed a 10-K/10-Q
     in 2016 and whose SEC name in 2015-2016 matches the CRSP issuer name on 2015-12-31 (same_company) is taken. If none matches, the
     first candidate that filed in 2016, checked by hand in data/universe/d25/cik_review.csv: `same` keeps it (abbreviations, renames,
     successors), `wrong` excludes the company. The script stops without writing a list while any mismatch is not in that file;
     Why (found 2026-10-29): comp.company.cik is today's CIK of the gvkey, which can be a subsidiary filer (PG&E Corp -> Pacific Gas &
     Electric, Exelon -> PECO) or a later acquirer that took the name (TCF Financial -> Chemical Financial). WRDS wciklink_gvkey gave the
     same wrong CIKs, so it is not used;
   - a 10-K or 10-Q filed in calendar 2016 (SEC submissions JSON);
   - not one of the 50 current companies, by CIK (data/universe/universe_ingest.csv) or by PERMNO (src/ingest/config/crsp_links.csv).
3. Allocation: n companies across the Fama-French 12 industries (Ken French Siccodes12, CRSP siccd on 2015-12-31; unmatched = Other),
   in proportion to each industry's total eligible market cap (largest remainder, capped at the industry's size).
4. Draw: within each industry, a simple random sample without replacement (every eligible company equally likely), with
   random.Random(f"{SEED}:{industry}").sample over the industry's companies sorted by CIK. Changed from a cap-weighted draw by
   longtimenos on 2026-10-29, so that smaller companies are not crowded out (docs/worklog/longtimenos/1029.md).
5. Inclusion probability of a company = its industry's places / its industry's eligible companies (exact), for inverse-probability weighting.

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
        select permno, permco, siccd, primaryexch, dlycap, ticker, cusip
        from crsp_q_stock.dsf_v2
        where dlycaldt = '{AS_OF}' and usincflg = 'Y' and securitytype = 'EQTY' and securitysubtype = 'COM' and sharetype = 'NS'
          and primaryexch in ('N', 'Q', 'A') and dlycap is not null""")
    _, aapl = m.query(con, f"select dlycap from crsp_q_stock.dsf_v2 where dlycaldt = '{AS_OF}' and ticker = 'AAPL'")
    _, links = m.query(con, f"""
        select l.lpermno, c.cik from crsp.ccmxpf_lnkhist l join comp.company c on c.gvkey = l.gvkey
        where l.linktype in ('LU', 'LC') and l.linkprim in ('P', 'C') and l.linkdt <= '{AS_OF}'
          and (l.linkenddt is null or l.linkenddt >= '{AS_OF}')""")
    _, cusip_links = m.query(con, f"""
        select cusip, cik, validated from wrdssec.wciklink_cusip
        where coalesce(cikdate1, '1900-01-01') <= '{AS_OF}' and coalesce(cikdate2, '9999-12-31') >= '{AS_OF}'""")
    _, names = m.query(con, f"""
        select permno, issuernm from crsp_q_stock.stksecurityinfohist where secinfostartdt <= '{AS_OF}' and secinfoenddt >= '{AS_OF}'""")
    con.close()
    scale = 1000.0 if aapl and float(aapl[0][0]) < 1e10 else 1.0   # CIZ dlycap is in USD thousands; checked on AAPL (~584 bn)
    compustat = {}
    for permno, cik in links:
        if cik:
            compustat.setdefault(int(permno), str(int(cik)).zfill(10))
    by_cusip: dict = defaultdict(dict)
    for cusip, cik, validated in cusip_links:
        if cusip and cik:
            c = str(int(cik)).zfill(10)
            by_cusip[str(cusip)[:8]][c] = by_cusip[str(cusip)[:8]].get(c, False) or str(validated).strip().upper() in ("1", "Y", "TRUE", "T")
    return [dict(zip(cols, r)) | {"cap_usd": float(r[4]) * scale} for r in rows], compustat, by_cusip, {int(p): n for p, n in names}


def cik_candidates(cusip: str | None, compustat_cik: str | None, by_cusip: dict) -> list[tuple[str, str]]:
    """[(CIK, source)] in the order of rule 2: CUSIP links valid on AS_OF (validated first, then by CIK), then the Compustat CIK."""
    cands = by_cusip.get(str(cusip or "")[:8], {})
    out = [(c, "cusip") for c in sorted(cands, key=lambda c: (not cands[c], c))]
    if compustat_cik and compustat_cik not in cands:
        out.append((compustat_cik, "compustat"))
    return out


_DROP = {"INC", "INCORPORATED", "CORP", "CORPORATION", "COR", "CO", "COS", "COMPANY", "COMPANIES", "LTD", "LIMITED", "LLC", "LP", "PLC",
         "THE", "OF", "AND", "HOLDINGS", "HOLDING", "HLDGS", "HLDG", "HLDS", "HLGDS", "GROUP", "GRP", "NEW", "DEL", "DE", "MD", "NV", "MA",
         "NY", "PA", "TN", "TENN", "FLA", "OHIO", "VA", "WA", "NC", "CALIF"}
_ABBR = {"INTL": "INTERNATIONAL", "INDS": "INDUSTRIES", "SVCS": "SERVICES", "SRVCS": "SERVICES", "FINL": "FINANCIAL",
         "FIN": "FINANCIAL", "FINANCE": "FINANCIAL", "RESH": "RESEARCH", "PPTYS": "PROPERTIES", "INVT": "INVESTMENT",
         "INVST": "INVESTMENTS", "INV": "INVESTMENT", "MGMT": "MANAGEMENT", "AMER": "AMERICA", "NATL": "NATIONAL", "COMMS": "COMMUNICATIONS",
         "COMM": "COMMUNITY", "TECHS": "TECHNOLOGIES", "SOLS": "SOLUTIONS", "SOLNS": "SOLUTIONS", "SOLUTNS": "SOLUTIONS",
         "MFG": "MANUFACTURING", "ENGR": "ENGINEERING", "SOFTWR": "SOFTWARE", "ENTMT": "ENTERTAINMENT", "SECUR": "SECURITY",
         "PWR": "POWER", "SYS": "SYSTEMS", "LABS": "LABORATORIES", "RL": "REAL", "EST": "ESTATE", "CMNTYS": "COMMUNITIES",
         "APT": "APARTMENT", "BANCSHRS": "BANCSHARES", "STRS": "STORES", "PRODS": "PRODUCTS", "TRANS": "TRANSPORTATION",
         "1ST": "FIRST", "MACHS": "MACHINES", "HANDLG": "HANDLING", "FAM": "FAMILY", "SOL": "SOLUTIONS", "SUST": "SUSTAINABLE",
         "INFRA": "INFRASTRUCTURE", "CAP": "CAPITAL", "MTG": "MORTGAGE", "TR": "TRUST", "WLDWD": "WORLDWIDE", "REST": "RESORTS",
         "HOTELS": "HOTEL", "NATRL": "NATURAL", "VIT": "VITAMIN"}


def name_tokens(name: str) -> list[str]:
    """Upper-case words with punctuation removed, runs of single letters joined (T C F -> TCF), abbreviations expanded, legal words dropped."""
    words, out = re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper().replace("&", " AND ")).split(), []
    for w in words:
        if len(w) == 1 and out and out[-1][1]:
            out[-1] = (out[-1][0] + w, True)
        else:
            out.append((w, len(w) == 1))
    return [_ABBR.get(w, w) for w, _ in out if _ABBR.get(w, w) not in _DROP]


def same_company(crsp_name: str, sec_names: list[str]) -> bool:
    """CRSP issuer name vs the CIK's SEC names: the same words in any order after name_tokens, the joined words equal, or one joined
    name a prefix of the other (at least 4 characters)."""
    a = name_tokens(crsp_name)
    for n in sec_names:
        b = name_tokens(n)
        ja, jb = "".join(a), "".join(b)
        if ja and jb and (sorted(a) == sorted(b) or ja == jb or (min(len(ja), len(jb)) >= 4 and (ja.startswith(jb) or jb.startswith(ja)))):
            return True
    return False


def sec_names_2015_2016(sub: dict) -> list[str]:
    """The filer's names in effect at some time in 2015-2016: former names whose period overlaps it, and the current name if it was."""
    former = sub.get("formerNames") or []
    out = [f["name"] for f in former if f.get("from", "")[:10] <= "2016-12-31" and f.get("to", "")[:10] >= "2015-01-01"]
    if not former or max(f.get("to", "")[:10] for f in former) <= "2016-12-31":
        out.append(sub.get("name", ""))
    return out or [sub.get("name", ""), *(f["name"] for f in former)]   # no dated name covers 2015-2016: all names


def filed_10k_10q_2016(cik: str, ua: str, session, cache: dict) -> dict:
    """{"ok": filed a 10-K/10-Q in 2016, "names": SEC names in 2015-2016}; cached by CIK."""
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
    ok, names = False, []
    if sub:
        names = sec_names_2015_2016(sub)
        ok = hit(sub["filings"]["recent"])
        for f in sub["filings"].get("files", []):
            if ok or not (f.get("filingFrom", "") <= "2016-12-31" and f.get("filingTo", "") >= "2016-01-01"):
                continue
            page = get(f"https://data.sec.gov/submissions/{f['name']}")
            ok = bool(page) and hit(page)
    cache[cik] = {"ok": ok, "names": names}
    return cache[cik]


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


def cap_quartiles(caps: list) -> str:
    """USD bn quartiles; printed to the terminal only (CRSP-derived, never written to a file)."""
    c = sorted(caps)
    return " / ".join(f"{c[int(q * (len(c) - 1))] / 1e9:.1f}" for q in (0.25, 0.5, 0.75))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--wrds-user", default=os.environ.get("WRDS_USERNAME"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--siccodes", type=Path)
    ap.add_argument("--sec-cache", type=Path, default=ROOT / "ingest_outputs/d25_sec_2016_v2_cache.json")
    a = ap.parse_args()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua or not a.wrds_user:
        sys.exit("set SEC_USER_AGENT and --wrds-user (password from ~/.pgpass)")
    ranges, _ = ff12_map(a.siccodes)
    rows, compustat, by_cusip, crsp_names = crsp_frame(a.wrds_user)
    by_co = defaultdict(list)
    for r in rows:
        by_co[int(r["permco"])].append(r)
    frame = []
    for permco, secs in by_co.items():
        cap = sum(s["cap_usd"] for s in secs)
        top = max(secs, key=lambda s: s["cap_usd"])
        if cap >= MIN_CAP_USD:
            frame.append({"permco": permco, "permno": int(top["permno"]), "ticker": top["ticker"], "sic": top["siccd"], "cusip": top["cusip"],
                          "exch": top["primaryexch"], "cap": cap, "ff12": ff12(top["siccd"], ranges)})
    allcaps = [sum(s["cap_usd"] for s in secs) for secs in by_co.values()]
    bands = [0, 100e6, 250e6, 500e6, 2e9, 10e9, float("inf")]
    print("companies by market cap band before the threshold (terminal only):",
          ", ".join(f">={lo / 1e6:.0f}M: {sum(lo <= c < hi for c in allcaps)}" for lo, hi in zip(bands, bands[1:])), flush=True)
    current = {r["cik"].zfill(10) for r in csv.DictReader(open(ROOT / "data/universe/universe_ingest.csv"))}
    current_permnos = {int(r["permno"]) for r in csv.DictReader(open(ROOT / "src/ingest/config/crsp_links.csv")) if r["permno"]}
    cache = json.loads(a.sec_cache.read_text()) if a.sec_cache.exists() else {}
    import requests  # here, so the helpers import without it (tests/scripts runs with pytest and pyyaml only)
    sess = requests.Session()
    counts, unreviewed, sources = Counter(), [], Counter()
    review_file = OUT / "cik_review.csv"
    review = {(r["permno"], r["cik"]): r for r in csv.DictReader(open(review_file))} if review_file.exists() else {}
    elig = []
    for i, f in enumerate(sorted(frame, key=lambda f: f["permco"])):
        if any(int(s["permno"]) in current_permnos for s in by_co[f["permco"]]):
            counts["current_50"] += 1
            continue
        cands = cik_candidates(f["cusip"], compustat.get(f["permno"]), by_cusip)
        if not cands:
            counts["no_cik"] += 1
            continue
        name = crsp_names.get(f["permno"], "")
        filed = [(c, src, filed_10k_10q_2016(c, ua, sess, cache)) for c, src in cands]
        filed = [x for x in filed if x[2]["ok"]]
        if not filed:
            counts["no_10k_10q_2016"] += 1
            continue
        match = [x for x in filed if same_company(name, x[2]["names"])]
        cik, source, sec = (match or filed)[0]
        if cik in current:
            counts["current_50"] += 1
            continue
        if not match:
            verdict = review.get((str(f["permno"]), cik), {}).get("verdict")
            if verdict not in ("same", "wrong"):
                unreviewed.append(f"{f['permno']},{cik},{f['ticker']},{name},{'; '.join(sec['names'])}")
            if verdict == "wrong":
                counts["cik_wrong_by_review"] += 1
                continue
        sources[source + ("" if match else ", name checked by hand")] += 1
        elig.append(f | {"cik": cik, "name": name})
        if i % 200 == 0:
            a.sec_cache.write_text(json.dumps(cache))
            print(f"  checked {i}/{len(frame)}", flush=True)
    a.sec_cache.write_text(json.dumps(cache))
    if unreviewed:
        print(f"{len(unreviewed)} CIKs whose SEC name does not match CRSP are not in {review_file.relative_to(ROOT)}; add a verdict "
              "(same / wrong) for each and rerun. No list written.\n  permno,cik,ticker_2015,crsp_name,sec_names", *unreviewed, sep="\n  ")
        return 2
    dup = [c for c, k in Counter(e["cik"] for e in elig).items() if k > 1]
    elig = [e for e in elig if e["cik"] not in dup] + [max((e for e in elig if e["cik"] == c), key=lambda e: e["cap"]) for c in dup]
    ind = defaultdict(list)
    for e in elig:
        ind[e["ff12"]].append(e)
    alloc = largest_remainder({k: sum(e["cap"] for e in v) for k, v in ind.items()}, a.n, {k: len(v) for k, v in ind.items()})
    picked, prob = draw(ind, alloc)
    picked.sort(key=lambda e: (e["ff12"], -e["cap"]))
    cap_of = {e["cik"]: e["cap"] for e in elig}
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
                          e["permno"], f"{prob[e['cik']]:.4f}"])
    summary = {"as_of": AS_OF, "min_cap_usd": MIN_CAP_USD, "seed": SEED, "n": a.n,
               "allocation": "FF12 places in proportion to eligible market cap (largest remainder)",
               "draw": "simple random sample within each industry",
               "frame_companies": len(frame), "excluded": dict(sorted(counts.items())), "eligible": len(elig),
               "cik_source": dict(sorted(sources.items())),
               "cik_review_rows": len(review),
               "eligible_by_ff12": {k: len(v) for k, v in sorted(ind.items())}, "allocation_by_ff12": dict(sorted(alloc.items())),
               "drawn_by_exchange": dict(Counter(e["exch"] for e in picked))}
    (OUT / "frame_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
