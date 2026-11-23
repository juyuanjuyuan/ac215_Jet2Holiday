"""Compare two processed runs table by table (M4-14.7): proc_20261122_r1 (new) against proc_20261120_r1 (old).

For the companies of the old run, every table must be unchanged; the new run may add companies (the 5 that D7 held). Each table is
read with pyarrow (no pandas type inference), the new run's rows of the old companies are matched to the old rows by key, and every
column is compared exactly (NaN equals NaN). Also lists the quarantined periods and writes the qc_fin_diff inputs with the one
duplicate-key `ambiguous` row set aside on both sides (qc_fin_diff stops on duplicate keys; as in M4-14.1).
    uv run --project src/process python docs/evidence/m4/proc_20261122_r1/compare_runs.py OLD_RUN_DIR NEW_RUN_DIR OUT_DIR FD_PARENT
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

old_dir, new_dir, out_dir, fd_parent = (Path(a) for a in sys.argv[1:5])
out_dir.mkdir(parents=True, exist_ok=True)
KEYS = {"dim_company": ["cik"], "filings": ["accession"], "filing_context": ["accession"], "sentences": ["sent_id"],
        "fin_periods": ["cik", "period_type", "period_start", "period_end", "period_status"]}


def _norm(v):
    if isinstance(v, float) and v != v:
        return "NaN"
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return v


def _diff_mask(a: pa.Array, b: pa.Array) -> pa.Array:
    if pa.types.is_floating(a.type):
        same = pc.or_kleene(pc.equal(a, b), pc.and_(pc.is_nan(a), pc.is_nan(b)))
        return pc.invert(pc.fill_null(pc.or_kleene(same, pc.and_(pc.is_null(a), pc.is_null(b))), False))
    return pa.array([_norm(x) != _norm(y) for x, y in zip(a.to_pylist(), b.to_pylist())], pa.bool_())


old_ciks = pa.array(sorted(set(pq.read_table(old_dir / "dim_company.parquet", columns=["cik"]).column("cik").to_pylist())))
dim_new = pq.read_table(new_dir / "dim_company.parquet", columns=["cik", "ticker_2015"]).to_pydict()
tick = dict(zip(dim_new["cik"], dim_new["ticker_2015"]))
added = sorted(set(dim_new["cik"]) - set(old_ciks.to_pylist()))
summary = {"old": old_dir.name, "new": new_dir.name, "method": "pyarrow, matched by key, every column exact (NaN equals NaN)",
           "companies": {"old": len(old_ciks), "new": len(set(dim_new["cik"])), "added": [tick[c] for c in added],
                         "removed": sorted(set(old_ciks.to_pylist()) - set(dim_new["cik"]))}, "tables": {}}
for t, key in KEYS.items():
    fo, fn = old_dir / f"{t}.parquet", new_dir / f"{t}.parquet"
    so, sn = pq.read_schema(fo), pq.read_schema(fn)
    cik_n = pq.read_table(fn, columns=["cik"]).column("cik")
    mask = pc.is_in(cik_n, value_set=old_ciks)
    ko = pq.read_table(fo, columns=key)
    kn = pq.read_table(fn, columns=key).filter(mask)
    io = pc.sort_indices(ko, sort_keys=[(k, "ascending") for k in key])
    in_ = pc.sort_indices(kn, sort_keys=[(k, "ascending") for k in key])
    rec = {"rows_old": ko.num_rows, "rows_new": len(cik_n), "rows_new_of_old_companies": kn.num_rows,
           "keys_equal": ko.num_rows == kn.num_rows and ko.take(io).equals(kn.take(in_)),
           "columns_added": [c for c in sn.names if c not in so.names], "columns_removed": [c for c in so.names if c not in sn.names],
           "types_changed": {c: [str(so.field(c).type), str(sn.field(c).type)] for c in so.names
                             if c in sn.names and so.field(c).type != sn.field(c).type},
           "rows_by_added_company": dict(sorted(Counter(tick[c] for c in cik_n.filter(pc.invert(mask)).to_pylist()).items())),
           "columns_differing": {}}
    if rec["keys_equal"]:
        cik_o = pq.read_table(fo, columns=["cik"]).column("cik").take(io).combine_chunks()
        for c in so.names:
            if c not in sn.names:
                continue
            a = pq.read_table(fo, columns=[c]).column(c).take(io)
            b = pq.read_table(fn, columns=[c]).column(c).filter(mask).take(in_)
            if a.equals(b):
                continue
            d = _diff_mask(a.combine_chunks(), b.combine_chunks())
            n = pc.sum(d).as_py() or 0
            if n:
                by = Counter(tick.get(x, x) for x in cik_o.filter(d).to_pylist())
                rec["columns_differing"][c] = {"rows": n, "companies": len(by), "top": by.most_common(5)}
    rec["old_companies_unchanged"] = (rec["keys_equal"] and not rec["columns_differing"] and not rec["columns_added"]
                                      and not rec["columns_removed"] and not rec["types_changed"])
    summary["tables"][t] = rec
    print(t, json.dumps(rec)[:600], flush=True)

fin = pd.read_parquet(new_dir / "fin_periods.parquet")
q = fin[fin.period_status == "gross_margin_out_of_range"].assign(ticker=lambda d: d.cik.map(tick))
q[["ticker", "cik", "period_type", "period_start", "period_end", "fiscal_year", "fiscal_quarter", "revenue_first_reported",
   "gp_first_reported", "gross_margin", "revenue_first_filed_date", "period_note"]].sort_values(["ticker", "period_end"]).to_csv(
    out_dir / "quarantined_periods.csv", index=False)
summary["quarantined_periods"] = {"rows": int(len(q)), "companies": sorted(set(q.ticker))}
summary["period_status_new"] = {k: int(v) for k, v in fin.period_status.value_counts().items()}
man = json.loads((new_dir / "manifest.json").read_text())
summary["gates"] = man["gates"]
summary["held_companies"] = [h.get("ticker_2015") for h in man.get("held_companies", [])]
recs = json.loads((new_dir / "qc" / "gates.json").read_text())
want = {"D7.gross_margin_in_range_in_window", "D2.f7_every_periodic_doc_had_one", "D2.f7_periodic_docs_without_the_script",
        "C1.gross_margin_periods_quarantined", "C1.sum_check_years_quarantined", "D7.gross_loss_larger_than_revenue_in_window"}
summary["gate_records"] = [r for r in recs if r["gate"] in want or (r.get("kind") == "gate" and not r["ok"])]
(out_dir / "compare_summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")

key = ["cik", "period_type", "period_start", "period_end"]
for side, d in (("old", old_dir), ("new", new_dir)):
    f = pd.read_parquet(d / "fin_periods.parquet")
    aside = f[f.duplicated(key, keep=False) & (f.period_status == "ambiguous")]
    o = fd_parent / f"fin_diff_input_{side}"
    o.mkdir(parents=True, exist_ok=True)
    f.drop(index=aside.index).to_parquet(o / "fin_periods.parquet", index=False)
    pd.read_parquet(d / "dim_company.parquet").to_parquet(o / "dim_company.parquet", index=False)
    print(side, "set aside:", aside[key + ["period_status"]].astype(str).to_dict("records"), "| duplicate keys left:",
          int(f.drop(index=aside.index).duplicated(key).sum()))
print(json.dumps({k: summary[k] for k in ("companies", "quarantined_periods", "held_companies")}
                 | {"unchanged": {t: r["old_companies_unchanged"] for t, r in summary["tables"].items()}}))
