"""M3-04.2: features of a claim, all public at its t0. Each builder returns columns indexed like `claims` plus, where the source has
dates, a `known_*` column that `dataset.assert_point_in_time` checks. Ported from the local exploration (branch
`longtimenos/predict-asof-research`) without its CRSP variant: no licensed data.

  claim       kind, op, range width, form, FY vs quarter target, fiscal horizon
  wording     the extractor's `conditionality`; the hedging cues of the claim's sentence in `processed` (joined by sent_id)
  company     `filing_context` of the claim's filing (first-reported revenue growth and gross margin history as of t0), log of the
              last first-reported quarterly revenue (`xbrl.as_of`), SIC2, the company group (ADR-0020)
  track       the company's earlier development claims resolved strictly before t0: count, mean surprise, share fulfilled
  macro       (variant "base+macro" only) Philadelphia Fed Real-Time Data Set vintages available at t0 (a monthly vintage counts from
              the first day of the next month, a quarterly vintage from the first day of the next quarter)
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from . import dataset

CATEGORICAL = ["quantity", "op", "doc_type", "target_is_fy", "sic2", "conditionality", "universe_source"]
BASE_NUMS = ["range_width", "horizon_q", "n_hedge_hits", "hedge_proxy", "is_conditional_heuristic", "last_rev_yoy", "rev_yoy_mean_last4",
             "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8", "n_quarters_history", "log_revenue_q", "track_n",
             "track_mean_surprise", "track_hit_rate"]
MACRO_FILES = {  # file stem -> (feature, transform)
    "routputMvQd": ("rt_gdp_yoy", "yoy"), "rinvbfMvQd": ("rt_bus_inv_yoy", "yoy"), "rconmMvMd": ("rt_real_pce_yoy", "yoy"),
    "pconxMvQd": ("rt_core_pce_yoy", "yoy"), "employMvMd": ("rt_payrolls_yoy", "yoy"), "rucQvMd": ("rt_unrate", "level"),
    "pcpiMvMd": ("rt_cpi_yoy", "yoy"), "pcpixMvMd": ("rt_core_cpi_yoy", "yoy"), "iptMvMd": ("rt_indpro_yoy", "yoy"),
}
MACRO_NUMS = [f for f, _ in MACRO_FILES.values()]
XBRL_HISTORY_NUMS = ["last_rev_yoy", "rev_yoy_mean_last4", "rev_yoy_std_last8", "last_gm", "gm_yoy_delta_last", "gm_std_last8",
                     "n_quarters_history"]   # the company's first-reported XBRL history (`filing_context`)
TRACK_NUMS = ["track_n", "track_mean_surprise", "track_hit_rate"]
# The two research variants without licensed data. "base+macro" adds the Philadelphia Fed real-time macro vintages, a source outside the
# 22 indicators of ADR-0009 (D21), with the macro feature policy D23 still open: a team decision. The default is "base".
# The M4-01 ablations (docs/experiments/ms4-predictor-protocol.md, section 4) drop one block of "base": A2 the XBRL history, A3 the
# track record. They are evaluated on development folds only and never served (protocol section 6, item 4).
VARIANTS = {"base": BASE_NUMS, "base+macro": BASE_NUMS + MACRO_NUMS,
            "base_no_xbrl_history": [c for c in BASE_NUMS if c not in XBRL_HISTORY_NUMS],
            "base_no_track_record": [c for c in BASE_NUMS if c not in TRACK_NUMS]}


def claim(claims: pd.DataFrame, dim: pd.DataFrame) -> pd.DataFrame:
    fye = dict(zip(dim.cik, dim.fye_month))
    width = [100.0 * (h - lo) / m if q == "level" else (h - lo) for q, lo, h, m in
             zip(claims.quantity, claims.guided_low, claims.guided_high, claims.midpoint)]
    return pd.DataFrame({
        "quantity": claims.quantity, "op": claims.op_effective, "doc_type": claims.doc_type,
        "target_is_fy": ~claims.target_label.str.contains("Q"), "range_width": width,
        "horizon_q": [dataset.fiscal_horizon(t.date(), lab, None if pd.isna(fye.get(c)) else int(fye[c]))
                      for t, lab, c in zip(claims.t0_date, claims.target_label, claims.cik)],
    }, index=claims.index)


def wording(claims: pd.DataFrame, recs: dict[str, dict], sentences_path: str) -> pd.DataFrame:
    sid = [recs[p]["source"]["sent_id"] for p in claims.proposition_id]
    sent = pq.read_table(sentences_path, columns=["sent_id", "t0_date", "n_hedge_hits", "hedge_proxy", "is_conditional_heuristic"],
                         filters=[("sent_id", "in", sorted(set(sid)))]).to_pandas().drop_duplicates("sent_id").set_index("sent_id")
    out = pd.DataFrame({"conditionality": [recs[p].get("conditionality") for p in claims.proposition_id]}, index=claims.index)
    for c in ("n_hedge_hits", "hedge_proxy", "is_conditional_heuristic"):
        out[c] = [sent[c].get(s, np.nan) for s in sid]
    out["is_conditional_heuristic"] = out.is_conditional_heuristic.astype(float)
    out["known_sentence"] = [pd.Timestamp(sent["t0_date"].get(s)) if s in sent.index else pd.NaT for s in sid]
    return out


def company(claims: pd.DataFrame, filing_context_path: str, fin_periods_path: str, dim: pd.DataFrame) -> pd.DataFrame:
    from src.process import xbrl
    ctx = pd.read_parquet(filing_context_path).set_index("accession")
    out = pd.DataFrame({c: [ctx[c].get(a, np.nan) for a in claims.accession] for c in XBRL_HISTORY_NUMS}, index=claims.index)
    out["known_context"] = [ctx["asof_max_known_date"].get(a, None) for a in claims.accession]
    fin = pd.read_parquet(fin_periods_path)
    by_cik = {c: g for c, g in fin.groupby("cik")}
    size, known = [], []
    for c, t in zip(claims.cik, claims.t0_date):
        g = xbrl.as_of(by_cik[c], c, t.date(), ("Q",)) if c in by_cik else pd.DataFrame()
        g = g[g.revenue_first_reported > 0] if len(g) else g
        size.append(float(np.log(g.revenue_first_reported.iloc[-1])) if len(g) else np.nan)
        known.append(g.known_date_revenue.iloc[-1] if len(g) else None)
    out["log_revenue_q"], out["known_size"] = size, known
    out["sic2"] = claims.cik.map(dict(zip(dim.cik, dim.sic2)))
    out["universe_source"] = claims.company_group.to_numpy()      # label store column (ADR-0020 reporting column)
    out["inclusion_prob"] = claims.inclusion_prob.to_numpy()
    return out


def track(claims: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """The company's development claims (`history`, default `claims`) resolved strictly before t0: count, mean surprise, share
    fulfilled. Live claims pass the development claims as `history`, so they never use a held-out outcome. A withdrawn claim (kept only
    with `dataset.development_claims(..., withdrawn="not_fulfilled")`) counts in the count and as not fulfilled in the share (ADR-0035);
    it has no target, so the mean surprise leaves it out (its `resolved_at` is the withdrawal date, before its value was public)."""
    hist = claims if history is None else history
    if len(hist) and not (hist.resolved_at < pd.Timestamp(dataset.data.DEV_END)).all():
        raise AssertionError("track history holds an outcome public on or after 2025-01-01")
    by_cik = {c: g for c, g in hist.groupby("cik")}
    n, mean_s, hit, known = [], [], [], []
    for c, t in zip(claims.cik, claims.t0_date):
        g = by_cik.get(c)
        prev = g[g.resolved_at < t] if g is not None else hist.iloc[:0]
        n.append(len(prev))
        mean_s.append(prev.target.mean() if len(prev) else np.nan)
        hit.append(prev.fulfilled.mean() if len(prev) else np.nan)
        known.append(prev.resolved_at.max() if len(prev) else pd.NaT)
    return pd.DataFrame({"track_n": n, "track_mean_surprise": mean_s, "track_hit_rate": hit, "known_track": known}, index=claims.index)


_VINTAGE = re.compile(r"^[A-Z]+(\d{2})([MQ])(\d{1,2})$")


def vintage_available(col: str) -> pd.Timestamp:
    """Conservative availability of a vintage column (ROUTPUT26M11 -> 2026-12-01; RUC26Q3 -> 2026-10-01)."""
    m = _VINTAGE.match(col)
    yy, kind, n = int(m.group(1)), m.group(2), int(m.group(3))
    year = 1900 + yy if yy >= 60 else 2000 + yy
    month = n if kind == "M" else 3 * n - 2  # first month of the vintage's quarter
    step = 1 if kind == "M" else 3
    return pd.Timestamp(year, month, 1) + pd.DateOffset(months=step)


def macro(claims: pd.DataFrame, macro_dir: str) -> pd.DataFrame:
    out = pd.DataFrame(index=claims.index)
    known = pd.Series(pd.NaT, index=claims.index)
    for stem, (feat, how) in MACRO_FILES.items():
        df = pd.read_excel(Path(macro_dir) / f"{stem}.xlsx", engine="calamine")
        obs = df.iloc[:, 0].astype(str)
        per_year = 4 if ":Q" in obs.iloc[0] else 12
        vint = [(vintage_available(c), c) for c in df.columns[1:]]
        vals, kn = [], []
        for t in claims.t0_date:
            avail = [(a, c) for a, c in vint if a <= t]
            if not avail:
                vals.append(np.nan); kn.append(pd.NaT); continue
            a, c = max(avail)
            s = pd.to_numeric(df[c], errors="coerce").dropna()
            if how == "level":
                vals.append(float(s.iloc[-1]))
            else:
                vals.append(float(100 * (s.iloc[-1] / s.iloc[-1 - per_year] - 1)) if len(s) > per_year else np.nan)
            kn.append(a)
        out[feat] = vals
        known = pd.Series([max(x, y) if pd.notna(x) and pd.notna(y) else (y if pd.notna(y) else x) for x, y in zip(known, kn)],
                          index=claims.index)
    out["known_macro"] = known
    return out


def build(claims: pd.DataFrame, recs: dict[str, dict], processed_dir: str, macro_dir: str | None = None,
          history: pd.DataFrame | None = None) -> pd.DataFrame:
    """All features of `claims`, next to the claim columns; the macro block only when `macro_dir` is given."""
    P = Path(processed_dir)
    dim = pd.read_parquet(P / "dim_company.parquet")
    parts = [claims, claim(claims, dim), wording(claims, recs, str(P / "sentences.parquet")),
             company(claims, str(P / "filing_context.parquet"), str(P / "fin_periods.parquet"), dim), track(claims, history)]
    if macro_dir is not None:
        parts.append(macro(claims, macro_dir))
    X = pd.concat(parts, axis=1)
    # a duplicated name keeps the claim's own (first) column, as in the research build: `op` is the op the record states
    return X.loc[:, ~X.columns.duplicated()]
