"""Label store checks (plan task M4-14.4): invariants and plausibility of one label run, and a row-level diff against the previous run.

The resolver's unit tests prove the code follows its rule on hand-made cases; the builder's gates prove the table is well formed. Neither
looks at the verdicts a run actually wrote, and the human verdict audit (M3-01.9) was cut on 2026-11-12. These checks are automated and
read only what a consumer may read: rows come through `split.read_split` (development, purged, live). Held-out rows are counted from
the parquet row count and never loaded (AGENTS.md 6.5).

    uv run --project src/resolve python -m src.resolve.check labels --labels <dir>/labels_20261112_r3/labels.parquet \
        [--previous <dir>/labels_20261112_r2/labels.parquet] [--out-dir <dir>] [--strict]
    uv run --project src/resolve python -m src.resolve.check snapshot-sample [--out tests/resolve/snapshots/sample_labels.csv]

`labels` exits 1 when an error-level check fails (with `--strict`, also on a warning) and writes `check.md` and `check.json` to
`--out-dir` when given. `snapshot-sample` rebuilds the repository sample's label store and writes the snapshot that
`tests/resolve/test_check.py` compares with; rewrite it only when a verdict change is intended, and say why in the PR.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from . import split as splitmod

ROOT = Path(__file__).resolve().parents[2]
CHECK_VERSION = "label_check_v1"
VISIBLE_SPLITS = ("development", "purged", "live")      # never "heldout"
SCORED = ("fulfilled", "not_fulfilled")
TEXT_SOURCES = ("sec_filing_text", "web")    # a scored row from these (M4-13, label_store_v5) states an event: its quote, no realized value
HELDOUT_START = pd.Timestamp(splitmod.HELDOUT_START)

# plausibility of a realized value against the guidance midpoint (a sign of a wrong fact, period or unit, not a verdict error by itself),
# per unit of the resolver's `quantity` (rule.py, rule_gm.py); a quantity in none of these sets is not checked and is counted instead
RATIO_QUANTITIES = {"level", "gp_level_usd"}                          # usd levels: realized / midpoint
POINT_QUANTITIES = {"yoy_pct", "qoq_pct", "gm_level_pct", "gp_yoy_pct"}  # percent or percentage points: realized - midpoint
BPS_QUANTITIES = {"gm_yoy_bps", "gm_qoq_bps"}                          # basis points: realized - midpoint
USD_CHANGE_QUANTITIES = {"yoy_usd"}                                    # a change in usd: (realized - midpoint) / the base period's value
LEVEL_RATIO = (0.5, 2.0)          # usd levels: realized / midpoint outside this range
PCT_POINTS = 25.0                 # percent quantities: |realized - midpoint| above this many points
BPS_GAP = 1000.0                  # basis-point quantities: |realized - midpoint| above this many bps (10 points)
USD_CHANGE_SHARE = 0.25           # usd changes: |realized - midpoint| above this share of the base period's value
# shifts against the previous run, per split and metric family
SHARE_SHIFT = 0.05                # fulfilled share among scored rows moves by more than 5 points ...
MIN_SCORED = 50                   # ... in a cell with at least this many scored rows in both runs
EXAMPLES = 10                     # example rows per finding or transition

# columns the diff compares when both runs have them (later schemas add the last ones)
DIFF_COLUMNS = ["split", "verdict", "reason", "realized", "fact_accession", "resolved_at", "withdrawn_at", "dir_verdict", "dir_split"]
# the sample snapshot: what decides a label, nothing that changes with the build (run ids, code commit)
SNAPSHOT_COLUMNS = ["proposition_id", "cik", "metric_family", "quantity", "split", "verdict", "reason", "realized", "fact_accession",
                    "resolved_at", "claim_key", "event", "withdrawn_at", "dir_verdict", "dir_reason", "dir_split"]
# every row of the plausibility warning, for review against the filing (flagged.csv)
FLAGGED_COLUMNS = ["proposition_id", "cik", "accession", "split", "metric_family", "quantity", "op", "target_label", "guided_low",
                   "guided_high", "guidance_mid", "realized", "base_revenue", "base_value", "verdict", "t0_date", "fact_accession"]
SAMPLE_PROCESSED = ROOT / "data" / "sample" / "processed"
SAMPLE_EXTRACTION = {"ext_doc_v1": [ROOT / "data" / "sample" / "extractions" / "ext_doc_v1.records.jsonl"]}
SAMPLE_PROCESSED_RUN = "sample-5co-r2"
SAMPLE_SCHEMA = "label_store_v4"
SNAPSHOT_PATH = ROOT / "tests" / "resolve" / "snapshots" / "sample_labels.csv"


def load_visible(path: Path) -> tuple[pd.DataFrame, int]:
    """Development, purged and live rows of a label parquet (through read_split), and the number of rows not loaded (held-out)."""
    parts = [splitmod.read_split(path, s) for s in VISIBLE_SPLITS]
    df = pd.concat(parts, ignore_index=True)
    return df, pq.ParquetFile(path).metadata.num_rows - len(df)


def _finding(level: str, check: str, message: str, rows: pd.DataFrame | None = None) -> dict:
    ex = []
    if rows is not None and len(rows):
        cols = [c for c in ("proposition_id", "cik", "split", "metric_family", "verdict", "t0_date", "resolved_at") if c in rows]
        ex = rows[cols].head(EXAMPLES).astype(str).to_dict("records")
    return {"level": level, "check": check, "message": message, "n": 0 if rows is None else int(len(rows)), "examples": ex}


def _date(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce")


def invariants(df: pd.DataFrame) -> list[dict]:
    """Error-level checks on the visible rows. Each returns a finding only when it fails."""
    out = []
    dup = df[df["proposition_id"].duplicated(keep=False)]
    if len(dup):
        out.append(_finding("error", "unique_proposition_id", "a proposition_id repeats", dup))
    scored = df[df["verdict"].isin(SCORED)]
    source = scored["fact_accession"]                 # the XBRL fact; a verdict from another source (label_store_v5, ADR-0042) has its document
    value = scored["realized"]
    if "evidence_accession" in scored:
        none = pd.Series(None, index=scored.index, dtype=object)
        doc = scored["evidence_accession"].fillna(scored.get("evidence_url", none))      # a web page (M4-13) has its URL
        source = source.where(scored["verdict_source"].eq("xbrl"), doc)
        value = value.where(~scored["verdict_source"].isin(TEXT_SOURCES), scored.get("evidence_quote", none))
    missing = scored[value.isna() | source.isna() | scored["resolved_at"].isna()]
    if len(missing):
        out.append(_finding("error", "scored_has_evidence", "a fulfilled/not_fulfilled row without realized value (the quote, for a "
                            "non-numeric verdict), source document (accession or URL) or outcome date", missing))
    early = scored[_date(scored["resolved_at"]) < _date(scored["t0_date"])]
    if len(early):
        out.append(_finding("error", "outcome_after_t0", "an outcome dated before the claim's t0", early))
    live = df[(df["split"] == "live") & df["verdict"].isin(SCORED)]
    if len(live):
        out.append(_finding("error", "live_is_open", "a live (open) row carries a verdict", live))
    dev = df[df["split"] == "development"]
    leak = dev[(_date(dev["t0_date"]) >= HELDOUT_START) | (_date(dev["resolved_at"]) >= HELDOUT_START)
               | dev["reason"].eq(splitmod.OPEN_REASON)]
    if len(leak):
        out.append(_finding("error", "development_before_2025",
                            "a development row issued, or resolved, on or after 2025-01-01, or still open (should be purged)", leak))
    return out


def _num(s: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(s[col], errors="coerce").astype(float) if col in s else pd.Series(float("nan"), index=s.index)


def far_from_guidance(df: pd.DataFrame) -> pd.DataFrame:
    """Scored rows whose realized value is far from the guidance midpoint, judged in the unit of their quantity: a likely wrong fact,
    period, unit or extracted number. Rows of a quantity no rule here knows are not returned (see `unchecked_quantities`)."""
    s = df[df["verdict"].isin(SCORED) & df["realized"].notna()].copy()
    if s.empty or "guided_low" not in s or "quantity" not in s:
        return s.iloc[0:0]
    lo, hi = _num(s, "guided_low"), _num(s, "guided_high")
    mid = (lo.fillna(hi) + hi.fillna(lo)) / 2
    real, q = _num(s, "realized"), s["quantity"]
    gap = (real - mid).abs()
    ratio = real / mid.where(mid != 0)
    base = _num(s, "base_revenue").fillna(_num(s, "base_value")).abs()
    known = mid.notna()
    bad = (q.isin(RATIO_QUANTITIES) & known & ((ratio < LEVEL_RATIO[0]) | (ratio > LEVEL_RATIO[1]) | ratio.isna())) \
        | (q.isin(POINT_QUANTITIES) & known & (gap > PCT_POINTS)) \
        | (q.isin(BPS_QUANTITIES) & known & (gap > BPS_GAP)) \
        | (q.isin(USD_CHANGE_QUANTITIES) & known & (base > 0) & (gap / base.where(base > 0) > USD_CHANGE_SHARE))
    out = s[bad].copy()
    out["guidance_mid"] = mid[bad]
    return out


def unchecked_quantities(df: pd.DataFrame) -> dict[str, int]:
    """Scored rows the plausibility check cannot judge: a quantity outside the known units, or no base value for a usd change."""
    s = df[df["verdict"].isin(SCORED) & df["realized"].notna()]
    if s.empty or "quantity" not in s:
        return {}
    known = RATIO_QUANTITIES | POINT_QUANTITIES | BPS_QUANTITIES | USD_CHANGE_QUANTITIES
    base = _num(s, "base_revenue").fillna(_num(s, "base_value"))
    skip = ~s["quantity"].isin(known) | (s["quantity"].isin(USD_CHANGE_QUANTITIES) & ~(base.abs() > 0))
    return {str(k): int(v) for k, v in s.loc[skip, "quantity"].fillna("(none)").value_counts().items()}


def _shares(df: pd.DataFrame) -> pd.DataFrame:
    s = df[df["verdict"].isin(SCORED)]
    if s.empty:
        return pd.DataFrame(columns=["n", "fulfilled_share"])
    g = s.groupby(["split", "metric_family"])["verdict"]
    return pd.DataFrame({"n": g.size(), "fulfilled_share": g.apply(lambda v: float((v == "fulfilled").mean()))})


def share_shifts(cur: pd.DataFrame, prev: pd.DataFrame) -> list[dict]:
    a, b = _shares(prev), _shares(cur)
    j = a.join(b, how="inner", lsuffix="_prev", rsuffix="_cur")
    j = j[(j["n_prev"] >= MIN_SCORED) & (j["n_cur"] >= MIN_SCORED)]
    moved = j[(j["fulfilled_share_cur"] - j["fulfilled_share_prev"]).abs() > SHARE_SHIFT]
    return [_finding("warning", "fulfilled_share_shift",
                     f"{split}/{fam}: fulfilled share {r.fulfilled_share_prev:.3f} (n {int(r.n_prev)}) -> {r.fulfilled_share_cur:.3f} "
                     f"(n {int(r.n_cur)})") for (split, fam), r in moved.iterrows()]


def _norm(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return ""
    if isinstance(v, float):
        return f"{v:.10g}"
    return str(v)


def diff(cur: pd.DataFrame, prev: pd.DataFrame) -> dict:
    """Row-level differences on the visible rows of two label runs, keyed by proposition_id."""
    c, p = cur.set_index("proposition_id"), prev.set_index("proposition_id")
    added, removed = c.index.difference(p.index), p.index.difference(c.index)
    common = c.index.intersection(p.index)
    cols = [k for k in DIFF_COLUMNS if k in c.columns and k in p.columns]
    changes = []
    for col in cols:
        old = p.loc[common, col].map(_norm)
        new = c.loc[common, col].map(_norm)
        moved = old.index[old.values != new.values]
        if not len(moved):
            continue
        t = pd.DataFrame({"old": old[moved], "new": new[moved]})
        if col in ("realized", "fact_accession", "resolved_at", "withdrawn_at"):
            both = (t["old"] != "") & (t["new"] != "")
            t["old"] = t["old"].where(t["old"] == "", "value")
            t["new"] = t["new"].where(t["new"] == "", "value").mask(both, "another value")
        for (o, n), grp in t.groupby(["old", "new"]):
            changes.append({"column": col, "old": o or "(empty)", "new": n or "(empty)", "n": int(len(grp)),
                            "examples": list(grp.index[:EXAMPLES])})
    return {"compared_columns": cols, "common_rows": int(len(common)), "added_rows": int(len(added)), "removed_rows": int(len(removed)),
            "added_examples": list(added[:EXAMPLES]), "removed_examples": list(removed[:EXAMPLES]),
            "changes": sorted(changes, key=lambda x: (x["column"], -x["n"]))}


def check(path: Path, previous: Path | None = None) -> dict:
    cur, heldout = load_visible(path)
    findings = invariants(cur)
    far = far_from_guidance(cur)
    if len(far):
        by_q = ", ".join(f"{k} {v}" for k, v in far["quantity"].value_counts().items())
        findings.append(_finding("warning", "realized_near_guidance",
                                 f"realized value far from the guidance midpoint (usd levels outside {LEVEL_RATIO[0]}x-{LEVEL_RATIO[1]}x; "
                                 f"percent quantities more than {PCT_POINTS:g} points; bps more than {BPS_GAP:g}; usd changes more than "
                                 f"{USD_CHANGE_SHARE:.0%} of the base period): check the fact, period, unit and extracted number ({by_q})", far))
    report = {"check_version": CHECK_VERSION, "labels": str(path), "rows_checked": int(len(cur)), "heldout_rows_not_loaded": int(heldout),
              "rows_by_split": {k: int(v) for k, v in cur["split"].value_counts().items()},
              "plausibility_not_checked": unchecked_quantities(cur), "findings": findings, "_flagged": far}
    if previous is not None:
        prev, prev_heldout = load_visible(previous)
        report["previous"] = str(previous)
        report["heldout_rows_not_loaded_previous"] = int(prev_heldout)
        report["diff"] = diff(cur, prev)
        findings.extend(share_shifts(cur, prev))
    report["errors"] = sum(f["level"] == "error" for f in findings)
    report["warnings"] = sum(f["level"] == "warning" for f in findings)
    return report


def to_markdown(r: dict) -> str:
    lines = [f"# Label check ({r['check_version']})", "", f"Labels: `{r['labels']}`"]
    if "previous" in r:
        lines.append(f"Previous: `{r['previous']}`")
    lines += ["", f"Rows checked {r['rows_checked']:,} ({', '.join(f'{k} {v:,}' for k, v in sorted(r['rows_by_split'].items()))}); "
              f"held-out rows not loaded {r['heldout_rows_not_loaded']:,}."
              + (f" Scored rows the plausibility check cannot judge: {r['plausibility_not_checked']}." if r["plausibility_not_checked"] else ""),
              "",
              f"**{r['errors']} error(s), {r['warnings']} warning(s).**", ""]
    for f in r["findings"]:
        lines.append(f"- **{f['level']}** `{f['check']}`: {f['message']}" + (f" ({f['n']} rows)" if f["n"] else ""))
        for e in f["examples"][:3]:
            lines.append(f"  - {e}")
    if "diff" in r:
        d = r["diff"]
        lines += ["", "## Diff against the previous run (visible rows)", "",
                  f"Common rows {d['common_rows']:,}; added {d['added_rows']:,}; removed {d['removed_rows']:,}. "
                  f"Columns compared: {', '.join(d['compared_columns'])}.", ""]
        if d["changes"]:
            lines += ["| column | old | new | rows | examples |", "|---|---|---|---|---|"]
            for ch in d["changes"]:
                lines.append(f"| {ch['column']} | {ch['old']} | {ch['new']} | {ch['n']:,} | {', '.join(ch['examples'][:3])} |")
        else:
            lines.append("No value changed on the common rows.")
    return "\n".join(lines) + "\n"


def sample_labels(out_root: Path) -> Path:
    """Build the repository sample's label store (no withdrawals) under out_root; returns its labels.parquet."""
    from . import label_store as ls
    empty = out_root / "no_withdrawals.jsonl"
    empty.write_text("")
    run_id = "labels_20990101_r1"     # a placeholder id: the snapshot never stores it
    ls.build(SAMPLE_PROCESSED, SAMPLE_EXTRACTION, run_id, out_root, processed_run=SAMPLE_PROCESSED_RUN, schema=SAMPLE_SCHEMA,
             withdrawals=empty)
    return out_root / run_id / "labels.parquet"


