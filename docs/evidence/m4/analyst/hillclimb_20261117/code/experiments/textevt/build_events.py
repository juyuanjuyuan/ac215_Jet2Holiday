"""8-K filings (form, items, acceptance date in US Eastern time) for the claim companies, from the SEC bulk submissions zip.

Untrusted downloaded data: read with zipfile/json only, never extracted; run with `python -I`. Only the CIKs in cache/claims.parquet
are read. acceptanceDateTime is UTC (the processed layer converts it to ET for t0, e.g. 2016-02-26T00:12Z -> 2016-02-25 19:12 ET);
we do the same and keep the ET calendar date as the date the filing became public. Filings accepted after 2024-12-31 are dropped at
load (every development snapshot is before 2024-12-11).

    python -I build_events.py --zip .../submissions_20261104.zip --runs RUNS
Writes RUNS/outputs/textevt/events_8k.parquet and a validation summary to the log."""
import argparse
import json
import logging
import time
import zipfile
from pathlib import Path

import pandas as pd

CUTOFF = pd.Timestamp("2024-12-31")
START = "2014-01-01"          # older pages that end before this date are skipped (no snapshot looks back that far)
FORMS = ("8-K", "8-K/A")


def setup(runs: Path) -> logging.Logger:
    (runs / "logs/textevt").mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(runs / "logs/textevt/build_events.log"), logging.StreamHandler()])
    return logging.getLogger("events")


def rows_of(block: dict, cik: str) -> list[dict]:
    keys = ("accessionNumber", "form", "acceptanceDateTime", "filingDate", "items")
    n = len(block.get("accessionNumber", []))
    cols = {k: block.get(k, [""] * n) for k in keys}
    return [{"cik": cik, **{k: cols[k][j] for k in keys}} for j in range(n) if cols["form"][j] in FORMS]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--runs", required=True)
    ap.add_argument("--repo", default="<REPO>")
    a = ap.parse_args()
    runs = Path(a.runs)
    log = setup(runs)
    t = time.time()
    ciks = sorted(pd.read_parquet(runs / "cache/claims.parquet", columns=["cik"]).cik.unique())
    log.info(f"{len(ciks)} claim CIKs")
    rows, missing, pages = [], [], 0
    with zipfile.ZipFile(a.zip) as z:
        names = set(z.namelist())
        for cik in ciks:
            main_name = f"CIK{cik}.json"
            if main_name not in names:
                missing.append(cik)
                continue
            d = json.loads(z.read(main_name))
            rows += rows_of(d["filings"]["recent"], cik)
            for f in d["filings"].get("files", []):
                if str(f.get("filingTo", "9999")) < START or f["name"] not in names:
                    continue
                rows += rows_of(json.loads(z.read(f["name"])), cik)
                pages += 1
    log.info(f"read {len(ciks) - len(missing)} companies, {pages} older pages, {len(rows)} 8-K/8-K/A rows; missing {missing}")
    E = pd.DataFrame(rows).drop_duplicates("accessionNumber")
    utc = pd.to_datetime(E.acceptanceDateTime.where(E.acceptanceDateTime.str.len() > 0), utc=True, errors="coerce")
    E["accept_et"] = utc.dt.tz_convert("America/New_York").dt.tz_localize(None)
    E["filing_date"] = pd.to_datetime(E.filingDate)
    n_noacc = int(E.accept_et.isna().sum())
    # date the filing became public: ET acceptance date; if absent, the filing date (never earlier than acceptance)
    E["known"] = E.accept_et.dt.normalize().fillna(E.filing_date)
    E = E[E.known <= CUTOFF].rename(columns={"accessionNumber": "accession"})
    E["items"] = E["items"].fillna("").astype(str)
    E = E[["cik", "accession", "form", "accept_et", "filing_date", "known", "items"]].sort_values(["cik", "known", "accession"])
    gap = (E.filing_date - E.known).dt.days
    log.info(f"kept {len(E)} rows to {CUTOFF.date()}; no acceptance time {n_noacc}; filing_date - known days: "
             f"{gap.value_counts().sort_index().head(6).to_dict()}; forms {E.form.value_counts().to_dict()}")
    log.info(f"8-K per year: {E[E.form == '8-K'].known.dt.year.value_counts().sort_index().to_dict()}")

    # validation 1: ET acceptance date vs the processed layer's t0_date for the same accessions
    P = pd.read_parquet(Path(a.repo) / "ingest_outputs/processed_gcs/proc_20261104_r1/filings.parquet", columns=["accession", "form", "t0_date"])
    m = E.merge(P, on="accession", how="inner", suffixes=("", "_p"))
    eq = (pd.to_datetime(m.t0_date) == m.known)
    log.info(f"validation vs processed filings: {len(m)} common accessions, ET date == t0_date for {int(eq.sum())} ({eq.mean():.4f})")
    if (~eq).any():
        log.info("mismatches (first 5):\n" + m.loc[~eq, ["accession", "accept_et", "known", "t0_date"]].head().to_string())
    # validation 2: the ingest-derived 8k_items table (filing_date, items) for the same companies and years
    K = pd.read_parquet(Path(a.repo) / "ingest_outputs/sec_bulk/8k_items.parquet")
    K = K[K.cik.isin(ciks)]
    K = K[(pd.to_datetime(K.filing_date) >= "2015-01-01") & (pd.to_datetime(K.filing_date) <= CUTOFF)]
    mine = E[(E.form == "8-K") & (E.filing_date >= "2015-01-01")]
    log.info(f"validation vs sec_bulk/8k_items.parquet (2015-2024): theirs {len(K)} rows, ours (8-K) {len(mine)}; "
             f"item-string multiset equal: {sorted(K['items'].fillna('').tolist()) == sorted(mine['items'].tolist())}")
    out = runs / "outputs/textevt/events_8k.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    E.to_parquet(out, index=False)
    log.info(f"wrote {out} ({len(E)} rows) in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
