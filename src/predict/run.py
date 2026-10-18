"""M2-09 numeric outcome baselines on the development set (protocol: docs/experiments/ms2-outcome-baseline.md).

    uv run --project src/predict python -m src.predict.run --resolved <resolved_v0.parquet> --out-dir <dir>

Reads resolver v0 output (held-out rows are never read), builds one row per claim, scores B1-B4 on the evaluation
years and writes baselines_dev.parquet, metrics.json and report.md. Without --resolved it only writes a
stage_status.json (the compose skeleton mode).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

from . import baselines, data, metrics

DISCLAIMER = ("Not investment advice. A guidance miss is not an accusation of bad faith. No person checked the extraction "
              "output (ADR-0010 rejected); extraction errors pass into these numbers unmeasured.")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                              cwd=Path(__file__).resolve().parent).stdout.strip()
    except Exception:
        return None


def score(ev: pd.DataFrame, n_boot: int, seed: int) -> dict:
    out: dict = {}
    cls = {
        "B1_always_fulfilled": lambda d: metrics.classification(d["fulfilled"], d["b1_label"], d["b1_p"]),
        "B2_base_rate": lambda d: metrics.classification(d["fulfilled"], d["b2_label"], d["b2_p"]),
        "B3_guidance_midpoint": lambda d: metrics.classification(d["fulfilled"], d["b3_label"]),
        "B4_prior_surprise": lambda d: metrics.classification(d["fulfilled"], d["b4_label"]),
    }
    out["classification"] = {k: {"point": f(ev), "ci95": metrics.bootstrap(ev, f, n=n_boot, seed=seed)} for k, f in cls.items()}
    num: dict = {}
    for q in data.NUMERIC_QUANTITIES:
        sub = ev[ev["quantity"] == q]
        if sub.empty:
            continue
        for name, col in (("B3_guidance_midpoint", "b3_pred"), ("B4_prior_surprise", "b4_pred")):
            f = (lambda c: (lambda d: metrics.numeric(q, d["realized"], d[c])))(col)
            num[f"{q}|{name}"] = {"point": f(sub), "ci95": metrics.bootstrap(sub, f, n=n_boot, seed=seed)}
        num[f"{q}|B4_fallback_share"] = float(sub["b4_fallback"].mean())
    out["numeric"] = num
    out["by_year"] = {
        str(y): {
            "n": int(len(g)), "fulfilled_share": float(g["fulfilled"].mean()), "b2_p": float(g["b2_p"].iloc[0]),
            "b2_n_train": int(g["b2_n_train"].iloc[0]),
        }
        for y, g in ev.groupby("year")
    }
    out["by_doc_type"] = {k: int(v) for k, v in ev["doc_type"].value_counts().sort_index().items()}
    return out


def fmt(x, pct: bool = False) -> str:
    if x is None:
        return "n/a"
    return f"{100 * x:.1f} %" if pct else f"{x:.3f}"


def report(m: dict) -> str:
    c = m["counts"]
    L = ["# M2-09 numeric outcome baselines on development", "", DISCLAIMER, "",
         f"Input `{m['input']['path']}` sha256 `{m['input']['sha256'][:12]}…`, processed run `{m['input']['processed_run']}`, "
         f"rule `{m['input']['rule_version']}`, code `{(m['code_commit'] or 'unknown')[:7]}`, seed {m['config']['seed']}, "
         f"{m['config']['bootstrap']} company-clustered bootstrap resamples. Protocol: `docs/experiments/ms2-outcome-baseline.md`.", "",
         "## Counts", "",
         f"- rows read (t0 before 2025-01-01): {c['rows_read']}; scored {c['scored_rows']}; purged (resolved on or after 2025-01-01) "
         f"{c['purged_rows']}; conflicting duplicates {c['conflicting_rows']} rows / {c['conflicting_claims']} claims",
         f"- claims (first issue): {c['claims']} {c['claims_by_verdict']}; by quantity {c['claims_by_quantity']}",
         f"- evaluation claims (t0 in {m['config']['eval_years'][0]}-{m['config']['eval_years'][-1]}): {c['evaluation_claims']}",
         "", "## Fulfilled vs not fulfilled", "",
         "| Baseline | n | accuracy | recall not fulfilled | Brier | AUC |", "|---|---|---|---|---|---|"]
    for k, v in m["metrics"]["classification"].items():
        p, ci = v["point"], v["ci95"]
        acc = f"{fmt(p['accuracy'], True)}" + (f" [{fmt(ci['accuracy'][0], True)}, {fmt(ci['accuracy'][1], True)}]" if "accuracy" in ci else "")
        brier = fmt(p.get("brier")) + (f" [{fmt(ci['brier'][0])}, {fmt(ci['brier'][1])}]" if "brier" in ci else "") if "brier" in p else "n/a"
        L.append(f"| {k} | {p['n']} | {acc} | {fmt(p['recall_not_fulfilled'], True)} | {brier} | {fmt(p.get('auc'))} |")
    L += ["", "## Realized value", "", "| Quantity | Baseline | n | mean error | median error |", "|---|---|---|---|---|"]
    for k, v in m["metrics"]["numeric"].items():
        if not isinstance(v, dict):
            continue
        q, name = k.split("|")
        p, ci = v["point"], v["ci95"]
        unit = "ape" if q == "level" else "abs_error_pp"
        pct = q == "level"
        mean = fmt(p[f"mean_{unit}"], pct) + (f" [{fmt(ci[f'mean_{unit}'][0], pct)}, {fmt(ci[f'mean_{unit}'][1], pct)}]" if f"mean_{unit}" in ci else "")
        L.append(f"| {q} ({'abs. % error' if pct else 'abs. error, pp'}) | {name} | {p['n']} | {mean} | {fmt(p[f'median_{unit}'], pct)} |")
    fb = {k.split('|')[0]: v for k, v in m["metrics"]["numeric"].items() if k.endswith("B4_fallback_share")}
    L += ["", f"B4 falls back to the midpoint (fewer than {m['config']['min_history']} earlier resolved claims of the company): "
          + ", ".join(f"{q} {fmt(v, True)}" for q, v in fb.items()), "",
          "The LLM outcome baseline is not scored on development: an LLM is scored only on claims resolved after its release "
          "(AGENTS.md section 5), and no development claim qualifies for the team's current model. It is scored once on the "
          "held-out test in M4-02 with a model released before 2025-01-01.", ""]
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--resolved", type=Path, help="resolved_v0.parquet from src/resolve; omit for the skeleton status mode")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--seed", type=int, default=20261017)
    ap.add_argument("--bootstrap", type=int, default=2000)
    ap.add_argument("--first-eval-year", type=int, default=data.EVAL_YEARS[0])
    ap.add_argument("--min-history", type=int, default=baselines.MIN_HISTORY)
    a = ap.parse_args(argv)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    if a.resolved is None:
        (a.out_dir / "stage_status.json").write_text(json.dumps({"stage": "predict", "implemented": False}, indent=1) + "\n")
        print(f"predict: skeleton mode, wrote {a.out_dir / 'stage_status.json'}")
        return 0

    years = tuple(range(a.first_eval_year, data.DEV_END.year))
    rows = data.read_development(a.resolved)
    claims, counts = data.build_claims(rows)
    preds = baselines.all_baselines(claims, years, a.min_history)
    ev_mask = data.evaluation_mask(claims, years)
    full = pd.concat([claims, preds], axis=1)
    ev = full[ev_mask].reset_index(drop=True)
    counts["evaluation_claims"] = int(len(ev))
    counts["evaluation_by_quantity"] = {k: int(v) for k, v in ev["quantity"].value_counts().sort_index().items()}

    m = {
        "stage": "predict", "task": "M2-09 numeric baselines (development)",
        "input": {"path": str(a.resolved), "sha256": sha256(a.resolved),
                  "processed_run": sorted(rows["processed_run"].unique().tolist()),
                  "rule_version": sorted(rows["rule_version"].unique().tolist())},
        "code_commit": git_commit(),
        "config": {"seed": a.seed, "bootstrap": a.bootstrap, "eval_years": list(years), "min_history": a.min_history,
                   "dev_end": data.DEV_END.isoformat(), "claim_key": data.CLAIM_KEY},
        "counts": counts,
        "metrics": score(ev, a.bootstrap, a.seed),
        "disclaimer": DISCLAIMER,
    }
    m["input"]["processed_run"] = ",".join(m["input"]["processed_run"])
    m["input"]["rule_version"] = ",".join(m["input"]["rule_version"])

    keep = ["cik", "accession", "proposition_id", "doc_type", "t0_date", "resolved_at", "year", "target_label", "quantity",
            "op", "guided_low", "guided_high", "tolerance", "midpoint", "realized", "verdict", "fulfilled", "n_mentions",
            "b1_p", "b1_label", "b2_p", "b2_label", "b2_n_train", "b3_pred", "b3_label", "b4_pred", "b4_label",
            "b4_n_history", "b4_fallback"]
    ev[keep].to_parquet(a.out_dir / "baselines_dev.parquet", index=False)
    (a.out_dir / "metrics.json").write_text(json.dumps(m, indent=1, sort_keys=True, default=str) + "\n")
    (a.out_dir / "report.md").write_text(report(m))
    print(f"predict: {counts['claims']} development claims, {counts['evaluation_claims']} evaluated -> {a.out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
