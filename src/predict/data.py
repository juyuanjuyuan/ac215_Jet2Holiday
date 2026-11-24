"""Development evaluation set for the M2-09 outcome baselines (protocol: docs/experiments/ms2-outcome-baseline.md).

Reads resolver v0 output (`resolved_v0.parquet`) with the held-out boundary applied by the reader, so no row with
t0 on or after 2025-01-01 is ever loaded. Keeps scored rows, purges rows whose outcome became public on or after the
boundary, and collapses repeated mentions of the same guidance into one claim (its first issue).
"""
from __future__ import annotations

import datetime as dt
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

DEV_END = dt.date(2025, 1, 1)          # first held-out issue date (AGENTS.md section 5)
EVAL_YEARS = tuple(range(2018, 2025))  # evaluation years; 2016-2017 are history only
SCORED = ("fulfilled", "not_fulfilled")
WITHDRAWN = "withdrawn"
# How the predictor treats a withdrawn claim (`dataset.development_claims`, `predictor --withdrawn`): "drop" leaves it out (the M3-04
# behaviour and the default); "not_fulfilled" keeps it with binary label 0 (ADR-0035 item 2) and no value target (M4-01 decision D-2
# as first confirmed; group B); "reported_value" also gives it the value target of its reported value (D-2 as changed on 2026-11-21).
WITHDRAWN_HANDLING = ("drop", "not_fulfilled", "reported_value")
# label_store_v3+ (ADR-0022): the verdict a withdrawn claim's reported value gives, and the date that value became public. Read when the
# store has them (`dataset._read`); older stores have no withdrawn verdict.
WITHDRAWAL_COLUMNS = ["verdict_without_withdrawal", "resolved_at_without_withdrawal"]
CLAIM_KEY = ["cik", "target_label", "quantity", "op", "guided_low", "guided_high"]  # same key as src/resolve summary
COLUMNS = [
    "processed_run", "rule_version", "proposition_id", "cik", "accession", "doc_type", "t0_date", "target_label",
    "op", "verdict", "reason", "quantity", "guided_low", "guided_high", "tolerance", "realized", "resolved_at",
]
NUMERIC_QUANTITIES = ("level", "yoy_pct")  # qoq_pct / yoy_usd are too rare to score numerically (counted instead)


def read_development(path: str | Path) -> pd.DataFrame:
    """Rows of resolver v0 output with t0 before DEV_END. The filter is applied while reading."""
    table = pq.read_table(path, columns=COLUMNS, filters=[("t0_date", "<", DEV_END)])
    df = table.to_pandas()
    for c in ("t0_date", "resolved_at"):
        df[c] = pd.to_datetime(df[c])
    if len(df) and not (df["t0_date"] < pd.Timestamp(DEV_END)).all():
        raise AssertionError("a held-out row was read")
    return df


def build_claims(rows: pd.DataFrame, scored_verdicts: tuple[str, ...] = SCORED) -> tuple[pd.DataFrame, dict]:
    """One row per claim (first issue), with exclusion counts. `rows` must come from read_development. `scored_verdicts` are the verdicts
    kept (default fulfilled and not_fulfilled); with `withdrawn` added, a withdrawn claim is kept with `fulfilled` 0 (ADR-0035).
    kept_rows = scored_rows - scored_rows_without_quantity - purged_rows."""
    end = pd.Timestamp(DEV_END)
    if len(rows) and not (rows["t0_date"] < end).all():
        raise AssertionError("build_claims received a held-out row")
    counts: dict = {"rows_read": int(len(rows))}
    indet = rows[rows["verdict"] == "indeterminate"]
    counts["indeterminate_by_reason"] = dict(sorted(Counter(indet["reason"]).items()))
    scored = rows[rows["verdict"].isin(scored_verdicts)].copy()
    counts["scored_rows"] = int(len(scored))
    # label_store_v5 (ADR-0042) also scores statements without a quantity (M4-12 company releases, M4-13 filing text and web). They are
    # left out before claims are built (a row without a quantity cannot share a claim key with a numeric claim) and counted; 0 before v5
    no_quantity = scored["quantity"].isna()
    counts["scored_rows_without_quantity"] = int(no_quantity.sum())
    scored = scored[~no_quantity]
    purged = scored["resolved_at"] >= end
    counts["purged_rows"] = int(purged.sum())
    kept = scored[~purged].copy()
    counts["kept_rows"] = int(len(kept))

    g = kept.groupby(CLAIM_KEY, dropna=False)
    conflict = (g["verdict"].transform("nunique") > 1) | (g["realized"].transform("nunique") > 1) \
        | (g["resolved_at"].transform("nunique") > 1)
    counts["conflicting_rows"] = int(conflict.sum())
    counts["conflicting_claims"] = int(kept[conflict].drop_duplicates(CLAIM_KEY).shape[0])
    kept = kept[~conflict].copy()
    kept["n_mentions"] = kept.groupby(CLAIM_KEY, dropna=False)["proposition_id"].transform("size")
    kept = kept.sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort")
    claims = kept.drop_duplicates(CLAIM_KEY, keep="first").copy()

    claims["fulfilled"] = (claims["verdict"] == "fulfilled").astype(int)
    claims["year"] = claims["t0_date"].dt.year
    claims["midpoint"] = (claims["guided_low"] + claims["guided_high"]) / 2.0
    claims = claims.sort_values(["t0_date", "cik", "accession", "proposition_id"], kind="mergesort").reset_index(drop=True)
    counts["claims"] = int(len(claims))
    counts["claims_by_quantity"] = dict(sorted(Counter(claims["quantity"]).items()))
    counts["claims_by_verdict"] = dict(sorted(Counter(claims["verdict"]).items()))
    return claims, counts


def training_mask(claims: pd.DataFrame, year: int) -> pd.Series:
    """Training set of evaluation year `year`: issued and resolved before the year starts (purged at the fold start)."""
    start = pd.Timestamp(year=year, month=1, day=1)
    return (claims["t0_date"] < start) & (claims["resolved_at"] < start)


def evaluation_mask(claims: pd.DataFrame, years=EVAL_YEARS) -> pd.Series:
    return claims["year"].isin(list(years))
