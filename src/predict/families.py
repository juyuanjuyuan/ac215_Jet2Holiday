"""M4-15: P(fulfilled) at t0 for every scored family (ADR-0043), on development only, and the serving bundle of the kept models.

The revenue predictor (`predictor.py`, ADR-0028) and the M4-01 freeze do not change. The specification, including the selection rule,
was written in the work log before the first real-data run (`docs/worklog/longtimenos/1120.md`, entries "M4-15.2-15.5" and
"M4-15.7"); M4-15.3's XBRL features and M4-15.4's TabPFN before run r4 (`docs/worklog/longtimenos/1123.md`).

    uv run --project src/predict --group research python -m src.predict.families run --tabpfn \\
        --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet \\
        --non-numeric ingest_outputs/non_numeric_pilot/v3_full_merged/verdicts.csv \\
                      docs/evidence/m4/non_numeric_pilot/v3_d25c/verdicts.csv docs/evidence/m4/non_numeric_pilot/v3_d25d/verdicts.csv \\
        --nongaap-full docs/evidence/m4/nongaap_full/v1/verdicts.csv.gz docs/evidence/m4/nongaap_full/v1_d25c/verdicts.csv \\
                       docs/evidence/m4/nongaap_full/v1_d25d/verdicts.csv \\
        --nongaap-direction docs/evidence/m4/nongaap_direction/v1/verdicts.csv docs/evidence/m4/nongaap_direction/v1_d25c/verdicts.csv \\
        --processed-dir ingest_outputs/processed_local/proc_20261122_r1 \\
        --out ingest_outputs/predict_local/<run_id>

    ... families fit-bundle (the same inputs) --metrics <run>/metrics.json --out ingest_outputs/predict_local/<bundle_id>
    ... families predict --bundle <bundle dir> --labels <label run> --processed-dir <its processed run> --out <file>.parquet

M4-15.10 (longtimenos' decision of 2026-11-24, after run r4): `run ... --unified lgbm tpfn10k tpfn25 tpfn35` (with
`--tabpfn25-checkpoint`, `--tabpfn35-checkpoint`) adds one unified model for every family (`family` among the categoricals), each with
four calibrations (UNIFIED_CALIBRATIONS: raw p; one Platt map; a shared slope with an intercept per family, `fint`; one Platt map per
family, `fplatt`):
  unified_lgbm     LightGBM on all training claims
  unified_tpfn10k  TabPFN v2 on at most UNIFIED_TPFN_ROWS training claims (`pooled_subsample`: families under a common cap whole)
  unified_tpfn25   TabPFN 2.5 on all training claims, from a local checkpoint (LARGE_TABPFN)
  unified_tpfn35   TabPFN 3.5 on all training claims, from a local checkpoint (LARGE_TABPFN)
`combine` evaluates several runs of the same table together (runs with different unified variants, in parallel on one machine).
`selection_by_performance` keeps the variant with the lowest claim-weighted Brier over all families (PERFORMANCE_RULE), and
`fit-bundle` bundles it by default (`--variant` overrides); `predict` applies a unified bundle's calibration.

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
  Each evidence argument may list several files, one per reader run the label run used (the full runs and those of the companies
  that came back later); they are concatenated, and a proposition in two files stops the build. A verdict from any other source run
  stops the build (`origin`).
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
- With `--processed-dir` holding `fin_periods.parquet` (M4-15.3, `xbrl_block`), from first-reported XBRL values whose known date is
  strictly before t0, periods with `period_status` `ok` only, each from the latest such period:
    size_log_revenue  log10 of the company's fiscal-year revenue (every family)
    hist_fy_yoy       the claim's XBRL measure (revenue, gross margin or capex: its family, or a directional claim's metric family),
                      its fiscal-year change against the year before: `revenue_yoy`, `gm_yoy_delta` or `capex_yoy` (NaN otherwise)
    hist_q_yoy        the same on the latest quarter (against the same quarter a year before)
    hist_level        the measure's fiscal-year level: gross margin, or capex over revenue of the same year (NaN for revenue)
  Revenue values flagged `revenue_concept_suspect` and gross-margin or capex values whose status is not `resolved` are left out.
  `known_xbrl_size` and `known_xbrl_hist` hold the latest known date used; `check_point_in_time` asserts they are before t0.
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
No tuning. With `--tabpfn` (ADR-0043 item 4, M4-15.4): every fit (a family's or the pooled one) with at most TABPFN_MAX_ROWS training
claims is TabPFN v2 with its public weights on CPU (`TabPFNBinary`, defaults, seed `models.SEED`), the others LightGBM as above. The
LightGBM-only per-family models of the earlier runs are kept as a reported variant:
  family_lgbm_raw, family_lgbm_platt   per family, LightGBM whatever the size (equal to family_raw / family_platt without --tabpfn)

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

Serving bundle (M4-15.8, `fit-bundle`): the variant the run's selection kept (per family or pooled; the Platt models), fitted as a
2025 fold would be: trained on development claims resolved before 2024-01-01 and Platt-calibrated on those resolved in 2024, so every
development claim is used and the protocol is the evaluated one (no in-sample calibration). Its record is `run.json`. Per family
it stores the model (a LightGBM booster, or TabPFN's training context, which `predict` refits: TabPFN keeps its data, no weights are
stored), the Platt map, the base rate with its Wilson 95% interval and n over all the family's development claims, and whether the
family's probability is shown (ADR-0043 item 7: the kept model's Brier below b0 with an interval below 0 in the run's metrics; else the
base rate is shown). `track.parquet` holds the development claims' company, family, outcome date and y, for the live claims' track
record. No licensed input, so the bundle can be published.

`predict` scores the open claims of a label run at t0, one row per open mention, into `<out>/predictions_families.parquet`
(PREDICT_COLUMNS, the API's table) with `<out>/run.json`: revenue, gross margin and capex claims whose main verdict is
`not_yet_reported` (`split.read_split(..., "live")`), and directional claims whose directional verdict is (a proposition in both is
scored once, in the first family of FAMILIES). `first_issue_id` is the first issue under the family's key (KEYS) among those mentions;
a family the bundle could not fit gets its base rate as `p_fulfilled` and is not shown. Non-GAAP and non-numeric claims are not scored: the label store does not mark which of
them are open (their XBRL reason is `non_gaap_basis` or a missing metric). The track record of a live claim counts development claims
only (the held-out split is never read); its XBRL features are those known before its t0.

`m415_families_20261120_r1` read its non-GAAP and non-numeric verdicts from the evidence tables (code at commit 7d9eabc).
"""
from __future__ import annotations

import argparse
import json
import os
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
PLAN_TASKS = ("M4-15.2", "M4-15.3", "M4-15.4", "M4-15.5", "M4-15.10")
BUNDLE_TASKS = ("M4-15.8", "M4-15.10")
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
XBRL_MEASURES = ("revenue", "gross_margin", "capex")                 # families whose measure has first-reported XBRL values
XBRL_NUMS = ["size_log_revenue", "hist_fy_yoy", "hist_q_yoy", "hist_level"]
TABPFN_MAX_ROWS = 10_000                                           # ADR-0043 item 4: TabPFN for fits with at most this many rows
TABPFN_ENV = {"TABPFN_MODEL_VERSION": "v2", "TABPFN_NO_BROWSER": "1", "TABPFN_ALLOW_CPU_LARGE_DATASET": "1",
              "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}   # as src/predict/points.py on the M4-01 line
UNIFIED_VARIANTS = ("lgbm", "tpfn10k", "tpfn25", "tpfn35")        # M4-15.10: one model for every family
UNIFIED_TPFN_ROWS = 10_000                                         # tpfn10k: TabPFN v2 on at most this many training claims
LARGE_TABPFN = {                                                   # M4-15.10: unified variants on newer TabPFN weights; max_rows is the
    "tpfn25": {"kind": "tabpfn25", "weights": "v2.5", "model_version": "V2_5", "max_rows": 50_000,   # weights' inference config
               "license": "tabpfn-2.5-license-v1.1", "option": "--tabpfn25-checkpoint"},
    "tpfn35": {"kind": "tabpfn35", "weights": "v3.5", "model_version": "V3_5", "max_rows": 1_000_000,
               "license": "tabpfn-3-5-license-v1.0", "option": "--tabpfn35-checkpoint"}}
LARGE_KINDS = {spec["kind"]: v for v, spec in LARGE_TABPFN.items()}   # bundle kind -> variant
BUNDLE_TRAIN_END, BUNDLE_CALIB_END = pd.Timestamp(2024, 1, 1), pd.Timestamp(2025, 1, 1)   # the bundle's fit: a 2025 fold's split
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
          "pooled_platt": "p_pool_platt", "family_lgbm_raw": "p_fam_lgbm_raw", "family_lgbm_platt": "p_fam_lgbm_platt"}
MIN_FIT = models.MIN_CALIB                                       # 30: the repository's minimum support for a fitted group (ADR-0028)
N_BOOT, BOOT_SEED = 1000, 20261104
BINS = predictor.REL_BINS
SELECTION_RULE = ("The per-family models are the default. The pooled model replaces them only if its claim-weighted Brier is lower with "
                  "a paired, company-clustered 95% interval below 0, and no family's Brier is worse with an interval above 0 "
                  "(ADR-0043 item 5). Applied to the Platt pair; the raw pair is a secondary reading.")
