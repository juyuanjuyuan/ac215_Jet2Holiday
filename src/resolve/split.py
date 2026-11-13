"""The one shared issue-date split and purge (plan task M3-01.6; AGENTS.md section 5 and 6.6; ADR-0015 condition 4).

Every consumer of labels uses this module: the label store (M3-01.7) writes its `split` column with `assign_split`, and the predictor
(M3-04) and the Vertex pipeline (M3-03) read their rows with `read_split`.

Splits, by the claim's issue date t0 (EDGAR acceptance date) and the date its outcome became public (`resolved_at`):
  development  t0 before 2025-01-01 and the outcome public before 2025-01-01, or no outcome to wait for (an `indeterminate` claim)
  purged       t0 before 2025-01-01, but the outcome was public on or after 2025-01-01, or is not public yet (`not_yet_reported`);
               never used for fitting or for evaluation
  heldout      t0 on or after 2025-01-01, outcome public, or no outcome to wait for; only for the final evaluation (M4-02, M5-05)
  live         t0 on or after 2025-01-01 and the outcome not public yet: the open claims the app predicts (D13's prospective set)

Held-out rows are returned only by `read_split(..., "heldout", final_evaluation=True, purpose=...)`, which appends a line to
`ingest_outputs/heldout_access.jsonl` and warns on stderr. Reading development rows never loads a held-out row: the t0 filter is applied
by the parquet reader. Labelling a held-out row with its split (`assign_split`) is not a use of it.
"""
from __future__ import annotations

import datetime as dt
import inspect
import json
import sys
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HELDOUT_START = dt.date(2025, 1, 1)          # first held-out issue date (AGENTS.md section 5); same as src/predict/data.py DEV_END
OPEN_REASON = "not_yet_reported"             # resolver reason of a claim whose outcome is not public yet (src/resolve/rule.py)
SPLITS = ("development", "purged", "heldout", "live")
ROOT = Path(__file__).resolve().parents[2]
ACCESS_LOG = ROOT / "ingest_outputs" / "heldout_access.jsonl"


class HeldOutAccessError(PermissionError):
    """Raised when held-out rows are requested without `final_evaluation=True` (AGENTS.md 6.6)."""


def _date(x) -> dt.date | None:
    if x is None or (isinstance(x, float) and pd.isna(x)) or x is pd.NaT:
        return None
    ts = pd.Timestamp(x)
    return None if pd.isna(ts) else ts.date()


def split_of(t0_date, resolved_at=None, reason: str | None = None) -> str:
    """The split of one claim. `reason` is the resolver's reason (None when scored)."""
    t0 = _date(t0_date)
    if t0 is None:
        raise ValueError("a claim without a t0 date has no split")
    out = _date(resolved_at)
    is_open = reason == OPEN_REASON
    if t0 < HELDOUT_START:
        if is_open or (out is not None and out >= HELDOUT_START):
            return "purged"
        return "development"
    return "live" if is_open else "heldout"


def assign_split(df: pd.DataFrame, t0_col: str = "t0_date", resolved_col: str = "resolved_at", reason_col: str = "reason") -> pd.DataFrame:
    """A copy of `df` with a `split` column. Stops if any row has no usable t0."""
    t0 = pd.to_datetime(df[t0_col], errors="coerce")
    if t0.isna().any():
        raise ValueError(f"{int(t0.isna().sum())} row(s) without a usable {t0_col}")
    out = pd.to_datetime(df[resolved_col], errors="coerce") if resolved_col in df else pd.Series(pd.NaT, index=df.index)
    reason = df[reason_col] if reason_col in df else pd.Series(None, index=df.index, dtype=object)
    start = pd.Timestamp(HELDOUT_START)
    is_open = reason.eq(OPEN_REASON)
    early = t0 < start
    split = pd.Series("heldout", index=df.index, dtype=object)
    split[~early & is_open] = "live"
    split[early] = "development"
    split[early & (is_open | (out >= start))] = "purged"
    res = df.copy()
    res["split"] = split
    return res


