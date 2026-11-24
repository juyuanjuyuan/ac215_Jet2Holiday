"""Evaluate saved out-of-fold predictions (research, development only).

    python eval.py --alias base [--split selection|confirmation]
Selection = folds 2019-2022 (default). Confirmation = folds 2023-2024: read once, at the end. Writes runs/outputs/<alias>/metrics_<split>.json."""
import argparse
from pathlib import Path

import pandas as pd

import harness as H

RUNS = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alias", required=True)
    ap.add_argument("--split", choices=["selection", "confirmation"], default="selection")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--encompass", nargs="*", default=[], help="models to test against the consensus by encompassing logit")
    a = ap.parse_args()
    out = RUNS / "outputs" / a.alias
    log = H.logger(RUNS / "logs" / a.alias / f"eval_{a.split}.log", f"eval.{a.alias}.{a.split}")
    T = pd.read_parquet(out / "pred.parquet")
    models = [c[2:] for c in T.columns if c.startswith("p_") and c != "p_base"]
    years = H.SEL_YEARS if a.split == "selection" else H.CONF_YEARS
    M = H.evaluate(T, models, years, a.bootstrap)
    if a.encompass:
        sub = T[T.fold.isin(years) & T.c_rel.notna()]
        M["encompassing"] = {f"{m}@{pt}": H.encompassing(sub[sub.point == pt], m, "consensus") for m in a.encompass for pt in ("90", "30")}
    H.save(M, out / f"metrics_{a.split}.json")
    log.info(f"{a.alias} [{a.split}, folds {list(years)}]\n" + H.table(M, models))
    log.info("decomposition at 30 days (brier, rel, res, unc): " + "; ".join(
        f"{m} {v['brier']:.4f} {v['rel']:.4f} {v['res']:.4f} {v['unc']:.4f}" for m, v in M["decomposition_30"].items()))
    if a.encompass:
        log.info("encompassing: " + str({k: {w: [round(x, 3) for x in v] for w, v in d.items()} for k, d in M["encompassing"].items()}))


if __name__ == "__main__":
    main()
