"""M5-04.3: the append-only checks of an incremental processed run (tests/process/test_append_only.py).

Two checks, on tables in memory (pyarrow tables or pandas frames) or on two run directories:
  * `compare(old, new)`: every row of the old run comes back in the new run (matched by key) with every column equal (NaN equals NaN),
    except the columns that use information published after a period's first report (`xbrl.FUTURE_COLS`: `revenue_latest`,
    `revenue_latest_filed_date`, `revenue_n_reports`, `restated_flag`; the "*_latest diagnostics" of M5-04.3, never returned by
    `xbrl.as_of`). The new run may add rows. The same rule as `docs/evidence/m5/proc_20261123_r1/compare_inc.py`, which also allowed
    only these columns to change (it matched them by the suffix `_latest` and explained the other three by hand).
  * `new_filings_t0(old_filings, new_filings, audit_rows)`: every filing the new run adds has the acceptance time and t0 of the audit
    run's `t0_acceptance.csv` (ADR-0019), compared as stage A's gate A3 compares them (`filings.build`).

    uv run --project src/process python -m src.process.append_only OLD_RUN_DIR NEW_RUN_DIR [--audit-t0 t0_acceptance.csv] [--out f.json]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .xbrl import FUTURE_COLS

KEYS = {"filings": ["accession"], "filing_context": ["accession"], "sentences": ["sent_id"],
        "fin_periods": ["cik", "period_type", "period_start", "period_end", "period_status"]}
DIAGNOSTIC = frozenset(FUTURE_COLS)
# first-reported values: once a run has a value, a later run must have the same one (a value may appear where there was none, when
# SEC's newer companyfacts snapshot holds a fact the older one lacked; docs/evidence/m5/proc_20261123_r1/checks.md, Callaway)
FIRST_REPORTED = ("revenue_first_reported", "revenue_first_filed_date", "revenue_first_accn", "gp_first_reported", "gm_first_filed_date",
                  "capex_first_reported", "capex_first_filed_date", "capex_first_accn")


def _table(t) -> pa.Table:
    return t if isinstance(t, pa.Table) else pa.Table.from_pandas(t, preserve_index=False)


def _norm(v):
    if isinstance(v, float) and v != v:
        return "NaN"
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return v


def _differs(a: pa.Array, b: pa.Array) -> pa.Array:
    """Row-wise "not equal", with null equal to null and NaN equal to NaN."""
    if pa.types.is_floating(a.type) and pa.types.is_floating(b.type):
        same = pc.or_kleene(pc.equal(a, b), pc.and_(pc.is_nan(a), pc.is_nan(b)))
        return pc.invert(pc.fill_null(pc.or_kleene(same, pc.and_(pc.is_null(a), pc.is_null(b))), False))
    return pa.array([_norm(x) != _norm(y) for x, y in zip(a.to_pylist(), b.to_pylist())], pa.bool_())


def _positions(old: pa.Table, new: pa.Table, key: list[str]) -> tuple[pa.Array, pa.Array, int, dict]:
    """Row positions of the old keys found in the new table (old side, new side), the number of old keys missing, duplicate counts."""
    ko = [tuple(map(str, r)) for r in zip(*(old.column(k).to_pylist() for k in key))]
    kn = [tuple(map(str, r)) for r in zip(*(new.column(k).to_pylist() for k in key))]
    pos = {k: i for i, k in enumerate(kn)}
    take_o = [i for i, k in enumerate(ko) if k in pos]
    take_n = [pos[ko[i]] for i in take_o]
    return (pa.array(take_o, pa.int64()), pa.array(take_n, pa.int64()), len(ko) - len(take_o),
            {"old": len(ko) - len(set(ko)), "new": len(kn) - len(pos)})


def compare_table(old, new, key: list[str]) -> dict:
    """The old rows of one table against the new run's: missing keys, and per column the rows that differ (diagnostics allowed)."""
    old, new = _table(old), _table(new)
    take_o, take_n, missing, dup = _positions(old, new, key)
    rec = {"rows_old": old.num_rows, "rows_new": new.num_rows, "rows_added": new.num_rows - (old.num_rows - missing),
           "old_rows_missing": missing, "duplicate_keys": dup,
           "columns_removed": [c for c in old.column_names if c not in new.column_names], "columns_differing": {}}
    for c in old.column_names:
        if c not in new.column_names:
            continue
        a, b = old.column(c).take(take_o).combine_chunks(), new.column(c).take(take_n).combine_chunks()
        if a.type == b.type and a.equals(b):
            continue
        n = int(pc.sum(_differs(a, b)).as_py() or 0)
        if n:
            rec["columns_differing"][c] = {"rows": n, "allowed": c in DIAGNOSTIC}
    rec["old_rows_unchanged"] = (not missing and not rec["columns_removed"]
                                 and all(v["allowed"] for v in rec["columns_differing"].values()))
    return rec


