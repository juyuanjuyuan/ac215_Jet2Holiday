"""Offline QC tool (not a pipeline stage): compare the `fin_periods` table of two processed runs, column by column.

It produces the lists two gates ask for before the M4-14.1 run is published (both on the `src/process` owner's machine):
- ADR-0030 gate 2: every period whose revenue changes, and every company whose hold status changes (present in one run only);
- ADR-0044 G3: every column of the old run is identical in the new run, except in the companies whose revenue changed (the R2 guard).
  A company with any other change in an old column, or with a row added or removed, is a G3 violation, and the exit code is 1.

`stage_qc --compare-with` checks only that whole tables are byte-identical (re-run determinism), which a run with new columns or the
R2 guard can never be; this tool lists what changed instead.

    uv run --project src/process python -m src.process.qc_fin_diff --new <run dir or fin_periods.parquet> \\
        --old <run dir or fin_periods.parquet> [--out DIR]

A run dir is a directory holding `fin_periods.parquet` (and `dim_company.parquet`, used for tickers when present), e.g.
`ingest_outputs/processed_local/<run_id>/`. Values are compared exactly; missing equals missing.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

KEY = ["cik", "period_type", "period_start", "period_end"]
REVENUE_COLS = ["revenue_first_reported", "revenue_concept"]


def _table(p: Path) -> tuple[pd.DataFrame, dict]:
    path = p / "fin_periods.parquet" if p.is_dir() else p
    fin = pd.read_parquet(path)
    dim = path.parent / "dim_company.parquet"
    tick = {}
    if dim.exists():
        d = pd.read_parquet(dim)
        if "ticker_2015" in d.columns:
            tick = dict(zip(d.cik, d.ticker_2015))
    return fin, tick


def _missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or v is pd.NA or v is pd.NaT


def same(a, b) -> bool:
    """Exact equality, with missing == missing."""
    if _missing(a) or _missing(b):
        return _missing(a) and _missing(b)
    return bool(a == b)


def diff(new: pd.DataFrame, old: pd.DataFrame) -> dict:
    for name, t in (("new", new), ("old", old)):
        dup = t.duplicated(KEY).sum()
        if dup:
            raise SystemExit(f"{name} fin_periods has {dup} duplicate keys {KEY}")
    cols = [c for c in old.columns if c not in KEY]
    missing_cols = [c for c in cols if c not in new.columns]
    if missing_cols:
        raise SystemExit(f"the new run lacks columns of the old run: {missing_cols}")
    new_c, old_c = set(new.cik), set(old.cik)
    common = new_c & old_c
    n = new[new.cik.isin(common)].set_index(KEY)
    o = old[old.cik.isin(common)].set_index(KEY)
    only_new = n.index.difference(o.index)
    only_old = o.index.difference(n.index)
    both = o.index.intersection(n.index)
    changes = []  # (key, column, old, new)
    for k in both:
        a, b = o.loc[k], n.loc[k]
        for c in cols:
            if not same(a[c], b[c]):
                changes.append((k, c, a[c], b[c]))
    revenue_rows = sorted({k for k, c, _, _ in changes if c in REVENUE_COLS})
    revenue_companies = {k[0] for k in revenue_rows}
    touched = {k[0] for k, _, _, _ in changes} | {k[0] for k in only_new} | {k[0] for k in only_old}
    violations = sorted(touched - revenue_companies)
    return {"columns_compared": cols, "only_in_new_companies": sorted(new_c - old_c), "only_in_old_companies": sorted(old_c - new_c),
            "rows_only_in_new": list(only_new), "rows_only_in_old": list(only_old), "changes": changes,
            "revenue_rows": revenue_rows, "revenue_companies": sorted(revenue_companies), "g3_violations": violations}


def write(res: dict, out: Path, tick: dict) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    t = lambda c: tick.get(c, "")  # noqa: E731

    def keyrow(k):
        return {"ticker": t(k[0]), **dict(zip(KEY, k))}

    rev = {}
    for k, c, a, b in res["changes"]:
        if c in REVENUE_COLS:
            rev.setdefault(k, keyrow(k)).update({f"old_{c}": a, f"new_{c}": b})
    pd.DataFrame(list(rev.values()) or [{"ticker": ""}]).to_csv(out / "revenue_changes.csv", index=False)
    pd.DataFrame([{"ticker": t(k[0]), **dict(zip(KEY, k)), "column": c, "old": a, "new": b} for k, c, a, b in res["changes"]]
                 or [{"ticker": ""}]).to_csv(out / "column_changes.csv", index=False)
    pres = [{"ticker": t(c), "cik": c, "in": "new only"} for c in res["only_in_new_companies"]] + \
           [{"ticker": t(c), "cik": c, "in": "old only"} for c in res["only_in_old_companies"]]
    pd.DataFrame(pres or [{"ticker": ""}]).to_csv(out / "company_presence_changes.csv", index=False)
    pd.DataFrame([keyrow(k) for k in res["rows_only_in_new"]] or [{"ticker": ""}]).to_csv(out / "rows_only_in_new.csv", index=False)
    pd.DataFrame([keyrow(k) for k in res["rows_only_in_old"]] or [{"ticker": ""}]).to_csv(out / "rows_only_in_old.csv", index=False)
    by_col: dict[str, int] = {}
    for _, c, _, _ in res["changes"]:
        by_col[c] = by_col.get(c, 0) + 1
    summary = {
        "adr_0030_gate_2": {"periods_with_revenue_change": len(res["revenue_rows"]),
                            "companies_with_revenue_change": [t(c) or c for c in res["revenue_companies"]],
                            "hold_status_changes": {"new_only": [t(c) or c for c in res["only_in_new_companies"]],
                                                    "old_only": [t(c) or c for c in res["only_in_old_companies"]]}},
        "adr_0044_g3": {"ok": not res["g3_violations"], "violating_companies": [t(c) or c for c in res["g3_violations"]]},
        "rows_only_in_new": len(res["rows_only_in_new"]), "rows_only_in_old": len(res["rows_only_in_old"]),
        "changed_cells_by_column": dict(sorted(by_col.items())), "columns_compared": len(res["columns_compared"]),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="compare fin_periods of two processed runs (ADR-0030 gate 2, ADR-0044 G3)")
    ap.add_argument("--new", type=Path, required=True)
    ap.add_argument("--old", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    new, tick_n = _table(args.new)
    old, tick_o = _table(args.old)
    out = args.out or Path("ingest_outputs") / "fin_diff" / f"{args.new.name}_vs_{args.old.name}"
    summary = write(diff(new, old), out, {**tick_o, **tick_n})
    print(json.dumps(summary, indent=1, default=str))
    print(f"written: {out}")
    return 0 if summary["adr_0044_g3"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
