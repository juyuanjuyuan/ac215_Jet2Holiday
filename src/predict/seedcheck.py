"""M4-01.2: the seed check of the M4-01 protocol (docs/experiments/ms4-predictor-protocol.md, section 3). The candidate selected by
section 6 and the reference A0 are each run with the model seeds 20261104, 20261105 and 20261106 (`python -m src.predict.predictor
... --seed N`); the selection stands only if the difference keeps its sign under all three seeds, and the spread is reported. The
difference is the one the selection rule decides on (section 6, "better"): the candidate's pooled pinball loss minus A0's, on the same
claims.

    uv run --project src/predict python -m src.predict.seedcheck \\
        --candidate-runs ingest_outputs/predict_m401/m401_A1_s20261104 ingest_outputs/predict_m401/m401_A1_s20261105 \\
                         ingest_outputs/predict_m401/m401_A1_s20261106 \\
        --reference-runs ingest_outputs/predict_m401/m401_A0_s20261104 ingest_outputs/predict_m401/m401_A0_s20261105 \\
                         ingest_outputs/predict_m401/m401_A0_s20261106 \\
        --out ingest_outputs/predict_m401/seedcheck_A1

It reads each run's `run.json` and `rolling.parquet` (the development rows `predictor.py` writes); no label file and no held-out row.
It refuses (exit 2) unless the candidate runs share one candidate id other than A0, the reference runs are A0, each side has each
protocol seed exactly once, and all six runs used the same label file, processed tables, extraction records and withdrawn handling
(as their run.json records them). Per seed, the claims both runs scored in the value metrics (a prediction and a value target) are
paired by `proposition_id`; the company-clustered 95% interval of the difference is `predictor.cluster_ci`'s (seed `models.SEED`,
`--bootstrap` draws, as the selection rule's intervals), and is drawn again with the runs' seed as bootstrap seed.
`identical_predictions_across_seeds` says whether the seed changed any prediction of a side. Config c1 has no bagging and no feature
subsampling, so with fewer rows than LightGBM's bin-construction sample (200,000) its seed changes no prediction (the tests show it on
synthetic data), and the linear and empirical models have no seed: the check can then only show the sign of one difference. Writes
`seed_check.json` and prints one line per seed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import models, predictor

SEEDS = (20261104, 20261105, 20261106)   # protocol section 3: models.SEED and the two reruns
PROTOCOL = "docs/experiments/ms4-predictor-protocol.md, section 3"


class Refused(ValueError):
    """The runs cannot be compared as the protocol requires."""


def load_run(d: str | Path) -> dict:
    d = Path(d)
    if not (d / "run.json").is_file() or not (d / "rolling.parquet").is_file():
        raise Refused(f"{d}: no run.json or rolling.parquet (a run directory of src.predict.predictor is expected)")
    run = json.loads((d / "run.json").read_text())
    if not (run.get("candidate") or {}).get("id"):
        raise Refused(f"{d}/run.json names no candidate id (a predictor run from before M4-01.2, or not a protocol candidate)")
    return {"dir": str(d), "run": run, "rolling": pd.read_parquet(d / "rolling.parquet")}


def _inputs(r: dict) -> tuple:
    i = r["run"]["inputs"]
    return (i.get("labels_sha256"), json.dumps(i.get("processed_sha256"), sort_keys=True),
            json.dumps(sorted((i.get("records_sha256") or {}).values())), (r["run"].get("withdrawn") or {}).get("handling"))


def by_seed(runs: list[dict], side: str) -> dict[int, dict]:
    seeds = sorted(r["run"]["seed"] for r in runs)
    if seeds != sorted(SEEDS):
        raise Refused(f"the {side} runs have the seeds {seeds}; the protocol's are {list(SEEDS)}, each once")
    return {r["run"]["seed"]: r for r in runs}


def check(cand: list[dict], ref: list[dict]) -> tuple[str, dict[int, dict], dict[int, dict]]:
    """(the candidate id, candidate runs by seed, A0 runs by seed); raises Refused."""
    cids = sorted({r["run"]["candidate"]["id"] for r in cand})
    if len(cids) != 1 or cids == ["A0"]:
        raise Refused(f"the candidate runs must share one candidate id other than A0; they have {cids}")
    if {r["run"]["candidate"]["id"] for r in ref} != {"A0"}:
        raise Refused("the reference runs must be A0's")
    if len({_inputs(r) for r in cand + ref}) != 1:
        raise Refused("the runs differ in their label file, processed tables, extraction records or withdrawn handling")
    return cids[0], by_seed(cand, "candidate"), by_seed(ref, "reference")


def per_claim_pinball(R: pd.DataFrame) -> pd.Series:
    """Pinball loss (mean over the 19 levels) of every claim with a prediction and a value target, indexed by proposition_id."""
    q, y = R[predictor.QCOLS].to_numpy(float), R["target"].to_numpy(float)
    ok = ~np.isnan(q).any(axis=1) & ~np.isnan(y)
    return pd.Series(models.pinball(q[ok], y[ok]), index=R.proposition_id.to_numpy()[ok])


def compare(cand: dict, ref: dict, n_boot: int, seed: int) -> dict:
    """The candidate's pinball minus A0's on the claims both runs scored, with its company-clustered 95% interval: drawn with the
    selection rule's bootstrap seed `models.SEED`, and again with the runs' model seed `seed` as bootstrap seed (when the seed changes
    no prediction, the bootstrap is the only part a seed can change)."""
    pa, pb = per_claim_pinball(cand["rolling"]), per_claim_pinball(ref["rolling"])
    common = pa.index.intersection(pb.index)
    cik = cand["rolling"].set_index("proposition_id").cik
    d = pd.DataFrame({"cik": cik.loc[common].to_numpy(), "cand": pa.loc[common].to_numpy(), "ref": pb.loc[common].to_numpy()})
    d["d"] = d.cand - d.ref
    if not len(d):
        raise Refused("the candidate and A0 runs share no scored claim")
    diff = float(d.d.mean())
    return {"claims": int(len(d)), "companies": int(d.cik.nunique()), "only_candidate": int(len(pa) - len(common)),
            "only_reference": int(len(pb) - len(common)), "candidate_pinball": round(float(d.cand.mean()), 6),
            "reference_pinball": round(float(d.ref.mean()), 6), "difference": round(diff, 6),
            "difference [mean, 95% low, high]": predictor.cluster_ci(d, "d", n_boot, models.SEED),
            "difference [mean, 95% low, high], bootstrap seed = this seed": predictor.cluster_ci(d, "d", n_boot, seed),
            "sign": int(np.sign(diff))}


def identical_across_seeds(runs: dict[int, dict]) -> bool:
    """True if the three runs predicted exactly the same quantiles for the same claims (the seed changed nothing)."""
    f = [r["rolling"].set_index("proposition_id").sort_index()[predictor.QCOLS] for r in runs.values()]
    return all(x.index.equals(f[0].index) and np.array_equal(x.to_numpy(float), f[0].to_numpy(float), equal_nan=True) for x in f[1:])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.seedcheck", description="M4-01 seed check (protocol section 3)")
    ap.add_argument("--candidate-runs", nargs=3, required=True, help="the candidate's run directories, one per seed")
    ap.add_argument("--reference-runs", nargs=3, required=True, help="A0's run directories, one per seed")
    ap.add_argument("--out", required=True)
    ap.add_argument("--bootstrap", type=int, default=1000)
    a = ap.parse_args(argv)
    log_before = predictor.heldout_log_lines()
    try:
        cand, ref = [load_run(p) for p in a.candidate_runs], [load_run(p) for p in a.reference_runs]
        cid, cs, rs = check(cand, ref)
        per_seed = {s: compare(cs[s], rs[s], a.bootstrap, s) for s in SEEDS}
    except Refused as e:
        print(f"seedcheck: refused: {e}", file=sys.stderr)
        return 2
    signs = [per_seed[s]["sign"] for s in SEEDS]

    def rng(v: list[float]) -> float:
        return round(max(v) - min(v), 6)

    boot = [per_seed[s]["difference [mean, 95% low, high], bootstrap seed = this seed"] for s in SEEDS]
    spread = {k: rng([per_seed[s][k] for s in SEEDS]) for k in ("difference", "candidate_pinball", "reference_pinball")}
    spread.update({"interval_low, bootstrap seed = run seed": rng([b[1] for b in boot]),
                   "interval_high, bootstrap seed = run seed": rng([b[2] for b in boot])})
    log_after = predictor.heldout_log_lines()
    if log_after != log_before:
        raise AssertionError("the held-out access log changed during the seed check")
    result = {
        "protocol": PROTOCOL, "candidate": cid, "reference": "A0",
        "difference": "pooled pinball loss (mean over the 19 levels) of the candidate minus A0's, on the claims both runs scored",
        "seeds": list(SEEDS), "per_seed": {str(s): per_seed[s] for s in SEEDS}, "signs": signs,
        "sign_kept": bool(signs[0] != 0 and all(x == signs[0] for x in signs)),
        "spread": spread,
        "identical_predictions_across_seeds": {"candidate": identical_across_seeds(cs), "reference": identical_across_seeds(rs)},
        "runs": {"candidate": {str(s): cs[s]["dir"] for s in SEEDS}, "reference": {str(s): rs[s]["dir"] for s in SEEDS}},
        "inputs": {"labels_sha256": cand[0]["run"]["inputs"].get("labels_sha256"),
                   "withdrawn": (cand[0]["run"].get("withdrawn") or {}).get("handling")},
        "run_code_commits": sorted({str(r["run"].get("code_commit")) for r in cand + ref}),
        **predictor.git_state(),
        "bootstrap": {"draws": a.bootstrap, "seed": models.SEED},
        "heldout_access_log_lines": {"before": log_before, "after": log_after}}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "seed_check.json").write_text(json.dumps(result, indent=1) + "\n")
    for s in SEEDS:
        p = per_seed[s]
        lo, hi = p["difference [mean, 95% low, high]"][1:]
        print(f"seed {s}: {cid} pinball {p['candidate_pinball']:.4f} - A0 {p['reference_pinball']:.4f} = {p['difference']:+.4f} "
              f"[{lo:+.4f}, {hi:+.4f}] on {p['claims']} claims")
    print(f"sign kept under all three seeds: {result['sign_kept']}; spread of the difference {result['spread']['difference']:.4f} -> "
          f"{out / 'seed_check.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
