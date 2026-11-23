"""Stage C orchestration: fin_periods.parquet, filing_context.parquet, gm_resolvable back-filled into dim_company."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import capex, xbrl
from .common import RunDir, jdump, write_parquet
from .gates import Gates, by_cik

GM_OVERALL_THRESHOLD = 0.5

FIN_COLS = [
    "cik", "period_start", "period_end", "period_type", "days", "fiscal_year", "fiscal_quarter", "derived", "period_status", "period_note",
    "revenue_concept", "revenue_first_reported", "revenue_first_filed_date", "revenue_first_accn",
    "revenue_latest", "revenue_latest_filed_date", "revenue_n_reports", "restated_flag",
    "gp_first_reported", "gm_source", "gm_concept", "gm_first_accn", "gm_first_filed_date", "gross_margin", "gm_status", "gm_reason",
    "revenue_yoy", "revenue_qoq", "gm_yoy_delta", "gm_qoq_delta",
    "prior_year_value_in_same_filing", "revenue_yoy_as_presented", "revenue_alt_ratio", "revenue_concept_suspect",
    "known_date_revenue", "known_date_yoy", "known_date_qoq", "known_date_gm", "known_date_gm_yoy", "known_date_gm_qoq",
]


def build_fin_periods(dim: pd.DataFrame, log=print, revenue_rule=None, errors: dict | None = None,
                      sum_tol: float | None = None, gm_quarantine: bool = False) -> tuple[pd.DataFrame, dict]:
    """errors: when given, a company whose facts make the build raise is recorded there ({cik: error}) and left out (ADR-0017 D2);
    otherwise the error propagates. sum_tol: when given, fiscal years whose quarters disagree with their YTD by more than it are
    quarantined (xbrl.quarantine_sum_check_years; stage C passes the audit's `sum_check_tolerance`). gm_quarantine: periods whose
    gross margin gate D7 rejects are quarantined (xbrl.quarantine_gross_margin_periods, ADR-0046; stage C passes True)."""
    frames, diags = [], {}
    for r in dim.itertuples():
        fye_m = None if pd.isna(r.fye_month) else int(r.fye_month)
        try:
            fp, diag = xbrl.build_company(r.cik, fye_m, r.ticker_2015, revenue_rule)
            if not fp.empty:
                fp = capex.attach(fp, xbrl.load_companyfacts(r.cik))  # ADR-0044; leaves every existing column as it is
        except Exception as e:  # noqa: BLE001 - recorded as a gate failure that holds the company
            if errors is None:
                raise
            errors[r.cik] = f"{type(e).__name__}: {e}"
            continue
        if fp.empty:
            diags[r.cik] = diag
            continue
        if sum_tol is not None:
            fp = xbrl.quarantine_sum_check_years(fp, sum_tol)
        if gm_quarantine:
            fp = xbrl.quarantine_gross_margin_periods(fp)
        fp = xbrl.add_derived_measures(fp)
        fp = capex.finalize(fp)
        fp = xbrl.classify_gm(fp, diag)
        frames.append(fp)
        diags[r.cik] = {k: v for k, v in diag.items() if k != "filed_of"}
    fin = pd.concat(frames, ignore_index=True)
    fin["fiscal_year"] = pd.array(fin.fiscal_year.astype("float").round(), dtype="Int64")
    fin["fiscal_quarter"] = pd.array(fin.fiscal_quarter.astype("float").round(), dtype="Int64")
    for c in ("derived", "restated_flag", "revenue_concept_suspect", "capex_concept_suspect"):
        if c in fin.columns:
            fin[c] = fin[c].astype(bool)
    fin = fin.sort_values(["cik", "period_end", "period_type", "period_start"]).reset_index(drop=True)
    return fin[FIN_COLS + capex.CAPEX_COLS], diags


def gm_summary(fin: pd.DataFrame, dim: pd.DataFrame) -> pd.DataFrame:
    """Fraction of disclosed-in-window quarterly periods (first filed >= 2016-01-01) with a resolvable gross margin."""
    q = fin[(fin.period_type == "Q") & (fin.period_status == "ok") & (fin.revenue_first_filed_date >= xbrl.WINDOW_START)]
    out = []
    for cik, g in q.groupby("cik"):
        n = len(g)
        res = int((g.gm_status == "resolved").sum())
        reasons = g.gm_reason.dropna().value_counts().to_dict()
        out.append({"cik": cik, "n_quarters_in_window": n, "n_gm_resolved": res, "gm_resolvable": res / n if n else np.nan, "gm_reasons": json.dumps(reasons, sort_keys=True)})
    return pd.DataFrame(out)


def build_context(fin: pd.DataFrame, filings: pd.DataFrame, dim: pd.DataFrame) -> pd.DataFrame:
    sic2 = dict(zip(dim.cik, dim.sic2))
    fin_q = {cik: g for cik, g in fin.groupby("cik")}
    per = filings[filings.form != "8-K"].sort_values(["cik", "t0_date", "accession"])
    per_by_cik = {cik: list(zip(g.t0_date, g.accession)) for cik, g in per.groupby("cik")}
    rows = []
    for r in filings.itertuples():
        base = {"cik": r.cik, "accession": r.accession, "form": r.form, "t0_date": r.t0_date, "in_scope": bool(r.in_scope),
                "fiscal_year": r.fiscal_year, "fiscal_quarter": r.fiscal_quarter, "sic2": sic2.get(r.cik)}
        prev = [d for d, a in per_by_cik.get(r.cik, []) if a != r.accession and d < r.t0_date]  # strictly earlier: same-day order is unknown
        base["days_since_prev_periodic_filing"] = (r.t0_date - max(prev)).days if prev else None
        feat = {k: np.nan for k in ("last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8")}
        feat.update({"n_quarters_history": 0, "last_period_end": None, "asof_max_known_date": None})
        if r.in_scope and r.cik in fin_q:
            g = xbrl.as_of(fin_q[r.cik], r.cik, r.t0_date, ("Q",))
            feat["n_quarters_history"] = int(len(g))
            if len(g):
                feat["last_period_end"] = g.period_end.iloc[-1]
                yoy = g.revenue_yoy.dropna().astype(float)
                gm = g.gross_margin.dropna().astype(float)
                if len(yoy):
                    feat["last_rev_yoy"] = yoy.iloc[-1]
                if len(yoy) >= 4:
                    feat["rev_yoy_mean_last4"] = yoy.iloc[-4:].mean()
                if len(yoy) >= 8:
                    feat["rev_yoy_std_last8"] = yoy.iloc[-8:].std(ddof=1)
                if len(gm):
                    feat["last_gm"] = gm.iloc[-1]
                    d = g.gm_yoy_delta.dropna().astype(float)
                    if len(d):
                        feat["gm_yoy_delta_last"] = d.iloc[-1]
                if len(gm) >= 8:
                    feat["gm_std_last8"] = gm.iloc[-8:].std(ddof=1)
                kd = [d for c in xbrl.FIELD_GROUPS for d in g[c].tolist() if d is not None and not pd.isna(d)]
                feat["asof_max_known_date"] = max(kd) if kd else None
        rows.append({**base, **feat})
    ctx = pd.DataFrame(rows)
    ctx["n_quarters_history"] = ctx.n_quarters_history.astype("int32")
    return ctx


def stage_xbrl(run: RunDir, gates: Gates) -> None:
    filings = pd.read_parquet(run.table("filings"))
    dim = pd.read_parquet(run.table("dim_company"))
    errors: dict[str, str] = {}
    from .qc_checks import expectations
    fin, diags = build_fin_periods(dim, errors=errors, sum_tol=expectations()["sum_check_tolerance"], gm_quarantine=True)
    gates.record("C1.xbrl_company_built", not errors, f"{len(dim)} of {len(dim)}", f"{len(dim) - len(errors)} of {len(dim)}",
                 detail="; ".join(f"{c}: {e}" for c, e in list(errors.items())[:5]), held=by_cik(errors.items()))
    q = fin[fin.period_status == xbrl.SUM_CHECK_FAILED]
    tick = dict(zip(dim.cik, dim.ticker_2015))
    gates.record("C1.sum_check_years_quarantined", True, "evidence", f"{q.groupby(['cik', 'fiscal_year']).ngroups} fiscal years, {len(q)} rows",
                 detail="; ".join(f"{tick.get(c)} FY{int(y)}" for c, y in sorted(set(zip(q.cik, q.fiscal_year)))), kind="evidence")
    g = fin[fin.period_status == xbrl.GM_OUT_OF_RANGE]
    gates.record("C1.gross_margin_periods_quarantined", True, "evidence", f"{len(g)} periods of {g.cik.nunique()} companies",
                 detail="; ".join(f"{tick.get(c)} {t} {e}" for c, t, e in sorted(zip(g.cik, g.period_type, g.period_end.astype(str)))),
                 kind="evidence")
    write_parquet(fin, run.table("fin_periods"))
    ctx = build_context(fin, filings, dim)
    write_parquet(ctx, run.table("filing_context"))
    gm = gm_summary(fin, dim)
    dim = dim.drop(columns=["gm_resolvable", "gm_unresolvable_overall"]).merge(
        gm.rename(columns={"n_quarters_in_window": "gm_n_quarters", "n_gm_resolved": "gm_n_resolved", "gm_reasons": "gm_unresolvable_reasons"}),
        on="cik", how="left")
    dim["gm_unresolvable_overall"] = dim.gm_resolvable < GM_OVERALL_THRESHOLD  # "overall unresolvable": < half of the quarters disclosed since 2016
    write_parquet(dim, run.table("dim_company"))
    gm.to_csv(run.work / "gm_summary.csv", index=False)
    jdump(diags, run.work / "xbrl_diagnostics.json")
    print(f"fin_periods={len(fin)} filing_context={len(ctx)}")
