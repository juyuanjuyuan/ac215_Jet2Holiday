"""Capex columns of fin_periods (ADR-0044, decided by the `src/process` owner under ADR-0029 item c).

Stage C calls `attach` on one company's revenue rows (from `xbrl.build_company`) before the sum-check quarantine, and `finalize` after
it. `xbrl.build_company` and the revenue / gross-margin columns are not touched, so every column that existed before this module is
unchanged (ADR-0044 gate G3).

1. Concepts, per accession: the first of `CAPEX_CONCEPTS` the accession reports for the period. No sums, no extension concepts.
2. Suspect: in the same accession and period, the largest concept of `CAPEX_SUSPECT_CONCEPTS` is at least `SUSPECT_RATIO` x the pick.
   The value is kept and flagged; `xbrl.as_of` blanks it and the resolver makes the claim `indeterminate`.
3. Periods: capex facts are clustered on their own (`xbrl.merge_equivalent_periods`) and matched to the revenue rows by the same
   tolerances. A 12-month fact is an FY only in an annual report; in a 10-Q it is a trailing-twelve-month column.
4. Quarters: Q1 reported; Q2 and Q3 a reported single quarter, else H1 - Q1 and 9M - H1; Q4 = FY - 9M when both exist (a reported Q4
   only when it cannot be derived, as for revenue). A difference uses first-reported values of one concept in both parts; its known
   date is the later first-filed date, its accession the later one.
5. Columns: `CAPEX_COLS`. Payments are positive. `capex_yoy` is null across a change of concept or a suspect year.
6. Unresolvable, never imputed: `no_capex_concept`, `negative_value`, `negative_derived_quarter`, `concept_changed_within_year`,
   `ytd_part_missing`. An unresolvable period has no capex value.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from . import xbrl

CAPEX_CONCEPTS = [
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
    "PaymentsForCapitalImprovements",
    "PaymentsToAcquireOtherPropertyPlantAndEquipment",
]
CAPEX_SUSPECT_CONCEPTS = [
    # oil and gas
    "PaymentsToAcquireOilAndGasProperty", "PaymentsToAcquireOilAndGasPropertyAndEquipment",
    "PaymentsToExploreAndDevelopOilAndGasProperties", "PaymentsToAcquireOilAndGasEquipment",
    # real-estate development
    "PaymentsToDevelopRealEstateAssets", "PaymentsToAcquireAndDevelopRealEstate",
    # real-estate acquisition
    "PaymentsToAcquireRealEstate", "PaymentsToAcquireCommercialRealEstate", "PaymentsToAcquireOtherRealEstate",
    "PaymentsToAcquireResidentialRealEstate", "PaymentsToAcquireHeldForSaleRealEstate",
    "PaymentsToAcquireRealEstateAndRealEstateJointVentures",
    # construction in process
    "PaymentsForConstructionInProcess",
]
SUSPECT_RATIO = 0.10
# gates (ADR-0044 item 7). Rules, not audit counts, so they live here and not in config/expectations.yaml (whose keys must equal the
# audit run's, auditrun.expectations)
G1_MIN_COVERAGE_SHARE = 0.92   # published companies with an FY revenue row that have a resolved FY capex value first filed from 2016
G2_MAX_UNRESOLVABLE_SHARE = 0.02  # UNRESOLVABLE_COUNTED among the ok periods (first filed from 2016) with a capex fact
SURVEY_REFERENCE = "331 of 350 companies have an FY pick since 2016 (qc_capex_survey, docs/evidence/ms4/capex_survey)"
ANNUAL_FORMS = ("10-K", "20-F", "40-F")  # prefixes: amendments included

# reasons (ADR-0044 item 6); the three G2 counts are UNRESOLVABLE_COUNTED
NO_CONCEPT = "no_capex_concept"
NEGATIVE = "negative_value"
NEGATIVE_DERIVED = "negative_derived_quarter"
CONCEPT_CHANGED = "concept_changed_within_year"
PART_MISSING = "ytd_part_missing"
UNRESOLVABLE_COUNTED = (NEGATIVE, NEGATIVE_DERIVED, CONCEPT_CHANGED)

VALUE_COLS = ["capex_first_reported", "capex_concept", "capex_first_accn", "capex_first_filed_date", "capex_source"]
CAPEX_COLS = VALUE_COLS + ["capex_concept_suspect", "capex_status", "capex_reason", "known_date_capex", "capex_yoy",
                           "known_date_capex_yoy"]
START_TOL, END_TOL = 7, 3


def capex_facts(cf: dict) -> pd.DataFrame:
    """USD duration facts of the capex and suspect concepts, with a duration class, TTM columns dropped, periods merged."""
    rows = []
    for concept, body in cf.get("facts", {}).get("us-gaap", {}).items():
        if concept not in CAPEX_CONCEPTS and concept not in CAPEX_SUSPECT_CONCEPTS:
            continue
        for u in body.get("units", {}).get("USD", []):
            if "start" in u:
                rows.append((concept, u["start"], u["end"], u["val"], u["accn"], u["filed"], u.get("form") or ""))
    df = pd.DataFrame(rows, columns=["concept", "start", "end", "val", "accn", "filed", "form"])
    if df.empty:
        return df.assign(ptype=pd.Series(dtype=object))
    for c in ("start", "end", "filed"):
        df[c] = pd.to_datetime(df[c]).dt.date
    df["ptype"] = [xbrl.classify_duration(s, e) for s, e in zip(df.start, df.end)]
    ttm = (df.ptype == "FY") & ~df.form.str.startswith(ANNUAL_FORMS)
    df = df[df.ptype.notna() & ~ttm].copy()
    return xbrl.merge_equivalent_periods(df)


def first_reported(df: pd.DataFrame) -> dict[tuple, dict]:
    """Per period (start, end, ptype): the earliest-filed accession that reports a capex concept, its priority concept and value,
    and the suspect flag of that accession."""
    out: dict[tuple, dict] = {}
    if df.empty:
        return out
    cap = df[df.concept.isin(CAPEX_CONCEPTS)].copy()
    if cap.empty:
        return out
    cap["prio"] = cap.concept.map(CAPEX_CONCEPTS.index)
    sus = df[df.concept.isin(CAPEX_SUSPECT_CONCEPTS)].groupby(["accn", "start", "end"]).val.max().to_dict()
    cap = cap.sort_values(["filed", "accn", "prio", "concept"], kind="mergesort")
    for (s, e, pt), g in cap.groupby(["start", "end", "ptype"], sort=False):
        r = g.iloc[0]  # earliest filing; within it the highest-priority concept
        alt = sus.get((r.accn, s, e))
        suspect = bool(alt is not None and r.val > 0 and alt >= SUSPECT_RATIO * r.val)
        out[(s, e, pt)] = {"val": float(r.val), "concept": r.concept, "accn": r.accn, "filed": r.filed, "suspect": suspect}
    return out


def _find(rep: dict[tuple, dict], ptype: str, start: dt.date | None = None, end: dt.date | None = None) -> dict | None:
    """The reported period of `ptype` matching `start` and/or `end` within the merge tolerances (the closest one)."""
    best, best_d = None, None
    for (s, e, pt), v in rep.items():
        if pt != ptype:
            continue
        if start is not None and abs((s - start).days) > START_TOL:
            continue
        if end is not None and abs((e - end).days) > END_TOL:
            continue
        d = (abs((s - start).days) if start else 0) + (abs((e - end).days) if end else 0)
        if best_d is None or d < best_d:
            best, best_d = {**v, "start": s, "end": e}, d
    return best


def _reported(v: dict) -> dict:
    if v["val"] < 0:
        return {"reason": NEGATIVE}
    return {"capex_first_reported": v["val"], "capex_concept": v["concept"], "capex_first_accn": v["accn"],
            "capex_first_filed_date": v["filed"], "capex_source": "reported", "capex_concept_suspect": v["suspect"]}


def _difference(big: dict | None, small: dict | None) -> dict:
    """big - small (a year-to-date or FY value minus the year-to-date value before it)."""
    if big is None:
        return {"reason": NO_CONCEPT}
    if small is None:
        return {"reason": PART_MISSING}
    if big["val"] < 0 or small["val"] < 0:
        return {"reason": NEGATIVE}
    if big["concept"] != small["concept"]:
        return {"reason": CONCEPT_CHANGED}
    val = big["val"] - small["val"]
    if val < 0:
        return {"reason": NEGATIVE_DERIVED}
    later = big if (big["filed"], big["accn"]) >= (small["filed"], small["accn"]) else small
    return {"capex_first_reported": val, "capex_concept": big["concept"], "capex_first_accn": later["accn"],
            "capex_first_filed_date": later["filed"], "capex_source": "ytd_difference",
            "capex_concept_suspect": bool(big["suspect"] or small["suspect"])}


def value_for_row(rep: dict[tuple, dict], ptype: str, start: dt.date, end: dt.date, fiscal_quarter) -> dict:
    """The capex value (or the unresolvable reason) of one fin_periods row."""
    if not rep:
        return {"reason": NO_CONCEPT}
    if ptype in ("H1_YTD", "M9_YTD", "FY"):
        v = _find(rep, ptype, start, end)
        return _reported(v) if v else {"reason": NO_CONCEPT}
    fq = None if fiscal_quarter is None or pd.isna(fiscal_quarter) else int(fiscal_quarter)
    single = _find(rep, "Q", start, end)
    if fq == 4:
        fy = _find(rep, "FY", end=end)
        m9 = _find(rep, "M9_YTD", start=fy["start"]) if fy else None
        if fy is not None and m9 is not None:
            return _difference(fy, m9)
        if single is not None:
            return _reported(single)
        return _difference(fy, m9)
    if single is not None or fq in (None, 1):
        return _reported(single) if single else {"reason": NO_CONCEPT}
    big_type, small_type = ("H1_YTD", "Q") if fq == 2 else ("M9_YTD", "H1_YTD")
    big = _find(rep, big_type, end=end)
    small = None
    if big is not None:
        cand = [v for v in (_find(rep, small_type, start=big["start"]),) if v is not None and v["end"] < start]
        small = cand[0] if cand else None
    return _difference(big, small)


def attach(fp: pd.DataFrame, cf: dict) -> pd.DataFrame:
    """Add the capex value columns and a provisional reason to one company's rows (before the quarantine)."""
    fp = fp.copy()
    rep = first_reported(capex_facts(cf))
    vals = [value_for_row(rep, r.period_type, r.period_start, r.period_end, getattr(r, "fiscal_quarter", None))
            for r in fp.itertuples()]
    fp["capex_first_reported"] = [v.get("capex_first_reported", np.nan) for v in vals]
    for c in ("capex_concept", "capex_first_accn", "capex_first_filed_date", "capex_source"):
        fp[c] = [v.get(c) for v in vals]
    fp["capex_concept_suspect"] = [bool(v.get("capex_concept_suspect", False)) for v in vals]
    fp["capex_reason"] = [v.get("reason") for v in vals]
    return fp


