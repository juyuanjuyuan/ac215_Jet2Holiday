"""M4-03: one table per metric family with the naive rate, the ladder extrapolation, IPW (two learners) and the bounds, each with its
sample size, interval and assumption; development claims only.

    uv run --project src/selection python -m src.selection.run --labels <labels.parquet> --out-dir <dir>

Writes `summary.csv` (the table), `summary.md`, `by_year.csv`, `ladder.csv`, `bounds.csv`, `ipw.csv`, `missing_reasons.csv` and
`diagnostics.json`."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from src.selection import bounds, data, ipw, ladder

ASSUMPTIONS = {
    "naive": "none; describes scored claims only",
    "ladder": "within a tier, claims without a verdict (both kinds) come true as often as the tier's scored claims; monotone across tiers",
    "ipw": "checkable claims only: missing at random given X (tier, basis, form, section, issue year, quarters ahead); untestable",
    "worst case": "none: claims without a verdict all false / all true",
    "monotone": "claims without a verdict come true no more often than scored ones",
    "gamma": "the odds that a claim without a verdict came true are the scored odds divided by Gamma",
}


def code_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _counts(g: pd.DataFrame) -> tuple[int, int, float]:
    return len(g), int(g["R"].sum()), float(g["Y"].sum(skipna=True))


def summarize(pop: pd.DataFrame, reps: int = 300, seed: int = 20261129) -> tuple[pd.DataFrame, dict[str, pd.DataFrame], dict]:
    """The family table, the supporting tables and the IPW overlap diagnostics."""
    chk = pop[pop["kind"] != "unverifiable"].reset_index(drop=True)
    ipw_tab, diag, pis = ipw.estimates(chk, reps=reps, seed=seed)
    summary, lad = [], []
    for fam, g in pop.groupby("family"):
        rows, scored, k = _counts(g)
        c = chk[chk["family"] == fam]
        c_rows = len(c)
        nlo, nhi = ladder.wilson(k, scored)
        tr, ex = ladder.trend_test(g), ladder.extrapolate(g)
        lad.append(ladder.by_tier(g).assign(family=fam))
        row = {"family": fam, "rows_N": rows, "companies": g["cik"].nunique(), "scored_n": scored, "coverage": scored / rows,
               "unverifiable": int((g["kind"] == "unverifiable").sum()), "data_missing": int((g["kind"] == "data_missing").sum()),
               "unverifiable_share": float((g["kind"] == "unverifiable").mean()),
               "naive": k / scored if scored else math.nan, "naive_low": nlo, "naive_high": nhi,
               "ladder": ex["rate"], "ladder_rows_not_covered": ex["rows_not_covered"], "trend_z": tr["z"], "trend_p": tr["p"]}
        row["manski_low"], row["manski_high"] = bounds.manski(rows, scored, k)
        row["monotone_low"], row["monotone_high"] = bounds.monotone(rows, scored, k)
        row["checkable_rows"] = c_rows
        row["checkable_manski_low"], row["checkable_manski_high"] = bounds.manski(c_rows, scored, k)
        row["gamma_2"] = bounds.rate_under_gamma(rows, scored, k, 2.0)
        row["gamma_to_half"] = bounds.gamma_for(rows, scored, k, 0.5)
        for _, r in ipw_tab[ipw_tab["family"] == fam].iterrows():
            row[f"ipw_{r['learner']}"] = r["ipw_clip_0.01"]
            row[f"ipw_{r['learner']}_low"] = r["ipw_low"]
            row[f"ipw_{r['learner']}_high"] = r["ipw_high"]
            row[f"ipw_{r['learner']}_clip05"] = r["ipw_clip_0.05"]
        summary.append(row)
    by_year = []
    for (fam, yr), g in pop.groupby(["family", "year"]):
        rows, scored, k = _counts(g)
        c = chk[(chk["family"] == fam) & (chk["year"] == yr)]
        lo, hi = bounds.manski(rows, scored, k)
        by_year.append({"family": fam, "year": int(yr), "rows_N": rows, "scored_n": scored, "naive": k / scored if scored else math.nan,
                        "unverifiable_share": float((g["kind"] == "unverifiable").mean()), "manski_low": lo, "manski_high": hi,
                        "ipw_logistic": ipw.hajek(c["R"].to_numpy(), c["Y"].to_numpy(), pis["logistic"][c.index.to_numpy()])
                        if len(c) and "logistic" in pis else math.nan})
    tables = {"ladder": pd.concat(lad, ignore_index=True) if lad else pd.DataFrame(), "bounds": bounds.table(pop), "ipw": ipw_tab,
              "by_year": pd.DataFrame(by_year), "missing_reasons": data.missing_reasons(pop)}
    return pd.DataFrame(summary), tables, diag


def _pct(v) -> str:
    return "n/a" if v is None or pd.isna(v) else f"{100 * v:.1f}%"


def _rng(lo, hi) -> str:
    return f"{_pct(lo)}–{_pct(hi)}"


def markdown(summary: pd.DataFrame, tables: dict[str, pd.DataFrame], meta: dict) -> str:
    out = [f"# M4-03 selection correction: `{meta['label_run']}`, development claims", "",
           f"Label file sha256 `{meta['labels_sha256'][:12]}`, code `{meta['code_commit'][:12]}`. {meta['rows_read']} development rows read; "
           f"{meta['rows_N']} in the population (extractor tier >= 1, a family the directional predicate scores, not outside N). "
           "Not investment advice; a miss is not an accusation of bad faith.", ""]
    for _, r in summary.iterrows():
        out += [f"## {r['family']}", "",
                f"N = {r['rows_N']} claims of {r['companies']} companies: {r['scored_n']} scored ({_pct(r['coverage'])}), "
                f"{r['data_missing']} checkable but without an observed outcome, {r['unverifiable']} that this method cannot verify "
                f"({_pct(r['unverifiable_share'])} of N).", "",
                "| method | estimate | 95% interval | applies to | assumption |", "|---|---|---|---|---|",
                f"| naive (scored claims) | {_pct(r['naive'])} | {_rng(r['naive_low'], r['naive_high'])} | {r['scored_n']} scored | "
                f"{ASSUMPTIONS['naive']} |",
                f"| ladder extrapolation | {_pct(r['ladder'])} | | all N | {ASSUMPTIONS['ladder']} |"]
        for lr in ipw.LEARNERS:
            if f"ipw_{lr}" in r:
                out.append(f"| IPW, {lr} | {_pct(r[f'ipw_{lr}'])} | {_rng(r[f'ipw_{lr}_low'], r[f'ipw_{lr}_high'])} (company bootstrap) | "
                           f"{r['checkable_rows']} checkable | {ASSUMPTIONS['ipw']} |")
        out += [f"| worst-case bounds | | {_rng(r['manski_low'], r['manski_high'])} | all N | {ASSUMPTIONS['worst case']} |",
                f"| worst-case bounds | | {_rng(r['checkable_manski_low'], r['checkable_manski_high'])} | {r['checkable_rows']} checkable | "
                f"{ASSUMPTIONS['worst case']} |",
                f"| monotone bounds | | {_rng(r['monotone_low'], r['monotone_high'])} | all N | {ASSUMPTIONS['monotone']} |",
                f"| sensitivity, Gamma = 2 | {_pct(r['gamma_2'])} | | all N | {ASSUMPTIONS['gamma']} |", "",
                f"The rate of all N falls to 50% at Gamma = {r['gamma_to_half']:.2f}." if np.isfinite(r["gamma_to_half"]) else
                "The rate of all N does not fall to 50% at any Gamma.", ""]
    out += ["## Ladder (directional predicate of ADR-0027, development)", "",
            "| family | tier | claims | scored | fulfilled | rate (95%) | coverage |", "|---|---|---|---|---|---|---|"]
    for _, r in tables["ladder"].iterrows():
        out.append(f"| {r['family']} | {r['tier']} | {r['rows']} | {r['scored']} | {r['fulfilled']} | {_pct(r['rate'])} "
                   f"({_rng(r['low'], r['high'])}) | {_pct(r['coverage'])} |")
    trend = [f"{r['family']}: z = {r['trend_z']:.2f}, p = {r['trend_p']:.2g}" for _, r in summary.iterrows() if pd.notna(r["trend_z"])]
    out += ["", "Trend across tiers (Cochran-Armitage; z > 0: more specific claims come true more often): " + "; ".join(trend) + ".", "",
            "## By issue year", "", "| family | year | N | scored | naive | IPW logistic | worst-case bounds | cannot be verified |",
            "|---|---|---|---|---|---|---|---|"]
    for _, r in tables["by_year"].iterrows():
        out.append(f"| {r['family']} | {r['year']} | {r['rows_N']} | {r['scored_n']} | {_pct(r['naive'])} | {_pct(r['ipw_logistic'])} | "
                   f"{_rng(r['manski_low'], r['manski_high'])} | {_pct(r['unverifiable_share'])} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--labels", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--reps", type=int, default=300, help="company-bootstrap replicates")
    ap.add_argument("--seed", type=int, default=20261129)
    a = ap.parse_args(argv)
    raw = data.load(a.labels)
    pop = data.population(raw)
    if pop.empty:
        print("no population rows (is this a label store with directional columns, schema label_store_v4 or later?)", file=sys.stderr)
        return 1
    summary, tables, diag = summarize(pop, reps=a.reps, seed=a.seed)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    meta = {"label_run": a.labels.parent.name, "labels_sha256": hashlib.sha256(a.labels.read_bytes()).hexdigest(),
            "code_commit": code_commit(), "rows_read": len(raw), "rows_N": len(pop), "outside_reasons": sorted(data.OUTSIDE),
            "unverifiable_reasons": sorted(data.UNVERIFIABLE), "seed": a.seed, "bootstrap_reps": a.reps, "assumptions": ASSUMPTIONS,
            "split": "development (read_split with dir_resolved_at / dir_reason)"}
    summary.to_csv(a.out_dir / "summary.csv", index=False)
    for name, t in tables.items():
        t.to_csv(a.out_dir / f"{name}.csv", index=False)
    (a.out_dir / "diagnostics.json").write_text(json.dumps({"meta": meta, "overlap": diag}, indent=2, default=float) + "\n")
    (a.out_dir / "summary.md").write_text(markdown(summary, tables, meta))
    print((a.out_dir / "summary.md").read_text())
    return 0


if __name__ == "__main__":
    sys.exit(main())
