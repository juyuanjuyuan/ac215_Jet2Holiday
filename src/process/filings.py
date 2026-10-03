"""A3 / A4: filings.parquet and dim_company.parquet from the raw object metadata, the cleaning facts,
data/universe/universe.csv and the submissions snapshots.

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

from . import fiscal, t0
from .common import AUDIT_FILES, CACHE, UNIVERSE_CSV
from .gates import Gates

CONFIG = Path(__file__).parent / "config"


def load_scope() -> dict:
    return yaml.safe_load((CONFIG / "scope.yaml").read_text())


def load_universe() -> dict[str, dict]:
    with open(UNIVERSE_CSV, newline="") as f:
        return {r["cik"]: r for r in csv.DictReader(f) if r["included"] == "true"}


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
    }


def submissions_main(cik: str) -> dict | None:
    d = CACHE / "raw" / "edgar-index" / "submissions" / cik
    if not d.exists():
        return None
    cands = sorted(d.glob(f"*/CIK{cik}.json"))
    return json.loads(cands[-1].read_text()) if cands else None


def _date(s: str | None) -> dt.date | None:
    return dt.date.fromisoformat(s) if s else None


def build(run_clean_rows: list[dict], inventory: list[dict], gates: Gates, log=print) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    uni = load_universe()
    scope = load_scope()
    overrides = t0.load_overrides()
    inv_by_obj = {r["name"]: r for r in inventory}
    acc_to_cik = {r["metadata"]["accession"]: r["metadata"]["cik"] for r in inventory if r["metadata"].get("accession")}

    ov_evidence = t0.check_overrides(UNIVERSE_CSV, AUDIT_FILES["classification"], acc_to_cik)
    audit_class = {}
    with open(AUDIT_FILES["classification"], newline="") as f:
        for r in csv.DictReader(f):
            audit_class[r["accession"]] = "et_labeled_z" if r["class"].startswith("(b)") else "utc"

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
        form = md.get("form") or md["source_type"].replace("-2.02", "")
        published_raw = md["published_at"]
        t0_date, rule = t0.compute_t0(published_raw, cik, overrides)
        hdr = c.get("hdr_acceptance_datetime")
        row = {
            "cik": cik, "accession": md["accession"], "ticker_2015": md.get("ticker"), "form": form,
            "source_type": md["source_type"], "filing_date": _date(md["filing_date"]), "report_date": _date(md.get("report_date")),
            "items_raw": md.get("items") or None,
            "published_at_raw": published_raw, "t0_date": t0_date, "t0_rule": rule,
            "t0_basis": "sgml_header_acceptance_datetime" if hdr else "audit_edgar_index_referee",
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

    # ---- A3 assertions ---------------------------------------------------------------------------------
    k8 = df[df.source_type == "8-K-2.02"]
    mism = k8[k8.t0_date != k8.hdr_acceptance_date]
    gates.record("A3.8k_t0_equals_sgml_header_date", len(mism) == 0 and len(k8) > 0, f"{len(k8)} of {len(k8)}", f"{len(k8)-len(mism)} of {len(k8)}",
                 detail=("; ".join(mism.accession.head(10)) if len(mism) else ""))
    bad = df[df.apply(lambda r: audit_class.get(r.accession) != r.t0_rule, axis=1)]
    gates.record("A3.class_matches_audit_c2", len(bad) == 0 and len(df) == len(audit_class), f"{len(audit_class)} of {len(audit_class)}",
                 f"{len(df)-len(bad)} of {len(df)}", detail=("; ".join(bad.accession.head(10)) if len(bad) else ""))
    gates.record("A3.override_ciks_consistent", True, "universe.csv == yaml == audit class (b)", ov_evidence, kind="evidence")

    # ---- fiscal year / quarter --------------------------------------------------------------------------
    fye_m = {cik: (fiscal.fye_month(m) if m else None) for cik, m in fye.items()}
    fy, fq, fy_end, pend, pbasis = [], [], [], [], []
    per = df[df.source_type != "8-K-2.02"]
    per_by_cik = {cik: g.sort_values("filing_date") for cik, g in per.groupby("cik")}
    for r in df.itertuples():
        m = fye_m.get(r.cik)
        if r.source_type != "8-K-2.02":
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
    df["in_scope"] = [(r.cik not in vu) or (r.t0_date <= vu[r.cik]) for r in df.itertuples()]
    df["scope_note"] = [None if s else f"after valid_until {vu[c]} (Altaba, not the operating company)" for s, c in zip(df.in_scope, df.cik)]

    cols = ["cik", "accession", "ticker_2015", "form", "source_type", "filing_date", "report_date", "items_raw", "published_at_raw",
            "t0_date", "t0_rule", "t0_basis", "t0_ne_filing_date", "hdr_acceptance_date", "fiscal_year", "fiscal_quarter", "fy_end",
            "period_end", "period_basis", "in_scope", "scope_note", "raw_object", "raw_size", "raw_generation", "raw_sha256",
            "has_sgml_shell", "script_stripped", "n_cdn_scripts", "n_residual_cdn_scripts", "cleaned_sha256", "text_sha256", "text_path",
            "n_blocks", "n_table_blocks", "n_chars", "mdna_method", "mdna_char_start", "mdna_char_end", "mdna_char_len", "mdna_flag",
            "cover_reduced_disclosure", "mdna_note", "source_used", "source_doc_types", "n_docs_total", "n_docs_used", "dropped_types"]
    df = df[cols]

    # ---- dim_company ------------------------------------------------------------------------------------
    dim = []
    for cik, u in sorted(uni.items(), key=lambda kv: int(kv[1]["rank"])):
        sm = sub_main.get(cik) or {}
        g = df[df.cik == cik]
        sic = (sm.get("sic") or "").strip() or (None if u["sic"] in ("NA", "") else u["sic"])
        fyem = fye.get(cik)
        dim.append({
            "cik": cik, "ticker_2015": u["ticker_2015"], "universe_rank": int(u["rank"]),
            "name_sec_now": sm.get("name"), "name_universe": u["sec_name"], "market_cap_usd_snapshot": float(u["market_cap_usd"]),
            "state_of_incorporation": u["state_of_incorporation"],
            "sic": sic, "sic_description": (sm.get("sicDescription") or "").strip() or (None if u["sicDescription"] == "NA" else u["sicDescription"]),
            "sic2": sic[:2] if sic else None,
            "fiscal_year_end": fyem, "fye_month": fye_m.get(cik),
            "former_names": json.dumps(sm.get("formerNames", []), sort_keys=True),
            "exchanges": json.dumps(sm.get("exchanges", [])), "tickers_now": json.dumps(sm.get("tickers", [])),
            "entity_type": sm.get("entityType"), "filer_category": sm.get("category"),
            "delisted_from_nasdaq": u["delisted_from_nasdaq"] == "true",
            "delisted_from_nasdaq_date": _date(None if u["delisted_from_nasdaq_date"] == "NA" else u["delisted_from_nasdaq_date"]),
            "stopped_sec_reporting": u["stopped_sec_reporting"] == "true",
            "stopped_sec_reporting_date": _date(None if u["stopped_sec_reporting_date"] == "NA" else u["stopped_sec_reporting_date"]),
            "valid_until": vu.get(cik),
            "earnings_8k_available": bool(scope["earnings_8k_available"].get(cik, True)),
            "gm_resolvable": None, "gm_unresolvable_overall": None,
            "n_10k": int((g.form == "10-K").sum()), "n_10q": int((g.form == "10-Q").sum()), "n_8k": int((g.form == "8-K").sum()),
            "first_filing_date": g.filing_date.min(), "last_filing_date": g.filing_date.max(),
            "n_out_of_scope": int((~g.in_scope).sum()),
        })
    dim = pd.DataFrame(dim)
    evidence = {
        "t0_rule_counts": dict(Counter(df.t0_rule)),
        "t0_ne_filing_date": int(df.t0_ne_filing_date.sum()),
        "t0_minus_filing_date_days": dict(sorted(Counter((t - f).days for t, f in zip(df.t0_date, df.filing_date)).items())),
        "source_used": dict(Counter(df.source_used.dropna())),
        "period_basis": dict(Counter(df.period_basis)),
        "n_out_of_scope": int((~df.in_scope).sum()),
    }
    return df, dim, evidence