def finalize(fp: pd.DataFrame) -> pd.DataFrame:
    """After the quarantine: `capex_status` (null unless period_status is ok), known dates and `capex_yoy`."""
    fp = fp.copy()
    ok = fp.period_status == "ok"
    resolved = fp.capex_first_reported.notna()
    fp["capex_status"] = np.where(~ok, None, np.where(resolved, "resolved", "unresolvable"))
    fp["capex_reason"] = [r if o else None for r, o in zip(fp.capex_reason, ok)]
    fp["known_date_capex"] = [d if v else None for d, v in zip(fp.capex_first_filed_date, resolved)]
    fp["capex_yoy"] = np.nan
    fp["known_date_capex_yoy"] = None
    okr = fp[ok & resolved]
    idx = {(r.fiscal_year, r.fiscal_quarter, r.period_type): i for i, r in zip(okr.index, okr.itertuples())}
    for i, r in zip(okr.index, okr.itertuples()):
        j = idx.get((r.fiscal_year - 1, r.fiscal_quarter, r.period_type))
        if j is None:
            continue
        p = fp.loc[j]
        if p.capex_concept != r.capex_concept or p.capex_concept_suspect or r.capex_concept_suspect or not p.capex_first_reported:
            continue
        fp.at[i, "capex_yoy"] = r.capex_first_reported / p.capex_first_reported - 1
        fp.at[i, "known_date_capex_yoy"] = max(r.known_date_capex, p.known_date_capex)
    return fp