def snapshot_frame(path: Path) -> pd.DataFrame:
    """The snapshot rows of a label parquet: visible splits only, stable columns, values as strings, sorted by proposition_id."""
    df, _ = load_visible(path)
    cols = [c for c in SNAPSHOT_COLUMNS if c in df.columns]
    return df[cols].map(_norm).sort_values("proposition_id").reset_index(drop=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("labels")
    c.add_argument("--labels", type=Path, required=True, help="labels.parquet of the run to check")
    c.add_argument("--previous", type=Path, help="labels.parquet of the previous run, for the diff and the share shifts")
    c.add_argument("--out-dir", type=Path, help="write check.md and check.json here")
    c.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    s = sub.add_parser("snapshot-sample")
    s.add_argument("--out", type=Path, default=SNAPSHOT_PATH)
    a = ap.parse_args(argv)
    if a.cmd == "snapshot-sample":
        with tempfile.TemporaryDirectory() as tmp:
            snap = snapshot_frame(sample_labels(Path(tmp)))
        a.out.parent.mkdir(parents=True, exist_ok=True)
        snap.to_csv(a.out, index=False)
        print(f"wrote {a.out} ({len(snap)} rows)", file=sys.stderr)
        return 0
    r = check(a.labels, a.previous)
    flagged = r.pop("_flagged")
    md = to_markdown(r)
    if a.out_dir:
        a.out_dir.mkdir(parents=True, exist_ok=True)
        (a.out_dir / "check.md").write_text(md)
        (a.out_dir / "check.json").write_text(json.dumps(r, indent=1, default=str) + "\n")
        cols = [c for c in FLAGGED_COLUMNS if c in flagged.columns]
        flagged[cols].sort_values(["quantity", "proposition_id"]).to_csv(a.out_dir / "flagged.csv", index=False)
    print(md)
    return 1 if r["errors"] or (a.strict and r["warnings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
