"""M3-04.2: the predictor's claims, from the label store (ADR-0023) read only through `src.resolve.split.read_split`.

  development  one row per claim (first issue, `data.build_claims`: scored, purged, de-duplicated) with its target and threshold; the
               rows the model is fitted, calibrated and evaluated on
  live         the open claims (t0 from 2025-01-01, outcome not public yet), one row per claim with its threshold; the rows to predict
The held-out split is never requested (AGENTS.md section 5, ADR-0025).

  target      the realized surprise against the guidance midpoint (`baselines._surprise`): percent for level claims, percentage points
              for growth claims;
  threshold   the surprise at which the claim flips between fulfilled and not fulfilled under resolver v0 (`rule.predicate`).
Only level and growth (`yoy_pct`) claims are modelled; other kinds are counted. Ported from the local exploration (branch
`longtimenos/predict-asof-research`); the label corrections of that branch are not applied, since they are not in the label store.
"""
from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.resolve import split
from src.resolve.rule import point_tolerance, predicate, signed_bounds

from . import data
from .baselines import _apply, _surprise

FOLD_YEARS = tuple(range(2019, 2025))  # test years; each needs a calibration year (Y-1) and training rows resolved before it
# A level claim whose realized revenue is <= 0 or outside [1/5, 5] x the guidance midpoint is not a forecast miss but a wrong label
# (segment guidance taken as company revenue, an XBRL scale error, a negative derived Q4). Counted and left out, like an indeterminate
# verdict (declared 2026-11-04 in the exploration; no imputation).
PLAUSIBLE_LEVEL_RATIO = (0.2, 5.0)
LABEL_COLUMNS = data.COLUMNS + ["unit", "label_run_id", "company_group", "inclusion_prob", "metric_family"]


def surprise_units(quantity: str, value: float, mid: float) -> float:
    """`baselines._surprise` in reporting units: percent of the midpoint for level, percentage points for growth."""
    s = _surprise(quantity, value, mid)
    return 100.0 * s if quantity == "level" else s


def value_from_surprise(quantity: str, s: float, mid: float) -> float:
    """The inverse of `surprise_units`: a surprise back on the claim's own scale (revenue for level, growth in percent)."""
    return _apply(quantity, mid, s / 100.0 if quantity == "level" else s)


def threshold(row) -> tuple[float, str]:
    """(threshold in surprise units, side): fulfilled iff target >= threshold ('ge'), or <= threshold for a `<=` claim ('le').
    Uses `op_effective`, the op the resolver applied."""
    lo, hi = row.guided_low - row.tolerance, row.guided_high + row.tolerance
    if row.op_effective in ("between", "=", ">="):
        return surprise_units(row.quantity, lo, row.midpoint), "ge"
    if row.op_effective == "<=":
        return surprise_units(row.quantity, hi, row.midpoint), "le"
    raise ValueError(f"unknown op {row.op_effective!r}")


def read_records(records_paths: list[str], ids: set[str]) -> dict[str, dict]:
    """The extraction records of the given proposition ids (schema v0), as published (no correction applied)."""
    out = {}
    for p in records_paths:
        with open(p) as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    if r["proposition_id"] in ids:
                        out[r["proposition_id"]] = r
    missing = ids - set(out)
    if missing:
        raise AssertionError(f"{len(missing)} claims have no extraction record, e.g. {sorted(missing)[0]}")
    return out


def _read(labels_path: str, which: str) -> pd.DataFrame:
    if which not in ("development", "live"):
        raise ValueError("the predictor reads only the development and live splits")
    names = set(pq.read_schema(labels_path).names)
    rows = split.read_split(labels_path, which, columns=LABEL_COLUMNS + [c for c in data.WITHDRAWAL_COLUMNS if c in names])
    for c in ("t0_date", "resolved_at") + (("resolved_at_without_withdrawal",) if "resolved_at_without_withdrawal" in rows else ()):
        rows[c] = pd.to_datetime(rows[c])
    return rows


def _signed_op(claims: pd.DataFrame, recs: dict[str, dict], counts: dict) -> pd.DataFrame:
    """resolver v0 stores the record's own op next to the signed bounds; for a growth claim written as a positive decline it applied the
    swapped op (`rule.signed_bounds`): recompute it, and check that the bounds it gives are the stored ones."""
    eff = [signed_bounds(recs[p], q) for p, q in zip(claims.proposition_id, claims.quantity)]
    if not all(abs(lo - a) < 1e-9 and abs(hi - b) < 1e-9 for (_, lo, hi), a, b in zip(eff, claims.guided_low, claims.guided_high)):
        raise AssertionError("signed bounds of the records differ from the label store's stored bounds")
    claims["op_effective"] = [o for o, _, _ in eff]
    counts["op_swapped_by_sign"] = int((claims.op_effective != claims.op).sum())
    return claims


