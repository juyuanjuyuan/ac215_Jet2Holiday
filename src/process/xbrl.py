"""Stage C: XBRL companyfacts -> fin_periods (one row per company period) with point-in-time bookkeeping.

Point-in-time rule: every number carries the date it first became public (`first_filed_date`, the SEC filing date
of the earliest filing that reported it). Downstream features may only use rows/fields whose known date is
<= the statement's t0_date: see `as_of` at the bottom of this module. The *latest* value of a fact (restatements)
is kept for diagnostics only and is never returned by `as_of`.

C1  concept resolution by ACCESSION, not by a fixed concept name
    revenue : first concept with a value in that accession among REVENUE_CONCEPTS (31 companies change concept
              around 2018, which is expected)
    gross profit : `GrossProfit`; else revenue minus a total cost concept (COST_TOTAL) from the same accession;
              else unresolvable with a reason code. No imputation, no company-extension concepts.
C2  periods are built from the facts' own start/end dates, never from companyfacts `fy`/`fp`
    Q (single quarter, 84-98 days), H1_YTD (176-191), M9_YTD (266-283), FY (363-372).
    Q1-Q3 use the reported single-quarter facts, Q4 = FY - 9M YTD (derived = true).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re

import numpy as np
import pandas as pd

from . import fiscal, revenue_rules
from .common import CACHE

REVENUE_CONCEPTS = [
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "SalesRevenueGoodsNet",
    "SalesRevenueServicesNet",
]
GP_CONCEPT = "GrossProfit"
COST_TOTAL = ["CostOfRevenue", "CostOfGoodsAndServicesSold"]
_PARTIAL_COST = re.compile(r"^Cost(?:Of)?(?:Goods|Services|Revenue|Sales|Product)", re.I)
WANTED = set(REVENUE_CONCEPTS) | {GP_CONCEPT} | set(COST_TOTAL)

DUR_CLASSES = [("Q", 84, 98), ("H1_YTD", 176, 191), ("M9_YTD", 266, 283), ("FY", 363, 372)]
RESTATE_TOL = 0.005
SUSPECT_RATIO = 1.5  # another revenue concept in the same accession is > 1.5x the one the priority rule chose
WINDOW_START = dt.date(2016, 1, 1)


def classify_duration(start: dt.date, end: dt.date) -> str | None:
    d = (end - start).days + 1
    for name, lo, hi in DUR_CLASSES:
        if lo <= d <= hi:
            return name
    return None


_CF_LAST: dict[str, dict] = {}  # the last company read: stage C reads it twice in a row (revenue rows, then capex.attach)


def load_companyfacts(cik: str) -> dict:
    """The newest cached companyfacts snapshot of `cik` (read-only; the last one read is kept, so stage C parses each file once)."""
    if cik in _CF_LAST:
        return _CF_LAST[cik]
    d = CACHE / "raw" / "edgar-xbrl" / "companyfacts" / cik
    files = sorted(d.glob("*.json"))
    if not files:
        raise FileNotFoundError(f"no companyfacts for {cik}")
    data = json.loads(files[-1].read_text())
    _CF_LAST.clear()
    _CF_LAST[cik] = data
    return data


def facts_frame(cf: dict) -> pd.DataFrame:
    """All USD duration facts of the concepts we need plus any partial-cost concepts (for reason codes)."""
    rows = []
    for ns, concepts in cf.get("facts", {}).items():
        if ns != "us-gaap":
            continue
        for concept, body in concepts.items():
            partial = bool(_PARTIAL_COST.match(concept)) and concept not in COST_TOTAL
            if concept not in WANTED and not partial:
                continue
            for u in body.get("units", {}).get("USD", []):
                if "start" not in u:
                    continue
                rows.append((concept, u["start"], u["end"], u["val"], u["accn"], u["filed"], u.get("form")))
    df = pd.DataFrame(rows, columns=["concept", "start", "end", "val", "accn", "filed", "form"])
    if df.empty:
        return df
    df["start"] = pd.to_datetime(df["start"]).dt.date
    df["end"] = pd.to_datetime(df["end"]).dt.date
    df["filed"] = pd.to_datetime(df["filed"]).dt.date
    return df


def merge_equivalent_periods(df: pd.DataFrame, start_tol: int = 7, end_tol: int = 3) -> pd.DataFrame:
    """The same reporting period is tagged with start/end dates a few days apart in different filings (MSFT Q1 FY17 is
    2016-07-01 in the original 10-Q and 2016-07-02 in a recast comparative; 52/53-week filers differ by up to a week).
    Facts of the same duration class whose end is within `end_tol` and start within `start_tol` days of an earlier-filed
    fact are one period: they take the (start, end) of the earliest-filed fact, so that "first reported" and "latest"
    are taken over the same period instead of splitting it into two ambiguous ones."""
    if df.empty:
        return df
    df = df.sort_values(["ptype", "filed", "accn", "end", "start"], kind="mergesort").copy()  # filing order: earliest first
    clusters: dict[str, list[tuple[dt.date, dt.date]]] = {}
    starts, ends = [], []
    for pt, s, e in zip(df.ptype, df.start, df.end):
        cl = clusters.setdefault(pt, [])
        hit = next(((cs, ce) for cs, ce in cl if abs((e - ce).days) <= end_tol and abs((s - cs).days) <= start_tol), None)
        if hit is None:
            hit = (s, e)
            cl.append(hit)
        starts.append(hit[0])
        ends.append(hit[1])
    df["start"], df["end"] = starts, ends
    return df


def _rev_concept_by_accession(df: pd.DataFrame) -> dict[str, str]:
    present = df[df.concept.isin(REVENUE_CONCEPTS)].groupby("accn").concept.agg(set)
    out = {}
    for accn, cs in present.items():
        for c in REVENUE_CONCEPTS:
            if c in cs:
                out[accn] = c
                break
    return out


def _pick(g: pd.DataFrame) -> tuple:
    """Earliest-filed then latest-filed record of a group of facts for one period (ties by accession)."""
    g = g.sort_values(["filed", "accn"], kind="mergesort")
    return g.iloc[0], g.iloc[-1], len(g)


def prepare_facts(cik: str) -> pd.DataFrame:
    """Duration facts of one company with a duration class, equivalent periods merged (empty frame when the company has none)."""
    df = facts_frame(load_companyfacts(cik))
    if df.empty:
        return df
    df["ptype"] = [classify_duration(s, e) for s, e in zip(df.start, df.end)]
    df = df[df.ptype.notna()].copy()
    return merge_equivalent_periods(df)


def build_company(cik: str, fye_m: int | None, ticker: str | None = None,
                  revenue_rule: revenue_rules.RevenueRule | None = None) -> tuple[pd.DataFrame, dict]:
    """Rows of fin_periods for one company plus diagnostics (per-accession revenue concept, gm reason inputs).
    `revenue_rule` selects the revenue concept; None = the production rule (revenue_rules.PRODUCTION), which is what stage C always uses."""
    df = prepare_facts(cik)
    if df.empty:
        return pd.DataFrame(), {"rev_concept_by_accn": {}}

    rev, rev_concept = revenue_rules.select_revenue(df, revenue_rule or revenue_rules.PRODUCTION, cik, REVENUE_CONCEPTS)
    rev_all = df[df.concept.isin(REVENUE_CONCEPTS)]
    alt_max = rev_all.groupby(["accn", "start", "end"]).val.max().to_dict()  # diagnostics only, never used for the value
    gp = df[df.concept == GP_CONCEPT]
    cost = df[df.concept.isin(COST_TOTAL)]
    partial_concepts = sorted(set(df.concept) - WANTED)

    # ---- per (accession, period) gross profit ---------------------------------------------------------------
    def keyed(frame: pd.DataFrame) -> dict[tuple, float]:
        out = {}
        for r in frame.sort_values("concept").itertuples():  # deterministic if a concept repeats
            out.setdefault((r.accn, r.start, r.end, r.concept), r.val)
        return out

    gp_k = keyed(gp)
    cost_k = keyed(cost)
    rev_k = {}
    for r in rev.itertuples():
        rev_k.setdefault((r.accn, r.start, r.end), r.val)
    filed_of = {}
    for r in df.itertuples():
        filed_of.setdefault(r.accn, r.filed)

    def gm_in_accession(accn, s, e):
        rv = rev_k.get((accn, s, e))
        if rv is None or rv == 0:
            return None
        g = gp_k.get((accn, s, e, GP_CONCEPT))
        if g is not None:
            return g, "GrossProfit", GP_CONCEPT, rv
        for c in COST_TOTAL:
            cv = cost_k.get((accn, s, e, c))
            if cv is not None:
                return rv - cv, "Revenue-Cost", c, rv
        return None

    # ---- period rows (reported periods) -----------------------------------------------------------------------
    rows = []
    for (s, e, pt), g in rev.groupby(["start", "end", "ptype"]):
        first, last, n = _pick(g)
        row = {
            "cik": cik, "period_start": s, "period_end": e, "period_type": pt, "days": (e - s).days + 1, "derived": False,
            "revenue_concept": first.concept, "revenue_first_reported": float(first.val), "revenue_first_filed_date": first.filed,
            "revenue_first_accn": first.accn, "revenue_latest": float(last.val), "revenue_latest_filed_date": last.filed,
            "revenue_n_reports": n,
        }
        # first accession (by filing date) in which gross profit is resolvable for this period
        accs = sorted({(r.filed, r.accn) for r in g.itertuples()})
        gmres = None
        for filed, accn in accs:
            gmres = gm_in_accession(accn, s, e)
            if gmres:
                row.update({"gp_first_reported": float(gmres[0]), "gm_source": gmres[1], "gm_concept": gmres[2],
                            "gm_first_accn": accn, "gm_first_filed_date": filed, "gm_revenue_basis": float(gmres[3])})
                break
        # as presented: prior-year comparative in the same (first) filing
        cand = [(abs((e - dt.timedelta(days=365) - r2.end).days), r2.val) for r2 in rev[(rev.accn == first.accn) & (rev.ptype == pt)].itertuples()
                if r2.end != e and abs((e - dt.timedelta(days=365) - r2.end).days) <= 15]
        row["prior_year_value_in_same_filing"] = float(min(cand)[1]) if cand else np.nan
        # the priority rule can pick a partial concept (e.g. a contract-revenue subtotal) while another revenue
        # concept in the same accession is much larger; the value is kept as the rule dictates but flagged
        amax = alt_max.get((first.accn, s, e))
        row["revenue_alt_ratio"] = (float(amax) / float(first.val)) if (amax is not None and first.val) else np.nan
        row["revenue_concept_suspect"] = bool(row["revenue_alt_ratio"] > SUSPECT_RATIO) if not pd.isna(row["revenue_alt_ratio"]) else False
        rows.append(row)
    fp = pd.DataFrame(rows)
    if fp.empty:
        return fp, {"rev_concept_by_accn": rev_concept}

    # ---- fiscal labels --------------------------------------------------------------------------------------
    labels = [fiscal.fiscal_period(e, fye_m) if fye_m else None for e in fp.period_end]
    fp["fiscal_year"] = [l["fiscal_year"] if l else None for l in labels]
    fp["fiscal_quarter"] = [l["fiscal_quarter"] if l else None for l in labels]
    # the quarter a period closes: H1 -> 2, 9M -> 3, FY -> 4 (labels come from the end date)
    notes = []
    status = []
    for r, l in zip(fp.itertuples(), labels):
        want = {"Q": None, "H1_YTD": 2, "M9_YTD": 3, "FY": 4}[r.period_type]
        if l is None:
            status.append("ambiguous"); notes.append("period end is not aligned with the fiscal calendar (fiscal year end change / stub)")
        elif want is not None and l["fiscal_quarter"] != want:
            status.append("ambiguous"); notes.append(f"{r.period_type} ends in fiscal quarter {l['fiscal_quarter']}")
        else:
            status.append("ok"); notes.append(None)
    fp["period_status"], fp["period_note"] = status, notes
    dup = fp[fp.period_status == "ok"].groupby(["fiscal_year", "fiscal_quarter", "period_type"]).size()
    dup_keys = set(dup[dup > 1].index)
    for i, r in fp.iterrows():
        if r.period_status == "ok" and (r.fiscal_year, r.fiscal_quarter, r.period_type) in dup_keys:
            fp.at[i, "period_status"], fp.at[i, "period_note"] = "ambiguous", "two reported periods map to the same fiscal period"

    # ---- Q4 = FY - 9M YTD (derived) ------------------------------------------------------------------------
    ok = fp[fp.period_status == "ok"]
    fy_rows = {(r.fiscal_year): r for r in ok[ok.period_type == "FY"].itertuples()}
    m9_rows = {(r.fiscal_year): r for r in ok[ok.period_type == "M9_YTD"].itertuples()}
    derived = []
    for y, fyr in fy_rows.items():
        m9 = m9_rows.get(y)
        if m9 is None or abs((fyr.period_start - m9.period_start).days) > 7:
            continue
        s = m9.period_end + dt.timedelta(days=1)
        if classify_duration(s, fyr.period_end) != "Q":
            continue
        d = {
            "cik": cik, "period_start": s, "period_end": fyr.period_end, "period_type": "Q", "days": (fyr.period_end - s).days + 1,
            "derived": True, "revenue_concept": fyr.revenue_concept if fyr.revenue_concept == m9.revenue_concept else f"{fyr.revenue_concept}/{m9.revenue_concept}",
            "revenue_first_reported": fyr.revenue_first_reported - m9.revenue_first_reported,
            "revenue_first_filed_date": max(fyr.revenue_first_filed_date, m9.revenue_first_filed_date),
            "revenue_first_accn": fyr.revenue_first_accn if fyr.revenue_first_filed_date >= m9.revenue_first_filed_date else m9.revenue_first_accn,
            "revenue_latest": fyr.revenue_latest - m9.revenue_latest,
            "revenue_latest_filed_date": max(fyr.revenue_latest_filed_date, m9.revenue_latest_filed_date), "revenue_n_reports": 1,
            "fiscal_year": y, "fiscal_quarter": 4, "period_status": "ok", "period_note": "Q4 = FY - 9M YTD",
            "prior_year_value_in_same_filing": np.nan,
            "revenue_alt_ratio": max(fyr.revenue_alt_ratio, m9.revenue_alt_ratio) if not (pd.isna(fyr.revenue_alt_ratio) or pd.isna(m9.revenue_alt_ratio)) else np.nan,
            "revenue_concept_suspect": bool(fyr.revenue_concept_suspect or m9.revenue_concept_suspect),
        }
        gfy, gm9 = getattr(fyr, "gp_first_reported", np.nan), getattr(m9, "gp_first_reported", np.nan)
        if not (pd.isna(gfy) or pd.isna(gm9)):
            d.update({"gp_first_reported": gfy - gm9, "gm_source": fyr.gm_source if fyr.gm_source == m9.gm_source else f"{fyr.gm_source}/{m9.gm_source}",
                      "gm_concept": fyr.gm_concept, "gm_first_accn": fyr.gm_first_accn,
                      "gm_first_filed_date": max(fyr.gm_first_filed_date, m9.gm_first_filed_date),
                      "gm_revenue_basis": d["revenue_first_reported"]})
        derived.append(d)
    q4_direct_vs_derived = []
    if derived:
        dyears = {d["fiscal_year"] for d in derived}
        is_direct_q4 = (fp.period_type == "Q") & (fp.fiscal_quarter == 4) & fp.fiscal_year.isin(dyears) & (fp.period_status == "ok")
        dmap = {d["fiscal_year"]: d for d in derived}
        for r in fp[is_direct_q4].itertuples():  # cross-check, then drop: the published Q4 is FY - 9M, one row per period
            d = dmap[r.fiscal_year]
            if d["revenue_first_reported"]:
                q4_direct_vs_derived.append((str(r.period_end), r.revenue_first_reported, d["revenue_first_reported"]))
        fp = pd.concat([fp[~is_direct_q4], pd.DataFrame(derived)], ignore_index=True)

    for col in ("gp_first_reported", "gm_source", "gm_concept", "gm_first_accn", "gm_first_filed_date", "gm_revenue_basis"):
        if col not in fp.columns:
            fp[col] = np.nan if col in ("gp_first_reported", "gm_revenue_basis") else None
    fp["restated_flag"] = [
        (abs(l - f) / abs(f) > RESTATE_TOL) if f else False for f, l in zip(fp.revenue_first_reported, fp.revenue_latest)
    ]
    fp["gross_margin"] = [
        (g / b) if (isinstance(b, float) and b and not math.isnan(b) and not pd.isna(g)) else np.nan
        for g, b in zip(fp.gp_first_reported, fp.gm_revenue_basis)
    ]
    fp = fp.sort_values(["period_end", "period_type", "period_start"]).reset_index(drop=True)
    return fp, {
        "rev_concept_by_accn": rev_concept, "partial_cost_concepts": partial_concepts,
        "has_total_cost_or_gp": bool(len(gp) or len(cost)),
        "q4_direct_vs_derived": q4_direct_vs_derived,
        "filed_of": filed_of,
    }


SUM_CHECK_FAILED = "sum_check_failed"  # period_status of the Q / YTD rows of a fiscal year whose quarters disagree with its YTD
GM_OUT_OF_RANGE = "gross_margin_out_of_range"  # period_status of a period whose gross profit is above revenue, or revenue <= 0 (ADR-0046)


def sum_check_rows(ok: pd.DataFrame, tol: float) -> list[dict]:
    """Q1+Q2 vs H1_YTD and Q1+Q2+Q3 vs M9_YTD per fiscal year of one company's `ok` rows, on first-reported revenue (QC gate D7
    and `quarantine_sum_check_years` use this one definition)."""
    rows = []
    for fy, g in ok[ok.period_type != "FY"].groupby("fiscal_year"):
        dd = {(r.period_type, r.fiscal_quarter): r for r in g.itertuples()}
        for target, tq, parts in (("H1_YTD", 2, [1, 2]), ("M9_YTD", 3, [1, 2, 3])):
            t = dd.get((target, tq))
            if t is None or any(("Q", p) not in dd for p in parts):
                continue
            s = sum(dd[("Q", p)].revenue_first_reported for p in parts)
            rel = abs(s - t.revenue_first_reported) / abs(t.revenue_first_reported) if t.revenue_first_reported else np.nan
            restated = bool(t.restated_flag or any(dd[("Q", p)].restated_flag for p in parts))
            rows.append({"fiscal_year": int(fy), "check": f"{'+'.join('Q'+str(p) for p in parts)} vs {target}",
                         "sum_of_quarters": s, "ytd_first_reported": t.revenue_first_reported, "rel_diff": rel, "exceeds_tol": bool(rel > tol),
                         "any_component_restated": restated, "in_window": bool(t.revenue_first_filed_date >= WINDOW_START),
                         "suspect_concept": bool(t.revenue_concept_suspect or any(dd[("Q", p)].revenue_concept_suspect for p in parts))})
    return rows


def quarantine_sum_check_years(fp: pd.DataFrame, tol: float) -> pd.DataFrame:
    """2026-11-04: a fiscal year (first reported from 2016) whose unrestated quarters disagree with its YTD by more than `tol` gets
    period_status SUM_CHECK_FAILED on its Q (derived Q4 included), H1_YTD and M9_YTD rows, so `as_of` and the resolver skip them
    and no growth rate is built on them; its FY row stays. Before, gate D7 held the whole company (AVP, UTL, HIG, ZIOP, TBNK, AMRK,
    HTZ, ASH). Run before `add_derived_measures`."""
    bad: dict[int, list[str]] = {}
    for r in sum_check_rows(fp[fp.period_status == "ok"], tol):
        if r["exceeds_tol"] and r["in_window"] and not r["any_component_restated"]:
            bad.setdefault(r["fiscal_year"], []).append(f"{r['check']} differ by {r['rel_diff']:.1%}")
    if not bad:
        return fp
    fp = fp.copy()
    hit = (fp.period_status == "ok") & fp.period_type.isin(["Q", "H1_YTD", "M9_YTD"]) & fp.fiscal_year.isin(list(bad))
    fp.loc[hit, "period_note"] = [f"FY{int(y)}: " + "; ".join(bad[int(y)]) for y in fp.loc[hit, "fiscal_year"]]
    fp.loc[hit, "period_status"] = SUM_CHECK_FAILED
    return fp


def quarantine_gross_margin_periods(fp: pd.DataFrame) -> pd.DataFrame:
    """2026-11-22 (ADR-0046): a period first reported from 2016 whose gross margin is above 1 (gross profit above revenue), or below -1
    with revenue at or below 0, gets period_status GM_OUT_OF_RANGE, so `as_of`, the resolvers and the growth rates skip it. These are
    the rows gate D7 fails on; before, it held the whole company (FF, GNE, MGPI, PDLI, SRNE in proc_20261120_r1). A gross loss larger
    than revenue (gm < -1 on positive revenue) is a real number and stays `ok` (evidence, 2026-11-04). Run after
    `quarantine_sum_check_years`, before `add_derived_measures`."""
    ok = fp.period_status == "ok"
    in_window = pd.Series([d is not None and not pd.isna(d) and d >= WINDOW_START for d in fp.revenue_first_filed_date], index=fp.index)
    gm, rev = fp.gross_margin, fp.revenue_first_reported
    bad = ok & in_window & ((gm > 1) | ((gm < -1) & ~(rev > 0)))
    if not bad.any():
        return fp
    fp = fp.copy()
    fp.loc[bad, "period_note"] = [f"gross margin {g:.3f}: " + ("gross profit above revenue" if g > 1 else "revenue at or below 0")
                                  for g in fp.loc[bad, "gross_margin"]]
    fp.loc[bad, "period_status"] = GM_OUT_OF_RANGE
    return fp


def add_derived_measures(fp: pd.DataFrame) -> pd.DataFrame:
    """revenue_yoy / qoq, gross margin deltas and their known dates, all on first-reported values."""
    fp = fp.copy()
    cols = ["revenue_yoy", "revenue_qoq", "gm_yoy_delta", "gm_qoq_delta", "revenue_yoy_as_presented"]
    for c in cols:
        fp[c] = np.nan
    for c in ("known_date_revenue", "known_date_yoy", "known_date_qoq", "known_date_gm", "known_date_gm_yoy", "known_date_gm_qoq"):
        fp[c] = None
    fp["known_date_revenue"] = fp.revenue_first_filed_date
    fp["known_date_gm"] = [d if not pd.isna(g) else None for d, g in zip(fp.gm_first_filed_date, fp.gross_margin)]
    ok = fp[fp.period_status == "ok"]
    idx = {(r.fiscal_year, r.fiscal_quarter, r.period_type): i for i, r in zip(ok.index, ok.itertuples())}
    for i, r in zip(ok.index, ok.itertuples()):
        prev_year = idx.get((r.fiscal_year - 1, r.fiscal_quarter, r.period_type))
        if prev_year is not None:
            p = fp.loc[prev_year]
            if p.revenue_first_reported:
                fp.at[i, "revenue_yoy"] = r.revenue_first_reported / p.revenue_first_reported - 1
                fp.at[i, "known_date_yoy"] = max(r.revenue_first_filed_date, p.revenue_first_filed_date)
            if not pd.isna(r.gross_margin) and not pd.isna(p.gross_margin):
                fp.at[i, "gm_yoy_delta"] = r.gross_margin - p.gross_margin
                fp.at[i, "known_date_gm_yoy"] = max(r.known_date_gm, p.known_date_gm)
        if r.period_type == "Q":
            pq_key = (r.fiscal_year, r.fiscal_quarter - 1, "Q") if r.fiscal_quarter > 1 else (r.fiscal_year - 1, 4, "Q")
            prev_q = idx.get(pq_key)
            if prev_q is not None:
                p = fp.loc[prev_q]
                if p.revenue_first_reported:
                    fp.at[i, "revenue_qoq"] = r.revenue_first_reported / p.revenue_first_reported - 1
                    fp.at[i, "known_date_qoq"] = max(r.revenue_first_filed_date, p.revenue_first_filed_date)
                if not pd.isna(r.gross_margin) and not pd.isna(p.gross_margin):
                    fp.at[i, "gm_qoq_delta"] = r.gross_margin - p.gross_margin
                    fp.at[i, "known_date_gm_qoq"] = max(r.known_date_gm, p.known_date_gm)
        pri = r.prior_year_value_in_same_filing
        if not pd.isna(pri) and pri:
            fp.at[i, "revenue_yoy_as_presented"] = r.revenue_first_reported / pri - 1
    return fp


def classify_gm(fp: pd.DataFrame, diag: dict) -> pd.DataFrame:
    """gm_status per fiscal period + reason code for the unresolvable ones (never imputed).

    reason codes: no_cost_concept | partial_cost_only | concept_discontinued_after_YYYY (task list), plus
    gap_within_resolvable_range for a period between two resolvable ones (reported, not in the task list).
    "before the concept existed" and "never existed" are both no_cost_concept / partial_cost_only: the company had
    no total cost concept in that accession.
    """
    fp = fp.copy()
    resolved = fp.gross_margin.notna()
    first_ok = fp.loc[resolved, "gm_first_filed_date"].min() if resolved.any() else None
    last_ok = fp.loc[resolved, "gm_first_filed_date"].max() if resolved.any() else None
    partial = bool(diag.get("partial_cost_concepts"))
    status, reason = [], []
    for r in fp.itertuples():
        if r.period_status != "ok":
            status.append(None); reason.append(None); continue
        if not pd.isna(r.gross_margin):
            status.append("resolved"); reason.append(None); continue
        status.append("unresolvable")
        if last_ok is None or r.revenue_first_filed_date < first_ok:
            reason.append("partial_cost_only" if partial else "no_cost_concept")
        elif r.revenue_first_filed_date > last_ok:
            reason.append(f"concept_discontinued_after_{last_ok.year}")
        else:
            reason.append("gap_within_resolvable_range")
    fp["gm_status"], fp["gm_reason"] = status, reason
    return fp


# ----------------------------------------------------------------------------------- point-in-time access

# columns that depend on information published after a period's first report: never returned by as_of
FUTURE_COLS = ["revenue_latest", "revenue_latest_filed_date", "revenue_n_reports", "restated_flag"]
FIELD_GROUPS = {
    "known_date_revenue": ["revenue_first_reported", "revenue_first_filed_date", "revenue_first_accn", "revenue_concept",
                           "prior_year_value_in_same_filing", "revenue_yoy_as_presented", "revenue_alt_ratio", "revenue_concept_suspect"],
    "known_date_yoy": ["revenue_yoy"],
    "known_date_qoq": ["revenue_qoq"],
    "known_date_gm": ["gp_first_reported", "gross_margin", "gm_source", "gm_concept", "gm_first_accn", "gm_first_filed_date"],
    "known_date_gm_yoy": ["gm_yoy_delta"],
    "known_date_gm_qoq": ["gm_qoq_delta"],
    # ADR-0044 (capex); absent in runs built before it, then skipped
    "known_date_capex": ["capex_first_reported", "capex_concept", "capex_first_accn", "capex_first_filed_date", "capex_source"],
    "known_date_capex_yoy": ["capex_yoy"],
}
CAPEX_SUSPECT_BLANKED = FIELD_GROUPS["known_date_capex"] + FIELD_GROUPS["known_date_capex_yoy"] + ["known_date_capex", "known_date_capex_yoy"]


def as_of(fin: pd.DataFrame, cik: str, t0_date: dt.date, period_types: tuple = ("Q",)) -> pd.DataFrame:
    """Rows of `fin` for `cik` that were public on t0_date (known date <= t0_date), as a copy.

    Rows whose revenue concept is suspect (the priority rule chose a partial concept) are never returned. The capex fields of a
    row whose capex concept is suspect (ADR-0044) are blanked; the row itself stays, since rows are keyed by revenue.
    A row is returned only if its revenue was first reported on or before t0_date. Every derived field is blanked
    when its own known date is later than t0_date. Columns that use later information (`revenue_latest`,
    `restated_flag`, ...) are removed. The result can therefore never contain a number a reader on t0_date could not
    have seen.
    """
    g = fin[(fin.cik == cik) & (fin.period_type.isin(period_types)) & (fin.period_status == "ok") & (~fin.revenue_concept_suspect.astype(bool))]
    known = np.array([d is not None and not pd.isna(d) and d <= t0_date for d in g.known_date_revenue], dtype=bool)
    g = g.loc[known].copy()  # (a boolean ndarray: an empty python list would select zero columns)
    g = g.drop(columns=[c for c in FUTURE_COLS if c in g.columns])
    for kd, cols in FIELD_GROUPS.items():
        if kd not in g.columns:  # a run built before the group existed (capex: ADR-0044)
            continue
        late = np.array([(d is None or pd.isna(d) or d > t0_date) for d in g[kd]], dtype=bool) if len(g) else np.array([], dtype=bool)
        for c in cols:
            if c in g.columns and late.any():
                g.loc[late, c] = np.nan if g[c].dtype.kind in "fi" else None
        if late.any():
            g.loc[late, kd] = None
    if "capex_concept_suspect" in g.columns and len(g):
        sus = g.capex_concept_suspect.astype(bool).to_numpy()
        for c in CAPEX_SUSPECT_BLANKED:
            if c in g.columns and sus.any():
                g.loc[sus, c] = np.nan if g[c].dtype.kind in "fi" else None
    return g.sort_values("period_end").reset_index(drop=True)
