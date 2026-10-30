"""D25: flag CIKs of the added companies that filed no 10-K or 10-Q in calendar 2015 (docs/worklog/juyuanjuyuan/1030.md).

    SEC_USER_AGENT="ClaimLedger AC215 <contact>" python3 scripts/d25_check_2015_filers.py [--list data/universe/d25/added.csv]

A company listed on 2015-12-31 normally filed a 10-K or 10-Q in 2015 under its own CIK. A CIK that did not is usually a successor
registered later (a spin-off or a new holding company), so the company's earlier filings are under another CIK and ingest, which
reads one CIK per company, does not fetch them. Read-only: SEC submissions JSON (the main file plus the older pages that cover 2015),
<= 4 requests/second, cached in the gitignored ingest_outputs/d25_sec_submissions/. Prints the flagged rows; exit 0 either way.
"""

import argparse
import csv
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PERIODIC = {"10-K", "10-K405", "10-KT", "10-Q"}


def fetch(name: str, cache: Path, ua: str) -> dict:
    p = cache / name
    if not p.exists():
        for k in range(4):
            try:
                time.sleep(0.25)  # <= 4 requests/second (SEC fair access allows 10)
                body = urllib.request.urlopen(urllib.request.Request(f"https://data.sec.gov/submissions/{name}",
                                                                     headers={"User-Agent": ua}), timeout=30).read()
                p.write_bytes(body)
                break
            except OSError:
                time.sleep(2 ** k)
        else:
            sys.exit(f"STOP: could not fetch {name}")
    return json.loads(p.read_text())


def filings(block: dict) -> list[tuple[str, str]]:
    return list(zip(block["form"], block["filingDate"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", type=Path, default=ROOT / "data/universe/d25/added.csv")
    ap.add_argument("--cache", type=Path, default=ROOT / "ingest_outputs/d25_sec_submissions")
    a = ap.parse_args()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        sys.exit("set SEC_USER_AGENT")
    a.cache.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(a.list)))
    flagged = []
    for r in rows:
        d = fetch(f"CIK{r['cik']}.json", a.cache, ua)
        fs = filings(d["filings"]["recent"])
        for page in d["filings"].get("files", []):
            if page["filingFrom"] <= "2015-12-31" and page["filingTo"] >= "2015-01-01":
                fs += filings(fetch(page["name"], a.cache, ua))
        if not any(form in PERIODIC and day.startswith("2015") for form, day in fs):
            flagged.append((r["ticker_2015"], r["cik"], r["name"], min(day for _, day in fs), d["name"]))
    print(f"{len(rows)} CIKs checked; {len(flagged)} filed no 10-K/10-Q in 2015")
    for ticker, cik, name, first, sec_name in flagged:
        print(f"  {ticker} {cik} {name}: first SEC filing {first}, SEC name now {sec_name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
