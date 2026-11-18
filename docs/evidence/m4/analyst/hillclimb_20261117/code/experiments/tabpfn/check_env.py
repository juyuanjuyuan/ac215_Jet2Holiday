"""Sanity check: the tabpfn venv reproduces the harness's snapshot-trained 'dynamic' LightGBM (base run) on one selection fold.

    source env.sh && $PY check_env.py --year 2019
Fits dynamic.KindModel pair on all snapshots of the fold's train claims (as bench/harness.run) and compares with outputs/base/pred.parquet
p_dynamic on that fold's evaluation rows (rows of that fold only are read)."""
import argparse
import time

import numpy as np
import pandas as pd

import common as C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--year", type=int, default=2019)
    a = ap.parse_args()
    log = C.logger("check", f"check_env_{time.strftime('%Y%m%d_%H%M%S')}.log")
    if a.year not in C.SEL_YEARS:
        raise SystemExit("selection folds only")
    X = pd.read_parquet(C.CACHE / "claims.parquet")
    D = pd.read_parquet(C.CACHE / "snapshots.parquet")
    D["log_revenue_q"] = D.i.map(X.log_revenue_q)
    f = C.dataset.folds(X, years=(a.year,))[a.year]
    te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
    tr, ca = D[D.i.isin(X.index[f["train"]])], D[D.i.isin(X.index[f["calib"]])]
    t = time.time()
    m = C.dynamic.fit_pair(D, X, f["train"], f["calib"], C.Q_NUMS)
    p = C.dynamic.predict_pair(m, te)
    B = pd.read_parquet(C.RUNS / "outputs" / "base" / "pred.parquet", columns=["sid", "fold", "p_dynamic"],
                        filters=[("fold", "==", a.year)])
    b = te[["sid"]].assign(p=p).merge(B, on="sid", how="inner", validate="1:1")
    d = np.abs(b.p - b.p_dynamic)
    log.info(f"fold {a.year}: {len(b)} of {len(te)} rows matched; |p - base p_dynamic| max {d.max():.2e}, mean {d.mean():.2e} "
             f"({time.time() - t:.1f} s; train {tr.i.nunique()} claims / {len(tr)} snapshots)")
    log.info(C.env_info())


if __name__ == "__main__":
    main()
