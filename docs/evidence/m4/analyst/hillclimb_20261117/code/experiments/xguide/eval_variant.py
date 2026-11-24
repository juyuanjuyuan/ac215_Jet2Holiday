"""Evaluate a variant's out-of-fold predictions on the SELECTION folds only (research, development only).

    python eval_variant.py --pred RUNS/outputs/xguide/variants/<name>/pred.parquet --name <name>
Same metrics as bench/eval.py (harness.evaluate, company-clustered bootstrap, 1000 draws); bench/eval.py reads only
RUNS/outputs/<alias>/pred.parquet, so variants under RUNS/outputs/xguide/variants/ need this wrapper. Writes metrics_selection.json next
to the predictions and logs to RUNS/logs/xguide/eval_<name>.log. There is no confirmation option."""
import argparse
import sys
from pathlib import Path

import pandas as pd

RUNS = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RUNS / "bench"))
import harness as H  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args()
    log = H.logger(RUNS / "logs" / "xguide" / f"eval_{a.name}.log", f"eval.xguide.{a.name}")
    T = pd.read_parquet(a.pred)
    if not set(T.fold.unique()) <= set(H.SEL_YEARS):
        raise AssertionError("variant predictions must cover selection folds only")
    models = [c[2:] for c in T.columns if c.startswith("p_") and c != "p_base"]
    M = H.evaluate(T, models, H.SEL_YEARS, a.bootstrap)
    H.save(M, Path(a.pred).parent / "metrics_selection.json")
    log.info(f"xguide variant {a.name} [selection, folds {list(H.SEL_YEARS)}]\n" + H.table(M, models))
    log.info("decomposition at 30 days (brier, rel, res, unc): " + "; ".join(
        f"{m} {v['brier']:.4f} {v['rel']:.4f} {v['res']:.4f} {v['unc']:.4f}" for m, v in M["decomposition_30"].items()))


if __name__ == "__main__":
    main()