def split_counts(df: pd.DataFrame, by: str | None = "verdict") -> pd.DataFrame:
    """Rows per split (and per `by`, when given), with every split present: the label store's counts table."""
    d = df if "split" in df else assign_split(df)
    if by and by in d:
        t = d.groupby(["split", by]).size().unstack(fill_value=0)
        t["total"] = t.sum(axis=1)
    else:
        t = d.groupby("split").size().to_frame("total")
    return t.reindex(list(SPLITS), fill_value=0)


def _t0_value(field_type: pa.DataType, day: dt.date):
    """HELDOUT_START in the parquet type of the t0 column, for a reader filter."""
    if pa.types.is_date(field_type):
        return day
    if pa.types.is_timestamp(field_type):
        ts = pd.Timestamp(day)
        return ts.tz_localize(field_type.tz) if field_type.tz else ts
    if pa.types.is_string(field_type) or pa.types.is_large_string(field_type):
        return day.isoformat()                                     # ISO dates compare correctly as strings
    raise TypeError(f"t0 column of type {field_type} is not supported")


def _log_access(path: Path, rows: int, purpose: str, log_path: Path) -> None:
    caller = inspect.stack()[2]
    rec = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "file": str(path), "rows": rows, "purpose": purpose,
           "caller": f"{Path(caller.filename).name}:{caller.lineno}"}
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(f"[held-out] {rows} held-out rows read for: {purpose} (logged to {log_path})", file=sys.stderr)


def read_split(path: str | Path, which: str, *, final_evaluation: bool = False, purpose: str = "", columns: list[str] | None = None,
               t0_col: str = "t0_date", log_path: Path | None = None, resolved_col: str = "resolved_at",
               reason_col: str = "reason") -> pd.DataFrame:
    """Rows of one split from a label parquet file.

    `development`: the reader keeps only t0 < 2025-01-01, so no held-out row is loaded; purged rows are dropped.
    `live`: the reader keeps only t0 >= 2025-01-01 and reason `not_yet_reported`, so no resolved held-out row is loaded.
    `heldout`: only with `final_evaluation=True` and a non-empty `purpose`; the call is logged.
    `purged`: the development-period rows that were purged (for counts and reports).
    `resolved_col` / `reason_col` name the outcome date and reason the split is computed from: the main verdict's by default, or
    `dir_resolved_at` / `dir_reason` for a reader that uses the directional verdict of ADR-0027 (label_store_v4)."""
    if which not in SPLITS:
        raise ValueError(f"unknown split {which!r}; one of {SPLITS}")
    path = Path(path)
    if which == "heldout":
        if not final_evaluation:
            raise HeldOutAccessError("held-out rows are for the final evaluation only (AGENTS.md 6.6, ADR-0015): pass final_evaluation=True")
        if not purpose.strip():
            raise HeldOutAccessError("a held-out read needs a purpose (it is logged)")
    field = pq.read_schema(path).field(t0_col).type
    start = _t0_value(field, HELDOUT_START)
    if which in ("development", "purged"):
        filters = [(t0_col, "<", start)]
    elif which == "live":
        filters = [(t0_col, ">=", start), (reason_col, "==", OPEN_REASON)]
    else:
        filters = [(t0_col, ">=", start)]
    cols = None if columns is None else sorted(set(columns) | {t0_col, resolved_col, reason_col})
    df = pq.read_table(path, columns=cols, filters=filters).to_pandas()
    df = assign_split(df, t0_col=t0_col, resolved_col=resolved_col, reason_col=reason_col)
    df = df[df["split"] == which].reset_index(drop=True)
    if which == "heldout":
        _log_access(path, len(df), purpose, log_path or ACCESS_LOG)
    if which in ("development", "purged") and len(df) and (pd.to_datetime(df[t0_col]) >= pd.Timestamp(HELDOUT_START)).any():
        raise AssertionError("a held-out row was read")             # the reader filter must have kept them out
    return df
