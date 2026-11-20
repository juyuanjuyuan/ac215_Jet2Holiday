"""Offline QC tool (not a pipeline stage): which XBRL concepts carry capital expenditure, for the capex column of ADR-0029 item c.

Evidence for the `processed/` contract ADR of the capex column (plan M4-14.1). It changes no stage output and no contract.

For every company of data/universe/universe_ingest_all.csv it reads the cached companyfacts (the same file stage C reads:
`xbrl.load_companyfacts`, the newest snapshot per CIK) and reports, for every us-gaap USD duration concept that looks like capex
(`is_candidate`): how many distinct periods of each duration class were first filed from 2016-01-01, the share of negative
values, and the first and last filing dates. Per company it records which concept a candidate priority list would pick in each
fiscal year's first FY filing, and whether single-quarter facts exist beyond Q1 (if not, Q2 and Q3 can only be built from
year-to-date values: H1 - Q1 and 9M - H1). Every other `PaymentsToAcquire*` / `PaymentsFor*` concept seen is listed too, so a
capex concept missing from the pattern shows up.

`PRIORITY` is the survey's candidate list, not a decision: the concept list, the columns and the gates are the `src/process`
owner's, in the contract ADR (ADR-0029 item c).

    uv run --project src/process python -m src.process.qc_capex_survey [--fetch] [--out docs/evidence/ms4/capex_survey]

`--fetch` first downloads the newest companyfacts object per CIK under `raw/edgar-xbrl/companyfacts/` into the raw cache with
`gcs.download_all` (metered, sha256-checked, resumable; objects already cached are not read again). It needs bucket read access.
Without `--fetch` it reads the cache only.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

from . import xbrl
from .common import CACHE

REPO = Path(__file__).resolve().parents[2]
UNIVERSE = REPO / "data" / "universe" / "universe_ingest_all.csv"
PREFIX = "raw/edgar-xbrl/companyfacts/"
SINCE = dt.date(2016, 1, 1)
ANNUAL_FORMS = ("10-K", "20-F", "40-F")  # prefixes: amendments (10-K/A) included

# candidate priority for the survey only (see the module docstring)
PRIORITY = [
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
    "PaymentsForCapitalImprovements",
    "PaymentsToAcquireOtherPropertyPlantAndEquipment",
]
_CAPEX = re.compile(
    r"^(PaymentsToAcquire\w*(PropertyPlant|ProductiveAssets|Equipment|RealEstate|Software|IntangibleAssets|OilAndGasProperty)\w*"
    r"|PaymentsFor\w*(CapitalImprovements|Software|ConstructionInProcess)\w*"
    r"|PaymentsToDevelop\w*|PaymentsToExploreAndDevelop\w*|CapitalExpenditure\w*)$")
_PAYMENTS = re.compile(r"^(PaymentsToAcquire|PaymentsFor)\w+$")
_EXCLUDE = re.compile(r"(Business|Investment|Securities|Loans?|Interest|Noncontrolling|Equity|Debt|Stock|Dividend|Notes|Mortgage)", re.I)


def is_candidate(concept: str) -> bool:
    """A us-gaap concept name that may carry capex (business acquisitions, investments and financing payments excluded)."""
    return concept in PRIORITY or (bool(_CAPEX.match(concept)) and not _EXCLUDE.search(concept))


def payments_frame(cf: dict) -> pd.DataFrame:
    """USD duration facts of every `PaymentsToAcquire*` / `PaymentsFor*` / capex-pattern concept, with a duration class."""
    rows = []
    for concept, body in cf.get("facts", {}).get("us-gaap", {}).items():
        if not (is_candidate(concept) or _PAYMENTS.match(concept)):
            continue
        for u in body.get("units", {}).get("USD", []):
            if "start" in u:
                rows.append((concept, u["start"], u["end"], u["val"], u["accn"], u["filed"], u.get("form")))
    df = pd.DataFrame(rows, columns=["concept", "start", "end", "val", "accn", "filed", "form"])
    if df.empty:
        return df.assign(ptype=[])
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c]).dt.date
    df["ptype"] = [xbrl.classify_duration(s, e) for s, e in zip(df.start, df.end)]
    # a 12-month value is an FY only in an annual report; in a 10-Q it is a trailing-twelve-month column (AMZN; PR #184 review)
    ttm = (df.ptype == "FY") & ~df.form.fillna("").str.startswith(ANNUAL_FORMS)
    return df[df.ptype.notna() & ~ttm].copy()


def survey_company(cik: str, cf: dict) -> tuple[list[dict], dict]:
    """Per-concept rows and the per-company row for one company's companyfacts."""
    df = payments_frame(cf)
    concept_rows = []
    company = {"cik": cik, "has_candidate": False, "priority_concepts": "", "fy_picks": "", "n_fy": 0, "n_pick_switches": 0,
               "q_per_fy": None, "ytd_only": None, "any_negative": False, "other_candidates": "", "other_payments": ""}
    if df.empty:
        return concept_rows, company
    first_filed = df.groupby(["concept", "ptype", "start", "end"]).filed.min().reset_index()
    recent = first_filed[first_filed.filed >= SINCE]
    for concept, g in df.groupby("concept"):
        r = recent[recent.concept == concept]
        concept_rows.append({
            "cik": cik, "concept": concept, "candidate": is_candidate(concept), "in_priority": concept in PRIORITY,
            **{f"n_{pt}": int((r.ptype == pt).sum()) for pt in ("Q", "H1_YTD", "M9_YTD", "FY")},
            "share_negative": round(float((g.val < 0).mean()), 4),
            "first_filed": min(g.filed).isoformat(), "last_filed": max(g.filed).isoformat(),
        })
    cand = df[df.concept.map(is_candidate)]
    company["has_candidate"] = not cand.empty
    company["any_negative"] = bool((cand.val < 0).any())
    present = set(cand.concept)
    company["priority_concepts"] = ";".join(c for c in PRIORITY if c in present)
    company["other_candidates"] = ";".join(sorted(present - set(PRIORITY)))
    company["other_payments"] = ";".join(sorted(set(df.concept) - present))
    # the concept the candidate priority would pick in each fiscal year's first FY filing (keyed by the FY end date)
    # only fiscal years first reported from SINCE: a 2013 comparative column in a 2016 10-K is not a 2016 report
    fy = df[(df.ptype == "FY") & df.concept.isin(PRIORITY)]
    fy = fy[fy.groupby("end").filed.transform("min") >= SINCE]
    picks = {}
    for end, g in fy.sort_values(["filed", "accn"]).groupby("end"):
        accn = g.iloc[0].accn
        in_accn = set(g[g.accn == accn].concept)
        picks[end] = next(c for c in PRIORITY if c in in_accn)
    seq = [picks[e] for e in sorted(picks)]
    company["n_fy"] = len(seq)
    company["n_pick_switches"] = sum(a != b for a, b in zip(seq, seq[1:]))
    company["fy_picks"] = ";".join(f"{e.isoformat()}:{picks[e]}" for e in sorted(picks))
    # quarter structure of the picked concepts: about 3 single quarters per FY when Q2 and Q3 are reported, about 1 when only Q1 is
    used = set(seq)
    if used and seq:
        r = recent[recent.concept.isin(used)]
        n_q, n_fy = int((r.ptype == "Q").sum()), int((r.ptype == "FY").sum())
        if n_fy:
            company["q_per_fy"] = round(n_q / n_fy, 2)
            company["ytd_only"] = bool(n_q / n_fy < 1.5)
    return concept_rows, company


