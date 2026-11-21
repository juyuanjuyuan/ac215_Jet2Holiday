"""M4-15: P(fulfilled) at t0 for every scored family (ADR-0043, proposed), on development only.

Nothing here is served or published. The revenue predictor (`predictor.py`, ADR-0028) and the 2026-11-23 freeze do not change. The
specification, including the selection rule, was written in the work log before the first real-data run
(`docs/worklog/longtimenos/1120.md`, entries "M4-15.2-15.5" and "M4-15.7").

    uv run --project src/predict python -m src.predict.families run \\
        --labels ingest_outputs/labels/labels_20261120_r6/labels.parquet \\
        --non-numeric ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv \\
        --processed-dir ingest_outputs/processed_local/proc_20261120_r1 \\
        --out ingest_outputs/predict_local/<run_id>

Table (M4-15.2, `build_table`): one row per claim, development only, from a `label_store_v5` run (ADR-0042), which holds every
family's verdict with its source.
  revenue, gross_margin, capex  `verdict` by `metric_family` on rows whose verdict is the XBRL rule's (capex: rule `resolve_v4`,
                                ADR-0045) or a withdrawal of it; outcome date `resolved_at`
  directional                   `dir_verdict` (ADR-0027), except on the rows of M4-12's direction run; outcome date `dir_resolved_at`
  nongaap                       `verdict` of M4-12's magnitude run and `dir_verdict` of its direction run (source `company_release`,
                                or a withdrawal); outcome date `resolved_at` / `dir_resolved_at`, the release's acceptance
  non_numeric                   `verdict` of M4-13's run (source `sec_filing_text` or `web`, or a withdrawal); outcome date `resolved_at`
- The label store is read only through `split.read_split(..., "development")`, with `dir_resolved_at` / `dir_reason` for the directional
  verdict. The held-out split is never requested.
- M4-12's and M4-13's runs are identified by the `source_run` on the label rows of the claims in their evidence tables (`source_runs`).
  A verdict from any other source stops the build (`origin`).
- y = 1 for fulfilled, 0 for not_fulfilled or withdrawn (ADR-0035). A withdrawn claim's outcome date is its withdrawal date (ADR-0022).
  Indeterminate rows are dropped, and so is every row whose t0 or outcome date is on or after 2025-01-01.
- A proposition decided in two families belongs to the first of FAMILIES. The numeric verdict is the claim's own predicate; the
  directional verdict of a tier-3 claim is a second reading of the same claim.
- One row per claim: the first issue (t0, accession, proposition id) of each family key (KEYS). A key whose mentions disagree on y is
  dropped, as in `data.build_claims`.
- An M4-12 or M4-13 claim is the row its run scored, the claim's first development issue (its `proposition_id` is in the evidence
  table). The label store copied that verdict to the claim's other mentions (the same filing or later ones); these are counted and
  dropped, because the label store has no measure, sentence or M4-12 bounds to key them by.
- Evidence tables (`read_evidence`) supply only the claim-side fields the label store lacks: M4-12's target, measure, quantity, op,
  bounds and direction, and M4-13's stratum. Their verdicts are compared with the label run's, claim by claim (`compare_evidence`), and
  are never labels.

Features (M4-15.3, `features`): each is known at t0.
- CATS and NUMS: the claim's fields from the label store; the non-GAAP measure, quantity and op (M4-12, claim side); the M4-13 stratum
  (a lexicon over the claim sentence); the target kind (from the target label); the relative range width.
- The directional row's quantity is `dir_quantity`, which `tiers.py` sets from the claim's tier, comparison and quantity. `dir_direction`
  (stated, or implied by a level against revenue public at t0) and `dir_window` (the target period, or the four fiscal quarters after
  t0) enter only its key.
- Track record: count and share fulfilled of the company's earlier claims in the table whose outcome date is strictly before t0, over all
  families and within the family. `known_track_*` holds the latest outcome date used; `check_point_in_time` asserts it is before t0.
- With `--processed-dir`: SIC2 and the fiscal quarters from t0 to the target (`dataset.fiscal_horizon`), from `dim_company`.
- Never a feature (OUTCOME_SIDE): verdicts, reasons, realized values, outcome dates, verdict sources and source runs, the replaced XBRL
  verdicts (`*_xbrl`), evidence and withdrawal fields, release fields, and the outputs of the M4-13 SEC step (`event_type`, `deadline`,
  `deadline_basis`, `checkable`, `outcome`, ...). That step read later filings. Also never a feature: `period_type`, which the resolver
  fills from the outcome's XBRL fact (`target_kind` comes from the claim's label instead), and `quarters_ahead`, which is empty in the
  label store.

Folds and models (M4-15.4, `rolling`): `dataset.folds`, test years 2019-2024. Train on claims resolved before Y-1, calibrate on claims
resolved in Y-1, test on claims issued in Y.
  b0             the family's share fulfilled among its claims resolved before Y (training and calibration claims; ADR-0028's B2)
  family_raw     per family: LightGBM binary on the family's training claims (`models.CONFIG`, seed `models.SEED`, other parameters at
                 their defaults). b0 when the family has fewer than MIN_FIT training claims or one class
  family_platt   family_raw with Platt scaling (logistic regression on logit p) fitted on the family's calibration claims. The raw p
                 is kept when there are fewer than MIN_FIT calibration claims or one class
  pooled_raw     one LightGBM on all families' training claims, with `family` as a categorical feature
  pooled_platt   pooled_raw with one Platt map fitted on all calibration claims
No tuning. TabPFN (ADR-0043 item 4) is not on this branch and is left out.

Metrics (M4-15.5, `evaluate`): per family and pooled over families (claim-weighted).
- n, companies and share fulfilled.
- Per model: Brier; Brier minus b0 with a company-clustered bootstrap 95% interval (N_BOOT draws, seed BOOT_SEED, the same draws for
  every model of a block, so the comparison is paired); ECE and the Murphy decomposition in 10 equal-width bins; AUC.
- Pooled minus per-family, raw and Platt.
- The selection rule of ADR-0043 item 5 (`selection`), applied to the Platt pair. The raw pair is reported with the same rule as a
  secondary reading.

Writes under --out:
- `metrics.json` and `run.json`: inputs with sha256, code commit, counts per family, the evidence-against-label-run comparison, and
  the held-out access log lines before and after the run, which must be equal;
- `predictions.parquet`: the development predictions with their outcomes; local, never published.

`m415_families_20261120_r1` read its non-GAAP and non-numeric verdicts from the evidence tables (code at commit 7d9eabc).
"""
from __future__ import annotations

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.resolve import split
from src.resolve.rule import LABEL

