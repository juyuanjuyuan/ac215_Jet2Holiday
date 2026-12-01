"""M4-04.4, M4-04.9: the event table of the trading test (protocol `docs/experiments/ms4-heldout-protocol.md`, section 10; ADR-0031).

One row per claim (its first issue), development and held-out in one table (`split`):
  development  claims issued before 2025-01-01, for writing and testing the code of Test 1 and Test 2. They are never evidence.
               - Without the evidence tables of M4-12 and M4-13 (the first build): the claims with a rolling-fold probability of the
                 frozen group A run (`predictions.parquet`, split `development`, `fold_<issue year>`), all revenue.
               - With them (M4-04.9): the claims of M4-15's table (`families.build_table`: revenue, gross margin, capex, non-GAAP,
                 directional and non-numeric; development rows only) issued in a fold year, 2019 to 2024. The group A claims are among
                 the revenue claims and keep their probability; the build stops if one is missing or differs.
  heldout      - the claims of `docs/evidence/ms4/heldout/a0/claims.parquet` (`candidate_p`), the file the one allowed A0 run wrote
                 for this test: revenue only. The `live` rows of `predictions.parquet` are refused.
               - With `--heldout-families` (M4-04.9 (c)): the claims M4-15's served bundle scored in its one held-out evaluation
                 (protocol `m415_heldout_v1`, PR #261: `docs/evidence/ms4/heldout_m415/unified/predictions.parquet`), with
                 `p_families` = its `p_fulfilled`; from that file only the claim id, CIK, family, t0 date and that probability are
                 read (it also holds outcomes). Revenue, gross margin, capex and directional: M4-12's and M4-13's readers ran on
                 development claims only, so non-GAAP and non-numeric have no held-out claim. The team's decision of ADR-0043 item 8
                 (amendment of 2026-11-30) names variant V5 of this test as a use of these probabilities. Each claim's predicate is
                 not in that file, so it comes from the label run of the freeze in ONE logged final-evaluation read
                 (`heldout_family_claims`): predicate columns only, mapped as the development rows of the same family; no verdict,
                 realized value or outcome date is kept. A claim A0 also scored keeps A0's row (its fields must be equal) and gains
                 `p_families`; so the rows of V1 to V4 do not change.

Per claim:
  t0_at        the guidance filing's EDGAR acceptance time (naive US/Eastern, `filings.acceptance_et`)
  entry_day    the first session that opens after `t0_at` (Test 2 enters at its close)
  release      A claim with a target fiscal period (every family but non-numeric), by the rule of section 10: the first earnings 8-K
               (`8-K-2.02` or `8-K-earnings`, period not ambiguous) that reports the period, accepted after `t0_at` and after the
               period's end (`earnings_8k`); when there is none, the filing that first reported the fact (`fact_filing`:
               `fact_accession` of the label store, also for the bundle's held-out rows; the processed run's first-reported
               accession of that period for an A0 held-out row or a directional row), or for a non-GAAP claim the release M4-12
               read (`company_release`). A directional claim's period is its window; a four-quarter window ends with its last
               quarter (a development row without a window falls back to its target period; a held-out row does not).
               A non-numeric claim: the SEC filing its verdict cites, at its acceptance time (`evidence_filing`); when the evidence
               is a web page or a filing outside the processed run, only its date is known (`evidence_date`), and day 0 is that date
               when it is a session, else the next session. This rule is not in section 10: it is a development build, and a
               variant on these rows must be appended to section 10 before it runs.
               None of these: `status` is `no_resolving_release`, counted, and the row stays.
  day0..day2   the first session that opens after the release's acceptance time, and the two sessions after it
  est_first, est_last   sessions -250 and -30 from day 0 (the beta window of Test 1)
  p, p_source  the registered probability at t0 (section 10: the frozen candidate, group A) and where it comes from (`fold_2019` ..
               `fold_2024`, or `heldout_a0`); empty for a claim group A did not score
  p_families, p_families_source   the rolling-fold probability of the model M4-15.10 kept (FAMILY_MODEL), from `--family-predictions`
               (`predictions.parquet` of the run that fitted it; local on its owner's machine, never published); on a held-out claim
               the served bundle's probability at t0 (`heldout_m415`); empty without them
With `--crsp-dir` and `--factors-dir`, coverage reasons from the DATES of the price and factor files (`t1_cov`, `t1_model`, `n_est`,
`t2_cov`, `permno`). No return, price or factor value is read into the table or written anywhere: CRSP rows are licensed (ADR-0003).

Writes `events.parquet` and `manifest.json` under `--out`. The manifest holds the inputs with their sha256, the counts by split and
reason (and by family), the session check and the tercile breakpoints of the development probabilities, fixed here before any return
is joined. No verdict is written.

Not investment advice. A guidance miss is not an accusation of bad faith.
"""
from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from src.predict import dataset, dynamic, families
from src.resolve import split
from src.resolve.rule import parse_label

from . import sessions
from .heldout import sha256

HELDOUT_START = pd.Timestamp(split.HELDOUT_START)
WINDOW_LAST = 2                                   # the event window is day 0 to day +2
EST_FIRST, EST_LAST, EST_MIN = -250, -30, 120     # beta window of Test 1 and the returns it needs; fewer: market-adjusted, counted
HELDOUT_SOURCE = "heldout_a0"
HELDOUT_FAMILY_SOURCE = "heldout_m415"            # p_families_source of a held-out claim: the bundle's one held-out evaluation
HELDOUT_FAMILY_FILE_COLUMNS = ["proposition_id", "cik", "family", "t0_date", "p_fulfilled"]   # of PR #261's file; nothing else is read
HELDOUT_PREDICATE_COLUMNS = ["proposition_id", "cik", "accession", "t0_date", "target_label", "quantity", "guided_low", "guided_high",
                             "company_group", "inclusion_prob", "fact_accession", "dir_quantity", "dir_window", "processed_run"]
HELDOUT_READ_PURPOSE = ("M4-04.9 (c) final evaluation: predicate columns of the held-out claims M4-15's bundle scored "
                        "(m415_heldout_v1), for variants V5 and V6 of the trading test (ADR-0043 item 8, amendment of 2026-11-30); "
                        "no verdict column")
NO_HELDOUT_FAMILIES = ("nongaap", "non_numeric")  # their readers (M4-12, M4-13) ran on development claims only
REGISTERED_FAMILY = "revenue"                    # the family of the frozen candidate (group A, ADR-0028) and of section 10
FACT_FAMILIES = families.XBRL_FAMILIES            # their label rows carry the accession that first reported the fact
EVIDENCE_FAMILY = "non_numeric"                   # its event is the evidence its verdict cites, not a fiscal period's release
FAMILY_MODEL = "unified_tpfn35_platt"             # the model M4-15.10 kept (ADR-0043, amendment of 2026-11-24)
FAMILY_P = families.UNIFIED_MODELS[FAMILY_MODEL]  # its column in a `families run`'s predictions.parquet
FAMILY_LABEL_COLUMNS = ["proposition_id", "inclusion_prob", "fact_accession", "evidence_accession", "processed_run"]
FACTOR_FILES = {"ff3": "F-F_Research_Data_Factors_daily_CSV.zip", "ff5": "F-F_Research_Data_5_Factors_2x3_daily_CSV.zip",
                "mom": "F-F_Momentum_Factor_daily_CSV.zip"}