def _threshold(claims: pd.DataFrame) -> pd.DataFrame:
    thr = [threshold(r) for r in claims.itertuples()]
    claims["threshold"], claims["side"] = [t for t, _ in thr], [s for _, s in thr]
    return claims


def development_claims(labels_path: str, records_paths: list[str], withdrawn: str = "drop") -> tuple[pd.DataFrame, dict, dict, pd.DataFrame]:
    """(claims, counts, their extraction records, the development rows they come from).

    `read_split(..., "development")` already drops the purged rows, so build_claims finds none to purge; `purged_rows` counts them
    from `read_split(..., "purged")` instead (scored rows, as in M2-09; the same fix as `train.load_development`, PR #111).

    `withdrawn` (one of `data.WITHDRAWN_HANDLING`; counts under `counts["withdrawn"]` either way):
      drop            the M3-04 behaviour and the default: withdrawn claims are left out.
      not_fulfilled   group B and the first M4-01 group A runs (docs/experiments/ms4-predictor-protocol.md, section 2): a withdrawn claim
                      is kept with `fulfilled` 0 (ADR-0035 item 2) and `target` NaN, so it never enters the value model (decision D-2 as
                      first confirmed) and its reported value reaches no feature: its `resolved_at` is the withdrawal date, before that
                      value was public. A withdrawn point claim that was still open gets resolver v0's point tolerance, as a live claim
                      does. Implausible levels are left out as for any claim (as `src/eval/candidates.py` does on held-out claims).
      reported_value  group A under D-2 as changed on 2026-11-21: as `not_fulfilled`, but a withdrawn claim whose reported value exists
                      and became public before 2025-01-01 (`resolved_at_without_withdrawal`, label_store_v3+) keeps the surprise of that
                      value as its `target`, and its `resolved_at` becomes that date (after the withdrawal), so the value reaches no fold
                      or feature earlier. The threshold must reproduce `verdict_without_withdrawal` for every such claim.
    Every claim has the columns `withdrawn` and `reported_at`: the date its reported value became public (`resolved_at` for a
    fulfilled or not fulfilled claim; for a withdrawn one `resolved_at_without_withdrawal`, NaT when there is none). Group B places a
    withdrawn claim's snapshots against it (`dynamic.calendar`)."""
    if withdrawn not in data.WITHDRAWN_HANDLING:
        raise ValueError(f"withdrawn must be one of {data.WITHDRAWN_HANDLING}, not {withdrawn!r}")
    keep_withdrawn = withdrawn != "drop"
    rows = _read(labels_path, "development")
    claims, counts = data.build_claims(rows, data.SCORED + ((data.WITHDRAWN,) if keep_withdrawn else ()))
    purged = split.read_split(labels_path, "purged", columns=["verdict"])
    counts["purged_rows"] = int(purged["verdict"].isin(data.SCORED).sum())
    counts["purged_rows_not_scored"] = int(len(purged) - counts["purged_rows"])
    counts["purged_by"] = "read_split"
    counts["not_modelled_by_quantity"] = claims[~claims.quantity.isin(data.NUMERIC_QUANTITIES)].quantity.value_counts().to_dict()
    claims = claims[claims.quantity.isin(data.NUMERIC_QUANTITIES)].copy()
    recs = read_records(records_paths, set(claims.proposition_id))
    claims = _signed_op(claims, recs, counts)
    claims["withdrawn"] = claims.verdict == data.WITHDRAWN
    none = pd.Series(None, index=claims.index, dtype=object)
    claims["reported_at"] = claims.resolved_at.where(~claims.withdrawn, pd.to_datetime(claims.get("resolved_at_without_withdrawal", none)))
    no_tol = claims.withdrawn & claims.tolerance.isna()
    claims.loc[no_tol, "tolerance"] = [point_tolerance(o, q, lo) for o, q, lo in
                                       zip(claims.op_effective[no_tol], claims.quantity[no_tol], claims.guided_low[no_tol])]
    claims = _threshold(claims)
    claims["target"] = [surprise_units(q, r, m) for q, r, m in zip(claims.quantity, claims.realized, claims.midpoint)]
    valued = claims.withdrawn & claims.realized.notna() & claims.reported_at.notna() & (claims.reported_at < pd.Timestamp(data.DEV_END))
    valued &= withdrawn == "reported_value"
    claims.loc[claims.withdrawn & ~valued, "target"] = np.nan
    claims.loc[valued, "resolved_at"] = claims.loc[valued, "reported_at"]
    # the threshold must reproduce every verdict (it is how the probability is read off the predicted distribution); a withdrawn claim
    # is not fulfilled whatever its reported value (ADR-0035), so it has no verdict to reproduce, except the verdict its reported value
    # gives when that value is its target (`reported_value`)
    d = claims[~claims.withdrawn]
    implied = [int(predicate(r.op_effective, r.guided_low, r.guided_high, r.realized, r.tolerance)["verdict"] == "fulfilled")
               for r in d.itertuples()]
    by_thr = np.where(d.side == "ge", d.target >= d.threshold - 1e-9, d.target <= d.threshold + 1e-9).astype(int)
    if not ((np.array(implied, dtype=int) == d.fulfilled.to_numpy()).all() and (by_thr == d.fulfilled.to_numpy()).all()):
        raise AssertionError("threshold does not reproduce the label store's verdicts")
    w = claims[valued]
    if len(w):
        met = (w.verdict_without_withdrawal == "fulfilled").astype(int).to_numpy()
        implied = [int(predicate(r.op_effective, r.guided_low, r.guided_high, r.realized, r.tolerance)["verdict"] == "fulfilled")
                   for r in w.itertuples()]
        by_thr = np.where(w.side == "ge", w.target >= w.threshold - 1e-9, w.target <= w.threshold + 1e-9).astype(int)
        if not (w.verdict_without_withdrawal.isin(data.SCORED).all() and (np.array(implied, dtype=int) == met).all()
                and (by_thr == met).all()):
            raise AssertionError("threshold does not reproduce a withdrawn claim's verdict without the withdrawal")
    ratio = claims.realized / claims.midpoint
    implausible = (claims.quantity == "level") & ((claims.realized <= 0) | (ratio < PLAUSIBLE_LEVEL_RATIO[0]) | (ratio > PLAUSIBLE_LEVEL_RATIO[1]))
    counts["implausible_excluded"] = sorted(claims.loc[implausible, "proposition_id"])
    claims = claims[~implausible]
    counts["modelled_claims"] = int(len(claims))
    counts["modelled_by_verdict"] = claims.verdict.value_counts().sort_index().to_dict()
    counts["withdrawn"] = {
        "handling": withdrawn, "development_rows": int((rows.verdict == data.WITHDRAWN).sum()),
        "purged_rows": int((purged.verdict == data.WITHDRAWN).sum()), "modelled_claims": int(claims.withdrawn.sum()),
        "modelled_with_reported_value": int((claims.withdrawn & claims.realized.notna()).sum()),
        "tolerance_from_rule": int(no_tol.sum())}
    if withdrawn == "reported_value":
        with_target = claims.withdrawn & claims.target.notna()
        met = claims.get("verdict_without_withdrawal", pd.Series(None, index=claims.index, dtype=object)) == "fulfilled"
        counts["withdrawn"].update({"modelled_with_value_target": int(with_target.sum()),
                                    "value_target_met_by_reported_value": int((with_target & met).sum())})
    return claims.reset_index(drop=True), counts, recs, rows