UNIFIED_CALIBRATIONS = ("raw", "platt", "fint", "fplatt")          # M4-15.10: how a unified model's p is calibrated (`calibration_fit`)
UNIFIED_MODELS = {f"unified_{v}_{c}": f"p_uni_{v}_{c}" for v in UNIFIED_VARIANTS for c in UNIFIED_CALIBRATIONS}
PERFORMANCE_RULE = ("M4-15.10, longtimenos' decision of 2026-11-24 (made after run r4): the variant with the lowest claim-weighted Brier "
                    "over all families is kept, among the run's per-family, pooled and unified variants a bundle can serve "
                    "(BUNDLE_VARIANTS; not the LightGBM-only per-family variant kept for comparison); each family's paired "
                    "difference from the per-family Platt model is reported. ADR-0043 item 7 still decides, per family, whether the "
                    "kept variant's probability is shown.")
BUNDLE_VARIANTS = ("family_platt", "family_raw", "pooled_platt", "pooled_raw", *UNIFIED_MODELS)


def models_of(P: pd.DataFrame) -> dict[str, str]:
    """MODELS plus the unified variants (M4-15.10) whose columns the rolling run wrote."""
    return {**MODELS, **{m: c for m, c in UNIFIED_MODELS.items() if c in P.columns}}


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


def paths_of(p) -> list[str]:
    """One path or a list of paths, as a list of strings."""
    return [str(x) for x in (p if isinstance(p, (list, tuple)) else [p])]


def read_evidence(nongaap_full, nongaap_direction, non_numeric) -> dict[str, pd.DataFrame]:
    """The M4-12 and M4-13 evidence tables, keyed by EVIDENCE's names (strings; one row per scored claim). Each argument is one file or
    a list of files (one per reader run of the label run), concatenated; a proposition in two files stops."""
    def cat(paths, cols):
        return pd.concat([pd.read_csv(p, dtype=str, usecols=cols) for p in paths_of(paths)], ignore_index=True)
    ev = {"nongaap_full": cat(nongaap_full, NONGAAP_COLUMNS),
          "nongaap_direction": cat(nongaap_direction, NONGAAP_COLUMNS + ["direction"]).rename(columns={"direction": "ng_direction"}),
          "non_numeric": cat(non_numeric, NON_NUMERIC_COLUMNS)}
    for name, d in ev.items():
        if d.proposition_id.duplicated().any():
            raise SystemExit(f"STOP: {name} repeats a proposition_id")
    return ev


def _rows_of(name: str, main: pd.DataFrame, direc: pd.DataFrame) -> pd.DataFrame:
    """The label rows on which an evidence table's verdict lives: the directional reader's for M4-12's direction run, else the main one's."""
    return direc if EVIDENCE[name][0] == "dir_verdict" else main


def source_runs(main: pd.DataFrame, direc: pd.DataFrame, ev: dict[str, pd.DataFrame],
                n_files: dict[str, int] | None = None) -> dict[str, list[str]]:
    """Each evidence table's run ids in the label store: the `source_run` values on the label rows of its claims (none when no claim of
    the table set a development verdict). Stops when a table's rows carry more run ids than the table has files, or two tables share
    one."""
    out = {}
    for name, d in ev.items():
        lab = _rows_of(name, main, direc)
        r = [str(x) for x in sorted(lab.loc[lab.proposition_id.isin(set(d.proposition_id)), "source_run"].dropna().unique())]
        if len(r) > (n_files or {}).get(name, 1):
            raise SystemExit(f"STOP: the label rows of {name}'s claims carry {len(r)} source runs: {r}")
        out[name] = r
    named = [r for v in out.values() for r in v]
    if len(set(named)) < len(named):
        raise SystemExit(f"STOP: two evidence tables share a source run: {out}")
    return out


def origin(lab: pd.DataFrame, runs: dict[str, list[str]], directional: bool = False) -> pd.Series:
    """Which source set each row's main verdict (or, with `directional`, its `dir_verdict`): 'xbrl' (the XBRL rule, or a withdrawal of
    its verdict) or the evidence table whose run did. Stops on a verdict of a run that is no evidence table's, and on an 'xbrl' row whose
    verdict source is neither XBRL nor a withdrawal."""
    verdict = "dir_verdict" if directional else "verdict"
    source = f"{verdict}_source" if directional else "verdict_source"
    own = {r: n for n in EVIDENCE if EVIDENCE[n][0] == verdict for r in runs[n]}
    others = {r for n in EVIDENCE if EVIDENCE[n][0] != verdict for r in runs[n]}  # runs that set the other verdict leave this one XBRL's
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


def candidates(main: pd.DataFrame, direc: pd.DataFrame, ev: dict[str, pd.DataFrame],
               n_files: dict[str, int] | None = None) -> tuple[pd.DataFrame, dict]:
    """Every decided development proposition of every family, before overlaps and first issues are resolved."""
    runs = source_runs(main, direc, ev, n_files)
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


def build_table(labels: str | Path, non_numeric, nongaap_full=NONGAAP_FULL, nongaap_direction=NONGAAP_DIRECTION) -> tuple[pd.DataFrame, dict]:
    """The multi-family development table, one row per claim, and its counts. Each evidence argument is a path or a list of paths."""
    main, direc = read_labels(labels)
    ev = read_evidence(nongaap_full, nongaap_direction, non_numeric)
    n_files = {"nongaap_full": len(paths_of(nongaap_full)), "nongaap_direction": len(paths_of(nongaap_direction)),
               "non_numeric": len(paths_of(non_numeric))}
    c, counts = candidates(main, direc, ev, n_files)
    counts["evidence_rows"] = {k: int(len(v)) for k, v in ev.items()}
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