LABEL_COLUMNS = ["proposition_id", "cik", "accession", "target_label", "quantity", "guided_low", "guided_high", "company_group",
                 "inclusion_prob", "fact_accession", "processed_run", "label_run_id"]
HELDOUT_COLUMNS = ["proposition_id", "cik", "accession", "target_label", "quantity", "guided_low", "guided_high", "company_group",
                   "inclusion_prob", "t0_date", "candidate_p"]
CLAIM_COLUMNS = ["claim_id", "split", "family", "cik", "company_group", "inclusion_prob", "quantity", "target_label", "guided_low",
                 "guided_high", "guidance_accession", "t0_date", "fact_accession", "evidence_accession", "evidence_date", "p",
                 "p_source", "p_families", "p_families_source"]
SHARED_WITH_GROUP_A = ["cik", "company_group", "inclusion_prob", "quantity", "target_label", "guided_low", "guided_high",
                       "guidance_accession", "t0_date", "fact_accession"]
SCHEMA = pa.schema([
    ("claim_id", pa.string()), ("split", pa.string()), ("family", pa.string()), ("cik", pa.string()), ("company_group", pa.string()),
    ("inclusion_prob", pa.float64()), ("quantity", pa.string()), ("target_label", pa.string()), ("guided_low", pa.float64()),
    ("guided_high", pa.float64()), ("guidance_accession", pa.string()), ("t0_at", pa.timestamp("us")), ("t0_date", pa.date32()),
    ("entry_day", pa.date32()), ("target_fy", pa.int64()), ("target_fq", pa.int64()), ("target_is_fy", pa.bool_()),
    ("period_end", pa.date32()), ("release_accession", pa.string()), ("release_at", pa.timestamp("us")),
    ("release_basis", pa.string()), ("release_source_type", pa.string()), ("day0", pa.date32()), ("day1", pa.date32()),
    ("day2", pa.date32()), ("est_first", pa.date32()), ("est_last", pa.date32()), ("hold_sessions", pa.int64()),
    ("p", pa.float64()), ("p_source", pa.string()), ("p_families", pa.float64()), ("p_families_source", pa.string()),
    ("status", pa.string()), ("permno", pa.string()), ("t1_cov", pa.string()),
    ("n_est", pa.int64()), ("t1_model", pa.string()), ("t2_cov", pa.string()),
])
DAY_COLUMNS = [f.name for f in SCHEMA if f.type == pa.date32()]


class Stop(Exception):
    """An input is not what this table may be built from."""


# ---- claims -----------------------------------------------------------------------------------------------------------------------
def development_claims(labels_path: str | Path, predictions_path: str | Path) -> tuple[pd.DataFrame, dict]:
    """(claims, info): one row per development claim with a rolling-fold probability. Stops when a prediction is not out of sample
    (its fold is not its issue year) or is issued from 2025-01-01."""
    pred = pd.read_parquet(predictions_path, columns=["claim_id", "first_issue_id", "split", "as_of", "p_fulfilled", "model_source",
                                                      "model_version"])
    d = pred[pred.split == "development"]
    if d.empty:
        raise Stop(f"{predictions_path} has no development row")
    if (d.groupby("first_issue_id").p_fulfilled.nunique() != 1).any():
        raise Stop("mentions of one claim carry different probabilities")
    first = d.drop_duplicates("first_issue_id").reset_index(drop=True)
    as_of = pd.to_datetime(first.as_of)
    if (as_of >= HELDOUT_START).any():
        raise Stop("a development prediction is issued from 2025-01-01")
    if not (first.model_source == "fold_" + as_of.dt.year.astype(str)).all():
        raise Stop("a development probability is not its issue year's rolling fold (it would not be out of sample)")
    rows = split.read_split(labels_path, "development", columns=LABEL_COLUMNS)
    r = rows[rows.proposition_id.isin(set(first.first_issue_id))]
    if len(r) != len(first) or not r.proposition_id.is_unique:
        raise Stop(f"{len(first)} predicted development claims, {len(r)} label rows")
    m = first.merge(r, left_on="first_issue_id", right_on="proposition_id", validate="1:1")
    t0 = pd.to_datetime(m.t0_date)
    if not (t0 == pd.to_datetime(m.as_of)).all():
        raise Stop("a prediction's as_of is not its claim's t0 date")
    claims = pd.DataFrame({
        "claim_id": m.proposition_id, "split": "development", "family": REGISTERED_FAMILY, "cik": m.cik,
        "company_group": m.company_group, "inclusion_prob": m.inclusion_prob.astype(float), "quantity": m.quantity,
        "target_label": m.target_label, "guided_low": m.guided_low.astype(float), "guided_high": m.guided_high.astype(float),
        "guidance_accession": m.accession, "t0_date": t0, "fact_accession": m.fact_accession, "evidence_accession": None,
        "evidence_date": pd.NaT, "p": m.p_fulfilled.astype(float), "p_source": m.model_source, "p_families": np.nan,
        "p_families_source": None})
    info = {"model_version": sorted(first.model_version.unique()), "label_run_id": sorted(r.label_run_id.dropna().unique()),
            "processed_run": sorted(r.processed_run.dropna().unique()), "mentions": int(len(d)), "claims": int(len(first)),
            "prediction_rows_not_read": {k: int(v) for k, v in pred[pred.split != "development"].split.value_counts().items()}}
    return claims[CLAIM_COLUMNS], info


def heldout_claims(claims_path: str | Path) -> pd.DataFrame:
    """The held-out claims of the A0 run record, with `candidate_p`. No outcome column is read."""
    h = pd.read_parquet(claims_path, columns=HELDOUT_COLUMNS)
    t0 = pd.to_datetime(h.t0_date)
    if (t0 < HELDOUT_START).any():
        raise Stop("a row of the held-out file is issued before 2025-01-01")
    if not h.proposition_id.is_unique or h.candidate_p.isna().any():
        raise Stop("the held-out file has a repeated claim or a claim without a probability")
    claims = pd.DataFrame({
        "claim_id": h.proposition_id, "split": "heldout", "family": REGISTERED_FAMILY, "cik": h.cik,
        "company_group": h.company_group, "inclusion_prob": h.inclusion_prob.astype(float), "quantity": h.quantity,
        "target_label": h.target_label, "guided_low": h.guided_low.astype(float), "guided_high": h.guided_high.astype(float),
        "guidance_accession": h.accession, "t0_date": t0, "fact_accession": None, "evidence_accession": None,
        "evidence_date": pd.NaT, "p": h.candidate_p.astype(float), "p_source": HELDOUT_SOURCE, "p_families": np.nan,
        "p_families_source": None})
    return claims[CLAIM_COLUMNS]


