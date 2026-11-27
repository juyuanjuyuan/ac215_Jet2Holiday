"""M4-02.8: the input of the gpt-oss-120b rerun (ADR-0015 condition 6) from the frozen label run, with one logged held-out read.

    uv run --project src/predict python docs/evidence/ms4/llm_rerun/prepare_input.py \
        --labels ingest_outputs/labels/labels_20261123_r2/labels.parquet --out ingest_outputs/scratch/llm_rerun/input.parquet

`src/predict/llm.py heldout` (the frozen setup of 2026-10-19) reads every row of one label file: the held-out claims it asks about and
the earlier outcomes public before each t0 that its prompt lists. It reads the file directly, so the held-out rows are read here
instead, once, through `read_split(..., "heldout", final_evaluation=True, purpose=...)`, which appends one line to the held-out access
log. The development and purged rows (t0 before 2025-01-01) come through the same reader without a held-out read.

Rows are kept to revenue `level` and `yoy_pct`: the protocol's scored claims (section 3) and the early run's effective scope (its
resolver scored nothing else). label_store_v5 also scores gross margin, capex and statements without a quantity, which the frozen code
would otherwise ask about and list as earlier outcomes. The output stays local (it holds held-out outcomes) and is never committed;
this script prints counts and sha256 only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from src.predict import data, llm  # noqa: E402
from src.resolve import split  # noqa: E402

PURPOSE = ("M4-02.8 (ADR-0015 condition 6, owner's go 2026-11-24): gpt-oss-120b rerun of the frozen setup on the held-out revenue "
           "claims of the frozen label run that the early run did not answer; prompts hold claim fields and earlier outcomes public "
           "before t0 only")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    labels, out = Path(a.labels), Path(a.out)
    log = split.ACCESS_LOG
    before = len(log.read_text().splitlines()) if log.exists() else 0
    parts = {w: split.read_split(labels, w) for w in ("development", "purged")}
    parts["heldout"] = split.read_split(labels, "heldout", final_evaluation=True, purpose=PURPOSE)
    after = len(log.read_text().splitlines()) if log.exists() else 0
    if after != before + 1:
        raise AssertionError(f"the access log grew by {after - before} lines, expected 1")
    rows = pd.concat([p.assign(part=w) for w, p in parts.items()], ignore_index=True)
    keep = (rows.metric_family == "revenue") & rows.quantity.isin(data.NUMERIC_QUANTITIES)
    kept = rows.loc[keep, sorted(set(llm.READ_COLS) | {"metric_family"})]
    out.parent.mkdir(parents=True, exist_ok=True)
    kept.to_parquet(out, index=False)
    print(json.dumps({
        "labels": labels.name, "labels_sha256": sha256(labels), "purpose": PURPOSE,
        "access_log_lines": {"before": before, "after": after},
        "rows_read": {w: int(len(p)) for w, p in parts.items()},
        "rows_kept_revenue_level_yoy": {w: int((keep & (rows.part == w)).sum()) for w in parts},
        "out": out.name, "out_sha256": sha256(out)}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
