"""train.py with (a) a column subset of the extra blocks and (b) extra monotone constraints for the full-year model
(dynamic.MONO is read at fit time). Research, development only.
    python train_mono.py --alias A --years ... --models ... --extra f.parquet --cols c1 c2 --mono c1=1 c2=1"""
import argparse, time
from pathlib import Path
import harness as H
from src.predict import dynamic

RUNS = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--alias", required=True); ap.add_argument("--models", nargs="+", required=True)
ap.add_argument("--extra", nargs="*", default=[]); ap.add_argument("--cols", nargs="*", default=None)
ap.add_argument("--mono", nargs="*", default=[]); ap.add_argument("--years", nargs="*", type=int, default=list(H.SEL_YEARS))
a = ap.parse_args()
for kv in a.mono:
    k, v = kv.split("="); dynamic.MONO[k] = int(v)
log = H.logger(RUNS / "logs" / a.alias / "train.log", f"train.{a.alias}")
t = time.time()
D, X, extra = H.load(H.CACHE, a.extra)
if a.cols is not None:
    assert set(a.cols) <= set(extra), set(a.cols) - set(extra)
    extra = list(a.cols)
log.info(f"extra columns {extra}; monotone additions {a.mono}")
T = H.run(D, X, H.specs(a.models, extra), years=a.years, log=log)
out = RUNS / "outputs" / a.alias; out.mkdir(parents=True, exist_ok=True)
T.to_parquet(out / "pred.parquet")
H.save({"alias": a.alias, "models": a.models, "extra": a.extra, "cols": extra, "mono": a.mono, "rows": len(T),
        "seconds": round(time.time() - t, 1)}, out / "train_meta.json")
log.info(f"wrote {out / 'pred.parquet'} in {time.time() - t:.0f} s")
