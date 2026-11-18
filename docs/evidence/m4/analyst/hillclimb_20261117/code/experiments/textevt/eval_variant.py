"""Evaluate a variant's out-of-fold predictions with the shared harness (selection folds 2019-2022 only), keeping files under textevt.

Same code path as bench/eval.py (harness.evaluate, harness.table, harness.encompassing); reads RUNS/outputs/textevt/<variant>/pred.parquet,
writes metrics_selection.json next to it, logs to RUNS/logs/textevt/eval_<variant>.log. Never evaluates the confirmation folds.
    python eval_variant.py --variant compact"""
import argparse
import sys
from pathlib import Path

import pandas as pd

RUNS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUNS / "bench"))
import harness as H  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args()
    out = RUNS / "outputs/textevt" / a.variant
    log = H.logger(RUNS / "logs/textevt" / f"eval_{a.variant}.log", f"eval.textevt.{a.variant}")
    T = pd.read_parquet(out / "pred.parquet")
    T = T[T.fold.isin(H.SEL_YEARS)]
    models = [c[2:] for c in T.columns if c.startswith("p_") and c != "p_base"]
    M = H.evaluate(T, models, H.SEL_YEARS, a.bootstrap)
    sub = T[T.c_rel.notna()]
    M["encompassing"] = {f"{m}@{pt}": H.encompassing(sub[sub.point == pt], m, "consensus")
                         for m in models if m != "consensus" for pt in ("90", "30")}
    H.save(M, out / "metrics_selection.json")
    log.info(f"textevt/{a.variant} [selection, folds {list(H.SEL_YEARS)}]\n" + H.table(M, models))
    log.info("decomposition at 30 days (brier, rel, res, unc): " + "; ".join(
        f"{m} {v['brier']:.4f} {v['rel']:.4f} {v['res']:.4f} {v['unc']:.4f}" for m, v in M["decomposition_30"].items()))
    log.info("by year at 30 days: " + str({y: {m: round(b, 4) for m, b in d.items()} for y, d in M["by_year_30"].items()}))
    log.info("encompassing: " + str({k: {w: [round(x, 3) for x in v] for w, v in d.items()} for k, d in M["encompassing"].items()}))


if __name__ == "__main__":
    main()