def heldout_family_claims(labels_path: str | Path, predictions_path: str | Path,
                          log_path: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """(claims, info): the held-out claims M4-15's served bundle scored (protocol `m415_heldout_v1`; ADR-0043 item 8, amendment of
    2026-11-30, which names variant V5 of this test), with `p_families` = the bundle's `p_fulfilled`. Only HELDOUT_FAMILY_FILE_COLUMNS
    are read from that file. The predicates come from the label run in one final-evaluation read of HELDOUT_PREDICATE_COLUMNS (the
    reader adds the outcome date and reason to compute the split; they are dropped here). They are mapped as `family_claims` maps a
    development row: a directional claim's quantity and period are those of its window and it has no bounds; `fact_accession` is
    kept for the XBRL families (the filing that first reported the fact, the fallback of section 10). One difference: a directional
    claim without a window gets no period here, where `family_claims` falls back to its target period (the table of 2026-11-30 was
    built so; one held-out claim has no window, addendum section 5)."""
    have = pq.read_schema(predictions_path).names
    if any(c not in have for c in HELDOUT_FAMILY_FILE_COLUMNS):
        raise Stop(f"{predictions_path} has no column {[c for c in HELDOUT_FAMILY_FILE_COLUMNS if c not in have]}")
    P = pd.read_parquet(predictions_path, columns=HELDOUT_FAMILY_FILE_COLUMNS)
    if not P.proposition_id.is_unique:
        raise Stop("the held-out family probabilities repeat a claim")
    if (pd.to_datetime(P.t0_date) < HELDOUT_START).any():
        raise Stop("a held-out family claim is issued before 2025-01-01")
    p = P.p_fulfilled.to_numpy(dtype=float)
    if np.isnan(p).any() or (p < 0).any() or (p > 1).any():
        raise Stop("a held-out family probability is missing or outside [0, 1]")
    if not P.family.isin(families.FAMILIES).all() or P.family.isin(NO_HELDOUT_FAMILIES).any():
        raise Stop(f"a held-out claim's family is unknown or one of {NO_HELDOUT_FAMILIES}, whose readers ran on development claims only")
    L = split.read_split(labels_path, "heldout", final_evaluation=True, purpose=HELDOUT_READ_PURPOSE,   # ADR-0043 item 8
                         columns=HELDOUT_PREDICATE_COLUMNS, log_path=log_path)[HELDOUT_PREDICATE_COLUMNS]
    L = L[L.proposition_id.isin(set(P.proposition_id))]
    if not L.proposition_id.is_unique:
        raise Stop("a held-out claim has more than one label row")
    m = P.merge(L, on="proposition_id", how="left", validate="1:1", suffixes=("", "_label"), indicator=True)
    if (m._merge != "both").any():
        raise Stop(f"{int((m._merge != 'both').sum())} held-out family claims have no held-out label row")
    if (m.cik != m.cik_label).any():
        raise Stop("a held-out claim's CIK differs between the probabilities and the label run")
    t0 = pd.to_datetime(m.t0_date).dt.normalize()
    if (t0 != pd.to_datetime(m.t0_date_label).dt.normalize()).any():
        raise Stop("a held-out claim's t0 date differs between the probabilities and the label run")
    fam, directional = m.family, m.family == "directional"
    claims = pd.DataFrame({
        "claim_id": m.proposition_id, "split": "heldout", "family": fam, "cik": m.cik, "company_group": m.company_group,
        "inclusion_prob": m.inclusion_prob.astype(float), "quantity": m.dir_quantity.where(directional, m.quantity),
        "target_label": m.dir_window.where(directional, m.target_label),
        "guided_low": m.guided_low.astype(float).where(~directional), "guided_high": m.guided_high.astype(float).where(~directional),
        "guidance_accession": m.accession, "t0_date": t0, "fact_accession": m.fact_accession.where(fam.isin(FACT_FAMILIES)),
        "evidence_accession": None, "evidence_date": pd.NaT, "p": np.nan, "p_source": None, "p_families": p,
        "p_families_source": HELDOUT_FAMILY_SOURCE})
    info = {"file": "the one held-out evaluation of M4-15's served bundle (protocol m415_heldout_v1, PR #261)",
            "columns_read": HELDOUT_FAMILY_FILE_COLUMNS, "predicate_columns": HELDOUT_PREDICATE_COLUMNS,
            "claims": {f: int((fam == f).sum()) for f in families.FAMILIES},
            "processed_run": sorted(m.processed_run.dropna().unique()), "purpose": HELDOUT_READ_PURPOSE}
    return claims[CLAIM_COLUMNS], info


def with_heldout_families(held: pd.DataFrame, fam: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """The A0 held-out claims and the bundle's, one row per claim. A claim in both keeps A0's row and gains `p_families`; it must be a
    revenue claim with the same fields (A0's file has no `fact_accession`: its rows keep none, as in the first build). The fact
    filing the label run gives such a claim is returned for a check against the processed run's (`build`)."""
    both = held.claim_id[held.claim_id.isin(set(fam.claim_id))]
    f = fam.set_index("claim_id")
    if len(both):
        a, g = held.set_index("claim_id").loc[both], f.loc[both]
        if not (g.family == REGISTERED_FAMILY).all():
            raise Stop("a claim A0 scored is not a revenue claim of the bundle's held-out claims")
        for col in [c for c in SHARED_WITH_GROUP_A if c != "fact_accession"]:
            if not _same(a[col], g[col]).all():
                raise Stop(f"the A0 held-out claims and the bundle's differ in {col}")
    out = held.copy()
    hit = out.claim_id.isin(set(both))
    out.loc[hit, "p_families"] = out.loc[hit, "claim_id"].map(f.p_families).to_numpy(dtype=float)
    out.loc[hit, "p_families_source"] = HELDOUT_FAMILY_SOURCE
    rest = fam[~fam.claim_id.isin(set(both))]
    facts = f.loc[both, "fact_accession"] if len(both) else pd.Series(dtype=object)
    return pd.concat([out, rest], ignore_index=True)[CLAIM_COLUMNS], {"a0_claims_also_scored": int(len(both)),
                                                                       "a0_fact_accession_from_label_run": facts}


def family_claims(labels_path: str | Path, non_numeric, nongaap_full, nongaap_direction) -> tuple[pd.DataFrame, dict]:
    """(claims, info): the development claims of M4-15's table issued in a fold year, one row per claim of six families, without a
    probability. `families.build_table` reads development rows only; its verdicts and outcome dates are not kept, except a
    non-numeric claim's outcome date, which is the date of its event."""
    T, c = families.build_table(labels_path, non_numeric, nongaap_full, nongaap_direction)
    T = T[T.year.isin(dataset.FOLD_YEARS)].reset_index(drop=True)
    if T.empty:
        raise Stop("no development claim is issued in a fold year")
    if (T.t0_date >= HELDOUT_START).any():
        raise Stop("a claim of the family table is issued from 2025-01-01")
    rows = pd.concat([split.read_split(labels_path, "development", columns=FAMILY_LABEL_COLUMNS)[FAMILY_LABEL_COLUMNS],
                      split.read_split(labels_path, "development", columns=FAMILY_LABEL_COLUMNS, resolved_col="dir_resolved_at",
                                       reason_col="dir_reason")[FAMILY_LABEL_COLUMNS]]).drop_duplicates("proposition_id")
    m = T.merge(rows, on="proposition_id", how="left", validate="1:1", indicator=True)
    if (m._merge != "both").any():
        raise Stop(f"{int((m._merge != 'both').sum())} claims of the family table have no development label row")
    fam = m.family
    window = m.dir_window.where(fam == "directional")                     # the period a directional predicate is about
    claims = pd.DataFrame({
        "claim_id": m.proposition_id, "split": "development", "family": fam, "cik": m.cik, "company_group": m.company_group,
        "inclusion_prob": m.inclusion_prob.astype(float), "quantity": m.quantity,
        "target_label": window.where(window.notna(), m.target_label), "guided_low": m.low.astype(float),
        "guided_high": m.high.astype(float), "guidance_accession": m.accession, "t0_date": pd.to_datetime(m.t0_date),
        "fact_accession": m.fact_accession.where(fam.isin(FACT_FAMILIES)),
        "evidence_accession": m.evidence_accession.where(fam.isin(("nongaap", EVIDENCE_FAMILY))),
        "evidence_date": pd.to_datetime(m.resolved_at.where(fam == EVIDENCE_FAMILY)), "p": np.nan, "p_source": None,
        "p_families": np.nan, "p_families_source": None})
    info = {"table": "src.predict.families.build_table (M4-15.2), claims issued in a fold year", "fold_years": list(dataset.FOLD_YEARS),
            "claims_in_table": {f: int(n) for f, n in c["claims"].items()},
            "claims": {f: int((fam == f).sum()) for f in families.FAMILIES}, "label_run_id": c["label_run_id"],
            "processed_run": sorted(m.processed_run.dropna().unique()), "source_runs": c["source_runs"]}
    return claims[CLAIM_COLUMNS], info


def _same(a: pd.Series, b: pd.Series) -> pd.Series:
    """Element-wise equality of two aligned columns, with two missing values equal."""
    if pd.api.types.is_float_dtype(a) or pd.api.types.is_float_dtype(b):
        a, b = pd.to_numeric(a, errors="coerce"), pd.to_numeric(b, errors="coerce")
    return (a == b) | (a.isna() & b.isna())


def with_group_a(fam: pd.DataFrame, a0: pd.DataFrame) -> pd.DataFrame:
    """The family claims with the group A probability on the claims group A scored. Stops unless each of them is a revenue claim of
    the family table with the same fields: the events of the first build must not change."""
    missing = set(a0.claim_id) - set(fam.claim_id)
    if missing:
        raise Stop(f"{len(missing)} claims with a group A probability are not in the family table, e.g. {sorted(missing)[0]}")
    a, f = a0.set_index("claim_id"), fam.set_index("claim_id").loc[a0.claim_id]
    if not (f.family == REGISTERED_FAMILY).all():
        raise Stop("a claim with a group A probability is not a revenue claim of the family table")
    for col in SHARED_WITH_GROUP_A:
        if not _same(a[col], f[col]).all():
            raise Stop(f"the family table and the group A claims differ in {col}")
    out = fam.copy()
    out["p"], out["p_source"] = out.claim_id.map(a.p), out.claim_id.map(a.p_source)
    return out


def with_family_p(claims: pd.DataFrame, predictions_path: str | Path) -> tuple[pd.DataFrame, dict]:
    """The development claims with `p_families`: FAMILY_P of a `families run`'s predictions.parquet, joined by first-issue
    proposition id. Only the claim's id, family, fold and that column are read (the file also holds outcomes). Stops unless the file
    covers exactly the claims, each in its own family and in the fold of its issue year."""
    cols = ["proposition_id", "family", "fold", FAMILY_P]
    have = pq.read_schema(predictions_path).names
    if any(c not in have for c in cols):
        raise Stop(f"{predictions_path} has no column {[c for c in cols if c not in have]}: it is not a run of {FAMILY_MODEL}")
    P = pd.read_parquet(predictions_path, columns=cols)
    if not P.proposition_id.is_unique:
        raise Stop("the family predictions repeat a claim")
    if set(P.proposition_id) != set(claims.claim_id):
        raise Stop(f"the family predictions hold {len(P)} claims, the table {len(claims)}; "
                   f"{len(set(P.proposition_id) ^ set(claims.claim_id))} are in one only")
    P = P.set_index("proposition_id").loc[claims.claim_id]
    if not (P.family.to_numpy() == claims.family.to_numpy()).all():
        raise Stop("a claim's family differs between the predictions and the table")
    if not (P.fold.to_numpy() == pd.to_datetime(claims.t0_date).dt.year.to_numpy()).all():
        raise Stop("a family probability is not its issue year's rolling fold (it would not be out of sample)")
    p = P[FAMILY_P].to_numpy(dtype=float)
    if np.isnan(p).any() or (p < 0).any() or (p > 1).any():
        raise Stop("a family probability is missing or outside [0, 1]")
    out = claims.copy()
    out["p_families"], out["p_families_source"] = p, ("fold_" + P.fold.astype(int).astype(str)).to_numpy()
    return out, {"model": FAMILY_MODEL, "column": FAMILY_P, "claims": int(len(P))}


# ---- releases ---------------------------------------------------------------------------------------------------------------------
def earnings_releases(filings: pd.DataFrame) -> dict:
    """(cik, fiscal year, fiscal quarter) -> its earnings 8-Ks as (acceptance time, accession, source type), earliest first. The
    filter is `dynamic.release_dates`': a filing whose period is ambiguous reports no period."""
    f = filings[filings.source_type.isin(dynamic.EARNINGS_SOURCES) & filings.fiscal_year.notna() & filings.fiscal_quarter.notna()
                & filings.acceptance_et.notna()]
    f = f[~f.period_basis.astype(str).str.contains("ambiguous")].sort_values(["acceptance_et", "accession"], kind="mergesort")
    out: dict = {}
    for c, y, q, at, acc, src in zip(f.cik, f.fiscal_year, f.fiscal_quarter, f.acceptance_et, f.accession, f.source_type):
        out.setdefault((c, int(y), int(q)), []).append((at, acc, src))
    return out


def fact_filings(fin: pd.DataFrame) -> dict:
    """(cik, fiscal year, fiscal quarter or "FY") -> the accession that first reported the period's revenue (`fin_periods`)."""
    f = fin[fin.period_type.isin(("Q", "FY")) & (fin.period_status == "ok") & fin.revenue_first_accn.notna() & fin.fiscal_year.notna()]
    f = f.sort_values(["revenue_first_filed_date", "revenue_first_accn"], kind="mergesort")
    out: dict = {}
    for c, kind, y, q, acc in zip(f.cik, f.period_type, f.fiscal_year, f.fiscal_quarter, f.revenue_first_accn):
        if kind == "Q" and pd.isna(q):
            continue
        out.setdefault((c, int(y), "FY" if kind == "FY" else int(q)), acc)
    return out


def _target(label: str, fye_month) -> tuple:
    """(fiscal year, fiscal quarter, full year?, nominal period end) of a target label; all missing when it cannot be read. A window
    `FY2022Q1-FY2022Q4` (a directional claim's four quarters) is read as its last quarter: the window is known when that is reported."""
    if not isinstance(label, str):
        return None, None, None, pd.NaT
    label = label.split("-")[-1]
    fy, fq, _, end = dynamic.target_period(label, fye_month)
    if fy != fy:
        return None, None, None, pd.NaT
    return int(fy), int(fq), parse_label(label)[1].period_type == "FY", pd.Timestamp(end)


def add_events(claims: pd.DataFrame, filings: pd.DataFrame, fin: pd.DataFrame, dim: pd.DataFrame,
               cal: sessions.Sessions) -> tuple[pd.DataFrame, dict]:
    """(events, checks): the timing columns for every claim (the module text gives the rule per family). A claim that gets no event
    keeps its row with the reason in `status`."""
    accepted, source_type = dict(zip(filings.accession, filings.acceptance_et)), dict(zip(filings.accession, filings.source_type))
    releases, facts, fye = earnings_releases(filings), fact_filings(fin), dict(zip(dim.cik, dim.fye_month))
    checks = {"release_candidates_not_after_t0": 0, "release_candidates_not_after_period_end": 0,
              "fact_accession_of_processed_run": {"compared": 0, "equal": 0},
              "nongaap_earnings_8k_is_the_release_m4_12_read": {"compared": 0, "equal": 0}}
    rows = []
    for r in claims.itertuples(index=False):
        row = {"t0_at": pd.NaT, "entry_day": pd.NaT, "target_fy": None, "target_fq": None, "target_is_fy": None, "period_end": pd.NaT,
               "release_accession": None, "release_at": pd.NaT, "release_basis": None, "release_source_type": None, "day0": pd.NaT,
               "day1": pd.NaT, "day2": pd.NaT, "est_first": pd.NaT, "est_last": pd.NaT, "hold_sessions": None, "status": "ok"}
        rows.append(row)
        t0_at = accepted.get(r.guidance_accession, pd.NaT)
        if pd.isna(t0_at):
            row["status"] = "no_guidance_acceptance_time"
            continue
        if pd.Timestamp(t0_at).normalize() != pd.Timestamp(r.t0_date):
            raise Stop(f"{r.claim_id}: t0 date {pd.Timestamp(r.t0_date).date()} is not its filing's acceptance date {t0_at}")
        row.update(t0_at=t0_at, entry_day=cal.after(t0_at))
        fy, fq, is_fy, end = _target(r.target_label, fye.get(r.cik))
        if fy is not None:
            row.update(target_fy=fy, target_fq=fq, target_is_fy=is_fy, period_end=end)
        cited = r.evidence_accession if isinstance(r.evidence_accession, str) else None
        if r.family == EVIDENCE_FAMILY:                           # the evidence its verdict cites
            at = accepted.get(cited, pd.NaT) if cited else pd.NaT
            if not pd.isna(at) and at > t0_at:
                row.update(release_at=at, release_accession=cited, release_source_type=source_type.get(cited),
                           release_basis="evidence_filing")
            elif not pd.isna(r.evidence_date) and pd.Timestamp(r.evidence_date) > pd.Timestamp(t0_at).normalize():
                row.update(release_at=pd.Timestamp(r.evidence_date).normalize(), release_accession=cited, release_basis="evidence_date")
            else:
                row["status"] = "no_resolving_release"
                continue
        else:                                                     # section 10: the release of the target fiscal period
            if fy is None:
                row["status"] = "no_target_period"
                continue
            cand = releases.get((r.cik, fy, fq), [])
            late = [c for c in cand if c[0] > t0_at]
            ok = [c for c in late if c[0].normalize() > end]
            checks["release_candidates_not_after_t0"] += len(cand) - len(late)
            checks["release_candidates_not_after_period_end"] += len(late) - len(ok)
            own = facts.get((r.cik, fy, "FY" if is_fy else fq))
            if r.family == REGISTERED_FAMILY and isinstance(r.fact_accession, str):
                checks["fact_accession_of_processed_run"]["compared"] += 1
                checks["fact_accession_of_processed_run"]["equal"] += int(own == r.fact_accession)
            if ok:
                row.update(release_at=ok[0][0], release_accession=ok[0][1], release_source_type=ok[0][2], release_basis="earnings_8k")
                if r.family == "nongaap" and cited:
                    checks["nongaap_earnings_8k_is_the_release_m4_12_read"]["compared"] += 1
                    checks["nongaap_earnings_8k_is_the_release_m4_12_read"]["equal"] += int(ok[0][1] == cited)
            else:
                acc, basis = (cited, "company_release") if r.family == "nongaap" else (
                    r.fact_accession if isinstance(r.fact_accession, str) else own, "fact_filing")
                at = accepted.get(acc, pd.NaT) if acc else pd.NaT
                if pd.isna(at) or at <= t0_at:
                    row["status"] = "no_resolving_release"
                    continue
                row.update(release_at=at, release_accession=acc, release_basis=basis,
                           release_source_type=source_type.get(acc) if basis == "company_release" else None)   # as the first build
        d0 = cal.after(row["release_at"])
        row.update(day0=d0, day1=cal.shift(d0, 1), day2=cal.shift(d0, WINDOW_LAST), est_first=cal.shift(d0, EST_FIRST),
                   est_last=cal.shift(d0, EST_LAST))
        row["hold_sessions"] = cal.position(row["day2"]) - cal.position(row["entry_day"])
    ev = pd.concat([claims.reset_index(drop=True), pd.DataFrame(rows)], axis=1)
    return ev, checks


# ---- coverage (dates of the licensed and public files; no value) --------------------------------------------------------------------
def return_days(crsp_dir: str | Path, ciks) -> tuple[dict, pd.DatetimeIndex, dict]:
    """(cik10 -> permno -> sorted days with a return, every day any file has a row, files read per dated folder). A later dated
    folder replaces an earlier one's rows. Only the date and whether the return is missing are kept."""
    out, every, folders = {}, set(), {}
    for cik in sorted({str(c).zfill(10) for c in ciks}):
        files = sorted(glob.glob(str(Path(crsp_dir) / cik / "*" / "daily.csv")))
        if not files:
            continue
        parts = []
        for i, f in enumerate(files):
            x = pd.read_csv(f, usecols=["permno", "dlycaldt", "dlyret"], dtype={"permno": str})
            parts.append(pd.DataFrame({"permno": x.permno, "day": pd.to_datetime(x.dlycaldt), "has": x.dlyret.notna(), "v": i}))
            folders[Path(f).parent.name] = folders.get(Path(f).parent.name, 0) + 1
        x = pd.concat(parts).sort_values("v", kind="mergesort").drop_duplicates(["permno", "day"], keep="last")
        every.update(x.day.unique())
        out[cik] = {p: np.sort(g.day[g.has].to_numpy(dtype="datetime64[ns]")) for p, g in x.groupby("permno")}
    return out, pd.DatetimeIndex(sorted(every)), folders


def factor_days(factors_dir: str | Path) -> tuple[dict, str]:
    """(file key -> its daily dates, the dated folder read): the newest snapshot under `factors_dir`."""
    folders = sorted(p for p in Path(factors_dir).iterdir() if p.is_dir())
    if not folders:
        raise Stop(f"no factor snapshot under {factors_dir}")
    out = {}
    for key, name in FACTOR_FILES.items():
        with zipfile.ZipFile(folders[-1] / name) as z:
            text = z.read(z.namelist()[0]).decode("latin-1")
        first = [line.split(",")[0].strip() for line in text.splitlines()]
        out[key] = pd.to_datetime([s for s in first if len(s) == 8 and s.isdigit()], format="%Y%m%d")
    return out, folders[-1].name


def read_links(paths: list[str | Path]) -> pd.DataFrame:
    """The reviewed CIK-PERMNO links (`src/ingest/config/crsp_links*.csv`): primary rows with their validity interval."""
    lk = pd.concat([pd.read_csv(p, dtype=str) for p in paths], ignore_index=True)
    lk = lk[(lk.primary == "true") & lk.permno.notna()].copy()
    lk["start"], lk["end"] = pd.to_datetime(lk.link_start), pd.to_datetime(lk.link_end)
    return lk[["cik10", "permno", "start", "end"]]


def permno_at(links: pd.DataFrame, cik10: str, day) -> str | None:
    """The primary PERMNO of a company on a day; None when no link covers it."""
    m = links[(links.cik10 == cik10) & ~(links.start > day) & ~(links.end < day)]
    return None if m.empty else m.sort_values("start").permno.iloc[-1]


def check_sessions(cal: sessions.Sessions, price_days: pd.DatetimeIndex, factors: dict) -> dict:
    """Stops unless the session rules give exactly the days of the price files and of each factor file over that file's range."""
    out = {}
    for name, days in [("prices", price_days)] + sorted(factors.items()):
        days = days[days >= cal.days[0]]
        rule = cal.between(days.min(), days.max())
        if not rule.equals(pd.DatetimeIndex(days)):
            diff = rule.symmetric_difference(days)
            raise Stop(f"the session rules differ from the {name} file dates on {[d.date().isoformat() for d in diff[:5]]}")
        out[name] = {"first": days.min().date().isoformat(), "last": days.max().date().isoformat(), "sessions": int(len(days))}
    return out


def _n(days: np.ndarray, first, last) -> int:
    """Days with a return from `first` to `last`, both included."""
    a, b = np.datetime64(pd.Timestamp(first), "ns"), np.datetime64(pd.Timestamp(last), "ns")
    return int(np.searchsorted(days, b, side="right") - np.searchsorted(days, a, side="left"))


def _window_reason(days: np.ndarray | None, first, last, cal: sessions.Sessions) -> str:
    """Why a company's returns do or do not cover the sessions `first` to `last`."""
    if days is None or len(days) == 0:
        return "no_price_rows"
    if _n(days, first, last) == len(cal.between(first, last)):
        return "covered"
    if days[-1] < np.datetime64(pd.Timestamp(last), "ns"):
        return "series_ends_in_or_before_window"
    if days[0] > np.datetime64(pd.Timestamp(first), "ns"):
        return "series_starts_in_or_after_window"
    return "missing_return_in_window"


def add_coverage(ev: pd.DataFrame, returns: dict, links: pd.DataFrame, price_last: pd.Timestamp, factor_last: dict,
                 cal: sessions.Sessions) -> pd.DataFrame:
    """Coverage columns for the events with `status` ok.
    t1_cov  Test 1 (returns and FF3 factors on day 0 to day +2): `covered`, `after_price_end` / `after_factor_end` (section 10's
            uncovered events), `no_permno`, or why the company's series does not cover the window.
    t1_model, n_est  for a covered event: `ff3` when the beta window has at least 120 returns (`n_est`), else `market_adjusted`.
    t2_cov  Test 2 (returns on every session after `entry_day` up to day +2, with the FF3, FF5 and momentum factors): as `t1_cov`,
            plus `no_holding_period` (day +2 is not after the entry day). `series_ends_in_or_before_window` is a delisting inside
            the holding period: Test 2 uses the delisting return (M4-04.6)."""
    ev = ev.copy()
    cols = {"permno": [], "t1_cov": [], "n_est": [], "t1_model": [], "t2_cov": []}
    t2_factor_last = min(factor_last.values())
    for r in ev.itertuples(index=False):
        if r.status != "ok":
            for c in cols:
                cols[c].append(None)
            continue
        cik = str(r.cik).zfill(10)
        permno = permno_at(links, cik, r.day0)
        days = returns.get(cik, {}).get(permno) if permno else None
        if r.day2 > price_last:
            t1 = "after_price_end"
        elif r.day2 > factor_last["ff3"]:
            t1 = "after_factor_end"
        elif permno is None:
            t1 = "no_permno"
        else:
            t1 = _window_reason(days, r.day0, r.day2, cal)
        n_est = _n(days, r.est_first, r.est_last) if days is not None else 0
        if r.hold_sessions <= 0:
            t2 = "no_holding_period"
        elif r.day2 > price_last:
            t2 = "after_price_end"
        elif r.day2 > t2_factor_last:
            t2 = "after_factor_end"
        else:
            p_entry = permno_at(links, cik, r.entry_day)
            held = returns.get(cik, {}).get(p_entry) if p_entry else None
            t2 = "no_permno" if p_entry is None else _window_reason(held, cal.shift(r.entry_day, 1), r.day2, cal)
        cols["permno"].append(permno); cols["t1_cov"].append(t1); cols["n_est"].append(n_est)
        cols["t1_model"].append(None if t1 != "covered" else "ff3" if n_est >= EST_MIN else "market_adjusted"); cols["t2_cov"].append(t2)
    for c, v in cols.items():
        ev[c] = v
    return ev


# ---- the table ----------------------------------------------------------------------------------------------------------------------
def breakpoints(p: pd.Series) -> dict:
    """Tercile breakpoints of the development probabilities, one per claim that has one (section 10: fixed from the frozen
    candidate's development predictions, not from held-out p). Test 2 is long above `high` and short at or below `low`."""
    p = p.dropna()
    lo, hi = np.quantile(p.to_numpy(dtype=float), [1 / 3, 2 / 3])
    return {"n": int(len(p)), "low": round(float(lo), 6), "high": round(float(hi), 6),
            "definition": "1/3 and 2/3 quantiles (linear) of p over the development claims with a rolling-fold probability, one per claim"}


def to_table(ev: pd.DataFrame) -> pa.Table:
    ev = ev.copy()
    for c in SCHEMA.names:
        if c not in ev:
            ev[c] = None
    for c in DAY_COLUMNS:
        ev[c] = pd.to_datetime(ev[c]).dt.date
    for c in ("target_fy", "target_fq", "hold_sessions", "n_est"):
        ev[c] = pd.array(ev[c], dtype="Int64")
    ev["target_is_fy"] = pd.array(ev["target_is_fy"], dtype="boolean")
    order = ev.assign(_s=ev.split.map({"development": 0, "heldout": 1})).sort_values(["_s", "t0_at", "cik", "claim_id"], kind="mergesort")
    return pa.Table.from_pandas(order[SCHEMA.names], schema=SCHEMA, preserve_index=False).replace_schema_metadata(None)


def _by(ev: pd.DataFrame, col: str) -> dict:
    if col not in ev or ev[col].isna().all():
        return {}
    return {s: {str(k): int(v) for k, v in g[col].value_counts().sort_index().items()} for s, g in ev.groupby("split")}


def _vc(s: pd.Series) -> dict:
    return {str(k): int(v) for k, v in s.value_counts().sort_index().items()}


def _family_counts(g: pd.DataFrame) -> dict:
    """One family's rows of one split: claims, events and coverage."""
    ok = g[g.status == "ok"]
    out = {"rows": int(len(g)), "companies": int(g.cik.nunique()), "with_p": int(g.p.notna().sum()),
           "with_p_families": int(g.p_families.notna().sum()), "status": _vc(g.status), "release_basis": _vc(ok.release_basis),
           "company_event_days": int(len(ok.drop_duplicates(["cik", "day0"])))}
    for c in ("t1_cov", "t2_cov"):
        if c in ok and ok[c].notna().any():
            out[c] = _vc(ok[c])
    return out


def counts(ev: pd.DataFrame) -> dict:
    ok = ev[ev.status == "ok"]
    out = {"rows": {k: int(v) for k, v in ev.split.value_counts().sort_index().items()},
           "companies": {s: int(g.cik.nunique()) for s, g in ev.groupby("split")},
           "with_p": {s: int(g.p.notna().sum()) for s, g in ev.groupby("split")},
           "with_p_families": {s: int(g.p_families.notna().sum()) for s, g in ev.groupby("split")},
           "status": _by(ev, "status"), "release_basis": _by(ok, "release_basis"),
           "company_event_days": {s: int(len(g.drop_duplicates(["cik", "day0"]))) for s, g in ok.groupby("split")},
           "t0_year": _by(ev.assign(y=pd.to_datetime(ev.t0_date).dt.year), "y")}
    for c in ("t1_cov", "t1_model", "t2_cov"):
        out[c] = _by(ok, c)
    if "t1_cov" in ok and ok.t1_cov.notna().any():
        cov = ok[ok.t1_cov == "covered"]
        out["company_event_days_covered_t1"] = {s: int(len(g.drop_duplicates(["cik", "day0"]))) for s, g in cov.groupby("split")}
    out["by_family"] = {s: {f: _family_counts(g[g.family == f]) for f in families.FAMILIES if (g.family == f).any()}
                        for s, g in ev.groupby("split")}
    scored = ev[ev.p.notna()]                                      # the rows of the registered tests: group A's claims
    out["registered"] = {s: _family_counts(g) for s, g in scored.groupby("split")}
    return out


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True).stdout.strip()


def _rel(path: str | Path, repo: Path) -> str:
    p = Path(path).resolve()
    return str(p.relative_to(repo)) if p.is_relative_to(repo) else p.name


def _file(path: str | Path, repo: Path) -> dict:
    return {"path": _rel(path, repo), "sha256": sha256(path)}


def build(labels: str | Path, predictions: str | Path, heldout_file: str | Path, processed: str | Path, *,
          crsp_dir: str | Path | None = None, factors_dir: str | Path | None = None, links: list[str | Path] | None = None,
          cal: sessions.Sessions | None = None, family_tables: dict | None = None,
          family_predictions: str | Path | None = None, heldout_families: str | Path | None = None,
          access_log: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """(events, manifest parts) from the inputs named in the module text. `family_tables`: the evidence tables of M4-12 and M4-13
    (`non_numeric`, `nongaap_full`, `nongaap_direction`: a path or a list of paths each); with them the development rows are the
    claims of every family, without them the group A claims only. `family_predictions` needs `family_tables`; `heldout_families`
    (the bundle's held-out probabilities, M4-04.9 (c)) needs `family_predictions`, and reads the label run's held-out predicates once
    (logged to `access_log`, by default the shared log)."""
    cal = cal or sessions.Sessions()
    P = Path(processed)
    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "accession", "source_type", "fiscal_year", "fiscal_quarter",
                                                              "period_basis", "acceptance_et"])
    fin = pd.read_parquet(P / "fin_periods.parquet", columns=["cik", "period_type", "period_status", "fiscal_year", "fiscal_quarter",
                                                              "revenue_first_accn", "revenue_first_filed_date"])
    dim = pd.read_parquet(P / "dim_company.parquet", columns=["cik", "fye_month"])
    dev, info = development_claims(labels, predictions)
    if info["processed_run"] != [P.name]:
        raise Stop(f"the labels were resolved on {info['processed_run']}, not on the processed run {P.name}")
    parts: dict = {"claims": info, "families": None, "family_probabilities": None, "tercile_breakpoints_families": None,
                   "heldout_families": None}
    if family_predictions and not family_tables:
        raise Stop("family predictions need the evidence tables of the family claims")
    if heldout_families and not family_predictions:
        raise Stop("held-out family probabilities need the development ones (their terciles come from development rows)")
    if family_tables:
        fam, parts["families"] = family_claims(labels, family_tables["non_numeric"], family_tables["nongaap_full"],
                                               family_tables["nongaap_direction"])
        if parts["families"]["processed_run"] != [P.name]:
            raise Stop(f"the family claims were resolved on {parts['families']['processed_run']}, not on {P.name}")
        dev = with_group_a(fam, dev)
        if family_predictions:
            dev, parts["family_probabilities"] = with_family_p(dev, family_predictions)
            parts["tercile_breakpoints_families"] = breakpoints(dev.p_families)
    held = heldout_claims(heldout_file)
    if heldout_families:
        hf, parts["heldout_families"] = heldout_family_claims(labels, heldout_families, access_log)
        if parts["heldout_families"]["processed_run"] != [P.name]:
            raise Stop(f"the held-out family claims were resolved on {parts['heldout_families']['processed_run']}, not on {P.name}")
        held, overlap = with_heldout_families(held, hf)
        facts, fye, own = fact_filings(fin), dict(zip(dim.cik, dim.fye_month)), overlap.pop("a0_fact_accession_from_label_run")
        compared = equal = 0
        H = held.set_index("claim_id")
        for cid, acc in own.items():                          # A0's rows keep the processed run's fact filing; is it the label run's?
            r = H.loc[cid]
            fy, fq, is_fy, _ = _target(r.target_label, fye.get(r.cik))
            if isinstance(acc, str) and fy is not None:
                compared += 1
                equal += int(facts.get((r.cik, fy, "FY" if is_fy else fq)) == acc)
        parts["heldout_families"].update(overlap, a0_rows_fact_accession_of_processed_run={"compared": compared, "equal": equal})
    if set(dev.claim_id) & set(held.claim_id):
        raise Stop("a claim is in both splits")
    ev, checks = add_events(pd.concat([dev, held], ignore_index=True), filings, fin, dim, cal)
    parts.update(checks=checks, tercile_breakpoints=breakpoints(dev.p))
    if crsp_dir and factors_dir and links:
        returns, price_days, folders = return_days(crsp_dir, ev.cik.unique())
        factors, factor_folder = factor_days(factors_dir)
        parts["sessions_check"] = check_sessions(cal, price_days, factors)
        factor_last = {k: v.max() for k, v in factors.items()}
        ev = add_coverage(ev, returns, read_links(links), price_days.max(), factor_last, cal)
        parts["market_data"] = {"price_files_by_folder": dict(sorted(folders.items())), "companies_with_prices": len(returns),
                                "price_last": price_days.max().date().isoformat(), "factor_folder": factor_folder,
                                "factor_last": {k: v.date().isoformat() for k, v in sorted(factor_last.items())}}
    else:
        parts["market_data"] = None
    parts["counts"] = counts(ev)
    return ev, parts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="M4-04.4: the event table of the trading test (development and held-out claims)")
    ap.add_argument("--labels", required=True, help="labels.parquet of the label run of the freeze")
    ap.add_argument("--predictions", required=True, help="predictions.parquet of the frozen group A run")
    ap.add_argument("--heldout-claims", required=True, help="docs/evidence/ms4/heldout/a0/claims.parquet")
    ap.add_argument("--processed", required=True, help="directory of the processed run the labels were resolved on")
    ap.add_argument("--crsp-dir", help="local copy of raw/crsp/ (licensed; only dates are read)")
    ap.add_argument("--factors-dir", help="local copy of raw/kenfrench/factors-daily/")
    ap.add_argument("--links", nargs="*", default=["src/ingest/config/crsp_links.csv", "src/ingest/config/crsp_links_d25.csv"])
    ap.add_argument("--protocol", help="src/eval/config/ms4_heldout.yaml: the labels must have its sha256")
    ap.add_argument("--freeze-manifest", help="manifest.json of the frozen run: predictions.parquet must have its sha256")
    ap.add_argument("--non-numeric", nargs="+", help="M4-13 evidence tables of the label run (with the two below: every family's claims)")
    ap.add_argument("--nongaap-full", nargs="+", help="M4-12 evidence tables (magnitude run)")
    ap.add_argument("--nongaap-direction", nargs="+", help="M4-12 evidence tables (direction run)")
    ap.add_argument("--family-predictions", help=f"predictions.parquet of the `families run` that fitted {FAMILY_MODEL} (local, never "
                                                 "published; only the claim id, family, fold and that model's column are read)")
    ap.add_argument("--family-run", help="run.json of the M4-15 run record that lists that file: it must have a sha256 listed there")
    ap.add_argument("--heldout-families", help="predictions.parquet of M4-15's one held-out evaluation (m415_heldout_v1, PR #261): the "
                                               "held-out rows of V5 and V6; reads the label run's held-out predicates once (logged)")
    ap.add_argument("--heldout-families-run", help="run.json of that evaluation: the file must have the sha256 it records, and the "
                                                   "labels the label file it read")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    repo = Path(__file__).resolve().parents[2]
    out = Path(a.out)
    if (out / "events.parquet").exists():
        print(f"refused: {out / 'events.parquet'} exists; a rebuilt table goes to a new directory", file=sys.stderr)
        return 2
    tables = {"non_numeric": a.non_numeric, "nongaap_full": a.nongaap_full, "nongaap_direction": a.nongaap_direction}
    if any(tables.values()) and not all(tables.values()):
        ap.error("--non-numeric, --nongaap-full and --nongaap-direction go together")
    if (a.family_predictions or a.family_run) and not all(tables.values()):
        ap.error("--family-predictions needs the three evidence tables")
    if bool(a.heldout_families) != bool(a.heldout_families_run) or (a.heldout_families and not a.family_predictions):
        ap.error("--heldout-families and --heldout-families-run go together, and need --family-predictions")
    log = split.ACCESS_LOG
    lines_before = len(log.read_text().splitlines()) if log.is_file() else 0
    try:
        pins = {}
        if a.protocol:
            want = yaml.safe_load(Path(a.protocol).read_text())["labels"]["sha256"]
            if sha256(a.labels) != want:
                raise Stop(f"{a.labels} is not the label file of {a.protocol}")
            pins["labels"] = _rel(a.protocol, repo)
        if a.freeze_manifest:
            want = json.loads(Path(a.freeze_manifest).read_text())["files"]["predictions.parquet"]["sha256"]
            if sha256(a.predictions) != want:
                raise Stop(f"{a.predictions} is not the predictions file of {a.freeze_manifest}")
            pins["predictions"] = _rel(a.freeze_manifest, repo)
        if a.family_run:
            listed = [r.get("predictions_sha256") for r in json.loads(Path(a.family_run).read_text()).get("runs", [])]
            if not a.family_predictions or sha256(a.family_predictions) not in listed:
                raise Stop(f"{a.family_predictions} is not a predictions file of {a.family_run}")
            pins["family_predictions"] = _rel(a.family_run, repo)
        if a.heldout_families_run:
            rec = json.loads(Path(a.heldout_families_run).read_text())
            if sha256(a.heldout_families) != rec["output_files"]["predictions.parquet"]:
                raise Stop(f"{a.heldout_families} is not the predictions file of {a.heldout_families_run}")
            if sha256(a.labels) != rec["labels"]["sha256"] or rec.get("status") != "ok":
                raise Stop(f"{a.labels} is not the label file of {a.heldout_families_run}, or that evaluation did not finish")
            pins["heldout_families"] = _rel(a.heldout_families_run, repo)
        ev, parts = build(a.labels, a.predictions, a.heldout_claims, a.processed, crsp_dir=a.crsp_dir, factors_dir=a.factors_dir,
                          links=a.links, family_tables=tables if all(tables.values()) else None,
                          family_predictions=a.family_predictions, heldout_families=a.heldout_families)
    except Stop as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    lines = log.read_text().splitlines() if log.is_file() else []
    lines_after = len(lines)
    reads = 1 if a.heldout_families else 0                   # the one read of the held-out predicates, and nothing else
    if lines_after != lines_before + reads or (reads and json.loads(lines[-1]).get("purpose") != HELDOUT_READ_PURPOSE):
        print(f"stopped: the held-out access log grew by {lines_after - lines_before} lines during the build, not {reads}",
              file=sys.stderr)
        return 1
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(to_table(ev), out / "events.parquet")
    code_paths = ["src/eval", "src/predict", "src/resolve"]
    P = Path(a.processed)
    manifest = {
        "task": "M4-04.4, M4-04.9", "protocol": "docs/experiments/ms4-heldout-protocol.md, section 10",
        "note": "Development rows are for writing and testing Test 1 and Test 2; only held-out rows are evidence. The registered "
                "tests use the rows with `p` (group A, revenue). The rows of the other families follow event rules that are not in "
                "section 10. No verdict and no return, price or factor value is in this directory. Not investment advice.",
        "code": {"commit": _git(repo, "rev-parse", "HEAD"),
                 "uncommitted": _git(repo, "status", "--porcelain", "--", *code_paths).splitlines()},
        "inputs": {"labels": _file(a.labels, repo), "predictions": _file(a.predictions, repo),
                   "heldout_claims": _file(a.heldout_claims, repo), "processed_run": P.name,
                   "family_tables": {k: [_file(f, repo) for f in v] for k, v in tables.items()} if all(tables.values()) else None,
                   "family_predictions": _file(a.family_predictions, repo) if a.family_predictions else None,
                   "heldout_families": _file(a.heldout_families, repo) if a.heldout_families else None,
                   "processed": {n: sha256(P / n) for n in ("dim_company.parquet", "filings.parquet", "fin_periods.parquet")},
                   "links": [_file(p, repo) for p in a.links] if a.crsp_dir else [], "pinned_by": pins},
        "heldout_access_log_lines": {"before": lines_before, "after": lines_after},
        "events": {"rows": int(len(ev)), "sha256": sha256(out / "events.parquet"), "columns": SCHEMA.names},
        **parts,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(json.dumps(parts["counts"], indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
