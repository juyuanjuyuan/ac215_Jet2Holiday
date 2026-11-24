"""resolve stage: schema-v0 propositions + first-reported XBRL revenue -> verdicts (resolver v0, M2-06; rule in rule.py and README).

Resolve (M2-06.2): reads proposition records (JSONL, one or more files), `fin_periods.parquet` and `dim_company.parquet` of a processed
run, and writes <out-dir>/resolved_v0.parquet (one row per record, sorted by proposition_id) and <out-dir>/resolved_v0.summary.json
(verdict x reason counts, input sha256, rule version, code commit). Nothing is uploaded.

    uv run --project src/resolve python -m src.resolve.run \
        --propositions 'ingest_outputs/resolve_cache/ext_doc_v1/shard_*.records.jsonl' \
        --processed-dir ingest_outputs/resolve_cache/proc_20261002_r2 --out-dir ingest_outputs/resolve/ext_doc_v1

Resolve mode also writes <out-dir>/stage_status.json ("implemented": true, verdict counts) for the api's /version. Without --propositions
the command only counts the sample tables and writes stage_status.json with "implemented": false.

    uv run --project src/resolve python -m src.resolve.run --sample-dir data/sample/processed --out-dir out/resolve
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pyarrow.parquet as pq

REPO = Path(__file__).resolve().parents[2]
NOTE = "skeleton (M2-01): no verdict is computed; the resolver is M2-06"
OUT_NAME = "resolved_v0.parquet"


def table_rows(sample_dir: Path) -> dict[str, int]:
    """Row count of every parquet file under sample_dir (read from the file footer, no data loaded)."""
    return {str(p.relative_to(sample_dir)): pq.ParquetFile(p).metadata.num_rows for p in sorted(sample_dir.rglob("*.parquet"))}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def git_commit() -> str | None:
    """HEAD of the checkout; in a container (no git, no .git) the GIT_COMMIT variable that compose passes."""
    try:
        r = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=REPO)
    except OSError:
        r = None
    if r is not None and r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    return os.environ.get("GIT_COMMIT") or None


def load_fin(processed_dir: Path):
    """fin_periods without the columns that use information published after a period's first report: the resolver
    cannot read *_latest / restated_flag even by mistake (as_of drops them too)."""
    import pandas as pd

    from src.process import xbrl
    fin = pd.read_parquet(processed_dir / "fin_periods.parquet")
    return fin.drop(columns=[c for c in xbrl.FUTURE_COLS if c in fin.columns])


def load_records(paths: list[Path]) -> list[dict]:
    recs = []
    for p in paths:
        with open(p) as f:
            recs += [json.loads(line) for line in f if line.strip()]
    ids = Counter(r["proposition_id"] for r in recs)
    dup = [i for i, n in ids.items() if n > 1]
    if dup:
        sys.exit(f"resolve: {len(dup)} proposition_id(s) occur more than once, e.g. {dup[:3]}")
    return recs


def resolve_all(recs: list[dict], fin, dim, rule_version: str = "resolve_v0"):
    """Resolve every record. `resolve_v0` (default): rule v0 for every record, output unchanged. `resolve_v1`: gross-margin records
    by `rule_gm` (ADR-0033), every other record by rule v0; every row gets `rule_gm.EXTRA_COLUMNS` (null for revenue rows).
    `resolve_v5`: `resolve_v1` plus capex records by `rule_capex` (ADR-0045); the other records' rows are those of `resolve_v1`."""
    import pandas as pd

    from . import rule, rule_capex, rule_gm
    if rule_version not in ("resolve_v0", rule_gm.RULE_VERSION, rule_capex.RULE_VERSION):
        raise ValueError(f"unknown rule version {rule_version!r}")
    fye = {r.cik: int(r.fye_month) for r in dim.itertuples() if not pd.isna(r.fye_month)}
    last_known = fin.groupby("cik").revenue_first_filed_date.max().to_dict()
    stopped = frozenset(dim.cik[dim.stopped_sec_reporting.fillna(False).astype(bool)]) if "stopped_sec_reporting" in dim.columns else frozenset()
    v1 = rule_version in (rule_gm.RULE_VERSION, rule_capex.RULE_VERSION)
    capex = rule_version == rule_capex.RULE_VERSION

    def one(r):
        if capex and (r.get("metric") or {}).get("family") == rule_capex.FAMILY:
            return rule_capex.resolve_capex(r, fin, fye, last_known, stopped)
        if v1 and (r.get("metric") or {}).get("family") == rule_gm.FAMILY:
            return rule_gm.resolve_gm(r, fin, fye, last_known, stopped)
        out = rule.resolve_one(r, fin, fye, last_known, stopped)
        if v1:
            out.update({c: None for c in rule_gm.EXTRA_COLUMNS})
        return out

    rows = [one(r) for r in sorted(recs, key=lambda r: r["proposition_id"])]
    df = pd.DataFrame(rows)
    check(df, rule_version)
    return df