from . import data, dataset, models, predictor
from .metrics import auc

FAMILIES = ("revenue", "gross_margin", "capex", "nongaap", "directional", "non_numeric")   # also the precedence for a proposition in two families
XBRL_FAMILIES = ("revenue", "gross_margin", "capex")
Y_OF = {"fulfilled": 1, "not_fulfilled": 0, "withdrawn": 0}                      # ADR-0035; any other verdict is not decided
DEV_END = pd.Timestamp(data.DEV_END)
NONGAAP_FULL = "docs/evidence/m4/nongaap_full/v1/verdicts.csv.gz"
NONGAAP_DIRECTION = "docs/evidence/m4/nongaap_direction/v1/verdicts.csv"
NON_NUMERIC = "ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv"
CLAIM_FIELDS = ["cik", "accession", "doc_type", "section", "target_label", "comparison_type", "op", "magnitude_source", "conditionality",
                "quantity", "guided_low", "guided_high", "metric_family", "metric_basis", "direction", "extractor_tier", "company_group"]
LABEL_COLUMNS = ["proposition_id", "verdict", "verdict_source", "source_run", "label_run_id", *CLAIM_FIELDS]
RUN_COLUMNS = ["schema_version", "rule_version", "processed_run"]               # constant per label run; recorded in run.json
DIR_COLUMNS = ["dir_verdict", "dir_verdict_source", "dir_quantity", "dir_direction", "dir_window"]
NONGAAP_COLUMNS = ["proposition_id", "t0_date", "target", "measure", "quantity", "op", "low", "high", "verdict", "release_t0"]
NON_NUMERIC_COLUMNS = ["proposition_id", "t0_date", "stratum", "verdict", "resolved_at", "purged"]
EVIDENCE = {   # evidence table: (label-store verdict it filled, its outcome-date column, the label-store sources of its run's verdicts)
    "nongaap_full": ("verdict", "release_t0", ("company_release", "sec_filing_text")),
    "nongaap_direction": ("dir_verdict", "release_t0", ("company_release", "sec_filing_text")),
    "non_numeric": ("verdict", "resolved_at", ("sec_filing_text", "web")),
}
WITHDRAWAL_SOURCE = "sec_filing_text"                            # the source of a `withdrawn` verdict (ADR-0022, ADR-0042 item 4)
MISSING = "(missing)"                                            # how counts show a missing value (e.g. no quantity)
PLAN_TASKS = ("M4-15.2", "M4-15.3", "M4-15.4", "M4-15.5", "M4-15.6", "M4-15.7")
SIDE_FIELDS = ["measure", "stratum", "ng_target", "ng_direction", "dir_window", "dir_direction"]   # claim side, set by some families only
KEYS = {                                                         # first-issue keys; `low`/`high` are the claim's (signed) bounds
    "revenue": ["cik", "target_label", "quantity", "op", "low", "high"],          # the label store's claim key (data.CLAIM_KEY)
    "gross_margin": ["cik", "target_label", "quantity", "op", "low", "high"],
    "capex": ["cik", "target_label", "quantity", "op", "low", "high"],
    "directional": ["cik", "dir_window", "quantity", "dir_direction"],
    "nongaap": ["cik", "ng_target", "measure", "quantity", "op", "low", "high", "ng_direction"],   # M4-12's own first-issue keys
    "non_numeric": ["proposition_id"],                                            # M4-13 already keeps the first issue of a sentence
}
CATS = ["metric_family", "quantity", "op", "comparison_type", "magnitude_source", "conditionality", "doc_type", "section", "metric_basis",
        "direction", "target_kind", "measure", "stratum", "company_group"]
NUMS = ["extractor_tier", "range_width", "track_n_all", "track_share_all", "track_n_family", "track_share_family"]
PROCESSED_CATS, PROCESSED_NUMS = ["sic2"], ["horizon_q"]
OUTCOME_SIDE = frozenset({                                       # columns of the inputs that are never features (`features` asserts it)
    "y", "verdict", "reason", "resolved_at", "realized", "within_range", "above_high", "tolerance", "target_revenue", "base_revenue",
    "target_value", "base_value", "gm_reason", "fact_accession", "base_fact_accession", "period_type", "period_start", "period_end",
    "derived", "verdict_source", "withdrawn_at", "verdict_without_withdrawal", "resolved_at_without_withdrawal", "withdrawal_quote",
    "withdrawal_checked", "withdrawal_accession", "withdrawal_sent_id", "withdrawal_scope",
    "dir_verdict", "dir_reason", "dir_realized", "dir_resolved_at", "dir_verdict_source", "dir_verdict_xbrl", "dir_reason_xbrl",
    "dir_resolved_at_xbrl", "dir_verdict_without_withdrawal", "dir_resolved_at_without_withdrawal", "dir_withdrawn_at",
    "dir_withdrawal_accession", "dir_withdrawal_sent_id", "source_run", "verdict_xbrl", "reason_xbrl", "resolved_at_xbrl",
    "evidence_accession", "evidence_url", "evidence_quote", "evidence_period", "evidence_computed",
    "release_accession", "release_t0", "raw_span", "actual_period", "actual_basis", "computed", "quote", "note", "event_type", "event",
    "deadline", "deadline_basis", "checkable", "not_checkable_reason", "outcome", "rule", "source_kind", "publisher", "date_check",
    "retrieved_at", "content_sha256", "date_in_page", "fact", "sec_quote", "purged", "split", "dir_split"})
AMOUNT_QUANTITIES = ("level", "yoy_usd", "gp_level_usd", "capex_level_usd")   # dollar amounts: width in percent of the midpoint
BPS_QUANTITIES = ("gm_yoy_bps", "gm_qoq_bps")                    # basis points: width in points; other quantities are rates in points
MODELS = {"b0": "p_b0", "family_raw": "p_fam_raw", "family_platt": "p_fam_platt", "pooled_raw": "p_pool_raw",
          "pooled_platt": "p_pool_platt"}
