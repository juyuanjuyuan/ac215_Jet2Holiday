"""D25 (ADR-0020): build the 350-company ingest list and the extraction claims of the 300 added companies from the committed lists.

    uv run --no-project python scripts/universe_lists.py            # write both files
    uv run --no-project python scripts/universe_lists.py --check    # exit 1 if a committed file differs from what this code builds

Inputs (never edited here):
- data/universe/universe_ingest.csv: the 50 (`cik,ticker`); scripts/d25_draw.py excludes them by reading this file, so it stays the 50.
- data/universe/d25/added.csv: the 300 drawn by the D25 rule (PR #77), sorted by FF12 industry, then by size within the industry.

Outputs:
- data/universe/universe_ingest_all.csv: `cik,ticker`, the 50 in their order, then the 300 in file order (`ticker_2015` as the label).
  What ingest reads (`--universe-csv`) from ADR-0020 on.
- data/extraction/claims_d25.csv: who extracts each added company (ADR-0020; ADR-0017 A1). Rows sorted by industry (stable, so the size
  order within an industry is kept); the four handles in a seeded order; row i goes to handle i mod 4. Every handle gets 75 companies,
  and within every industry the counts differ by at most one. emilyyyliuu takes no added company: she extracts the filings of the 50
  that `ext_doc_v1` did not cover (ADR-0020), which are known only after the next processed run.
"""
from __future__ import annotations

import argparse
import csv
import io
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURRENT = ROOT / "data/universe/universe_ingest.csv"
ADDED = ROOT / "data/universe/d25/added.csv"
INGEST_ALL = ROOT / "data/universe/universe_ingest_all.csv"
CLAIMS = ROOT / "data/extraction/claims_d25.csv"

HANDLES = ["juyuanjuyuan", "longtimenos", "ewu18", "paranxia919"]   # equal shares (ADR-0020); GitHub logins, lower case
SEED = 20261029


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def to_csv(header: list[str], rows: list[list[str]]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


def ingest_all(current: list[dict], added: list[dict]) -> str:
    rows = [[r["cik"].zfill(10), r["ticker"]] for r in current] + [[r["cik"], r["ticker_2015"]] for r in added]
    for i, label in ((0, "cik"), (1, "ticker")):
        vals = [r[i] for r in rows]
        if len(set(vals)) != len(vals):
            sys.exit(f"duplicate {label} between the 50 and the 300")
    return to_csv(["cik", "ticker"], rows)


def claims(added: list[dict], handles: list[str] = HANDLES, seed: int = SEED) -> str:
    order = list(handles)
    random.Random(seed).shuffle(order)
    rows = sorted(added, key=lambda r: r["ff12"])  # stable: keeps the size order within an industry
    out = [[r["cik"], r["ticker_2015"], r["name"], r["ff12"], r["primary_exchange"], r["inclusion_prob"], order[i % len(order)]]
           for i, r in enumerate(rows)]
    return to_csv(["cik", "ticker_2015", "name", "ff12", "primary_exchange", "inclusion_prob", "handle"], out)


def build() -> dict[Path, str]:
    current, added = read_csv(CURRENT), read_csv(ADDED)
    return {INGEST_ALL: ingest_all(current, added), CLAIMS: claims(added)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare the committed files with what this code builds; write nothing")
    a = ap.parse_args()
    bad = 0
    for path, text in build().items():
        rel = path.relative_to(ROOT)
        if a.check:
            same = path.exists() and path.read_text() == text
            print(f"{rel}: {'ok' if same else 'DIFFERS from the code'}")
            bad += not same
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            print(f"wrote {rel} ({text.count(chr(10)) - 1} rows)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