def live_claims(labels_path: str, records_paths: list[str]) -> tuple[pd.DataFrame, dict, dict, pd.DataFrame]:
    """(open claims, counts, their extraction records, the live rows). One row per claim (first issue), no outcome."""
    rows = _read(labels_path, "live")
    if len(rows) and not ((rows.t0_date >= pd.Timestamp(data.DEV_END)) & (rows.reason == split.OPEN_REASON)).all():
        raise AssertionError("a live row is not an open claim issued from 2025-01-01")
    counts: dict = {"rows_read": int(len(rows)), "rows_by_quantity": rows.quantity.value_counts(dropna=False).to_dict()}
    ok = rows.quantity.isin(data.NUMERIC_QUANTITIES) & rows.op.notna() & rows.guided_low.notna() & rows.guided_high.notna()
    counts["rows_modelled"] = int(ok.sum())
    kept = rows[ok].sort_values(["t0_date", "accession", "proposition_id"], kind="mergesort").copy()
    kept["n_mentions"] = kept.groupby(data.CLAIM_KEY, dropna=False)["proposition_id"].transform("size")
    claims = kept.drop_duplicates(data.CLAIM_KEY, keep="first").copy()
    claims["year"] = claims.t0_date.dt.year
    claims["midpoint"] = (claims.guided_low + claims.guided_high) / 2.0
    recs = read_records(records_paths, set(claims.proposition_id))
    claims = _signed_op(claims, recs, counts)
    # resolver v0 sets the point tolerance only when it resolves a claim: apply its rule (`rule.point_tolerance`) to the open ones
    no_tol = claims.tolerance.isna()
    counts["tolerance_from_rule"] = int(no_tol.sum())
    claims.loc[no_tol, "tolerance"] = [point_tolerance(o, q, lo) for o, q, lo in
                                       zip(claims.op_effective[no_tol], claims.quantity[no_tol], claims.guided_low[no_tol])]
    claims = _threshold(claims)
    claims = claims.sort_values(["t0_date", "cik", "accession", "proposition_id"], kind="mergesort").reset_index(drop=True)
    counts["claims"] = int(len(claims))
    return claims, counts, recs, rows


