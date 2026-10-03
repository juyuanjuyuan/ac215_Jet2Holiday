"""D8: qc/coverage_report.md and the machine-readable tables behind it."""
from __future__ import annotations

import pandas as pd
import pyarrow.parquet as pq

from .common import RunDir

SENT_COLS = ["cik", "accession", "form", "section", "block_type", "t0_date", "pre_tier", "is_candidate_fls", "is_safe_harbor", "in_scope_metric",
             "level_guidance_flag", "is_heading"]


def _md(df: pd.DataFrame, index: bool = True, floatfmt: str = "{:.1%}") -> str:
    df = df.copy()
    if index:
        df = df.reset_index()
        df[df.columns[0]] = df[df.columns[0]].astype(str)  # year / ticker labels are labels, not quantities
    cols = [str(c) for c in df.columns]
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in df.itertuples(index=False):
        cells = []
        for v in row:
            if isinstance(v, float):
                cells.append(floatfmt.format(v) if 0 <= v <= 1 and floatfmt else f"{v:,.2f}")
            elif isinstance(v, int) or hasattr(v, "item") and str(type(v)).endswith("int64'>"):
                cells.append(f"{int(v):,}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def build(run: RunDir, f: pd.DataFrame, d: pd.DataFrame, d3: dict) -> dict:
    s = pq.read_table(run.table("sentences"), columns=SENT_COLS).to_pandas()
    tick = dict(zip(d.cik, d.ticker_2015))
    s["ticker"] = s.cik.map(tick)
    s["year"] = [x.year for x in s.t0_date]
    f = f.assign(ticker=f.cik.map(tick), year=[x.year for x in f.filing_date])
    out = []
    qc = run.qc

    # 1. filings: company x year
    cy = f.pivot_table(index="ticker", columns="year", values="accession", aggfunc="count", fill_value=0)
    cy["total"] = cy.sum(axis=1)
    cy.loc["TOTAL"] = cy.sum()
    cy.to_csv(qc / "coverage_filings_company_year.csv")
    fy = f.pivot_table(index="form", columns="year", values="accession", aggfunc="count", fill_value=0)
    fy["total"] = fy.sum(axis=1)
    fy.loc["TOTAL"] = fy.sum()
    fy.to_csv(qc / "coverage_filings_form_year.csv")
    out += ["# Coverage report", "", f"Run `{run.run_id}`. Filing year = SEC `filing_date`; sentence year = `t0_date`.", "",
            "## 1. Filings per company x year", "", _md(cy.astype(int), floatfmt=""), "", "By form:", "", _md(fy.astype(int), floatfmt=""), ""]

    # 2. sentences by section
    sec = s.groupby(["form", "section"]).size().unstack(fill_value=0)
    sec["total"] = sec.sum(axis=1)
    sec.loc["TOTAL"] = sec.sum()
    sec.to_csv(qc / "coverage_sentences_section.csv")
    bt = s.groupby(["section", "block_type"]).size().unstack(fill_value=0)
    bt.to_csv(qc / "coverage_sentences_block_type.csv")
    out += ["## 2. Sentences by section", "", _md(sec.astype(int), floatfmt=""), "", "By block type (para = sentence in a paragraph, table_row = one table row):", "",
            _md(bt.astype(int), floatfmt=""), ""]

    # 3. pre_tier distributions (the denominator of the adjudicability ladder)
    def tier_table(by, cand_only):
        g = s[s.is_candidate_fls] if cand_only else s
        t = g.groupby([by, "pre_tier"]).size().unstack(fill_value=0)
        for k in range(4):
            if k not in t.columns:
                t[k] = 0
        t = t[[0, 1, 2, 3]]
        t["total"] = t.sum(axis=1)
        t.loc["TOTAL"] = t.sum()
        return t

    out += ["## 3. pre_tier distribution", "",
            "`pre_tier` is the rule-based pre-adjudication estimate (0 = safe-harbor / no forward-looking cue / cue without metric+direction; 1 = cue+metric+direction, "
            "vague horizon; 2 = + clear horizon; 3 = + quantified magnitude). The first tables use ALL sentences (the denominator); the second set uses only "
            "`is_candidate_fls` sentences (forward-looking cue present, not safe harbor).", ""]
    for by in ("year", "form", "section", "ticker"):
        for cand in (False, True):
            t = tier_table(by, cand)
            t.to_csv(qc / f"coverage_pre_tier_by_{by}_{'candidates' if cand else 'all'}.csv")
            out += [f"### pre_tier by {by} — {'candidate FLS sentences' if cand else 'all sentences'}", "", _md(t.astype(int), floatfmt=""), ""]

    # 4. shares
    n = len(s)
    n_safe = int(s.is_safe_harbor.sum())
    n_cand = int(s.is_candidate_fls.sum())
    ism = s.in_scope_metric.value_counts()
    shares = pd.DataFrame({
        "metric": ["sentences (all)", "safe-harbor sentences", "candidate FLS sentences", "in_scope_metric = revenue_growth", "in_scope_metric = gross_margin",
                   "in_scope_metric = none", "level_guidance_flag (numeric level guidance, no direction word)"],
        "count": [n, n_safe, n_cand, int(ism.get("revenue_growth", 0)), int(ism.get("gross_margin", 0)), int(ism.get("none", 0)), int(s.level_guidance_flag.sum())],
    })
    shares["share_of_all_sentences"] = shares["count"] / n
    shares["share_of_candidates"] = [None, None, None] + [
        float(((s.is_candidate_fls) & (s.in_scope_metric == k)).sum() / n_cand) for k in ("revenue_growth", "gross_margin", "none")] + [float((s.level_guidance_flag).sum() / n_cand)]
    shares.to_csv(qc / "coverage_shares.csv", index=False)
    sh_sec = s.groupby("section").apply(lambda g: pd.Series({"sentences": len(g), "safe_harbor": int(g.is_safe_harbor.sum()), "candidates": int(g.is_candidate_fls.sum())}), include_groups=False)
    out += ["## 4. Shares", "", _md(shares.assign(**{"share_of_all_sentences": shares.share_of_all_sentences.map("{:.2%}".format),
                                                    "share_of_candidates": shares.share_of_candidates.map(lambda v: "" if pd.isna(v) else f"{v:.2%}")}), index=False, floatfmt=""), "",
            _md(sh_sec.astype(int), floatfmt=""), "",
            f"Filings whose `t0_date` differs from the SEC `filing_date`: **{d3['t0_ne_filing_date']:,}** of {len(f):,} "
            f"(`t0_date - filing_date` in days -> count: {d3['distribution_days']}; by form: {d3['by_form']}; all explained by acceptance after 17:30 ET: {d3['unexplained'] == 0}).", ""]
    (qc / "coverage_report.md").write_text("\n".join(out), encoding="utf-8")
    return {"n_sentences": n, "n_candidate_fls": n_cand, "n_safe_harbor": n_safe, "in_scope_metric": {k: int(v) for k, v in ism.items()},
            "pre_tier_all": {int(k): int(v) for k, v in s.pre_tier.value_counts().sort_index().items()},
            "pre_tier_candidates": {int(k): int(v) for k, v in s[s.is_candidate_fls].pre_tier.value_counts().sort_index().items()},
            "level_guidance_flag": int(s.level_guidance_flag.sum()), "sections": {k: int(v) for k, v in s.section.value_counts().items()}}