def check(df, rule_version: str = "resolve_v0") -> None:
    """Run-time gates: verdict set, point in time for every scored row."""
    from . import rule, rule_capex, rule_gm
    reasons = set(rule.REASONS) | (set(rule_gm.REASONS) if rule_version in (rule_gm.RULE_VERSION, rule_capex.RULE_VERSION) else set()) | (
        set(rule_capex.REASONS) if rule_version == rule_capex.RULE_VERSION else set())
    assert set(df.verdict) <= set(rule.VERDICTS), set(df.verdict)
    assert set(df.reason.dropna()) <= reasons, set(df.reason.dropna()) - reasons
    scored = df[df.verdict.isin(["fulfilled", "not_fulfilled"])]
    assert scored.reason.isna().all() and df[df.verdict == "indeterminate"].reason.notna().all()
    assert (scored.resolved_at > scored.t0_date).all(), "a verdict uses a value public on or before the claim's t0"
    assert (scored.period_end > scored.t0_date).all(), "a scored target period ended before the claim's t0"
    assert not df.withdrawal_checked.any()


def summary(df, inputs: dict) -> dict:
    from . import rule
    scored = df[df.verdict.isin(["fulfilled", "not_fulfilled"])]
    key = ["cik", "target_label", "quantity", "op", "guided_low", "guided_high"]
    return {
        "rule_version": rule.RULE_VERSION,
        "code_commit": git_commit(),
        "inputs": inputs,
        "n_records": len(df),
        "verdicts": dict(sorted(Counter(df.verdict).items())),
        "indeterminate_reasons": dict(sorted(Counter(df[df.verdict == "indeterminate"].reason).items())),
        "scored": {
            "n": len(scored),
            "distinct_claims": int(scored[key].drop_duplicates().shape[0]),
            "by_quantity_verdict": {f"{q}|{v}": n for (q, v), n in sorted(Counter(zip(scored.quantity, scored.verdict)).items())},
            "within_range": int(scored.within_range.sum()),
            "above_high": int(scored.above_high.sum()),
        },
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--propositions", nargs="*", help="proposition JSONL file(s) or glob(s); omit for the skeleton status mode")
    ap.add_argument("--processed-dir", type=Path, help="folder with fin_periods.parquet, dim_company.parquet and manifest.json of a processed run")
    ap.add_argument("--processed-run", help="data version of --processed-dir when it has no manifest.json (the sample: sample-5co-r2)")
    ap.add_argument("--sample-dir", default="data/sample/processed", type=Path)
    ap.add_argument("--out-dir", default="out/resolve", type=Path)
    args = ap.parse_args(argv)

    if not args.propositions:
        rows = table_rows(args.sample_dir) if args.sample_dir.is_dir() else {}
        if not rows:
            print(f"resolve: no parquet tables under {args.sample_dir} (build the sample with scripts/make_sample.py)", file=sys.stderr)
            return 2
        args.out_dir.mkdir(parents=True, exist_ok=True)
        status = {"stage": "resolve", "implemented": False, "note": NOTE, "tables": rows}
        (args.out_dir / "stage_status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
        print(f"resolve (skeleton): read {len(rows)} table(s), {sum(rows.values())} rows; wrote {args.out_dir / 'stage_status.json'}")
        return 0

    if args.processed_dir is None:
        ap.error("--propositions needs --processed-dir")
    import pandas as pd  # resolve mode only, so the status mode needs neither pandas nor src/process

    from . import rule
    paths = sorted({Path(p) for pat in args.propositions for p in (glob.glob(pat) or [pat])})
    missing = [p for p in paths if not p.is_file()]
    if missing:
        print(f"resolve: missing input {missing[0]}", file=sys.stderr)
        return 2
    fin = load_fin(args.processed_dir)
    dim = pd.read_parquet(args.processed_dir / "dim_company.parquet")
    manifest = args.processed_dir / "manifest.json"
    run_id = json.loads(manifest.read_text()).get("run_id") if manifest.is_file() else args.processed_run

    df = resolve_all(load_records(paths), fin, dim)
    df.insert(0, "processed_run", run_id)
    df.insert(1, "rule_version", rule.RULE_VERSION)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / OUT_NAME
    df.to_parquet(out, index=False)
    inputs = {"propositions": {p.name: sha256(p) for p in paths}, "processed_run": run_id,
              "fin_periods_sha256": sha256(args.processed_dir / "fin_periods.parquet"),
              "dim_company_sha256": sha256(args.processed_dir / "dim_company.parquet")}
    s = summary(df, inputs)
    s["output_sha256"] = sha256(out)
    (args.out_dir / "resolved_v0.summary.json").write_text(json.dumps(s, indent=1, sort_keys=True, default=str) + "\n")
    status = {"stage": "resolve", "implemented": True, "rule_version": rule.RULE_VERSION, "processed_run": run_id,
              "verdicts": s["verdicts"], "output": OUT_NAME, "output_sha256": s["output_sha256"]}
    (args.out_dir / "stage_status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n")
    print(f"resolve: {s['n_records']} records -> {out}; verdicts {s['verdicts']}; scored {s['scored']['n']} "
          f"({s['scored']['distinct_claims']} distinct claims)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
