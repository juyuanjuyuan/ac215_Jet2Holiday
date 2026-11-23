"""Compare an incremental processed run with the previous one (M5-04.3/.4): proc_20261123_r1 (new) against proc_20261122_r1 (old).

Every row the old run has must come back unchanged in the new run (matched by key, every column exact, NaN equal to NaN), except the
`*_latest` diagnostics, which M5-04.3 lets change as later filings arrive. The new run may add rows: the filings accepted after the old
raw state, their sentences and context, and new fiscal periods. Read with pyarrow (no pandas type inference).
    uv run --project src/process python docs/evidence/m5/proc_20261123_r1/compare_inc.py OLD_RUN_DIR NEW_RUN_DIR OUT_DIR
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

old_dir, new_dir, out_dir = (Path(a) for a in sys.argv[1:4])
out_dir.mkdir(parents=True, exist_ok=True)
KEYS = {"dim_company": ["cik"], "filings": ["accession"], "filing_context": ["accession"], "sentences": ["sent_id"],
        "fin_periods": ["cik", "period_type", "period_start", "period_end", "period_status"]}
ALLOWED = lambda c: c.endswith("_latest")           # noqa: E731  (M5-04.3: the *_latest diagnostics may change)


def _norm(v):
    if isinstance(v, float) and v != v:
        return "NaN"
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    return v


def _diff(a: pa.Array, b: pa.Array) -> pa.Array:
    if pa.types.is_floating(a.type):
        same = pc.or_kleene(pc.equal(a, b), pc.and_(pc.is_nan(a), pc.is_nan(b)))
        return pc.invert(pc.fill_null(pc.or_kleene(same, pc.and_(pc.is_null(a), pc.is_null(b))), False))
    return pa.array([_norm(x) != _norm(y) for x, y in zip(a.to_pylist(), b.to_pylist())], pa.bool_())


def _keys(t: pa.Table, key: list[str]) -> list[tuple]:
    cols = [t.column(k).to_pylist() for k in key]
    return [tuple(map(str, r)) for r in zip(*cols)]


summary = {"old": old_dir.name, "new": new_dir.name, "method": "pyarrow, matched by key, every column exact (NaN equals NaN)",
           "allowed_to_change": "columns ending in _latest (M5-04.3)", "tables": {}}
for t, key in KEYS.items():
    fo, fn = old_dir / f"{t}.parquet", new_dir / f"{t}.parquet"
    so, sn = pq.read_schema(fo), pq.read_schema(fn)
    if len(key) == 1:                                # pyarrow: position in the new run of every old key
        ka, kb = pq.read_table(fo, columns=key).column(key[0]).combine_chunks(), pq.read_table(fn, columns=key).column(key[0]).combine_chunks()
        n_old, n_new = len(ka), len(kb)
        dup = {"old": n_old - pc.count_distinct(ka).as_py(), "new": n_new - pc.count_distinct(kb).as_py()}
        idx = pc.index_in(ka, value_set=kb)
        found = pc.is_valid(idx)
        take_o = pc.indices_nonzero(found).cast(pa.int64())
        take_n = pc.filter(idx, found).cast(pa.int64())
        n_missing = n_old - len(take_o)
    else:
        ko, kn = _keys(pq.read_table(fo, columns=key), key), _keys(pq.read_table(fn, columns=key), key)
        pos_n = {k: i for i, k in enumerate(kn)}
        n_old, n_new = len(ko), len(kn)
        dup = {"old": len(ko) - len(set(ko)), "new": len(kn) - len(pos_n)}
        take_o = pa.array([i for i, k in enumerate(ko) if k in pos_n], pa.int64())
        take_n = pa.array([pos_n[k] for k in ko if k in pos_n], pa.int64())
        n_missing = n_old - len(take_o)
    rec = {"rows_old": n_old, "rows_new": n_new, "rows_added": n_new - (n_old - n_missing), "old_rows_missing": n_missing,
           "duplicate_keys": dup, "columns_added": [c for c in sn.names if c not in so.names],
           "columns_removed": [c for c in so.names if c not in sn.names],
           "types_changed": {c: [str(so.field(c).type), str(sn.field(c).type)] for c in so.names
                             if c in sn.names and so.field(c).type != sn.field(c).type},
           "columns_differing": {}}
    cik_o = pq.read_table(fo, columns=["cik"]).column("cik").take(take_o).combine_chunks()
    for c in so.names:
        if c not in sn.names:
            continue
        a = pq.read_table(fo, columns=[c]).column(c).take(take_o).combine_chunks()
        b = pq.read_table(fn, columns=[c]).column(c).take(take_n).combine_chunks()
        if a.equals(b):
            continue
        d = _diff(a, b)
        n = pc.sum(d).as_py() or 0
        if n:
            by = Counter(cik_o.filter(d).to_pylist())
            rec["columns_differing"][c] = {"rows": n, "companies": len(by), "allowed": ALLOWED(c), "top_ciks": by.most_common(5)}
    rec["old_rows_unchanged"] = (not n_missing and not rec["columns_removed"] and not rec["types_changed"]
                                 and all(v["allowed"] for v in rec["columns_differing"].values()))
    summary["tables"][t] = rec
    print(t, json.dumps(rec)[:700], flush=True)

fn = pq.read_table(new_dir / "filings.parquet", columns=["accession", "form", "source_type", "filing_date"]).to_pydict()
old_acc = set(pq.read_table(old_dir / "filings.parquet", columns=["accession"]).column("accession").to_pylist())
new = [i for i, a in enumerate(fn["accession"]) if a not in old_acc]
summary["new_filings"] = {"rows": len(new), "by_source_type": dict(Counter(fn["source_type"][i] for i in new)),
                          "filing_date_min": str(min(fn["filing_date"][i] for i in new)) if new else None,
                          "filing_date_max": str(max(fn["filing_date"][i] for i in new)) if new else None}
man = json.loads((new_dir / "manifest.json").read_text())
summary["gates"] = man.get("gates")
summary["held_companies"] = [h.get("ticker_2015") for h in man.get("held_companies", [])]
(out_dir / "compare_summary.json").write_text(json.dumps(summary, indent=1, default=str) + "\n")
print(json.dumps({"unchanged": {t: r["old_rows_unchanged"] for t, r in summary["tables"].items()}, "new_filings": summary["new_filings"]}))
