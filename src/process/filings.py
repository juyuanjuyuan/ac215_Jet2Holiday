"""A3 / A4: filings.parquet and dim_company.parquet from the raw object metadata, the cleaning facts, the stored filing-index pages,
the universe lists (data/universe/universe.csv for the 50, data/universe/d25/added.csv for the 300 of ADR-0020), the submissions
snapshots and the audit run of the raw state (auditrun.py).

Keys are CIKs everywhere. `ticker_2015` is a label copied from the universe, never a join key.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from . import auditrun, fiscal, t0
from .common import CACHE, D25_CSV, EIGHT_K_TYPES, UNIVERSE_CSV, form_of, sha256_bytes, sha256_file
from .gates import Gates, by_cik
from .mdna import NO_MDNA_METHODS

CONFIG = Path(__file__).parent / "config"


def load_scope() -> dict:
    return yaml.safe_load((CONFIG / "scope.yaml").read_text())


def load_universe() -> dict[str, dict]:
    """{cik: row}: the 50 (universe.csv included rows, `universe_source` top50_2015) and the 300 (d25/added.csv, `universe_source` d25).
    Rows of the 300 carry the universe.csv column names this module reads, with NA where added.csv has no such fact; FF12 and the
    inclusion probability exist for the 300 only."""
    with open(UNIVERSE_CSV, newline="") as f:
        uni = {r["cik"]: {**r, "universe_source": "top50_2015", "order": int(r["rank"]), "ff12": None, "inclusion_prob": None}
               for r in csv.DictReader(f) if r["included"] == "true"}
    with open(D25_CSV, newline="") as f:
        for i, r in enumerate(csv.DictReader(f)):
            if r["cik"] in uni:
                raise SystemExit(f"STOP: {r['cik']} is in both universe.csv and d25/added.csv")
            uni[r["cik"]] = {"cik": r["cik"], "ticker_2015": r["ticker_2015"], "rank": "NA", "sec_name": r["name"], "market_cap_usd": "NA",
                             "state_of_incorporation": "NA", "sic": "NA", "sicDescription": "NA", "fiscalYearEnd": None,
                             "delisted_from_nasdaq": "NA", "delisted_from_nasdaq_date": "NA", "stopped_sec_reporting": "NA",
                             "stopped_sec_reporting_date": "NA", "universe_source": "d25", "order": 1000 + i, "ff12": r["ff12"],
                             "inclusion_prob": float(r["inclusion_prob"])}
    return uni


def _na(v: str | None) -> str | None:
    return None if v in (None, "", "NA") else v


def _bool(v: str | None) -> bool | None:
    return None if _na(v) is None else v == "true"


def universe_facts() -> dict:
    """The universe as universe.csv states it (recorded verbatim in manifest.json, never altered)."""
    with open(UNIVERSE_CSV, newline="") as f:
        rows = list(csv.DictReader(f))
    inc = [r for r in rows if r["included"] == "true"]
    first = [r["first_10k_10q_since_2016"] for r in inc if r["first_10k_10q_since_2016"] not in ("NA", "")]
    return {
        "file": "data/universe/universe.csv",
        "rows_examined": len(rows),
        "included": len(inc),
        "selection_date_primary_snapshot": "2015-12-09",
        "selection_date_stated_target": "2015-12-31",
        "ranking_universe": "50 largest Nasdaq-listed US companies by market cap (all Nasdaq-listed, not only Nasdaq-100 members)",
        "window_start": "2016-01-01",
        "earliest_first_10k_10q": min(first),
        "includes_nasdaq100_only": False,
        "readme": "data/universe/README.md",
        "d25": {"file": "data/universe/d25/added.csv", "companies": sum(1 for _ in open(D25_CSV)) - 1, "sha256": sha256_file(D25_CSV),
                "rule": "data/universe/d25/README.md", "decision": "ADR-0020"},
    }


def mark_nothing_to_extract(df: pd.DataFrame) -> None:
    """In place: filings kept for the audit's counts but with nothing to extract go out of scope (2026-11-04): an 8-K release made
    only of images (n_chars 0), and a 10-K whose MD&A is in an exhibit raw/ does not store or whose stored document is too short to
    hold one (mdna.NO_MDNA_METHODS). A filing already out of scope keeps its note."""
    for i, n, m, s in zip(df.index, df.n_chars, df.mdna_method, df.in_scope):
        note = ("release has no text (images only)" if n == 0
                else f"no MD&A in the stored document ({m})" if m in NO_MDNA_METHODS else None)
        if note and s:
            df.at[i, "in_scope"], df.at[i, "scope_note"] = False, note


def submissions_main(cik: str) -> dict | None:
    d = CACHE / "raw" / "edgar-index" / "submissions" / cik
    if not d.exists():
        return None
    cands = sorted(d.glob(f"*/CIK{cik}.json"))
    return json.loads(cands[-1].read_text()) if cands else None


def _date(s: str | None) -> dt.date | None:
    return dt.date.fromisoformat(s) if s else None


def build(run_clean_rows: list[dict], inventory: list[dict], gates: Gates, log=print) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    uni_all = load_universe()
    scope = load_scope()
    inv_by_obj = {r["name"]: r for r in inventory}
    raw_ciks = {r["name"].split("/")[2] for r in inventory if r["name"].startswith("raw/edgar/")}
    not_in_universe = sorted(raw_ciks - set(uni_all))
    gates.record("A4.every_raw_cik_in_universe", not not_in_universe, "every CIK under raw/edgar/ is in universe.csv or d25/added.csv",
                 f"{len(not_in_universe)} not listed", detail="; ".join(not_in_universe[:10]),
                 held={c: "not in universe.csv or d25/added.csv" for c in not_in_universe})
    uni = {cik: u for cik, u in uni_all.items() if cik in raw_ciks}  # companies of the universe that this raw state holds
    without_raw = sorted(set(uni_all) - raw_ciks)

    audit_t0, audit_cik = {}, {}
    with open(auditrun.current().files["t0_acceptance"], newline="") as f:
        for r in csv.DictReader(f):
            audit_t0[r["accession"]] = (r["acceptance_et"], r["t0_date"])
            audit_cik[r["accession"]] = r["cik"]

    fye = {}
    sub_main = {}
    for cik, u in uni.items():
        sm = submissions_main(cik)
        sub_main[cik] = sm
        mmdd = (sm or {}).get("fiscalYearEnd") or u.get("fiscalYearEnd")
        fye[cik] = mmdd

    rows = []
    for c in run_clean_rows:
        r = inv_by_obj[c["object"]]
        md = r["metadata"]
        cik = md["cik"]
        form = form_of(md)
        is_8k = md["source_type"] in EIGHT_K_TYPES
        hdr = c.get("hdr_acceptance_datetime")
        index_obj, html = None, None
        if not is_8k:
            index_obj = t0.filing_index_object(cik, md["accession"])
            rec, path = inv_by_obj.get(index_obj), CACHE / index_obj
            if rec is not None and path.exists():
                b = path.read_bytes()
                html = b.decode("utf-8", "replace") if sha256_bytes(b) == rec["sha256"] else None
        acc_et, rule = t0.acceptance(is_8k, hdr, html)
        t0_date = acc_et.date() if acc_et else None
        row = {
            "cik": cik, "accession": md["accession"], "ticker_2015": md.get("ticker"), "form": form,
            "source_type": md["source_type"], "filing_date": _date(md["filing_date"]), "report_date": _date(md.get("report_date")),
            "items_raw": md.get("items") or None,
            "published_at_raw": md["published_at"], "acceptance_et": acc_et, "t0_date": t0_date, "t0_rule": rule,
            "t0_source_object": r["name"] if is_8k else index_obj, "t0_basis": "audit_t0_acceptance",
            "t0_ne_filing_date": t0_date != _date(md["filing_date"]),
            "hdr_acceptance_date": t0.header_acceptance_date(hdr) if hdr else None,
            "raw_object": r["name"], "raw_size": r["size"], "raw_generation": r["generation"], "raw_sha256": r["sha256"],
        }
        for k in ("has_sgml_shell", "script_stripped", "n_cdn_scripts", "n_residual_cdn_scripts", "cleaned_sha256", "text_sha256",
                  "n_blocks", "n_table_blocks", "n_chars", "text_path", "mdna_method", "mdna_char_start", "mdna_char_end",
                  "mdna_char_len", "mdna_flag", "cover_reduced_disclosure", "mdna_note", "source_used", "source_doc_types",
                  "n_docs_total", "n_docs_used", "dropped_types"):
            row[k] = c.get(k)
        rows.append(row)
    df = pd.DataFrame(rows).sort_values(["cik", "filing_date", "accession"]).reset_index(drop=True)

    # ---- A3 assertions (ADR-0019): every filing has an acceptance time, and it equals the audit run's ------------------------------
    # A failure holds the company of the filing (ADR-0017 D2).
    no_t0 = df[df.t0_date.isna()]
    gates.record("A3.every_filing_has_acceptance_time", len(no_t0) == 0, f"{len(df)} of {len(df)}", f"{len(df) - len(no_t0)} of {len(df)}",
                 detail="; ".join(no_t0.accession.head(10)), held=by_cik(zip(no_t0.cik, "no acceptance time " + no_t0.accession)))
    ours = {a: (str(e) if e is not None and not pd.isna(e) else None, str(t) if t is not None else None)
            for a, e, t in zip(df.accession, df.acceptance_et, df.t0_date)}
    not_in_audit = sorted(set(ours) - set(audit_t0))
    audit_only = sorted(set(audit_t0) - set(ours))
    differ = sorted(a for a in ours if a in audit_t0 and ours[a] != audit_t0[a])
    our_cik = dict(zip(df.accession, df.cik))
    gates.record("A3.acceptance_time_equals_audit", not (not_in_audit or audit_only or differ), f"{len(audit_t0)} of {len(audit_t0)}",
                 f"{len(ours) - len(not_in_audit) - len(differ)} of {len(ours)}; {len(not_in_audit)} not in the audit table, "
                 f"{len(audit_only)} audit rows without a filing", detail="; ".join((differ + not_in_audit + audit_only)[:10]),
                 held=by_cik([(our_cik[a], f"differs {a}") for a in differ] + [(our_cik[a], f"not in the audit table {a}") for a in not_in_audit]
                             + [(audit_cik[a], f"audit row without a filing {a}") for a in audit_only]))

    # ---- fiscal year / quarter --------------------------------------------------------------------------
    fye_m = {cik: (fiscal.fye_month(m) if m else None) for cik, m in fye.items()}
    fy, fq, fy_end, pend, pbasis = [], [], [], [], []
    per = df[~df.source_type.isin(EIGHT_K_TYPES)]
    per_by_cik = {cik: g.sort_values("filing_date") for cik, g in per.groupby("cik")}
    for r in df.itertuples():
        m = fye_m.get(r.cik)
        if r.source_type not in EIGHT_K_TYPES:
            fp = fiscal.fiscal_period(r.report_date, m) if (m and r.report_date) else None
            pe, basis = r.report_date, "report_date"
        else:
            ev = r.report_date or r.filing_date
            cands = per_by_cik.get(r.cik)
            pe, basis, fp = None, "fye_rule", None
            if cands is not None:
                lo = r.filing_date - dt.timedelta(days=3)
                for c in cands.itertuples():  # sorted by filing_date: first periodic filing that reports this release's quarter
                    if c.report_date is not None and c.report_date < ev and c.filing_date >= lo and (ev - c.report_date).days <= 110:
                        pe, basis = c.report_date, "periodic_match"
                        break
            if pe is None and m:
                pe = fiscal.last_quarter_end_before(ev, m)
            fp = fiscal.fiscal_period(pe, m) if (m and pe) else None
        fy.append(fp["fiscal_year"] if fp else None)
        fq.append(fp["fiscal_quarter"] if fp else None)
        fy_end.append(fp["fy_end"] if fp else None)
        pend.append(pe)
        pbasis.append(basis if fp else f"{basis}:ambiguous")
    df["fiscal_year"], df["fiscal_quarter"], df["fy_end"] = pd.array(fy, dtype="Int64"), pd.array(fq, dtype="Int64"), fy_end
    df["period_end"], df["period_basis"] = pend, pbasis

    # ---- scope ------------------------------------------------------------------------------------------
    vu = {cik: _date(d) for cik, d in scope["valid_until"].items()}
    df["in_scope"] = [(r.cik not in vu) or (r.t0_date is not None and r.t0_date <= vu[r.cik]) for r in df.itertuples()]
    df["scope_note"] = [None if s else f"after valid_until {vu[c]} (Altaba, not the operating company)" for s, c in zip(df.in_scope, df.cik)]
    mark_nothing_to_extract(df)

    cols = ["cik", "accession", "ticker_2015", "form", "source_type", "filing_date", "report_date", "items_raw", "published_at_raw",
            "acceptance_et", "t0_date", "t0_rule", "t0_source_object", "t0_basis", "t0_ne_filing_date", "hdr_acceptance_date", "fiscal_year", "fiscal_quarter", "fy_end",
            "period_end", "period_basis", "in_scope", "scope_note", "raw_object", "raw_size", "raw_generation", "raw_sha256",
            "has_sgml_shell", "script_stripped", "n_cdn_scripts", "n_residual_cdn_scripts", "cleaned_sha256", "text_sha256", "text_path",
            "n_blocks", "n_table_blocks", "n_chars", "mdna_method", "mdna_char_start", "mdna_char_end", "mdna_char_len", "mdna_flag",
            "cover_reduced_disclosure", "mdna_note", "source_used", "source_doc_types", "n_docs_total", "n_docs_used", "dropped_types"]
    df = df[cols]

    # ---- dim_company ------------------------------------------------------------------------------------
    dim = []
    for cik, u in sorted(uni.items(), key=lambda kv: kv[1]["order"]):
        sm = sub_main.get(cik) or {}
        g = df[df.cik == cik]
        sic = (sm.get("sic") or "").strip() or _na(u["sic"])
        fyem = fye.get(cik)
        dim.append({
            "cik": cik, "ticker_2015": u["ticker_2015"], "universe_source": u["universe_source"],
            "universe_rank": int(u["rank"]) if _na(u["rank"]) else None, "ff12": u["ff12"], "inclusion_prob": u["inclusion_prob"],
            "name_sec_now": sm.get("name"), "name_universe": u["sec_name"],
            "market_cap_usd_snapshot": float(u["market_cap_usd"]) if _na(u["market_cap_usd"]) else None,
            "state_of_incorporation": _na(u["state_of_incorporation"]),
            "sic": sic, "sic_description": (sm.get("sicDescription") or "").strip() or _na(u["sicDescription"]),
            "sic2": sic[:2] if sic else None,
            "fiscal_year_end": fyem, "fye_month": fye_m.get(cik),
            "former_names": json.dumps(sm.get("formerNames", []), sort_keys=True),
            "exchanges": json.dumps(sm.get("exchanges", [])), "tickers_now": json.dumps(sm.get("tickers", [])),
            "entity_type": sm.get("entityType"), "filer_category": sm.get("category"),
            "delisted_from_nasdaq": _bool(u["delisted_from_nasdaq"]),
            "delisted_from_nasdaq_date": _date(_na(u["delisted_from_nasdaq_date"])),
            "stopped_sec_reporting": _bool(u["stopped_sec_reporting"]),
            "stopped_sec_reporting_date": _date(_na(u["stopped_sec_reporting_date"])),
            "valid_until": vu.get(cik),
            "earnings_8k_available": bool(scope["earnings_8k_available"].get(cik, True)),
            "gm_resolvable": None, "gm_unresolvable_overall": None,
            "n_10k": int((g.form == "10-K").sum()), "n_10q": int((g.form == "10-Q").sum()), "n_8k": int((g.form == "8-K").sum()),
            "first_filing_date": g.filing_date.min(), "last_filing_date": g.filing_date.max(),
            "n_out_of_scope": int((~g.in_scope).sum()),
        })
    dim = pd.DataFrame(dim)
    evidence = {
        "universe_companies": {"listed": len(uni_all), "in_this_raw_state": len(uni), "without_raw_objects": len(without_raw),
                               "by_source_in_raw": dict(Counter(u["universe_source"] for u in uni.values()))},
        "audit_run": auditrun.current().run_id,
        "t0_rule_counts": dict(Counter(df.t0_rule)),
        "t0_ne_filing_date": int(df.t0_ne_filing_date.sum()),
        "t0_minus_filing_date_days": dict(sorted(Counter((t - f).days for t, f in zip(df.t0_date, df.filing_date) if t is not None).items())),
        "source_used": dict(Counter(df.source_used.dropna())),
        "period_basis": dict(Counter(df.period_basis)),
        "n_out_of_scope": int((~df.in_scope).sum()),
    }
    return df, dim, evidence