def mentions(rows: pd.DataFrame, claims: pd.DataFrame) -> pd.DataFrame:
    """Every row (mention) of `rows` whose claim is in `claims`: (claim_id, first_issue_id). A mention shares its claim's key."""
    key = claims[data.CLAIM_KEY + ["proposition_id"]].rename(columns={"proposition_id": "first_issue_id"})
    m = rows[data.CLAIM_KEY + ["proposition_id"]].merge(key, on=data.CLAIM_KEY, how="inner", validate="m:1")
    return m.rename(columns={"proposition_id": "claim_id"})[["claim_id", "first_issue_id"]]


def folds(claims: pd.DataFrame, years=FOLD_YEARS) -> dict[int, dict[str, pd.Series]]:
    """Per test year Y: train = resolved before 1 January of Y-1; calibrate = resolved during Y-1; test = issued in Y. Every label a
    fold uses was public before Y started."""
    out = {}
    for y in years:
        cal_start, test_start = pd.Timestamp(y - 1, 1, 1), pd.Timestamp(y, 1, 1)
        out[y] = {"train": claims.resolved_at < cal_start,
                  "calib": (claims.resolved_at >= cal_start) & (claims.resolved_at < test_start),
                  "test": claims.year == y}
        for part in ("train", "calib"):
            if not (claims.loc[out[y][part], "t0_date"] < test_start).all():
                raise AssertionError(f"fold {y}: a {part} claim was issued in the test year")
    return out


def assert_point_in_time(df: pd.DataFrame, known_cols: list[str], live: bool = False) -> None:
    """Every feature source's known date must be on or before the claim's t0. Development rows must be issued before 2025-01-01;
    live rows (`live=True`) from 2025-01-01 and still open. Raises on the first violation."""
    start = pd.Timestamp(data.DEV_END)
    if not live and not (df.t0_date < start).all():
        raise AssertionError("a held-out claim reached the dataset")
    if live and not ((df.t0_date >= start) & (df.reason == split.OPEN_REASON)).all():
        raise AssertionError("a row that is not an open claim reached the live dataset")
    for c in known_cols:
        k = pd.to_datetime(df[c])
        bad = k.notna() & (k > df.t0_date)
        if bad.any():
            raise AssertionError(f"{c}: {int(bad.sum())} rows use information dated after t0, e.g. {df.loc[bad, 'proposition_id'].iloc[0]}")


def fiscal_horizon(t0: dt.date, target_label: str, fye_m: int | None) -> float:
    """Fiscal quarters from the last quarter that ended before t0 to the target period's last quarter (FY target -> its Q4)."""
    from src.process import fiscal
    from src.resolve.rule import parse_label
    status, tgt = parse_label(target_label)
    if status != "ok" or not fye_m:
        return np.nan
    last = fiscal.fiscal_period(fiscal.last_quarter_end_before(t0, fye_m), fye_m)
    if last is None:
        return np.nan
    tq = tgt.fiscal_quarter or 4
    return float((tgt.fiscal_year * 4 + tq) - (last["fiscal_year"] * 4 + last["fiscal_quarter"]))
