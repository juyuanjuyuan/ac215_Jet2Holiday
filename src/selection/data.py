"""The population of M4-03 (README "Definitions"): one row per development proposition with a truth condition, its covariates X known
at t0, R (it has a directional verdict) and Y (fulfilled).

Rows are read only through `src.resolve.split.read_split(..., "development")` with the directional verdict's outcome date and reason
(ADR-0027), so no held-out row is loaded (AGENTS.md 6.5)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.resolve import split

SCORED = ("fulfilled", "not_fulfilled", "withdrawn")      # R = 1; withdrawn counts as not fulfilled (ADR-0035)

# `dir_reason` (src/resolve/tiers.py DIR_REASONS) sorted into three kinds (README "Definitions"):
# OUTSIDE: not a forward-looking claim about a metric the directional predicate covers, so not in N at all.
OUTSIDE = frozenset({"not_forward_looking", "out_of_scope_metric", "tier_0", "outcome_known_at_t0", "target_period_ended_before_t0",
                     "not_yet_reported"})
# UNVERIFIABLE: the claim's own content keeps the rule from ever scoring it (no truth condition the predicate can check). Its chance of
# a verdict is zero whatever happens later, so IPW cannot reach it (no overlap); only the bounds and the ladder say anything about it.
UNVERIFIABLE = frozenset({"non_gaap_basis", "basis_unclear", "unscorable_by_extractor", "second_order_claim", "no_direction",
                          "comparison_not_directional", "no_target_period", "direction_conflict", "implied_direction_unknown",
                          "target_period_ambiguous", "half_year_not_mapped_v0", "comparison_not_supported_v0",
                          "unit_not_supported_v0", "no_magnitude", "base_period_not_prior_year"})
# Every other indeterminate reason is DATA_MISSING, a checkable claim whose outcome was not observed: the XBRL rule's fact_missing,
# base_fact_missing, company_stopped_reporting, company_unknown, window_incomplete, revenue_concept_suspect; M4-12's company-release
# reasons on non-GAAP claims it tried (gaap_figure_only, actual_not_stated, value_not_in_quote, no_release_for_target_period); and any
# reason added later. `non_gaap_basis` (UNVERIFIABLE) is a non-GAAP claim no source tried.
COLUMNS = ["proposition_id", "cik", "t0_date", "doc_type", "section", "metric_family", "metric_basis", "extractor_tier",
           "quarters_ahead", "dir_verdict", "dir_verdict_source", "dir_reason", "dir_resolved_at"]
# The families whose claims ADR-0027's directional rule scores in every tier (tiers.scope_reason: revenue). A verdict from any documented
# source counts (ADR-0032: XBRL, the company's release for non-GAAP claims, filing text for withdrawals). Other families have only a few
# company-release verdicts on non-GAAP claims (214 "other" rows in labels_20261124_r1), a different kind of claim; they are left out.
FAMILIES = ["revenue"]


def load(labels: str | Path, columns: list[str] | None = None) -> pd.DataFrame:
    """Development rows of a label store (schema label_store_v4 or later), by the directional verdict's split."""
    have = set(pq.read_schema(labels).names)
    cols = [c for c in (columns or COLUMNS) if c in have]
    return split.read_split(labels, "development", columns=cols, resolved_col="dir_resolved_at", reason_col="dir_reason")


def population(df: pd.DataFrame, families: list[str] | None = FAMILIES, outside: set[str] | frozenset[str] = OUTSIDE) -> pd.DataFrame:
    """N: rows with tier >= 1 (a truth condition; tier 0 is boilerplate) in the families the directional predicate scores, minus the
    rows whose `dir_reason` says they are not a claim this population is about (`outside`, README). Adds R, Y, `kind` (scored,
    data_missing, unverifiable) and the covariates."""
    d = df.copy()
    d["tier"] = pd.to_numeric(d["extractor_tier"], errors="coerce")   # the ladder tier (label_store.py: dir_tier is extractor_tier)
    d = d[d["tier"] >= 1]
    if families is None:                                        # every family with a verdict (tests)
        families = sorted(d.loc[d["dir_verdict"].isin(SCORED), "metric_family"].dropna().unique())
    d = d[d["metric_family"].isin(families)]
    if outside:
        d = d[~(d["dir_verdict"].eq("indeterminate") & d["dir_reason"].isin(outside))]
    d = d.reset_index(drop=True)
    d["tier"] = d["tier"].astype(int)
    d["R"] = d["dir_verdict"].isin(SCORED).astype(int)
    d["Y"] = np.where(d["R"] == 1, (d["dir_verdict"] == "fulfilled").astype(float), np.nan)
    d["kind"] = np.where(d["R"] == 1, "scored", np.where(d["dir_reason"].isin(UNVERIFIABLE), "unverifiable", "data_missing"))
    d["year"] = pd.to_datetime(d["t0_date"]).dt.year.astype(int)
    d["family"] = d["metric_family"].astype(str)
    return d


def missing_reasons(pop: pd.DataFrame) -> pd.DataFrame:
    """Why the missing rows (R = 0) have no verdict, by family: the reasons the outcome is unobserved."""
    m = pop[pop["R"] == 0]
    return m.groupby(["family", "kind", "dir_reason"], dropna=False).size().rename("rows").reset_index().sort_values(
        ["family", "kind", "rows"], ascending=[True, True, False])