def first_reported_changes(old, new) -> dict:
    """fin_periods: old rows whose first-reported value (non-null in the old run) is different in the new run, per column."""
    old, new = _table(old), _table(new)
    take_o, take_n, _, _ = _positions(old, new, KEYS["fin_periods"])
    out = {}
    for c in FIRST_REPORTED:
        if c not in old.column_names or c not in new.column_names:
            continue
        a, b = old.column(c).take(take_o).combine_chunks(), new.column(c).take(take_n).combine_chunks()
        had = pc.is_valid(a)
        if pa.types.is_floating(a.type):
            had = pc.and_(had, pc.invert(pc.is_nan(a)))
        n = int(pc.sum(pc.and_(had, _differs(a, b))).as_py() or 0)
        if n:
            out[c] = n
    return out


def compare(old: dict, new: dict, tables=tuple(KEYS)) -> dict:
    return {t: compare_table(old[t], new[t], KEYS[t]) for t in tables if t in old and t in new}


def read_audit_t0(path: Path) -> dict[str, tuple[str, str]]:
    """accession -> (acceptance_et, t0_date) of an audit run's t0_acceptance.csv, as stage A reads it (filings.build)."""
    with open(path, newline="") as f:
        return {r["accession"]: (r["acceptance_et"], r["t0_date"]) for r in csv.DictReader(f)}


def _ours(df: pd.DataFrame) -> dict[str, tuple[str | None, str | None]]:
    """(acceptance_et, t0_date) as strings, the forms gate A3 compares with the audit's (filings.build)."""
    return {a: (str(pd.Timestamp(e).to_pydatetime()) if e is not None and not pd.isna(e) else None,
                str(pd.Timestamp(t).date()) if t is not None and not pd.isna(t) else None)
            for a, e, t in zip(df.accession, df.acceptance_et, df.t0_date)}


def new_filings_t0(old_filings: pd.DataFrame, new_filings: pd.DataFrame, audit_t0: dict[str, tuple[str, str]]) -> dict:
    """The filings the new run adds: each one's acceptance time and t0 must equal the audit run's. Also the old filings' t0 and
    acceptance time in the new run (they must not move)."""
    old, new = _ours(old_filings), _ours(new_filings)
    added = sorted(set(new) - set(old))
    not_in_audit = [a for a in added if a not in audit_t0]
    differ = [a for a in added if a in audit_t0 and new[a] != audit_t0[a]]
    moved = sorted(a for a in old if a in new and new[a] != old[a])
    return {"new_filings": len(added), "equal_to_audit": len(added) - len(not_in_audit) - len(differ), "not_in_audit": not_in_audit,
            "differ_from_audit": differ, "old_filings_t0_moved": moved,
            "ok": not (not_in_audit or differ or moved)}


def compare_runs(old_dir: Path, new_dir: Path, audit_t0_csv: Path | None = None) -> dict:
    """Both checks on two run directories (`ingest_outputs/processed_local/<run>/`)."""
    old = {t: pq.read_table(old_dir / f"{t}.parquet") for t in KEYS}
    new = {t: pq.read_table(new_dir / f"{t}.parquet") for t in KEYS}
    out = {"old": old_dir.name, "new": new_dir.name, "allowed_to_change": sorted(DIAGNOSTIC), "tables": compare(old, new),
           "first_reported_changed": first_reported_changes(old["fin_periods"], new["fin_periods"])}
    fo, fn = old["filings"].to_pandas(), new["filings"].to_pandas()
    added = fn[~fn.accession.isin(set(fo.accession))]
    out["new_filings_by_source_type"] = dict(Counter(added.source_type))
    if audit_t0_csv is not None:
        out["t0_vs_audit"] = new_filings_t0(fo, fn, read_audit_t0(audit_t0_csv))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old", type=Path)
    ap.add_argument("new", type=Path)
    ap.add_argument("--audit-t0", type=Path, default=None, help="the new run's audit run t0_acceptance.csv")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    r = compare_runs(a.old, a.new, a.audit_t0)
    text = json.dumps(r, indent=1, default=str)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