MIN_FIT = models.MIN_CALIB                                       # 30: the repository's minimum support for a fitted group (ADR-0028)
N_BOOT, BOOT_SEED = 1000, 20261104
BINS = predictor.REL_BINS
SELECTION_RULE = ("The per-family models are the default. The pooled model replaces them only if its claim-weighted Brier is lower with "
                  "a paired, company-clustered 95% interval below 0, and no family's Brier is worse with an interval above 0 "
                  "(ADR-0043 item 5). Applied to the Platt pair; the raw pair is a secondary reading.")


# ---- table (M4-15.2) -------------------------------------------------------------------------------------------------------------
def _fmt(v) -> str:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return ""
    return repr(round(float(v), 9)) if isinstance(v, (float, np.floating)) else str(v)


def _key(d: pd.DataFrame, cols: list[str]) -> pd.Series:
    return pd.Series(["|".join(_fmt(v) for v in r) for r in d[cols].itertuples(index=False, name=None)], index=d.index, dtype=object)


def _date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce").astype("datetime64[ns]")


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce").astype(float)


def _vc(s: pd.Series) -> dict:
    return {str(k): int(v) for k, v in s.value_counts().sort_index().items()}


def read_labels(path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(development rows by the main verdict, development rows by the directional verdict). No held-out row is loaded."""
    main = split.read_split(path, "development", columns=LABEL_COLUMNS + RUN_COLUMNS)
    direc = split.read_split(path, "development", columns=LABEL_COLUMNS + DIR_COLUMNS, resolved_col="dir_resolved_at",
                             reason_col="dir_reason")
    for d in (main, direc):
        if len(d) and not (_date(d.t0_date) < DEV_END).all():
            raise AssertionError("a held-out row was read")
    return main, direc


def read_evidence(nongaap_full: str | Path, nongaap_direction: str | Path, non_numeric: str | Path) -> dict[str, pd.DataFrame]:
    """The M4-12 and M4-13 evidence tables, keyed by EVIDENCE's names (strings; one row per scored claim)."""
    ev = {"nongaap_full": pd.read_csv(nongaap_full, dtype=str, usecols=NONGAAP_COLUMNS),
          "nongaap_direction": pd.read_csv(nongaap_direction, dtype=str, usecols=NONGAAP_COLUMNS + ["direction"])
          .rename(columns={"direction": "ng_direction"}),
          "non_numeric": pd.read_csv(non_numeric, dtype=str, usecols=NON_NUMERIC_COLUMNS)}
    for name, d in ev.items():
        if d.proposition_id.duplicated().any():
            raise SystemExit(f"STOP: {name} repeats a proposition_id")
    return ev


def _rows_of(name: str, main: pd.DataFrame, direc: pd.DataFrame) -> pd.DataFrame:
    """The label rows on which an evidence table's verdict lives: the directional reader's for M4-12's direction run, else the main one's."""
    return direc if EVIDENCE[name][0] == "dir_verdict" else main


def source_runs(main: pd.DataFrame, direc: pd.DataFrame, ev: dict[str, pd.DataFrame]) -> dict[str, str | None]:
    """Each evidence table's run id in the label store: the one `source_run` on the label rows of its claims (None when no claim of the
    table set a development verdict). Stops when a table's rows carry two run ids or two tables share one."""
    out = {}
    for name, d in ev.items():
        lab = _rows_of(name, main, direc)
        r = sorted(lab.loc[lab.proposition_id.isin(set(d.proposition_id)), "source_run"].dropna().unique())
        if len(r) > 1:
            raise SystemExit(f"STOP: the label rows of {name}'s claims carry {len(r)} source runs: {r}")
        out[name] = str(r[0]) if r else None
    named = [v for v in out.values() if v]
    if len(set(named)) < len(named):
        raise SystemExit(f"STOP: two evidence tables share a source run: {out}")
    return out


def origin(lab: pd.DataFrame, runs: dict[str, str | None], directional: bool = False) -> pd.Series:
    """Which source set each row's main verdict (or, with `directional`, its `dir_verdict`): 'xbrl' (the XBRL rule, or a withdrawal of
    its verdict) or the evidence table whose run did. Stops on a verdict of a run that is no evidence table's, and on an 'xbrl' row whose
    verdict source is neither XBRL nor a withdrawal."""
    verdict = "dir_verdict" if directional else "verdict"
    source = f"{verdict}_source" if directional else "verdict_source"
    own = {runs[n]: n for n in EVIDENCE if runs[n] and EVIDENCE[n][0] == verdict}
    others = {runs[n] for n in EVIDENCE if runs[n] and EVIDENCE[n][0] != verdict}  # runs that set the other verdict leave this one XBRL's
    o = lab.source_run.map(own).astype(object)
    xbrl = lab.source_run.isna() | lab.source_run.isin(others)
    unknown = o.isna() & ~xbrl
    if unknown.any():
        raise SystemExit(f"STOP: {int(unknown.sum())} label rows carry a source run of no evidence table: "
                         f"{sorted(lab.loc[unknown, 'source_run'].unique())}")
    o[xbrl] = "xbrl"
    ok = xbrl & (lab[source].eq("xbrl") | (lab[source].eq(WITHDRAWAL_SOURCE) & lab[verdict].eq("withdrawn")))
    for name in own.values():
        ok |= (o == name) & lab[source].isin(EVIDENCE[name][2])
    if not ok.all():
        raise SystemExit(f"STOP: {int((~ok).sum())} label rows have a {source} that does not match their source run, e.g. "
                         f"{lab.loc[~ok, 'proposition_id'].iloc[0]}")
    return o


def _label_part(rows: pd.DataFrame, family: str, verdict: pd.Series, outcome: pd.Series) -> pd.DataFrame:
    """Standard columns of one family's proposition rows: the label store's claim fields, the family's verdict and outcome date."""
    out = rows[["proposition_id", "t0_date", "label_run_id", *CLAIM_FIELDS]].copy()
    out["family"], out["verdict"], out["resolved_at"] = family, verdict.to_numpy(), outcome.to_numpy()
    out["low"], out["high"] = rows.guided_low.to_numpy(), rows.guided_high.to_numpy()
    for c in SIDE_FIELDS:
        out[c] = None
    return out


def _scored(rows: pd.DataFrame, table: pd.DataFrame, verdict: str, family: str, counts: dict) -> pd.DataFrame:
    """The rows an evidence table's run scored (its claims' first issues); the label store's other mentions are counted and dropped."""
    first = rows.proposition_id.isin(set(table.proposition_id))
    other = counts["other_mentions_dropped"].setdefault(family, {})
    for k, v in _vc(rows.loc[~first, verdict]).items():
        other[k] = other.get(k, 0) + v
    return rows[first]


def candidates(main: pd.DataFrame, direc: pd.DataFrame, ev: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, dict]:
    """Every decided development proposition of every family, before overlaps and first issues are resolved."""
    runs = source_runs(main, direc, ev)
    mo, do = origin(main, runs), origin(direc, runs, directional=True)
    counts: dict = {"source_runs": runs, "verdicts": {}, "other_mentions_dropped": {}, "rows_decided": {}}
    parts = []
    for fam in XBRL_FAMILIES:
        d = main[(mo == "xbrl") & (main.metric_family == fam)]
        counts["verdicts"][fam] = _vc(d.verdict)
        d = d[d.verdict.isin(Y_OF)]
        parts.append(_label_part(d, fam, d.verdict, d.resolved_at))
    d = direc[do == "xbrl"]
    counts["verdicts"]["directional"] = _vc(d.dir_verdict)
    d = d[d.dir_verdict.isin(Y_OF)]
    p = _label_part(d, "directional", d.dir_verdict, d.dir_resolved_at)
    p["quantity"], p["dir_window"], p["dir_direction"] = d.dir_quantity.to_numpy(), d.dir_window.to_numpy(), d.dir_direction.to_numpy()
    p["low"], p["high"] = np.nan, np.nan                       # a directional claim has no bounds in its predicate
    parts.append(p)

    a = _scored(main[mo == "nongaap_full"], ev["nongaap_full"], "verdict", "nongaap", counts)
    b = _scored(direc[do == "nongaap_direction"], ev["nongaap_direction"], "dir_verdict", "nongaap", counts)
    counts["verdicts"]["nongaap"] = _vc(pd.concat([a.verdict, b.dir_verdict], ignore_index=True))
    a, b = a[a.verdict.isin(Y_OF)], b[b.dir_verdict.isin(Y_OF)]
    side = pd.concat([ev["nongaap_full"].assign(ng_direction=None), ev["nongaap_direction"]], ignore_index=True)
    side = side[["proposition_id", "target", "measure", "quantity", "op", "low", "high", "ng_direction"]].rename(
        columns={"target": "ng_target", "quantity": "ng_quantity", "op": "ng_op", "low": "ng_low", "high": "ng_high"})
    for rows, verdict, outcome in ((a, a.verdict, a.resolved_at), (b, b.dir_verdict, b.dir_resolved_at)):
        p = _label_part(rows, "nongaap", verdict, outcome).drop(columns=["measure", "ng_target", "ng_direction"])
        p = p.merge(side, on="proposition_id", how="left", validate="one_to_one")
        p["quantity"], p["op"], p["low"], p["high"] = p.ng_quantity, p.ng_op, _num(p.ng_low), _num(p.ng_high)   # M4-12's claim side
        parts.append(p)

    d = _scored(main[mo == "non_numeric"], ev["non_numeric"], "verdict", "non_numeric", counts)
    counts["verdicts"]["non_numeric"] = _vc(d.verdict)
    d = d[d.verdict.isin(Y_OF)]
    p = _label_part(d, "non_numeric", d.verdict, d.resolved_at)
    p["stratum"] = p.proposition_id.map(dict(zip(ev["non_numeric"].proposition_id, ev["non_numeric"].stratum)))
    p["low"], p["high"] = np.nan, np.nan                       # a non-numeric claim has no bounds
    parts.append(p)

    cols = ["proposition_id", "family", "verdict", "resolved_at", "t0_date", "label_run_id", *CLAIM_FIELDS, "low", "high", *SIDE_FIELDS]
    c = pd.concat([p.reindex(columns=cols) for p in parts], ignore_index=True)
    c["t0_date"], c["resolved_at"] = _date(c.t0_date), _date(c.resolved_at)
    c["low"], c["high"], c["extractor_tier"] = _num(c.low), _num(c.high), _num(c.extractor_tier)
    c["y"] = c.verdict.map(Y_OF).astype(int)
    counts["rows_decided"] = {f: int((c.family == f).sum()) for f in FAMILIES}
    return c, counts


def compare_evidence(main: pd.DataFrame, direc: pd.DataFrame, ev: dict[str, pd.DataFrame]) -> dict:
    """Plan M4-15 assumption 2, claim by claim: each evidence row's verdict against the label run's verdict of the same proposition
    (`not_a_development_row` when the label run has no development row for it); for equal decided verdicts, whether the outcome dates
    differ; and whether t0 differs."""
    out = {}
    for name, (verdict, ev_outcome, _) in EVIDENCE.items():
        lab = _rows_of(name, main, direc)
        outcome = "dir_resolved_at" if verdict == "dir_verdict" else "resolved_at"
        lab = lab[["proposition_id", "t0_date", verdict, outcome]].rename(
            columns={"t0_date": "t0_label", verdict: "label_verdict", outcome: "label_outcome"})
        m = ev[name][["proposition_id", "t0_date", "verdict", ev_outcome]].rename(columns={ev_outcome: "ev_outcome"}) \
            .merge(lab, on="proposition_id", how="left", validate="one_to_one")
        lv = m.label_verdict.astype(object).where(m.label_verdict.notna(), "not_a_development_row")
        evv = m.verdict.astype(object).where(m.verdict.notna(), MISSING)
        same = evv.eq(lv) & evv.isin(["fulfilled", "not_fulfilled"])
        out[name] = {"claims": int(len(m)), "evidence -> label run": _vc(evv + " -> " + lv),
                     "same_decided_verdict_outcome_date_differs": int((same & (_date(m.ev_outcome) != _date(m.label_outcome))).sum()),
                     "t0_differs": int((m.t0_label.notna() & (_date(m.t0_date) != _date(m.t0_label))).sum())}
    return out


def resolve_claims(c: pd.DataFrame, counts: dict) -> pd.DataFrame:
    """Date filters, overlaps between families and first issues: one row per claim."""
    fam_rank = {f: i for i, f in enumerate(FAMILIES)}
    late = (c.t0_date >= DEV_END) | (c.resolved_at >= DEV_END) | c.resolved_at.isna()
    counts["dropped_t0_or_outcome_from_2025_or_missing"] = {f: int((late & (c.family == f)).sum()) for f in FAMILIES}
    c = c[~late]
    early = c.resolved_at <= c.t0_date
    counts["dropped_outcome_not_after_t0"] = {f: int((early & (c.family == f)).sum()) for f in FAMILIES}
    c = c[~early].copy()

    c["rank"] = c.family.map(fam_rank)
    c = c.sort_values(["proposition_id", "rank"], kind="mergesort")
    dup = c[c.proposition_id.duplicated(keep=False)]
    multi = dup.groupby("proposition_id", sort=True).family.agg(" + ".join)
    counts["overlaps"] = {"propositions_in_more_than_one_family": int(len(multi)),
                          "by_families": {k: int(v) for k, v in multi.value_counts().sort_index().items()},
                          "kept_in": "the first family of " + " > ".join(FAMILIES)}
    c = c.drop_duplicates("proposition_id", keep="first")

    c["key"] = None
    for f, cols in KEYS.items():
        m = c.family == f
        c.loc[m, "key"] = (f + "|" + _key(c[m], cols)).to_numpy()
    g = c.groupby("key").y
    conflict = g.transform("nunique") > 1
    counts["conflicting_keys"] = {f: int(c[conflict & (c.family == f)].key.nunique()) for f in FAMILIES}
    c = c[~conflict].sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort")
    T = c.drop_duplicates("key", keep="first").copy()
    T["year"] = T.t0_date.dt.year
    T = T.sort_values(["t0_date", "cik", "proposition_id"], kind="mergesort").reset_index(drop=True).drop(columns=["rank"])
    if T.proposition_id.duplicated().any() or T.key.duplicated().any():
        raise AssertionError("a claim is in the table twice")
    if not ((T.t0_date < DEV_END) & (T.resolved_at < DEV_END) & (T.resolved_at > T.t0_date)).all():
        raise AssertionError("a row outside development reached the table")
    counts["mentions_collapsed"] = {f: int((c.family == f).sum() - (T.family == f).sum()) for f in FAMILIES}
    counts["claims"] = {f: int((T.family == f).sum()) for f in FAMILIES}
    counts["claims_by_verdict"] = {f: {k: int(v) for k, v in T[T.family == f].verdict.value_counts().sort_index().items()} for f in FAMILIES}
    q = T.quantity.astype(object).where(T.quantity.notna(), MISSING)          # no quantity: kept, the model's level "NA" (models.Prep)
    counts["claims_by_quantity"] = {f: _vc(q[T.family == f]) for f in FAMILIES}
    counts["claims_without_quantity"] = {f: int(((T.family == f) & T.quantity.isna()).sum()) for f in FAMILIES}
    counts["claims_total"] = int(len(T))
    return T


def build_table(labels: str | Path, non_numeric: str | Path, nongaap_full: str | Path = NONGAAP_FULL,
                nongaap_direction: str | Path = NONGAAP_DIRECTION) -> tuple[pd.DataFrame, dict]:
    """The multi-family development table, one row per claim, and its counts."""
    main, direc = read_labels(labels)
    ev = read_evidence(nongaap_full, nongaap_direction, non_numeric)
    c, counts = candidates(main, direc, ev)
    counts["evidence_vs_label_run"] = compare_evidence(main, direc, ev)
    counts["label_rows_read"] = {"development_main_verdict": int(len(main)), "development_directional_verdict": int(len(direc))}
    counts["label_run_id"] = sorted(set(main.label_run_id.dropna()) | set(direc.label_run_id.dropna()))
    counts["label_store"] = {c: sorted(set(main[c].dropna())) for c in RUN_COLUMNS}
    T = resolve_claims(c, counts)
    return T, counts


# ---- features (M4-15.3) ----------------------------------------------------------------------------------------------------------
def target_kind(label) -> str:
    """'FY', 'Q' or 'H' from the claim's target label (rule.LABEL); 'other' for another label; 'none' without one."""
    if label is None or (not isinstance(label, str) and pd.isna(label)) or not str(label).strip():
        return "none"
    m = LABEL.match(str(label))
    if not m:
        return "other"
    return "Q" if m.group(2) else "H" if m.group(4) else "FY"


def range_width(quantity, low, high) -> float:
    """Width of the guided range: percent of the midpoint for dollar amounts, points for rates (basis points / 100); NaN without bounds."""
    if pd.isna(low) or pd.isna(high):
        return np.nan
    if quantity in AMOUNT_QUANTITIES:
        mid = (low + high) / 2.0
        return 100.0 * (high - low) / abs(mid) if mid != 0 else np.nan
    if quantity in BPS_QUANTITIES:
        return (high - low) / 100.0
    return float(high - low)


def track_record(T: pd.DataFrame) -> pd.DataFrame:
    """For each claim: count and share fulfilled of the company's claims in `T` whose outcome date (`resolved_at`) is strictly before the
    claim's t0, over all families (`_all`) and within its family (`_family`); `known_track_*` is the latest outcome date used. A claim
    never sees its own outcome: every outcome is after its claim's t0 (checked)."""
    if (T.resolved_at <= T.t0_date).any():
        raise AssertionError("a claim's outcome date is not after its t0")
    nat = np.datetime64("NaT", "ns")
    pos = pd.Series(np.arange(len(T)), index=T.index)
    out = {}
    for scope, keys in (("all", ["cik"]), ("family", ["cik", "family"])):
        n = np.zeros(len(T), dtype=int)
        share = np.full(len(T), np.nan)
        known = np.full(len(T), nat, dtype="datetime64[ns]")
        for _, g in T.groupby(keys, sort=False):
            h = g.sort_values("resolved_at", kind="mergesort")
            out_dates = h.resolved_at.to_numpy("datetime64[ns]")
            cum_y = np.concatenate([[0.0], np.cumsum(h.y.to_numpy(float))])
            k = np.searchsorted(out_dates, g.t0_date.to_numpy("datetime64[ns]"), side="left")   # outcomes strictly before t0
            i = pos[g.index].to_numpy()
            n[i] = k
            share[i] = np.where(k > 0, cum_y[k] / np.maximum(k, 1), np.nan)
            known[i] = np.where(k > 0, out_dates[np.maximum(k - 1, 0)], nat)
        out[f"track_n_{scope}"], out[f"track_share_{scope}"], out[f"known_track_{scope}"] = n, share, known
    return pd.DataFrame(out, index=T.index)


def check_point_in_time(X: pd.DataFrame) -> None:
    """Development only, and every `known_*` date strictly before the claim's t0."""
    if not ((X.t0_date < DEV_END) & (X.resolved_at < DEV_END)).all():
        raise AssertionError("a claim outside development reached the features")
    for c in [c for c in X.columns if c.startswith("known_")]:
        k = pd.to_datetime(X[c])
        bad = k.notna() & (k >= X.t0_date)
        if bad.any():
            raise AssertionError(f"{c}: {int(bad.sum())} claims use an outcome dated on or after t0, e.g. "
                                 f"{X.loc[bad, 'proposition_id'].iloc[0]}")


def company_block(T: pd.DataFrame, dim: pd.DataFrame) -> pd.DataFrame:
    """SIC2 and fiscal quarters from t0 to the target period (`dataset.fiscal_horizon`; NaN without an FY or quarter target)."""
    fye = {c: (None if pd.isna(m) else int(m)) for c, m in zip(dim.cik, dim.fye_month)}
    cache: dict = {}

    def horizon(t0, label, cik):
        k = (t0, label, fye.get(cik))
        if k not in cache:
            ok = isinstance(label, str) and target_kind(label) in ("FY", "Q") and k[2] is not None
            cache[k] = dataset.fiscal_horizon(t0.date(), label, k[2]) if ok else np.nan
        return cache[k]
    return pd.DataFrame({"sic2": T.cik.map(dict(zip(dim.cik, dim.sic2))).to_numpy(),
                         "horizon_q": [horizon(t, lab, c) for t, lab, c in zip(T.t0_date, T.target_label, T.cik)]}, index=T.index)


def feature_lists(processed: bool) -> tuple[list[str], list[str]]:
    cats, nums = list(CATS), list(NUMS)
    if processed:
        cats, nums = cats + PROCESSED_CATS, nums + PROCESSED_NUMS
    if (set(cats) | set(nums) | {"family"}) & OUTCOME_SIDE:
        raise AssertionError("an outcome-side column is listed as a feature")
    return cats, nums


def features(T: pd.DataFrame, dim: pd.DataFrame | None = None) -> pd.DataFrame:
    """`T` with the feature columns (and `known_track_*`), checked for point in time."""
    X = T.copy()
    X["target_kind"] = T.target_label.map(target_kind)
    X["range_width"] = [range_width(q, lo, hi) for q, lo, hi in zip(T.quantity, T.low, T.high)]
    X = X.join(track_record(T))
    if dim is not None:
        X = X.join(company_block(T, dim))
    check_point_in_time(X)
    return X


# ---- models (M4-15.4) ------------------------------------------------------------------------------------------------------------
class Binary:
    """LightGBM binary classifier on `models.Prep` (numerics as float, categoricals with the training levels)."""

    def __init__(self, cats: list[str], nums: list[str]):
        self.prep = models.Prep(cats, nums)

    def fit(self, X: pd.DataFrame, y) -> "Binary":
        import lightgbm as lgb
        Z = self.prep.fit(X).transform(X)
        self.booster = lgb.LGBMClassifier(objective="binary", random_state=models.SEED, verbose=-1, n_jobs=1, **models.CONFIG) \
            .fit(Z, np.asarray(y, dtype=int)).booster_
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(self.prep.transform(X)) if len(X) else np.array([])


def _logit(p) -> np.ndarray:
    p = np.clip(np.asarray(p, dtype=float), 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def platt_fit(p, y) -> dict | None:
    """Platt scaling: logistic regression of y on logit p (C=1e4, effectively unpenalised). None with fewer than MIN_FIT rows or one class."""
    y = np.asarray(y, dtype=int)
    if len(y) < MIN_FIT or len(np.unique(y)) < 2:
        return None
    from sklearn.linear_model import LogisticRegression
    lr = LogisticRegression(C=1e4, max_iter=2000).fit(_logit(p)[:, None], y)
    return {"coef": float(lr.coef_[0][0]), "intercept": float(lr.intercept_[0])}


def platt_apply(p, c: dict | None) -> np.ndarray:
    p = np.asarray(p, dtype=float)
    return p if c is None else 1.0 / (1.0 + np.exp(-(c["coef"] * _logit(p) + c["intercept"])))


def _fittable(d: pd.DataFrame) -> bool:
    return len(d) >= MIN_FIT and d.y.nunique() == 2


def rolling(X: pd.DataFrame, cats: list[str], nums: list[str], years=dataset.FOLD_YEARS) -> tuple[pd.DataFrame, dict]:
    """Out-of-sample probabilities of every claim issued in a fold year, from every model, with each fold's fits and sizes."""
    parts, info = [], {}
    for y, f in dataset.folds(X, years).items():
        tr, ca, te = X[f["train"]], X[f["calib"]], X[f["test"]]
        known = X[f["train"] | f["calib"]]
        b0 = known.groupby("family").y.mean()
        P = pd.DataFrame(index=te.index)
        P["fold"] = y
        P["p_b0"] = te.family.map(b0).astype(float)
        fold = {"n_train": int(len(tr)), "n_calib": int(len(ca)), "n_test": int(len(te)), "families": {}}
        if _fittable(tr):
            pm = Binary(cats + ["family"], nums).fit(tr, tr.y)
            pc = platt_fit(pm.predict(ca), ca.y) if len(ca) else None
            P["p_pool_raw"] = pm.predict(te)
            P["p_pool_platt"] = platt_apply(P.p_pool_raw, pc)
            fold["pooled"] = {"fit": "lightgbm", "calibration": "platt" if pc else "raw", "platt": pc}
        else:
            P["p_pool_raw"] = P["p_pool_platt"] = P.p_b0
            fold["pooled"] = {"fit": "b0", "calibration": "b0", "platt": None}
        P["p_fam_raw"], P["p_fam_platt"], P["fam_fit"], P["fam_calibration"] = np.nan, np.nan, None, None
        for fam in FAMILIES:
            m_te = te.family == fam
            trf, caf = tr[tr.family == fam], ca[ca.family == fam]
            entry = {"n_train": int(len(trf)), "n_calib": int(len(caf)), "n_test": int(m_te.sum()),
                     "b0": None if fam not in b0 else round(float(b0[fam]), 6)}
            if _fittable(trf):
                mf = Binary(cats, nums).fit(trf, trf.y)
                c = platt_fit(mf.predict(caf), caf.y) if len(caf) else None
                raw = mf.predict(te[m_te])
                entry.update(fit="lightgbm", calibration="platt" if c else "raw", platt=c)
            else:
                raw, c = P.loc[m_te, "p_b0"].to_numpy(), None
                entry.update(fit="b0", calibration="b0", platt=None)
            if m_te.any():
                P.loc[m_te, "p_fam_raw"] = raw
                P.loc[m_te, "p_fam_platt"] = platt_apply(raw, c)
                P.loc[m_te, "fam_fit"], P.loc[m_te, "fam_calibration"] = entry["fit"], entry["calibration"]
            fold["families"][fam] = entry
        info[int(y)] = fold
        parts.append(P)
    return pd.concat(parts), info


# ---- metrics (M4-15.5) -----------------------------------------------------------------------------------------------------------
def murphy(p, y, bins: int = BINS) -> dict:
    """Murphy decomposition in `bins` equal-width bins of p (the bins of `predictor.reliability`): Brier = reliability - resolution +
    uncertainty + within_bin, where within_bin holds the within-bin variance and covariance terms that binning leaves (0 when p is
    constant within each bin)."""
    p, y = np.asarray(p, dtype=float), np.asarray(y, dtype=float)
    k = np.minimum((p * bins).astype(int), bins - 1)
    obar, rel, res = y.mean(), 0.0, 0.0
    for b in np.unique(k):
        m = k == b
        w = m.mean()
        rel += w * (p[m].mean() - y[m].mean()) ** 2
        res += w * (y[m].mean() - obar) ** 2
    unc = obar * (1 - obar)
    brier = float(np.mean((p - y) ** 2))
    return {"reliability": float(rel), "resolution": float(res), "uncertainty": float(unc), "within_bin": brier - (rel - res + unc)}


def cluster_cis(cik, cols: dict[str, np.ndarray], n: int = N_BOOT, seed: int = BOOT_SEED) -> dict[str, list[float]]:
    """Mean of each column with a company-clustered 95% interval. One set of multinomial company resamples serves every column (a paired
    comparison); the resampling is `predictor.cluster_ci`'s, without its rounding."""
    codes, uniq = pd.factorize(pd.Series(np.asarray(cik)), sort=True)
    G = len(uniq)
    w = np.bincount(codes, minlength=G).astype(float)
    W = np.random.default_rng(seed).multinomial(G, np.full(G, 1 / G), size=n)
    den = W @ w
    out = {}
    for name, v in cols.items():
        s = np.bincount(codes, weights=np.asarray(v, dtype=float), minlength=G)
        st = (W @ s) / den
        out[name] = [float(s.sum() / w.sum()), float(np.percentile(st, 2.5)), float(np.percentile(st, 97.5))]
    return out


def _r(x, k: int = 6):
    if isinstance(x, dict):
        return {a: _r(b, k) for a, b in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(b, k) for b in x]
    return round(float(x), k) if isinstance(x, (float, np.floating)) else x


def block(P: pd.DataFrame, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    """Metrics of one set of claims (a family, or all families pooled with every claim weighted equally)."""
    y = P.y.to_numpy(float)
    br = {m: (P[c].to_numpy(float) - y) ** 2 for m, c in MODELS.items()}
    diffs = {f"{m}_minus_b0": br[m] - br["b0"] for m in MODELS if m != "b0"}
    diffs.update({"pooled_minus_family_raw": br["pooled_raw"] - br["family_raw"],
                  "pooled_minus_family_platt": br["pooled_platt"] - br["family_platt"]})
    ci = cluster_cis(P.cik.to_numpy(), diffs, n_boot, seed)
    out = {"n": int(len(P)), "companies": int(P.cik.nunique()), "share_fulfilled": float(y.mean()), "models": {}, "reliability": {}}
    for m, c in MODELS.items():
        p = P[c].to_numpy(float)
        ece, rows = predictor.reliability(p, y, BINS)
        out["models"][m] = {"brier": float(br[m].mean()), "ece": ece, "auc": auc(y.astype(int), p), "murphy": murphy(p, y)}
        if m != "b0":
            out["models"][m]["brier_minus_b0 [mean, 95% low, high]"] = ci[f"{m}_minus_b0"]
        out["reliability"][m] = rows
    out["pooled_minus_family [mean, 95% low, high]"] = {"raw": ci["pooled_minus_family_raw"], "platt": ci["pooled_minus_family_platt"]}
    return _r(out)


def selection(M: dict, variant: str) -> dict:
    """ADR-0043 item 5 on one pair (`raw` or `platt`): the pooled model replaces the per-family models only if its claim-weighted Brier
    is lower with a 95% interval below 0, and no family's Brier is worse with an interval above 0."""
    key = "pooled_minus_family [mean, 95% low, high]"
    overall = M["all_families"][key][variant]
    worse = sorted(f for f, b in M["by_family"].items() if b[key][variant][1] > 0)
    lower = overall[0] < 0 and overall[2] < 0
    return {"pooled_minus_family [mean, 95% low, high]": overall, "pooled_lower_with_interval_below_0": bool(lower),
            "families_worse_with_interval_above_0": worse, "pooled_replaces_per_family": bool(lower and not worse)}


def evaluate(X: pd.DataFrame, P: pd.DataFrame, n_boot: int = N_BOOT, seed: int = BOOT_SEED) -> dict:
    """Development metrics of the rolling predictions: per family, all families pooled, by year, the selection rule and ADR-0043 item 7's
    display check (a model's Brier below b0 with an interval below 0)."""
    no_b0 = P.p_b0.isna()
    D = P[~no_b0].join(X[["proposition_id", "family", "cik", "y"]])
    M: dict = {"no_support": {"claims_without_b0": int(no_b0.sum()),
                              "by_family": {f: int((no_b0 & (X.loc[P.index, "family"] == f)).sum()) for f in FAMILIES}}}
    M["all_families"] = block(D, n_boot, seed)
    M["by_family"] = {f: block(D[D.family == f], n_boot, seed) for f in FAMILIES if (D.family == f).any()}
    M["by_year"] = {int(y): {"n": int(len(g)), "n_by_family": {f: int((g.family == f).sum()) for f in FAMILIES},
                             "brier": {m: round(float(((g[c] - g.y) ** 2).mean()), 6) for m, c in MODELS.items()}}
                    for y, g in D.groupby("fold")}
    M["by_family_year"] = {f: {int(y): {"n": int(len(g)), "brier": {m: round(float(((g[c] - g.y) ** 2).mean()), 6) for m, c in MODELS.items()}}
                               for y, g in D[D.family == f].groupby("fold")} for f in FAMILIES if (D.family == f).any()}
    M["fits"] = {f: {k: int(v) for k, v in D[D.family == f].fam_fit.value_counts().sort_index().items()} for f in FAMILIES
                 if (D.family == f).any()}
    sel = {"rule": SELECTION_RULE, "primary_platt": selection(M, "platt"), "secondary_raw": selection(M, "raw")}
    sel["decision"] = "pooled" if sel["primary_platt"]["pooled_replaces_per_family"] else "per_family"
    M["selection"] = sel
    key = "brier_minus_b0 [mean, 95% low, high]"
    M["beats_b0_with_interval_below_0"] = {g: {m: bool(b["models"][m][key][2] < 0) for m in MODELS if m != "b0"}
                                           for g, b in [("all_families", M["all_families"]), *M["by_family"].items()]}
    return M


# ---- CLI -------------------------------------------------------------------------------------------------------------------------
def _rel(p: Path) -> str:
    """A path relative to the repository root when it is inside it (run.json is committed)."""
    try:
        return str(Path(p).resolve().relative_to(split.ROOT))
    except ValueError:
        return str(p)


def run(a: argparse.Namespace) -> int:
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before = predictor.heldout_log_lines()
    T, counts = build_table(a.labels, a.non_numeric, a.nongaap_full, a.nongaap_direction)
    dim = pd.read_parquet(Path(a.processed_dir) / "dim_company.parquet") if a.processed_dir else None
    cats, nums = feature_lists(dim is not None)
    X = features(T, dim)
    print(f"table: {counts['claims']} ({time.time() - t_start:.0f} s)", flush=True)
    P, fold_info = rolling(X, cats, nums)
    M = evaluate(X, P, a.bootstrap, BOOT_SEED)
    M["folds"] = fold_info
    keep = ["proposition_id", "family", "cik", "t0_date", "resolved_at", "y"]
    X.loc[P.index, keep].join(P).reset_index(drop=True).to_parquet(out / "predictions.parquet", index=False)
    log_after = predictor.heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the run")
    import lightgbm
    import sklearn
    inputs = {"labels": a.labels, "non_numeric": a.non_numeric, "nongaap_full": a.nongaap_full, "nongaap_direction": a.nongaap_direction}
    run_rec = {
        "run_id": a.run_id or out.name, "module": "src.predict.families", "plan_tasks": list(PLAN_TASKS),
        "adr": "ADR-0043 (proposed)", "split": "development only (split.read_split 'development'; the held-out split is never requested)",
        "seed": models.SEED, "lightgbm_config": models.CONFIG, "min_fit": MIN_FIT, "bootstrap": {"draws": a.bootstrap, "seed": BOOT_SEED},
        "bins": BINS, "fold_years": list(dataset.FOLD_YEARS), "families": list(FAMILIES), "keys": KEYS,
        "features": {"categorical": cats, "numeric": nums, "pooled_adds": ["family"], "processed_dir": a.processed_dir},
        "not_used": {"tabpfn": "not on this base branch (ADR-0043 item 4)", "quarters_ahead": "empty in the label store",
                     "period_type": "filled by the resolver from the outcome's XBRL fact", "outcome_side": sorted(OUTCOME_SIDE)},
        "inputs": {k: v for k, v in inputs.items()},
        "inputs_use": {"labels": "every family's verdict and outcome date (label_store_v5)",
                       "evidence tables": "which label row is an M4-12 or M4-13 claim's first issue, and the claim-side fields the label "
                                          "store lacks; their verdicts only in counts.evidence_vs_label_run"},
        "inputs_sha256": {k: predictor.sha256(v) for k, v in inputs.items()},
        **({"dim_company_sha256": predictor.sha256(Path(a.processed_dir) / "dim_company.parquet")} if a.processed_dir else {}),
        **predictor.git_state(),
        "versions": {"python": platform.python_version(), "lightgbm": lightgbm.__version__, "scikit-learn": sklearn.__version__,
                     "pandas": pd.__version__, "numpy": np.__version__},
        "counts": {**counts, "evaluated_claims": M["all_families"]["n"],
                   "evaluated_by_family": {f: b["n"] for f, b in M["by_family"].items()}},
        "heldout_access_log": {"path": _rel(split.ACCESS_LOG), "lines_before": log_before, "lines_after": log_after},
        "seconds": round(time.time() - t_start)}
    (out / "metrics.json").write_text(json.dumps(M, indent=1) + "\n")
    (out / "run.json").write_text(json.dumps(run_rec, indent=1, default=str) + "\n")
    sel = M["selection"]
    print(f"done in {run_rec['seconds']} s -> {out}; decision: {sel['decision']} "
          f"(Platt pair: pooled - per-family {sel['primary_platt']['pooled_minus_family [mean, 95% low, high]']})")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.families")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="build the table and features, fit the rolling folds, write metrics.json, run.json, predictions.parquet")
    r.add_argument("--labels", required=True, help="label_store_v5 labels.parquet (read only through split.read_split, development)")
    r.add_argument("--non-numeric", default=NON_NUMERIC, help="M4-13 verdicts.csv: its claims and their stratum (verdicts only compared)")
    r.add_argument("--nongaap-full", default=NONGAAP_FULL, help="M4-12 claims with a magnitude: their claim-side fields (verdicts only compared)")
    r.add_argument("--nongaap-direction", default=NONGAAP_DIRECTION, help="M4-12 direction-only claims (verdicts only compared)")
    r.add_argument("--processed-dir", default=None, help="optional: the label store's processed run (dim_company: SIC2, fiscal horizon)")
    r.add_argument("--out", required=True)
    r.add_argument("--bootstrap", type=int, default=N_BOOT)
    r.add_argument("--run-id", default=None, help="default: the name of --out")
    a = ap.parse_args(argv)
    return run(a)


if __name__ == "__main__":
    raise SystemExit(main())
