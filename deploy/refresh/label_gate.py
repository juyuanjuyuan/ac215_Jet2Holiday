"""M5-04.9: the weekly refresh publishes a label run only if every development and purged row of the previous run is back unchanged.

New filings only add live rows or resolve live ones (2026-11-24: development and purged rows unchanged). A changed or missing
development/purged row means an input went wrong (on 2026-11-25 ten held companies turned 846 verdicts `indeterminate`), so the run
stops before `label_store publish` and a person looks. Held-out rows are not read. Exit 0 = pass, 3 = stop (summary on stdout).

    uv run --project src/resolve python deploy/refresh/label_gate.py <new labels.parquet> <previous labels.parquet>
"""
import json
import sys

import pandas as pd

COLS = ["proposition_id", "split", "verdict", "reason", "realized", "resolved_at"]
KEEP = ("development", "purged")


def rows(path: str) -> pd.DataFrame:
    d = pd.read_parquet(path, columns=COLS)
    d = d[d.split.isin(KEEP)].set_index("proposition_id").sort_index()
    d["resolved_at"] = pd.to_datetime(d.resolved_at)
    d["realized"] = pd.to_numeric(d.realized, errors="coerce")
    return d


def differs(a: pd.Series, b: pd.Series) -> pd.Series:
    """Element-wise inequality with missing equal to missing."""
    return (a != b) & ~(a.isna() & b.isna())


def main(new: str, old: str) -> int:
    n, o = rows(new), rows(old)
    missing = o.index.difference(n.index)
    common = o.index.intersection(n.index)
    diff = {c: differs(n.loc[common, c], o.loc[common, c]) for c in COLS[1:]}
    changed = pd.concat(diff, axis=1).any(axis=1)
    out = {"previous_rows": int(len(o)), "missing": int(len(missing)), "changed": int(changed.sum()),
           "changed_by_column": {c: int(v.sum()) for c, v in diff.items()},
           "examples": [*missing[:3].tolist(), *changed[changed].index[:3].tolist()]}
    print(json.dumps(out))
    return 0 if not len(missing) and not changed.any() else 3


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
