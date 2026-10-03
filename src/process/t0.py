"""A3: t0 is a calendar date in America/New_York, derived from `published_at` (kept verbatim in the output).

Rule (audit F1):
  * CIK in config/t0_overrides.yaml  ->  `published_at` is already Eastern wall-clock time, wrongly suffixed `Z`:
    drop the `Z` and take the date as written                        t0_rule = 'et_labeled_z'
  * every other CIK                  ->  `published_at` is a true UTC instant: convert to America/New_York,
    take that calendar date                                           t0_rule = 'utc'
Only the date is used downstream (decision recorded in the task), so DST-ambiguous hours do not matter.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

NY = ZoneInfo("America/New_York")
UTC = dt.timezone.utc
CONFIG = Path(__file__).parent / "config"


def load_overrides() -> dict[str, str]:
    """{cik10: ticker label} of the CIKs whose published_at is ET labelled Z."""
    cfg = yaml.safe_load((CONFIG / "t0_overrides.yaml").read_text())
    return {e["cik"]: e["ticker"] for e in cfg["ciks"]}


def _parse(published_at: str) -> dt.datetime:
    s = published_at.strip()
    z = s.endswith("Z")
    naive = dt.datetime.fromisoformat(s[:-1] if z else s)
    if naive.tzinfo is not None:
        naive = naive.replace(tzinfo=None)
    return naive


def et_naive(published_at: str, cik: str, overrides: dict[str, str]) -> tuple[dt.datetime, str]:
    """Eastern wall-clock datetime of acceptance and the rule used."""
    naive = _parse(published_at)
    if cik in overrides:
        return naive, "et_labeled_z"
    return naive.replace(tzinfo=UTC).astimezone(NY).replace(tzinfo=None), "utc"


def compute_t0(published_at: str, cik: str, overrides: dict[str, str]) -> tuple[dt.date, str]:
    et, rule = et_naive(published_at, cik, overrides)
    return et.date(), rule


def header_acceptance_date(acceptance_datetime: str) -> dt.date:
    """SGML header `<ACCEPTANCE-DATETIME>20180125073024` is US-Eastern wall clock (audit C2)."""
    return dt.datetime.strptime(acceptance_datetime[:14], "%Y%m%d%H%M%S").date()


def header_acceptance_et(acceptance_datetime: str) -> dt.datetime:
    return dt.datetime.strptime(acceptance_datetime[:14], "%Y%m%d%H%M%S")


def check_overrides(universe_csv: Path, audit_class_csv: Path, accession_to_cik: dict[str, str]) -> dict:
    """Stop-the-line consistency checks for the override list (called by the clean stage):
    1) tickers in the yaml resolve through universe.csv to the CIKs in the yaml;
    2) the CIK set of audit class '(b)' rows equals the yaml CIK set.
    Returns evidence for the manifest; raises AssertionError on any disagreement."""
    ov = load_overrides()
    with open(universe_csv, newline="") as f:
        uni = {r["ticker_2015"]: r["cik"] for r in csv.DictReader(f) if r["included"] == "true"}
    for cik, tk in ov.items():
        assert uni.get(tk) == cik, f"override {tk}/{cik} does not match universe.csv ({uni.get(tk)})"
    b_ciks: set[str] = set()
    n_b = 0
    with open(audit_class_csv, newline="") as f:
        for r in csv.DictReader(f):
            if r["class"].startswith("(b)"):
                b_ciks.add(accession_to_cik[r["accession"]])
                n_b += 1
    assert b_ciks == set(ov), f"audit class (b) CIKs {sorted(b_ciks)} != t0_overrides {sorted(ov)}"
    return {"override_ciks": sorted(ov), "audit_class_b_rows": n_b}