def track_record(T: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """For each claim: count and share fulfilled of the company's claims in `T` (or in `history`: the development claims, for live claims)
    whose outcome date (`resolved_at`) is strictly before the claim's t0, over all families (`_all`) and within its family (`_family`);
    `known_track_*` is the latest outcome date used. A claim never sees its own outcome: every outcome is after its claim's t0
    (checked when `history` is not given)."""
    if history is None:
        if (T.resolved_at <= T.t0_date).any():
            raise AssertionError("a claim's outcome date is not after its t0")
        history = T
    nat = np.datetime64("NaT", "ns")
    pos = pd.Series(np.arange(len(T)), index=T.index)
    out = {}
    for scope, keys in (("all", ["cik"]), ("family", ["cik", "family"])):
        n = np.zeros(len(T), dtype=int)
        share = np.full(len(T), np.nan)
        known = np.full(len(T), nat, dtype="datetime64[ns]")
        past = {k: h.sort_values("resolved_at", kind="mergesort") for k, h in history.groupby(keys, sort=False)}
        for k, g in T.groupby(keys, sort=False):
            h = past.get(k)
            if h is None:
                continue
            out_dates = h.resolved_at.to_numpy("datetime64[ns]")
            cum_y = np.concatenate([[0.0], np.cumsum(h.y.to_numpy(float))])
            k = np.searchsorted(out_dates, g.t0_date.to_numpy("datetime64[ns]"), side="left")   # outcomes strictly before t0
            i = pos[g.index].to_numpy()
            n[i] = k
            share[i] = np.where(k > 0, cum_y[k] / np.maximum(k, 1), np.nan)
            known[i] = np.where(k > 0, out_dates[np.maximum(k - 1, 0)], nat)
        out[f"track_n_{scope}"], out[f"track_share_{scope}"], out[f"known_track_{scope}"] = n, share, known
    return pd.DataFrame(out, index=T.index)


def check_point_in_time(X: pd.DataFrame, live: bool = False) -> None:
    """Development only (or, with `live`, open claims issued from 2025), and every `known_*` date strictly before the claim's t0."""
    if live:
        if not (X.t0_date >= DEV_END).all():
            raise AssertionError("a development claim reached the live features")
    elif not ((X.t0_date < DEV_END) & (X.resolved_at < DEV_END)).all():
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


def latest_known(keys: pd.DataFrame, rows: pd.DataFrame) -> pd.DataFrame:
    """For each row of `keys` (cik, t0_date): `value` and `known` of the latest period (by `period_end`) among the company's `rows` whose
    known date is strictly before t0; NaN / NaT when there is none. `rows`: cik, period_end, known, value."""
    r = rows.dropna(subset=["known", "value", "period_end"]).copy()
    r["known"], r["period_end"] = _date(r.known), _date(r.period_end)
    r = r.dropna(subset=["known", "period_end"]).sort_values(["cik", "known", "period_end"], kind="mergesort")
    state = []                                          # after each known date: the latest period known so far
    for cik, g in r.groupby("cik", sort=False):
        best_end, best_val, best_known = pd.NaT, np.nan, pd.NaT
        for known, end, val in zip(g.known, g.period_end, g.value):
            if pd.isna(best_end) or end > best_end:
                best_end, best_val, best_known = end, val, known
            state.append((cik, known, best_val, best_known))
    S = pd.DataFrame(state, columns=["cik", "at", "value", "known"])
    S["at"], S["known"] = _date(S["at"]), _date(S["known"])
    K = keys[["cik", "t0_date"]].copy()
    K["_i"], K["t0_date"] = np.arange(len(K)), _date(K.t0_date)
    K["cik"], S["cik"] = K.cik.astype(str), S.cik.astype(str)
    m = pd.merge_asof(K.sort_values("t0_date", kind="mergesort"), S.sort_values("at", kind="mergesort"), left_on="t0_date",
                      right_on="at", by="cik", direction="backward", allow_exact_matches=False).sort_values("_i")
    return pd.DataFrame({"value": m.value.to_numpy(float), "known": _date(m.known).to_numpy()}, index=keys.index)


def xbrl_block(T: pd.DataFrame, fin: pd.DataFrame) -> pd.DataFrame:
    """M4-15.3: company size and the claim's XBRL measure history at t0, from first-reported values known strictly before t0 (see the
    module docstring); `known_xbrl_size` / `known_xbrl_hist` are the latest known dates used."""
    f = fin[fin.period_status.eq("ok")].copy()
    f["cik"] = f.cik.astype(str)
    rev_ok = f.revenue_first_reported.gt(0) & ~f.revenue_concept_suspect.fillna(False).astype(bool)
    gm_ok = f.gm_status.eq("resolved")
    cx_ok = f.capex_status.eq("resolved") & ~f.capex_concept_suspect.fillna(False).astype(bool)
    fy, q = f.period_type.eq("FY"), f.period_type.eq("Q")

    def part(mask, value, known):
        return pd.DataFrame({"cik": f.cik[mask], "period_end": f.period_end[mask], "value": value[mask], "known": known[mask]})
    keys = T[["cik", "t0_date"]]
    out = pd.DataFrame(index=T.index)
    s = latest_known(keys, part(fy & rev_ok, np.log10(f.revenue_first_reported.where(rev_ok)), f.known_date_revenue))
    out["size_log_revenue"], out["known_xbrl_size"] = s.value, s.known
    measure = T.family.where(T.family.isin(XBRL_MEASURES), T.metric_family.where(T.family.eq("directional")))
    measure = measure.where(measure.isin(XBRL_MEASURES))
    yoy = {"revenue": (rev_ok, f.revenue_yoy, f.known_date_yoy), "gross_margin": (gm_ok, f.gm_yoy_delta, f.known_date_gm_yoy),
           "capex": (cx_ok, f.capex_yoy, f.known_date_capex_yoy)}
    cx_known = pd.concat([_date(f.known_date_capex), _date(f.known_date_revenue)], axis=1).max(axis=1, skipna=False)
    level = {"gross_margin": (gm_ok, f.gross_margin, f.known_date_gm),
             "capex": (cx_ok & rev_ok, f.capex_first_reported / f.revenue_first_reported, cx_known)}
    for c in ("hist_fy_yoy", "hist_q_yoy", "hist_level"):
        out[c] = np.nan
    known = pd.Series(pd.NaT, index=T.index, dtype="datetime64[ns]")
    for m in XBRL_MEASURES:
        rows = measure.eq(m)
        if not rows.any():
            continue
        ok, val, kn = yoy[m]
        parts = [("hist_fy_yoy", latest_known(keys[rows], part(fy & ok, val, kn))),
                 ("hist_q_yoy", latest_known(keys[rows], part(q & ok, val, kn)))]
        if m in level:
            ok, val, kn = level[m]
            parts.append(("hist_level", latest_known(keys[rows], part(fy & ok, val, kn))))
        for c, r in parts:
            out.loc[rows, c] = r.value.to_numpy()
            known.loc[rows] = pd.concat([known.loc[rows], r.known], axis=1).max(axis=1)
    out["known_xbrl_hist"] = known
    return out


def feature_lists(processed: bool, xbrl: bool = False) -> tuple[list[str], list[str]]:
    cats, nums = list(CATS), list(NUMS)
    if processed:
        cats, nums = cats + PROCESSED_CATS, nums + PROCESSED_NUMS
    if xbrl:
        nums = nums + XBRL_NUMS
    if (set(cats) | set(nums) | {"family"}) & OUTCOME_SIDE:
        raise AssertionError("an outcome-side column is listed as a feature")
    return cats, nums


def features(T: pd.DataFrame, dim: pd.DataFrame | None = None, fin: pd.DataFrame | None = None,
             history: pd.DataFrame | None = None) -> pd.DataFrame:
    """`T` with the feature columns (and `known_track_*`, `known_xbrl_*`), checked for point in time. With `history` (the development
    claims' cik, family, resolved_at and y), `T` holds live claims and their track record counts `history` only."""
    X = T.copy()
    X["target_kind"] = T.target_label.map(target_kind)
    X["range_width"] = [range_width(q, lo, hi) for q, lo, hi in zip(T.quantity, T.low, T.high)]
    X = X.join(track_record(T, history))
    if dim is not None:
        X = X.join(company_block(T, dim))
    if fin is not None:
        X = X.join(xbrl_block(T, fin))
    check_point_in_time(X, live=history is not None)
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


TORCH_THREADS: int | None = None                                  # set by --threads; applied when TabPFN is first built


def tabpfn_classifier(cat_idx: list[int], seed: int):
    """TabPFN v2 with its public weights on CPU (no account, browser or token), defaults; as `points.tabpfn_classifier` (M4-01 line).
    torch is imported only here (with LightGBM in the same process on macOS, two OpenMP runtimes can crash; the tests use a stub)."""
    for k, v in TABPFN_ENV.items():
        os.environ.setdefault(k, v)
    import torch
    if TORCH_THREADS:
        torch.set_num_threads(TORCH_THREADS)
    from tabpfn import TabPFNClassifier
    from tabpfn.constants import ModelVersion
    return TabPFNClassifier.create_default_for_version(ModelVersion.V2, device="cpu", categorical_features_indices=cat_idx,
                                                       random_state=seed, n_estimators="auto", n_preprocessing_jobs=1)


TABPFN_CHECKPOINTS: dict[str, str] = {}                           # LARGE_TABPFN variant -> local checkpoint, set by its option


def large_tabpfn_classifier(variant: str, cat_idx: list[int], seed: int):
    """TabPFN 2.5 or 3.5 (LARGE_TABPFN[variant]) on CPU from its local checkpoint, defaults (M4-15.10). Each checkpoint was downloaded
    once, after longtimenos accepted Prior Labs' license; a run reads only the file, with no account, browser or token."""
    spec = LARGE_TABPFN[variant]
    for k, v in TABPFN_ENV.items():
        os.environ.setdefault(k, v)
    path = TABPFN_CHECKPOINTS.get(variant)
    if not path or not Path(path).is_file():
        raise SystemExit(f"STOP: {spec['option']} must name the downloaded TabPFN {spec['weights']} checkpoint")
    import torch
    if TORCH_THREADS:
        torch.set_num_threads(TORCH_THREADS)
    from tabpfn import TabPFNClassifier
    from tabpfn.constants import ModelVersion
    return TabPFNClassifier.create_default_for_version(getattr(ModelVersion, spec["model_version"]), model_path=path, device="cpu",
                                                       categorical_features_indices=cat_idx, random_state=seed, n_estimators="auto",
                                                       n_preprocessing_jobs=1)


class TabPFNBinary:
    """TabPFN on the columns `Binary` uses: numerics as float (NaN kept), then categoricals ordinal-coded with the training levels (an
    unseen level is NaN) and declared categorical. A column without variation in the training context is settled from the context alone,
    as `points.TabPFNKind` does since 2026-11-18, so a row's probability never depends on the other rows predicted with it: an all-missing
    or single-valued numeric is dropped, a single value with missing values becomes its missing indicator, a one-level categorical is
    dropped. `factory(cat_idx, seed)` returns the classifier (tests pass a stub). TabPFN keeps its training rows: `context()` is what a
    bundle stores, and `refit` rebuilds the model from it."""

    def __init__(self, cats: list[str], nums: list[str], factory=None, seed: int = models.SEED):
        self.cats0, self.nums0, self.factory, self.seed = list(cats), list(nums), factory or tabpfn_classifier, seed

    def _settle(self, X: pd.DataFrame) -> None:
        self.dropped, self.indicators = [], []
        for c in self.nums0:
            v = X[c].astype(float)
            k = v.nunique(dropna=True)
            if k == 0 or (k == 1 and not v.isna().any()):
                self.dropped.append(c)
            elif k == 1:
                self.indicators.append(c)
        self.dropped += [c for c in self.cats0 if models._text(X[c]).nunique() <= 1]
        self.nums = [c for c in self.nums0 if c not in self.dropped]
        self.cats = [c for c in self.cats0 if c not in self.dropped]

    def _design(self, X: pd.DataFrame) -> np.ndarray:
        Z = X[self.nums].astype(float)
        if self.indicators:
            Z = Z.assign(**{c: Z[c].isna().astype(float) for c in self.indicators})
        cols = [Z.to_numpy()] + [models._text(X[c]).map(self.levels[c]).astype(float).to_numpy()[:, None] for c in self.cats]
        return np.column_stack(cols) if cols else np.empty((len(X), 0))

    def fit(self, X: pd.DataFrame, y) -> "TabPFNBinary":
        self._settle(X)
        self.levels = {c: {v: i for i, v in enumerate(sorted(models._text(X[c]).unique()))} for c in self.cats}
        self.train_X, self.train_y = X[self.cats0 + self.nums0].reset_index(drop=True), np.asarray(y, dtype=int)
        self.clf = self.factory(list(range(len(self.nums), len(self.nums) + len(self.cats))), self.seed)
        self.clf.fit(self._design(X), self.train_y)
        if list(self.clf.classes_) != [0, 1]:
            raise AssertionError(f"classes {list(self.clf.classes_)}")
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return self.clf.predict_proba(self._design(X))[:, 1] if len(X) else np.array([])

    def context(self) -> pd.DataFrame:
        return self.train_X.assign(y=self.train_y)


def fit_binary(tr: pd.DataFrame, cats: list[str], nums: list[str], tabpfn=None) -> tuple[object, str]:
    """ADR-0043 item 4: TabPFN (`tabpfn` is its factory) when the fit has at most TABPFN_MAX_ROWS rows, else LightGBM; LightGBM only
    when `tabpfn` is None. Returns the fitted model and 'tabpfn' or 'lightgbm'."""
    if tabpfn is not None and len(tr) <= TABPFN_MAX_ROWS:
        return TabPFNBinary(cats, nums, factory=tabpfn).fit(tr, tr.y), "tabpfn"
    return Binary(cats, nums).fit(tr, tr.y), "lightgbm"


def pooled_subsample(tr: pd.DataFrame, max_rows: int, seed: int = models.SEED) -> pd.DataFrame:
    """At most `max_rows` of `tr` (M4-15.10's tpfn10k): every family gets min(its size, c) rows, with c the largest common cap that fits,
    so the smaller families are kept whole and the larger ones are sampled down to c (seeded, original order kept)."""
    if len(tr) <= max_rows:
        return tr
    sizes = tr.family.value_counts()
    lo, hi = 0, int(sizes.max())
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if int(sizes.clip(upper=mid).sum()) <= max_rows:
            lo = mid
        else:
            hi = mid - 1
    parts = [g if len(g) <= lo else g.sample(n=lo, random_state=seed) for _, g in tr.groupby("family", sort=True)]
    return pd.concat(parts).sort_index()


def fit_unified(variant: str, tr: pd.DataFrame, cats: list[str], nums: list[str], tabpfn=None, large=None) -> tuple[object, str]:
    """M4-15.10's unified model on `tr` (every family; `cats` include `family`): LightGBM ('lgbm'), TabPFN v2 on at most
    UNIFIED_TPFN_ROWS rows ('tpfn10k', `tabpfn` is its factory) or TabPFN 2.5 / 3.5 ('tpfn25', 'tpfn35'; `large` maps them to
    their factories)."""
    if variant == "lgbm":
        return Binary(cats, nums).fit(tr, tr.y), "lightgbm"
    if variant == "tpfn10k":
        if tabpfn is None:
            raise SystemExit("STOP: the unified TabPFN v2 variant needs --tabpfn")
        if len(tr) > UNIFIED_TPFN_ROWS:
            raise AssertionError(f"tpfn10k got {len(tr)} rows; pooled_subsample caps them at {UNIFIED_TPFN_ROWS}")
        return TabPFNBinary(cats, nums, factory=tabpfn).fit(tr, tr.y), "tabpfn"
    if variant in LARGE_TABPFN:
        spec, factory = LARGE_TABPFN[variant], (large or {}).get(variant)
        if factory is None:
            raise SystemExit(f"STOP: the unified TabPFN {spec['weights']} variant needs {spec['option']}")
        if len(tr) > spec["max_rows"]:
            raise AssertionError(f"{variant} got {len(tr)} rows, above TabPFN {spec['weights']}'s range of {spec['max_rows']}")
        return TabPFNBinary(cats, nums, factory=factory).fit(tr, tr.y), spec["kind"]
    raise ValueError(f"unknown unified variant {variant!r}")


FINT_C = 1.0                                                       # fint: L2 penalty (C) on the slope and the family intercepts


def calibration_fit(kind: str, raw_ca: np.ndarray, ca: pd.DataFrame):
    """A unified model's calibration (UNIFIED_CALIBRATIONS), fitted on its raw p of the calibration claims `ca`:
      raw     none
      platt   one Platt map for every family (`platt_fit`)
      fint    one logistic regression of y on logit p and one indicator per family (L2 penalty C=FINT_C on the slope and the indicators,
              the shared intercept unpenalised): a shared slope, and family intercepts that shrink to the shared one when a family has
              few calibration claims (with thousands of calibration claims the slope's penalty is negligible)
      fplatt  one Platt map per family, on that family's calibration claims (raw p kept for a family under MIN_FIT claims)
    None means the raw p is kept."""
    y = ca.y.to_numpy(int)
    if kind == "raw":
        return None
    if kind == "platt":
        return platt_fit(raw_ca, y)
    if kind == "fplatt":
        return {fam: (platt_fit(raw_ca[m], y[m]) if m.any() else None) for fam in FAMILIES
                for m in [(ca.family == fam).to_numpy()]}
    if kind == "fint":
        if len(y) < MIN_FIT or len(np.unique(y)) < 2:
            return None
        from sklearn.linear_model import LogisticRegression
        fam = ca.family.to_numpy()
        Z = np.column_stack([_logit(raw_ca)] + [(fam == f).astype(float) for f in FAMILIES])
        lr = LogisticRegression(C=FINT_C, max_iter=5000).fit(Z, y)
        w = lr.coef_[0]
        return {"coef": float(w[0]), "intercept": float(lr.intercept_[0]), "family": {f: float(w[i + 1]) for i, f in enumerate(FAMILIES)},
                "penalty_C": FINT_C}
    raise ValueError(f"unknown calibration {kind!r}")


def calibration_apply(kind: str, raw: np.ndarray, family: pd.Series, cal) -> np.ndarray:
    raw = np.asarray(raw, dtype=float)
    if kind == "raw" or cal is None:
        return raw.copy()
    if kind == "platt":
        return platt_apply(raw, cal)
    fam = family.to_numpy()
    if kind == "fplatt":
        out = raw.copy()
        for f, c in cal.items():
            m = fam == f
            if m.any():
                out[m] = platt_apply(out[m], c)
        return out
    if kind == "fint":
        off = np.array([cal["family"].get(f, 0.0) for f in fam], dtype=float)
        return 1.0 / (1.0 + np.exp(-(cal["coef"] * _logit(raw) + cal["intercept"] + off)))
    raise ValueError(f"unknown calibration {kind!r}")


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


def rolling(X: pd.DataFrame, cats: list[str], nums: list[str], years=dataset.FOLD_YEARS, tabpfn=None,
            log=None, unified: tuple[str, ...] = (), large=None) -> tuple[pd.DataFrame, dict]:
    """Out-of-sample probabilities of every claim issued in a fold year, from every model, with each fold's fits and sizes. `tabpfn`:
    the TabPFN factory (ADR-0043 item 4) or None for LightGBM only; `unified`: M4-15.10's unified variants to add (UNIFIED_VARIANTS;
    `large` maps 'tpfn25' and 'tpfn35' to their factories); `log(str)` reports progress."""
    parts, info = [], {}
    for y, f in dataset.folds(X, years).items():
        t_fold = time.time()
        tr, ca, te = X[f["train"]], X[f["calib"]], X[f["test"]]
        known = X[f["train"] | f["calib"]]
        b0 = known.groupby("family").y.mean()
        P = pd.DataFrame(index=te.index)
        P["fold"] = y
        P["p_b0"] = te.family.map(b0).astype(float)
        fold = {"n_train": int(len(tr)), "n_calib": int(len(ca)), "n_test": int(len(te)), "families": {}}
        if _fittable(tr):
            pm, kind = fit_binary(tr, cats + ["family"], nums, tabpfn)
            pc = platt_fit(pm.predict(ca), ca.y) if len(ca) else None
            P["p_pool_raw"] = pm.predict(te)
            P["p_pool_platt"] = platt_apply(P.p_pool_raw, pc)
            fold["pooled"] = {"fit": kind, "calibration": "platt" if pc else "raw", "platt": pc}
        else:
            P["p_pool_raw"] = P["p_pool_platt"] = P.p_b0
            fold["pooled"] = {"fit": "b0", "calibration": "b0", "platt": None}
        fold["unified"] = {}
        for v in unified:                                   # M4-15.10: one model for every family, with its calibrations
            t_u = time.time()
            tr_u = pooled_subsample(tr, UNIFIED_TPFN_ROWS) if v == "tpfn10k" else tr
            if not _fittable(tr_u):
                for k in UNIFIED_CALIBRATIONS:
                    P[f"p_uni_{v}_{k}"] = P.p_b0
                fold["unified"][v] = {"fit": "b0", "n_train": int(len(tr_u)), "calibration": {}}
                continue
            mu, kind = fit_unified(v, tr_u, cats + ["family"], nums, tabpfn, large)
            both = np.asarray(mu.predict(pd.concat([te, ca])), dtype=float)   # one call: TabPFN reads its training rows once
            raw_te, raw_ca = both[:len(te)], both[len(te):]
            cals = {k: (calibration_fit(k, raw_ca, ca) if len(ca) else None) for k in UNIFIED_CALIBRATIONS}
            for k in UNIFIED_CALIBRATIONS:
                P[f"p_uni_{v}_{k}"] = calibration_apply(k, raw_te, te.family, cals[k])
            fold["unified"][v] = {"fit": kind, "n_train": int(len(tr_u)),
                                  "n_train_by_family": {f: int((tr_u.family == f).sum()) for f in FAMILIES},
                                  "calibration": {k: c for k, c in cals.items() if k != "raw"}, "seconds": round(time.time() - t_u)}
        for c in ("p_fam_raw", "p_fam_platt", "p_fam_lgbm_raw", "p_fam_lgbm_platt"):
            P[c] = np.nan
        P["fam_fit"], P["fam_calibration"] = None, None
        for fam in FAMILIES:
            m_te = te.family == fam
            trf, caf = tr[tr.family == fam], ca[ca.family == fam]
            entry = {"n_train": int(len(trf)), "n_calib": int(len(caf)), "n_test": int(m_te.sum()),
                     "b0": None if fam not in b0 else round(float(b0[fam]), 6)}
            if _fittable(trf):
                mf, kind = fit_binary(trf, cats, nums, tabpfn)
                c = platt_fit(mf.predict(caf), caf.y) if len(caf) else None
                raw = mf.predict(te[m_te])
                entry.update(fit=kind, calibration="platt" if c else "raw", platt=c)
                if kind == "lightgbm":
                    raw_l, c_l = raw, c
                else:                                   # the LightGBM-only variant of the earlier runs
                    ml = Binary(cats, nums).fit(trf, trf.y)
                    c_l = platt_fit(ml.predict(caf), caf.y) if len(caf) else None
                    raw_l = ml.predict(te[m_te])
                entry["lightgbm_variant"] = {"calibration": "platt" if c_l else "raw", "platt": c_l}
            else:
                raw, c = P.loc[m_te, "p_b0"].to_numpy(), None
                raw_l, c_l = raw, None
                entry.update(fit="b0", calibration="b0", platt=None)
            if m_te.any():
                P.loc[m_te, "p_fam_raw"] = raw
                P.loc[m_te, "p_fam_platt"] = platt_apply(raw, c)
                P.loc[m_te, "p_fam_lgbm_raw"] = raw_l
                P.loc[m_te, "p_fam_lgbm_platt"] = platt_apply(raw_l, c_l)
                P.loc[m_te, "fam_fit"], P.loc[m_te, "fam_calibration"] = entry["fit"], entry["calibration"]
            fold["families"][fam] = entry
        info[int(y)] = fold
        parts.append(P)
        if log:
            log(f"fold {y}: train {len(tr)}, test {len(te)}, pooled {fold['pooled']['fit']}, families "
                f"{ {k: v['fit'] for k, v in fold['families'].items()} }, unified "
                f"{ {k: (v['fit'], v.get('seconds')) for k, v in fold['unified'].items()} } ({time.time() - t_fold:.0f} s)")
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
    mods = models_of(P)
    br = {m: (P[c].to_numpy(float) - y) ** 2 for m, c in mods.items()}
    diffs = {f"{m}_minus_b0": br[m] - br["b0"] for m in mods if m != "b0"}
    diffs.update({f"{m}_minus_family_platt": br[m] - br["family_platt"] for m in mods if m not in ("b0", "family_platt")})
    diffs.update({"pooled_minus_family_raw": br["pooled_raw"] - br["family_raw"],
                  "pooled_minus_family_platt": br["pooled_platt"] - br["family_platt"],
                  "family_minus_family_lgbm_raw": br["family_raw"] - br["family_lgbm_raw"],
                  "family_minus_family_lgbm_platt": br["family_platt"] - br["family_lgbm_platt"]})
    ci = cluster_cis(P.cik.to_numpy(), diffs, n_boot, seed)
    out = {"n": int(len(P)), "companies": int(P.cik.nunique()), "share_fulfilled": float(y.mean()), "models": {}, "reliability": {}}
    for m, c in mods.items():
        p = P[c].to_numpy(float)
        ece, rows = predictor.reliability(p, y, BINS)
        out["models"][m] = {"brier": float(br[m].mean()), "ece": ece, "auc": auc(y.astype(int), p), "murphy": murphy(p, y)}
        if m != "b0":
            out["models"][m]["brier_minus_b0 [mean, 95% low, high]"] = ci[f"{m}_minus_b0"]
        out["reliability"][m] = rows
    out["pooled_minus_family [mean, 95% low, high]"] = {"raw": ci["pooled_minus_family_raw"], "platt": ci["pooled_minus_family_platt"]}
    out["family_minus_family_lgbm [mean, 95% low, high]"] = {"raw": ci["family_minus_family_lgbm_raw"],
                                                           "platt": ci["family_minus_family_lgbm_platt"]}
    out["minus_family_platt [mean, 95% low, high]"] = {m: ci[f"{m}_minus_family_platt"] for m in mods
                                                       if m not in ("b0", "family_platt")}
    return _r(out)


def selection_by_performance(M: dict, mods: dict[str, str]) -> dict:
    """PERFORMANCE_RULE (M4-15.10): the variant with the lowest claim-weighted Brier over all families, with its paired difference from
    the per-family Platt model overall and per family."""
    briers = {m: M["all_families"]["models"][m]["brier"] for m in mods if m in BUNDLE_VARIANTS}     # the variants a bundle can serve
    best = min(sorted(briers), key=lambda m: briers[m])
    key = "minus_family_platt [mean, 95% low, high]"

    def vs(b):
        return None if best == "family_platt" else b[key][best]
    by = {f: vs(b) for f, b in M["by_family"].items()}
    return {"rule": PERFORMANCE_RULE, "brier_all_families": dict(sorted(briers.items(), key=lambda kv: (kv[1], kv[0]))), "best": best,
            "best_minus_family_platt": {"all_families": vs(M["all_families"]), "by_family": by},
            "families_worse_than_family_platt_with_interval_above_0": sorted(f for f, d in by.items() if d and d[1] > 0),
            "families_better_than_family_platt_with_interval_below_0": sorted(f for f, d in by.items() if d and d[2] < 0)}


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
    mods = models_of(D)
    M["by_year"] = {int(y): {"n": int(len(g)), "n_by_family": {f: int((g.family == f).sum()) for f in FAMILIES},
                             "brier": {m: round(float(((g[c] - g.y) ** 2).mean()), 6) for m, c in mods.items()}}
                    for y, g in D.groupby("fold")}
    M["by_family_year"] = {f: {int(y): {"n": int(len(g)), "brier": {m: round(float(((g[c] - g.y) ** 2).mean()), 6) for m, c in mods.items()}}
                               for y, g in D[D.family == f].groupby("fold")} for f in FAMILIES if (D.family == f).any()}
    M["fits"] = {f: {k: int(v) for k, v in D[D.family == f].fam_fit.value_counts().sort_index().items()} for f in FAMILIES
                 if (D.family == f).any()}
    sel = {"rule": SELECTION_RULE, "primary_platt": selection(M, "platt"), "secondary_raw": selection(M, "raw")}
    sel["decision"] = "pooled" if sel["primary_platt"]["pooled_replaces_per_family"] else "per_family"
    M["selection"] = sel
    M["selection_by_performance"] = selection_by_performance(M, mods)
    key = "brier_minus_b0 [mean, 95% low, high]"
    M["beats_b0_with_interval_below_0"] = {g: {m: bool(b["models"][m][key][2] < 0) for m in mods if m != "b0"}
                                           for g, b in [("all_families", M["all_families"]), *M["by_family"].items()]}
    return M


# ---- CLI -------------------------------------------------------------------------------------------------------------------------
def _rel(p: Path) -> str:
    """A path relative to the repository root when it is inside it (run.json is committed)."""
    try:
        return str(Path(p).resolve().relative_to(split.ROOT))
    except ValueError:
        return str(p)


def _inputs(a: argparse.Namespace) -> dict[str, list[str]]:
    return {"labels": [a.labels], "non_numeric": paths_of(a.non_numeric), "nongaap_full": paths_of(a.nongaap_full),
            "nongaap_direction": paths_of(a.nongaap_direction)}


def _processed(a: argparse.Namespace) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """(dim_company, fin_periods) of --processed-dir; fin_periods is None when the directory has none (runs before r4)."""
    if not a.processed_dir:
        return None, None
    d = Path(a.processed_dir)
    fin = pd.read_parquet(d / "fin_periods.parquet") if (d / "fin_periods.parquet").exists() else None
    return pd.read_parquet(d / "dim_company.parquet"), fin


def _processed_sha(a: argparse.Namespace) -> dict:
    if not a.processed_dir:
        return {}
    d = Path(a.processed_dir)
    return {f"{n}_sha256": predictor.sha256(d / f"{n}.parquet") for n in ("dim_company", "fin_periods") if (d / f"{n}.parquet").exists()}


def _tabpfn_setup(a: argparse.Namespace) -> tuple[object, dict]:
    """The TabPFN factory (None without --tabpfn) and its versions for run.json; --threads sets torch's threads (no torch import here)."""
    global TORCH_THREADS
    if not getattr(a, "tabpfn", False):
        return None, {"used": False}
    import importlib.metadata as md

    def version(pkg):
        try:
            return md.version(pkg)
        except md.PackageNotFoundError:                 # the dependency group `research` is not installed (tests use a stub)
            return None
    TORCH_THREADS = a.threads
    for k, v in TABPFN_ENV.items():
        os.environ.setdefault(k, v)
    return tabpfn_classifier, {"used": True, "max_rows": TABPFN_MAX_ROWS, "version": version("tabpfn"), "torch": version("torch"),
                               "weights": "v2", "threads": a.threads, "env": {k: os.environ.get(k) for k in TABPFN_ENV}}


def _large_setup(a: argparse.Namespace) -> tuple[dict, dict]:
    """The factories of the LARGE_TABPFN variants whose checkpoint option is given, and their records for run.json."""
    global TORCH_THREADS
    import functools
    import importlib.metadata as md
    factories, info = {}, {}
    for v, spec in LARGE_TABPFN.items():
        path = getattr(a, spec["option"][2:].replace("-", "_"), None)
        if not path:
            continue
        if not Path(path).is_file():
            raise SystemExit(f"STOP: no TabPFN {spec['weights']} checkpoint at {path}")
        TABPFN_CHECKPOINTS[v] = str(path)
        if getattr(a, "threads", None):
            TORCH_THREADS = a.threads
        for k, val in TABPFN_ENV.items():
            os.environ.setdefault(k, val)
        try:
            ver = md.version("tabpfn")
        except md.PackageNotFoundError:
            ver = None
        factories[v] = functools.partial(large_tabpfn_classifier, v)
        info[v] = {"weights": spec["weights"], "max_rows": spec["max_rows"], "checkpoint": Path(path).name,
                   "checkpoint_sha256": predictor.sha256(path), "version": ver,
                   "license": f"Prior Labs' {spec['license']}, accepted by longtimenos on 2026-11-24"}
    return factories, info


def _versions() -> dict:
    import lightgbm
    import sklearn
    return {"python": platform.python_version(), "lightgbm": lightgbm.__version__, "scikit-learn": sklearn.__version__,
            "pandas": pd.__version__, "numpy": np.__version__}


def run(a: argparse.Namespace) -> int:
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before = predictor.heldout_log_lines()
    tabpfn, tabpfn_info = _tabpfn_setup(a)
    large, large_info = _large_setup(a)
    unified = tuple(a.unified or ())
    if "tpfn10k" in unified and tabpfn is None:
        raise SystemExit("STOP: the unified TabPFN v2 variant needs --tabpfn")
    for v in unified:
        if v in LARGE_TABPFN and v not in large:
            raise SystemExit(f"STOP: the unified TabPFN {LARGE_TABPFN[v]['weights']} variant needs {LARGE_TABPFN[v]['option']}")
    T, counts = build_table(a.labels, a.non_numeric, a.nongaap_full, a.nongaap_direction)
    dim, fin = _processed(a)
    cats, nums = feature_lists(dim is not None, fin is not None)
    X = features(T, dim, fin)
    print(f"table: {counts['claims']}; XBRL features: {fin is not None}; TabPFN: {tabpfn is not None}; unified: {list(unified)} "
          f"({time.time() - t_start:.0f} s)", flush=True)
    P, fold_info = rolling(X, cats, nums, tabpfn=tabpfn, log=lambda s: print(s, flush=True), unified=unified, large=large)
    M = evaluate(X, P, a.bootstrap, BOOT_SEED)
    M["folds"] = fold_info
    keep = ["proposition_id", "family", "cik", "t0_date", "resolved_at", "y"]
    X.loc[P.index, keep].join(P).reset_index(drop=True).to_parquet(out / "predictions.parquet", index=False)
    log_after = predictor.heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the run")
    inputs = _inputs(a)
    xbrl_cov = {} if fin is None else {f: {c: round(float(X.loc[X.family == f, c].notna().mean()), 4) for c in XBRL_NUMS}
                                       for f in FAMILIES if (X.family == f).any()}
    run_rec = {
        "run_id": a.run_id or out.name, "module": "src.predict.families", "plan_tasks": list(PLAN_TASKS),
        "adr": "ADR-0043", "split": "development only (split.read_split 'development'; the held-out split is never requested)",
        "seed": models.SEED, "lightgbm_config": models.CONFIG, "min_fit": MIN_FIT, "bootstrap": {"draws": a.bootstrap, "seed": BOOT_SEED},
        "bins": BINS, "fold_years": list(dataset.FOLD_YEARS), "families": list(FAMILIES), "keys": KEYS,
        "features": {"categorical": cats, "numeric": nums, "pooled_adds": ["family"], "processed_dir": a.processed_dir,
                     "xbrl_features": fin is not None, "xbrl_non_missing_share": xbrl_cov},
        "tabpfn": tabpfn_info,
        "unified": {"variants": list(unified), "tpfn10k_max_rows": UNIFIED_TPFN_ROWS, "large_tabpfn": large_info,
                    "calibrations": list(UNIFIED_CALIBRATIONS), "fint_penalty_C": FINT_C},
        "not_used": {"quarters_ahead": "empty in the label store", "period_type": "filled by the resolver from the outcome's XBRL fact",
                     "outcome_side": sorted(OUTCOME_SIDE)},
        "inputs": inputs,
        "inputs_use": {"labels": "every family's verdict and outcome date (label_store_v5)",
                       "evidence tables": "which label row is an M4-12 or M4-13 claim's first issue, and the claim-side fields the label "
                                          "store lacks; their verdicts only in counts.evidence_vs_label_run"},
        "inputs_sha256": {k: [predictor.sha256(p) for p in v] for k, v in inputs.items()},
        **_processed_sha(a),
        **predictor.git_state(),
        "versions": _versions(),
        "counts": {**counts, "evaluated_claims": M["all_families"]["n"],
                   "evaluated_by_family": {f: b["n"] for f, b in M["by_family"].items()}},
        "heldout_access_log": {"path": _rel(split.ACCESS_LOG), "lines_before": log_before, "lines_after": log_after},
        "seconds": round(time.time() - t_start)}
    (out / "metrics.json").write_text(json.dumps(M, indent=1) + "\n")
    (out / "run.json").write_text(json.dumps(run_rec, indent=1, default=str) + "\n")
    sel, perf = M["selection"], M["selection_by_performance"]
    print(f"done in {run_rec['seconds']} s -> {out}; decision: {sel['decision']} "
          f"(Platt pair: pooled - per-family {sel['primary_platt']['pooled_minus_family [mean, 95% low, high]']}); "
          f"by performance: {perf['best']} (minus family_platt {perf['best_minus_family_platt']['all_families']})")
    return 0


COMBINE_SAME = ("code_commit", "inputs_sha256", "dim_company_sha256", "fin_periods_sha256", "features", "fold_years", "seed")


def combine(a: argparse.Namespace) -> int:
    """M4-15.10: one evaluation of several `run`s of the same table (runs with different unified variants, in parallel on one machine).
    The first run gives every column that is not a unified model's (b0, per-family, pooled); each run adds its unified columns. The runs
    must share COMBINE_SAME and the claims, folds, outcomes and b0, and no unified variant may be in two runs."""
    t_start, out = time.time(), Path(a.out)
    runs = [Path(r) for r in a.runs]
    recs = [json.loads((r / "run.json").read_text()) for r in runs]
    preds = [pd.read_parquet(r / "predictions.parquet") for r in runs]
    folds = json.loads((runs[0] / "metrics.json").read_text())["folds"]
    ident = ["proposition_id", "family", "cik", "fold", "y", "p_b0"]
    P = preds[0][[c for c in preds[0].columns if not c.startswith("p_uni_")]].copy()
    owner: dict[str, Path] = {}
    for r, rec, Q in zip(runs, recs, preds):
        diff = [k for k in COMBINE_SAME if rec.get(k) != recs[0].get(k)]
        if diff:
            raise SystemExit(f"STOP: {r} differs from {runs[0]} in {diff}")
        if len(Q) != len(P) or not Q[ident].equals(P[ident]):
            raise SystemExit(f"STOP: {r} has other claims, folds, outcomes or b0 than {runs[0]}")
        for c in [c for c in Q.columns if c.startswith("p_uni_")]:
            if c in owner:
                raise SystemExit(f"STOP: {c} is in both {owner[c]} and {r}")
            owner[c], P[c] = r, Q[c].to_numpy()
        if r != runs[0]:
            for y, f in json.loads((r / "metrics.json").read_text())["folds"].items():
                folds[y]["unified"].update(f["unified"])
    claim_cols = ["proposition_id", "family", "cik", "t0_date", "resolved_at", "y"]
    M = evaluate(P[["proposition_id", "family", "cik", "y"]], P.drop(columns=claim_cols), a.bootstrap, BOOT_SEED)
    M["folds"] = folds
    out.mkdir(parents=True, exist_ok=True)
    P.to_parquet(out / "predictions.parquet", index=False)
    rec = {"run_id": a.run_id or out.name, "module": "src.predict.families combine", "plan_tasks": list(PLAN_TASKS), "adr": "ADR-0043",
           "split": "development only: the runs' development predictions (no label store is read)",
           "runs": [{"path": _rel(r), "run_id": q["run_id"], "run_json_sha256": predictor.sha256(r / "run.json"),
                     "predictions_sha256": predictor.sha256(r / "predictions.parquet"), "unified": q["unified"]["variants"],
                     "tabpfn": bool(q["tabpfn"].get("used")), "seconds": q.get("seconds")} for r, q in zip(runs, recs)],
           "non_unified_columns_from": recs[0]["run_id"],
           "unified": {"variants": [v for q in recs for v in q["unified"]["variants"]], "tpfn10k_max_rows": UNIFIED_TPFN_ROWS,
                       "large_tabpfn": {k: v for q in recs for k, v in q["unified"].get("large_tabpfn", {}).items()},
                       "calibrations": list(UNIFIED_CALIBRATIONS), "fint_penalty_C": FINT_C},
           "bootstrap": {"draws": a.bootstrap, "seed": BOOT_SEED},
           **{k: recs[0][k] for k in ("seed", "fold_years", "families", "features", "inputs", "inputs_sha256", "dim_company_sha256",
                                      "fin_periods_sha256", "counts") if k in recs[0]},
           **predictor.git_state(), "versions": _versions(), "seconds": round(time.time() - t_start)}
    (out / "metrics.json").write_text(json.dumps(M, indent=1) + "\n")
    (out / "run.json").write_text(json.dumps(rec, indent=1, default=str) + "\n")
    perf = M["selection_by_performance"]
    print(f"combined {len(runs)} runs -> {out}; by performance: {perf['best']} "
          f"(minus family_platt {perf['best_minus_family_platt']['all_families']})")
    return 0


# ---- serving bundle and live predictions (M4-15.8) -------------------------------------------------------------------------------
def wilson(k: int, n: int, z: float = 1.959964) -> list[float]:
    """Wilson score 95% interval of k successes in n."""
    if n == 0:
        return [float("nan"), float("nan")]
    p = k / n
    den = 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / den, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [float(mid - half), float(mid + half)]


def bundle_fit(X: pd.DataFrame, cats: list[str], nums: list[str], variant: str, tabpfn=None, large=None) -> dict:
    """The kept variant's final models (BUNDLE_VARIANTS): trained on claims resolved before BUNDLE_TRAIN_END, Platt maps fitted on those
    resolved before BUNDLE_CALIB_END (a 2025 fold's split). Per family, one pooled model (one Platt map), or one unified model with a
    calibration (M4-15.10, `calibration_fit`). Returns {group: {"model", "kind", "platt", "n_train", "n_calib", "cats"}, plus
    "calibration" and "calibration_map" for a unified group} with
    group a family or 'pooled'; a group without enough training claims gets kind 'b0'. A `_raw` variant keeps the raw p."""
    if variant not in BUNDLE_VARIANTS:
        raise SystemExit(f"STOP: no bundle for variant {variant!r} (one of {BUNDLE_VARIANTS})")
    tr, ca = X[X.resolved_at < BUNDLE_TRAIN_END], X[(X.resolved_at >= BUNDLE_TRAIN_END) & (X.resolved_at < BUNDLE_CALIB_END)]
    if variant.startswith("unified_"):
        v = variant.split("_")[1]
        t = pooled_subsample(tr, UNIFIED_TPFN_ROWS) if v == "tpfn10k" else tr
        cs = cats + ["family"]
        ck = variant.rsplit("_", 1)[1]                 # raw, platt, fint or fplatt
        base = {"n_train": int(len(t)), "n_calib": int(len(ca)), "cats": cs, "platt": None, "calibration": ck,
                "n_train_by_family": {f: int((t.family == f).sum()) for f in FAMILIES}}
        if not _fittable(t):
            return {"pooled": {"model": None, "kind": "b0", "calibration_map": None, **base}}
        m, kind = fit_unified(v, t, cs, nums, tabpfn, large)
        cal = calibration_fit(ck, np.asarray(m.predict(ca), dtype=float), ca) if len(ca) else None
        return {"pooled": {"model": m, "kind": kind, "calibration_map": cal, **base}}
    calibrate = not variant.endswith("_raw")
    groups = {"pooled": (tr, ca, cats + ["family"])} if variant.startswith("pooled_") else \
        {f: (tr[tr.family == f], ca[ca.family == f], cats) for f in FAMILIES}
    out = {}
    for g, (t, c, cs) in groups.items():
        if not _fittable(t):
            out[g] = {"model": None, "kind": "b0", "platt": None, "n_train": int(len(t)), "n_calib": int(len(c)), "cats": cs}
            continue
        m, kind = fit_binary(t, cs, nums, tabpfn)
        out[g] = {"model": m, "kind": kind, "platt": platt_fit(m.predict(c), c.y) if calibrate and len(c) else None,
                  "n_train": int(len(t)), "n_calib": int(len(c)), "cats": cs}
    return out


def fit_bundle(a: argparse.Namespace) -> int:
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before = predictor.heldout_log_lines()
    tabpfn, tabpfn_info = _tabpfn_setup(a)
    large, large_info = _large_setup(a)
    M = json.loads(Path(a.metrics).read_text())
    legacy = "pooled_platt" if M["selection"]["decision"] == "pooled" else "family_platt"
    kept = a.variant or (M.get("selection_by_performance") or {}).get("best") or legacy
    decision = "unified" if kept.startswith("unified_") else ("pooled" if kept.startswith("pooled_") else "per_family")
    T, counts = build_table(a.labels, a.non_numeric, a.nongaap_full, a.nongaap_direction)
    dim, fin = _processed(a)
    cats, nums = feature_lists(dim is not None, fin is not None)
    X = features(T, dim, fin)
    fits = bundle_fit(X, cats, nums, kept, tabpfn, large)
    key = "brier_minus_b0 [mean, 95% low, high]"
    fams = {}
    for f in FAMILIES:
        d = X[X.family == f]
        b = M["by_family"].get(f)
        shown = bool(b is not None and b["models"][kept][key][2] < 0)
        fams[f] = {"base_rate": round(float(d.y.mean()), 6) if len(d) else None, "base_rate_95": [round(v, 6) for v in
                   wilson(int(d.y.sum()), len(d))], "n": int(len(d)), "shown": shown,
                   "development_brier_minus_b0": None if b is None else b["models"][kept][key]}
    groups = {}
    for g, fit in fits.items():
        entry = {k: fit[k] for k in ("kind", "platt", "n_train", "n_calib")}
        if "calibration" in fit:                        # M4-15.10's unified group: its calibration and map
            entry.update(calibration=fit["calibration"], calibration_map=fit["calibration_map"])
        if "n_train_by_family" in fit:
            entry["n_train_by_family"] = fit["n_train_by_family"]
        entry["categorical"] = fit["cats"]
        if fit["kind"] == "lightgbm":
            (out / f"model_{g}.txt").write_text(fit["model"].booster.model_to_string())
            entry.update(file=f"model_{g}.txt", prep=fit["model"].prep.to_dict())
        elif fit["kind"] == "tabpfn" or fit["kind"] in LARGE_KINDS:
            fit["model"].context().to_parquet(out / f"context_{g}.parquet", index=False)
            entry.update(file=f"context_{g}.parquet", tabpfn_weights=LARGE_TABPFN[LARGE_KINDS[fit["kind"]]]["weights"]
                         if fit["kind"] in LARGE_KINDS else "v2")
        groups[g] = entry
    X[["cik", "family", "resolved_at", "y"]].reset_index(drop=True).to_parquet(out / "track.parquet", index=False)
    log_after = predictor.heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the fit")
    run_id = a.run_id or out.name
    inputs = _inputs(a)
    bundle = {
        "bundle_id": run_id, "model_version": f"m4-15-families:{run_id}", "module": "src.predict.families", "plan_tasks": list(BUNDLE_TASKS),
        "adr": "ADR-0043", "selection_run": {"metrics": _rel(Path(a.metrics)), "metrics_sha256": predictor.sha256(a.metrics),
                                             "decision": decision, "kept_model": kept,
                                             "chosen_by": "--variant" if a.variant else ("selection_by_performance (M4-15.10)"
                                                                                         if M.get("selection_by_performance")
                                                                                         else "selection (ADR-0043 item 5)")},
        "fit": {"train": f"development claims resolved before {BUNDLE_TRAIN_END.date()}",
                "calibration": f"development claims resolved from {BUNDLE_TRAIN_END.date()} to before {BUNDLE_CALIB_END.date()} (Platt)"},
        "groups": groups, "families": fams, "features": {"categorical": cats, "numeric": nums, "xbrl_features": fin is not None},
        "seed": models.SEED, "lightgbm_config": models.CONFIG, "min_fit": MIN_FIT, "tabpfn": tabpfn_info, "large_tabpfn": large_info,
        "display_rule": "ADR-0043 item 7: a family's probability is shown only where the kept model's development Brier minus b0 has a "
                        "95% interval below 0; otherwise the base rate with its interval and n",
        "inputs": inputs, "inputs_sha256": {k: [predictor.sha256(p) for p in v] for k, v in inputs.items()}, **_processed_sha(a),
        "label_store": counts["label_store"], "development_claims": counts["claims"], **predictor.git_state(), "versions": _versions(),
        "licensed_inputs": False,
        "heldout_access_log": {"path": _rel(split.ACCESS_LOG), "lines_before": log_before, "lines_after": log_after},
        "seconds": round(time.time() - t_start)}
    (out / "run.json").write_text(json.dumps(bundle, indent=1, default=str) + "\n")
    print(f"bundle {run_id}: decision {decision}; groups { {g: v['kind'] for g, v in groups.items()} }; shown "
          f"{[f for f, v in fams.items() if v['shown']]} ({bundle['seconds']} s) -> {out}")
    return 0


LIVE_COLUMNS = ["proposition_id", "t0_date", "label_run_id", *CLAIM_FIELDS]
PREDICT_COLUMNS = ["claim_id", "first_issue_id", "cik", "family", "p_fulfilled", "shown", "base_rate", "base_rate_low", "base_rate_high",
                   "base_rate_n", "as_of", "model_version", "label_run_id"]       # the API's table (M4-05), in this order


def first_issues(L: pd.DataFrame) -> pd.Series:
    """Each open mention's first issue: the proposition id of the earliest (t0, accession, proposition id) mention with the same family
    key (KEYS) among the scored mentions."""
    key = pd.Series(index=L.index, dtype=object)
    for f, cols in KEYS.items():
        m = L.family == f
        if m.any():
            key[m] = (f + "|" + _key(L[m], cols)).to_numpy()
    order = L.assign(_key=key).sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort")
    first = order.groupby("_key", sort=False).proposition_id.first()
    return key.map(first)


def live_claims(labels: str | Path) -> pd.DataFrame:
    """The open claims of a label run (split 'live') in the families `predict` scores: XBRL families by the main verdict, directional
    by the directional verdict; a proposition in both once, in the first family of FAMILIES. Only `split.read_split(..., "live")`:
    no resolved held-out row is loaded."""
    main = split.read_split(labels, "live", columns=LIVE_COLUMNS)
    direc = split.read_split(labels, "live", columns=LIVE_COLUMNS + ["dir_quantity", "dir_direction", "dir_window"],
                             resolved_col="dir_resolved_at", reason_col="dir_reason")
    a = main[main.metric_family.isin(XBRL_FAMILIES)].copy()
    a["family"] = a.metric_family
    b = direc[direc.dir_quantity.notna() & ~direc.proposition_id.isin(set(a.proposition_id))].copy()
    b["family"], b["quantity"] = "directional", b.dir_quantity
    b["guided_low"], b["guided_high"] = np.nan, np.nan
    L = pd.concat([a, b], ignore_index=True)
    L["t0_date"] = _date(L.t0_date)
    L["low"], L["high"], L["extractor_tier"] = _num(L.guided_low), _num(L.guided_high), _num(L.extractor_tier)
    for c in SIDE_FIELDS:
        if c not in L:
            L[c] = None
    L["resolved_at"] = pd.NaT
    return L.sort_values(["t0_date", "cik", "proposition_id"], kind="mergesort").reset_index(drop=True)


def load_group(bundle_dir: Path, g: dict, nums: list[str], factory=None, large=None):
    """A bundle group's model: the LightGBM booster, or TabPFN (v2; 2.5 or 3.5 for the kinds in LARGE_KINDS, `large` maps their
    variants to factories) refitted on its stored context."""
    if g["kind"] == "lightgbm":
        import lightgbm as lgb
        m = Binary(g["prep"]["cats"], g["prep"]["nums"])
        m.prep = models.Prep.from_dict(g["prep"])
        m.booster = lgb.Booster(model_str=(bundle_dir / g["file"]).read_text())
        return m
    if g["kind"] == "tabpfn" or g["kind"] in LARGE_KINDS:
        ctx = pd.read_parquet(bundle_dir / g["file"])
        v = LARGE_KINDS.get(g["kind"])
        f = (large or {}).get(v) if v else factory
        if f is None:
            raise SystemExit(f"STOP: the bundle's {g['kind']} group needs " + (LARGE_TABPFN[v]["option"] if v else "TabPFN"))
        return TabPFNBinary(g["categorical"], nums, factory=f).fit(ctx, ctx.y)
    return None


def predict_live(a: argparse.Namespace) -> int:
    t_start, bdir, out = time.time(), Path(a.bundle), Path(a.out)
    log_before = predictor.heldout_log_lines()
    B = json.loads((bdir / "run.json").read_text())
    factory = None
    if any(g["kind"] == "tabpfn" for g in B["groups"].values()):
        factory, _ = _tabpfn_setup(argparse.Namespace(tabpfn=True, threads=a.threads))
    large, _ = _large_setup(a)
    for g in B["groups"].values():
        v = LARGE_KINDS.get(g["kind"])
        if v and v not in large:
            raise SystemExit(f"STOP: the bundle uses TabPFN {LARGE_TABPFN[v]['weights']}: pass {LARGE_TABPFN[v]['option']}")
    L = live_claims(a.labels)
    dim, fin = _processed(a)
    if B["features"]["xbrl_features"] and fin is None:
        raise SystemExit("STOP: the bundle uses XBRL features: --processed-dir must hold fin_periods.parquet")
    history = pd.read_parquet(bdir / "track.parquet")
    history["resolved_at"] = _date(history.resolved_at)
    X = features(L, dim, fin if B["features"]["xbrl_features"] else None, history=history)
    nums = B["features"]["numeric"]
    X["p_raw"], X["p_fulfilled"] = np.nan, np.nan
    X["fit"] = None
    for g, entry in B["groups"].items():
        rows = X.index if g == "pooled" else X.index[X.family == g]
        if not len(rows):
            continue
        m = load_group(bdir, entry, nums, factory, large)
        if m is None:
            continue
        X.loc[rows, "p_raw"] = platt_apply(m.predict(X.loc[rows]), None)
        if "calibration" in entry:                      # M4-15.10: one unified model and its calibration
            X.loc[rows, "p_fulfilled"] = calibration_apply(entry["calibration"], X.loc[rows, "p_raw"].to_numpy(float),
                                                           X.loc[rows, "family"], entry["calibration_map"])
        else:
            X.loc[rows, "p_fulfilled"] = platt_apply(X.loc[rows, "p_raw"].to_numpy(float), entry["platt"])
        X.loc[rows, "fit"] = entry["kind"]
    fam = B["families"]
    base = X.family.map({f: v["base_rate"] for f, v in fam.items()}).astype(float)
    b0_rows = X.p_fulfilled.isna()                      # a family the bundle could not fit (too few claims): its base rate, not shown
    X.loc[b0_rows, "p_fulfilled"], X.loc[b0_rows, "fit"] = base[b0_rows], "b0"
    labels_run = sorted(set(L.label_run_id.dropna()))
    if len(labels_run) != 1:
        raise SystemExit(f"STOP: the open claims carry {len(labels_run)} label run ids: {labels_run}")
    out_df = pd.DataFrame({
        "claim_id": X.proposition_id.astype(str), "first_issue_id": first_issues(X).astype(str), "cik": X.cik.astype(str),
        "family": X.family.astype(str), "p_fulfilled": X.p_fulfilled.astype(float),
        "shown": (X.family.map({f: bool(v["shown"]) for f, v in fam.items()}).astype(bool) & X.fit.ne("b0")).astype(bool),
        "base_rate": base, "base_rate_low": X.family.map({f: v["base_rate_95"][0] for f, v in fam.items()}).astype(float),
        "base_rate_high": X.family.map({f: v["base_rate_95"][1] for f, v in fam.items()}).astype(float),
        "base_rate_n": X.family.map({f: v["n"] for f, v in fam.items()}).astype("int64"),
        "as_of": X.t0_date.dt.strftime("%Y-%m-%d"), "model_version": str(B["model_version"]), "label_run_id": labels_run[0]})
    if out_df.p_fulfilled.isna().any() or not out_df.p_fulfilled.between(0, 1).all():
        raise AssertionError("a live claim has no probability in [0, 1]")
    out.mkdir(parents=True, exist_ok=True)
    out_df[PREDICT_COLUMNS].to_parquet(out / "predictions_families.parquet", index=False)
    log_after = predictor.heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the prediction")
    rec = {"module": "src.predict.families predict", "plan_tasks": list(BUNDLE_TASKS), "bundle": B["bundle_id"],
           "bundle_run_json_sha256": predictor.sha256(bdir / "run.json"), "model_version": B["model_version"],
           "labels": a.labels, "labels_sha256": predictor.sha256(a.labels), "label_run_id": labels_run[0], **_processed_sha(a),
           "split": "live only (split.read_split 'live'); the held-out split is never requested",
           "columns": PREDICT_COLUMNS, "rows": int(len(out_df)), "claims": int(out_df.first_issue_id.nunique()),
           "by_family": {f: int((out_df.family == f).sum()) for f in FAMILIES if (out_df.family == f).any()},
           "fit_by_family": {f: str(X.loc[X.family == f, "fit"].iloc[0]) for f in FAMILIES if (X.family == f).any()},
           "shown_rows": int(out_df.shown.sum()), "as_of": "the mention's t0 date (the probability is P(fulfilled) at t0)",
           "not_scored": "nongaap and non_numeric: the label store does not mark which of their claims are open",
           **predictor.git_state(), "heldout_access_log": {"path": _rel(split.ACCESS_LOG), "lines_before": log_before,
                                                          "lines_after": log_after},
           "seconds": round(time.time() - t_start)}
    (out / "run.json").write_text(json.dumps(rec, indent=1, default=str) + "\n")
    print(f"{len(out_df)} open claim mentions scored ({rec['by_family']}; {rec['shown_rows']} shown) -> {out}")
    return 0


def _inputs_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--labels", required=True, help="label_store_v5 labels.parquet (read only through split.read_split, development)")
    p.add_argument("--non-numeric", nargs="+", default=[NON_NUMERIC], help="M4-13 verdicts.csv files: their claims and stratum")
    p.add_argument("--nongaap-full", nargs="+", default=[NONGAAP_FULL], help="M4-12 claims with a magnitude: their claim-side fields")
    p.add_argument("--nongaap-direction", nargs="+", default=[NONGAAP_DIRECTION], help="M4-12 direction-only claims")
    p.add_argument("--processed-dir", default=None, help="the label store's processed run (dim_company: SIC2, horizon; fin_periods: "
                                                         "M4-15.3's XBRL features)")
    p.add_argument("--tabpfn", action="store_true", help="ADR-0043 item 4: TabPFN v2 for fits with at most 10,000 rows")
    p.add_argument("--threads", type=int, default=None, help="torch threads for TabPFN")
    p.add_argument("--tabpfn25-checkpoint", default=None, help="M4-15.10: the local TabPFN 2.5 classifier checkpoint (unified tpfn25)")
    p.add_argument("--tabpfn35-checkpoint", default=None, help="M4-15.10: the local TabPFN 3.5 checkpoint (unified tpfn35)")
    p.add_argument("--out", required=True)
    p.add_argument("--run-id", default=None, help="default: the name of --out")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.families")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="build the table and features, fit the rolling folds, write metrics.json, run.json, predictions.parquet")
    _inputs_args(r)
    r.add_argument("--bootstrap", type=int, default=N_BOOT)
    r.add_argument("--unified", nargs="*", choices=UNIFIED_VARIANTS, default=[],
                   help="M4-15.10: unified variants to add (lgbm; tpfn10k needs --tabpfn; tpfn25 and tpfn35 need their checkpoints)")
    c = sub.add_parser("combine", help="M4-15.10: evaluate several runs of the same table together (unified variants run in parallel)")
    c.add_argument("--runs", nargs="+", required=True, help="run directories; the first gives the b0, per-family and pooled columns")
    c.add_argument("--bootstrap", type=int, default=N_BOOT)
    c.add_argument("--out", required=True)
    c.add_argument("--run-id", default=None, help="default: the name of --out")
    b = sub.add_parser("fit-bundle", help="fit the variant a run kept on all development claims and write the serving bundle")
    _inputs_args(b)
    b.add_argument("--metrics", required=True, help="the selection run's metrics.json (decision, display check)")
    b.add_argument("--variant", default=None, choices=BUNDLE_VARIANTS,
                   help="the variant to bundle; default: the run's selection_by_performance, else ADR-0043 item 5's decision")
    p = sub.add_parser("predict", help="score the open claims of a label run at t0 with a bundle")
    p.add_argument("--bundle", required=True)
    p.add_argument("--labels", required=True, help="label_store_v5 labels.parquet (only split 'live' is read)")
    p.add_argument("--processed-dir", default=None)
    p.add_argument("--threads", type=int, default=None)
    p.add_argument("--tabpfn25-checkpoint", default=None, help="needed when the bundle's model is TabPFN 2.5")
    p.add_argument("--tabpfn35-checkpoint", default=None, help="needed when the bundle's model is TabPFN 3.5")
    p.add_argument("--out", required=True, help="a directory: predictions_families.parquet and run.json are written in it")
    a = ap.parse_args(argv)
    return {"run": run, "combine": combine, "fit-bundle": fit_bundle, "predict": predict_live}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
