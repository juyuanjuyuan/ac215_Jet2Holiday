"""Extract forward-looking XBRL balance-sheet facts from the SEC companyfacts bulk zip (research, development only).

The zip is untrusted downloaded data: it is read in place with zipfile + json only (no extraction to disk, no other parser), only
for the CIKs of cache/claims.parquet. Run with `python -I`.

Writes (to --out-dir):
  facts_all.parquet    every (cik, tag, unit, end, filed, accn) row for the tags below (all filings that reported the value)
  facts_first.parquet  the FIRST-filed value per (cik, tag, end): min `filed`; on a same-day tie the non-amended form, then the
                       smallest accession. `known` = that filed date. A value first filed after a snapshot date can never be used
                       at that snapshot (features.py filters known <= tau), and later restatements are ignored.
"""
from __future__ import annotations

import argparse
import json
import logging
import time
import zipfile
from pathlib import Path

import pandas as pd

TAGS = ["ContractWithCustomerLiability", "ContractWithCustomerLiabilityCurrent", "ContractWithCustomerLiabilityNoncurrent",
        "DeferredRevenue", "DeferredRevenueCurrent", "DeferredRevenueNoncurrent", "RevenueRemainingPerformanceObligation",
        "AccountsReceivableNetCurrent", "InventoryNet"]
COLS = ["cik", "tag", "unit", "start", "end", "val", "filed", "accn", "form", "fy", "fp"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True)
    ap.add_argument("--claims", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", required=True)
    a = ap.parse_args()
    Path(a.log).parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s",
                        handlers=[logging.FileHandler(a.log), logging.StreamHandler()])
    log = logging.getLogger("extract")
    t = time.time()
    ciks = sorted(pd.read_parquet(a.claims, columns=["cik"]).cik.astype(str).unique())
    log.info(f"{len(ciks)} claim CIKs; tags {TAGS}")
    rows, absent, n_bytes = [], [], 0
    with zipfile.ZipFile(a.zip) as z:
        names = set(z.namelist())
        for k, c in enumerate(ciks):
            name = f"CIK{c}.json"
            if name not in names:
                absent.append(c)
                continue
            raw = z.read(name)
            n_bytes += len(raw)
            d = json.loads(raw)
            if str(d.get("cik", "")).lstrip("0") != c.lstrip("0"):
                raise AssertionError(f"{name}: cik field {d.get('cik')} does not match")
            g = (d.get("facts") or {}).get("us-gaap") or {}
            for tag in TAGS:
                for unit, facts in ((g.get(tag) or {}).get("units") or {}).items():
                    for f in facts:
                        rows.append((c, tag, unit, f.get("start"), f.get("end"), f.get("val"), f.get("filed"), f.get("accn"),
                                     f.get("form"), f.get("fy"), f.get("fp")))
            if (k + 1) % 25 == 0:
                log.info(f"read {k + 1}/{len(ciks)} files, {n_bytes / 1e6:.0f} MB, {len(rows)} fact rows, {time.time() - t:.0f} s")
    F = pd.DataFrame(rows, columns=COLS)
    F["end"] = pd.to_datetime(F.end, errors="coerce")
    F["start"] = pd.to_datetime(F.start, errors="coerce")
    F["filed"] = pd.to_datetime(F.filed, errors="coerce")
    F["val"] = pd.to_numeric(F.val, errors="coerce")
    n0 = len(F)
    F = F.dropna(subset=["end", "filed", "val"])
    log.info(f"absent CIK files: {absent}; fact rows {n0}, kept {len(F)} with end/filed/val; units {F.unit.value_counts().to_dict()}; "
             f"rows with a start date (duration facts, dropped): {int(F.start.notna().sum())}")
    F = F[(F.unit == "USD") & F.start.isna()].drop(columns=["start"])
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    F.to_parquet(out / "facts_all.parquet")
    F = F.assign(amend=F.form.astype(str).str.endswith("/A").astype(int))
    F = F.sort_values(["cik", "tag", "end", "filed", "amend", "accn"], kind="mergesort")
    first = F.drop_duplicates(["cik", "tag", "end"], keep="first").rename(columns={"filed": "known"})
    # same-day conflicts: different values for the same (cik, tag, end) on the first filed date
    same = F.merge(first[["cik", "tag", "end", "known"]], on=["cik", "tag", "end"])
    same = same[same.filed == same.known]
    conflicts = same.groupby(["cik", "tag", "end"]).val.nunique()
    log.info(f"first-filed rows {len(first)}; same-day value conflicts {int((conflicts > 1).sum())}")
    first = first[["cik", "tag", "end", "val", "known", "accn", "form"]].reset_index(drop=True)
    first.to_parquet(out / "facts_first.parquet")
    cov = first.groupby("tag").agg(companies=("cik", "nunique"), facts=("val", "size"), first_known=("known", "min"))
    log.info("coverage by tag (companies with any first-filed fact, all dates):\n" + cov.to_string())
    log.info(f"done in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
