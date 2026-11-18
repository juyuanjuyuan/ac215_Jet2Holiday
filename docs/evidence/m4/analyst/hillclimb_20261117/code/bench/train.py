"""Fit the named models on the rolling folds and save out-of-fold predictions (research, development only).

    python train.py --alias base --models consensus dynamic both [--extra block.parquet ...]
Writes runs/outputs/<alias>/pred.parquet and logs to runs/logs/<alias>/train.log. Predictions cover every fold year; eval.py reads
the selection folds unless told otherwise."""
import argparse
import time
from pathlib import Path

import harness as H

RUNS = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--alias", required=True)
    ap.add_argument("--models", nargs="+", default=["consensus", "dynamic", "both"])
    ap.add_argument("--extra", nargs="*", default=[])
    ap.add_argument("--cache-dir", default=str(H.CACHE))
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--years", nargs="*", type=int, default=list(H.SEL_YEARS + H.CONF_YEARS),
                    help="fold years to fit (subagents: 2019 2020 2021 2022)")
    a = ap.parse_args()
    out = Path(a.output_dir or RUNS / "outputs" / a.alias)
    log = H.logger(RUNS / "logs" / a.alias / "train.log", f"train.{a.alias}")
    t = time.time()
    D, X, extra = H.load(Path(a.cache_dir), a.extra)
    log.info(f"loaded {len(D)} snapshots, {len(X)} claims, extra columns {extra}")
    sp = H.specs(a.models, extra)
    T = H.run(D, X, sp, years=a.years, log=log)
    out.mkdir(parents=True, exist_ok=True)
    T.to_parquet(out / "pred.parquet")
    H.save({"alias": a.alias, "models": {k: {"fy": v[0], "q": v[1]} for k, v in sp.items()}, "extra": a.extra, "extra_cols": extra,
            "rows": len(T), "seconds": round(time.time() - t, 1)}, out / "train_meta.json")
    log.info(f"wrote {out / 'pred.parquet'} ({len(T)} rows) in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