def fetch(log=print) -> dict:
    """Download the newest companyfacts object per CIK into the raw cache (metered). Returns the meter before/after and bytes read."""
    from . import gcs  # imported here: the offline survey and its tests need no GCS client
    recs = gcs.list_objects(PREFIX)
    newest: dict[str, dict] = {}
    for r in sorted(recs, key=lambda r: r["name"]):
        parts = r["name"][len(PREFIX):].split("/")
        if len(parts) == 2 and parts[1].endswith(".json"):
            newest[parts[0]] = r  # sorted by name: the last one is the newest snapshot, as xbrl.load_companyfacts reads it
    todo = list(newest.values())
    before = gcs.meter()
    log(f"listed {len(recs)} objects under {PREFIX}; newest per CIK: {len(todo)}, {sum(r['size'] for r in todo)/1e9:.3f} GB")
    n = gcs.download_all(todo, kind="raw", log=log)
    return {"listed": len(recs), "newest_per_cik": len(todo), "bytes_read": n, "meter_before": before, "meter_after": gcs.meter()}


def run(out: Path, ciks: list[tuple[str, str]], load=xbrl.load_companyfacts) -> dict:
    concepts, companies = [], []
    missing = []
    for cik, ticker in ciks:
        try:
            cf = load(cik)
        except FileNotFoundError:
            missing.append(cik)
            continue
        rows, comp = survey_company(cik, cf)
        comp["ticker"] = ticker
        concepts += rows
        companies.append(comp)
    out.mkdir(parents=True, exist_ok=True)
    by_concept = defaultdict(lambda: {"n_companies": 0, "n_Q": 0, "n_H1_YTD": 0, "n_M9_YTD": 0, "n_FY": 0, "neg": []})
    for r in concepts:
        a = by_concept[r["concept"]]
        a["candidate"], a["in_priority"] = r["candidate"], r["in_priority"]
        a["n_companies"] += 1
        for k in ("n_Q", "n_H1_YTD", "n_M9_YTD", "n_FY"):
            a[k] += r[k]
        a["neg"].append(r["share_negative"])
    concept_table = sorted(
        ({"concept": c, "candidate": a["candidate"], "in_priority": a["in_priority"], "n_companies": a["n_companies"],
          "n_Q": a["n_Q"], "n_H1_YTD": a["n_H1_YTD"], "n_M9_YTD": a["n_M9_YTD"], "n_FY": a["n_FY"],
          "n_companies_with_negative": sum(x > 0 for x in a["neg"])} for c, a in by_concept.items()),
        key=lambda r: (not r["candidate"], -r["n_companies"], r["concept"]))
    _write(out / "concepts.csv", concept_table)
    _write(out / "companies.csv", companies)
    with_priority = [c for c in companies if c["priority_concepts"]]
    with_fy = [c for c in companies if c["n_fy"]]
    summary = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "universe": len(ciks), "with_companyfacts": len(companies), "missing_companyfacts": missing,
        "with_any_candidate": sum(c["has_candidate"] for c in companies),
        "with_priority_concept": len(with_priority),
        "with_fy_pick_since_2016": len(with_fy),
        "pick_switches": {"companies_with_any": sum(c["n_pick_switches"] > 0 for c in with_fy),
                          "total": sum(c["n_pick_switches"] for c in with_fy)},
        "ytd_only_companies": sum(bool(c["ytd_only"]) for c in with_fy),
        "single_quarter_companies": sum(c["ytd_only"] is False for c in with_fy),
        "companies_with_negative_candidate_values": sum(c["any_negative"] for c in companies),
        "priority": PRIORITY, "since": SINCE.isoformat(),
        "fy_pick_counts": dict(sorted(_count(p.split(":", 1)[1] for c in with_fy for p in c["fy_picks"].split(";")).items())),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


def _count(items) -> dict:
    out: dict[str, int] = defaultdict(int)
    for i in items:
        out[i] += 1
    return out


def _write(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("")
        return
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="capex concept survey over the cached companyfacts (offline QC, ADR-0029 item c)")
    ap.add_argument("--fetch", action="store_true", help="first download the newest companyfacts per CIK (GCS read, metered)")
    ap.add_argument("--out", type=Path, default=REPO / "docs" / "evidence" / "ms4" / "capex_survey")
    args = ap.parse_args(argv)
    fetched = fetch() if args.fetch else None
    with open(UNIVERSE) as f:
        ciks = [(r["cik"].zfill(10), r["ticker"]) for r in csv.DictReader(f)]
    summary = run(args.out, ciks)
    if fetched:
        summary["fetch"] = fetched
        (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("missing_companyfacts", "priority")}, indent=2))
    print(f"cache: {CACHE}; written: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
