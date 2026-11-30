"""Serving predictions for live claims (M4-11.5, M5-04.6): the frozen dynamic probability, B2p, of every live revenue claim of a label
run, at weekly snapshots up to a serving date.

    uv run --project src/predict --group research --frozen python -m src.predict.serve dynamic \\
        --labels ingest_outputs/labels/<label run>/labels.parquet --processed-dir ingest_outputs/processed_local/<processed run> \\
        --records 'ingest_outputs/extractions_gcs/ext_doc_v1*/shard_*.records.jsonl' \\
        --bundle ingest_outputs/predict_local/<frozen B2p bundle> --as-of YYYY-MM-DD --out ingest_outputs/predict_local/<run id>

Claims and snapshots are dynamic.py's live ones (`dataset.live_claims`, read through `split.read_split`; the held-out split is never
read): weekly from t0 to the serving date, ending the day before an earnings release that is already public (the claim stays open
until its XBRL report). Features: the base dynamic blocks (`dynamic.build`) and the guidance block (`xguide.block`), the blocks the
B2p bundle was fitted on. B2's price and consensus blocks are not built here, so a bundle with them is refused: their inputs for
open claims (I/B/E/S after 2024-12-19, CRSP after 2026-09-30) are not on this machine.

Serving point (rule R2 of `between.py`, chosen on development on 2026-11-18): the t0 model on the issue date; afterwards the model of
the next evaluation point: 90 while the expected release is at least 90 days away, 30 from 89 to 30 days, 7 after. Expected release:
the target period's end plus the company's median lag over its last four earnings releases of the same kind (full year: fourth-quarter
releases; quarter: any) public before the snapshot; without any, the median over every company's releases of that kind public
before it. A claim issued before 2025 is predicted from the 2025 context (claims resolved before 2024-01-01), the earliest the
bundle has.

Writes `predictions_dynamic.parquet` (one row per live claim mention; the fields of src/predict/README.md, "M4-11.5") and `run.json`.

    uv run --project src/predict --frozen python -m src.predict.serve t0 --labels ... --processed-dir ... --records ... \
        --model-run ingest_outputs/predict_m401/<frozen A0 run> --out ingest_outputs/predict_local/<run id>

`t0`: the frozen group A model (A0) on a label run, for the API's serving bundle (`src/api/bundle.py --predictions`): its live
claims from the saved model (`model/`, loaded, not refitted) and its development claims from the rolling folds the frozen run
reported (deterministic: compared row by row with the frozen run's table). The table carries the frozen run's model version and
this label run's id, as `bundle.py` requires.
"""
from __future__ import annotations

import argparse
import glob
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from src.resolve.rule import Target, expected_period_end

from . import consensus, data, dataset, dynamic, features, freeze, models, predictor, price, xguide

N_LAST = 4                     # releases in the company's median lag
SERVED_NAMES = {v: k for k, v in freeze.SERVED.items()} | {"consensus": "consensus", "tpfnt_dyn_xg_px": "B2px"}


# ---- expected release and serving point -----------------------------------------------------------------------------------------
def release_history(rel: dict, dim: pd.DataFrame) -> pd.DataFrame:
    """One row per earnings release (`dynamic.release_dates`): cik, fiscal year and quarter, the period's nominal end
    (`rule.expected_period_end`; the fourth quarter ends with the fiscal year), the release day and the lag in days. Sorted by release."""
    fye = dict(zip(dim.cik, dim.fye_month))
    rows = []
    for (cik, fy, fq), day in rel.items():
        m = fye.get(cik)
        if m is None or pd.isna(m) or not 1 <= int(fq) <= 4:
            continue
        end = pd.Timestamp(expected_period_end(Target(int(fy), "Q", int(fq)), int(m)))
        if pd.Timestamp(day) > end:
            rows.append((cik, int(fy), int(fq), end, pd.Timestamp(day)))
    h = pd.DataFrame(rows, columns=["cik", "fy", "fq", "period_end", "release"])
    h = h.sort_values(["release", "cik", "fy", "fq"], kind="mergesort").reset_index(drop=True)
    h["lag"] = (h.release - h.period_end).dt.days.astype(float)
    return h


class Releases:
    """Lags of the earnings releases public before a date, by company and kind, and pooled over companies."""

    def __init__(self, history: pd.DataFrame, n_last: int = N_LAST):
        self.n_last = n_last
        self.by: dict = {}
        for kind, hk in (("fy", history[history.fq == 4]), ("q", history)):
            self.by[("*", kind)] = (hk.release.to_numpy(dtype="datetime64[ns]"), hk.lag.to_numpy(dtype=float))
            for cik, g in hk.groupby("cik", sort=False):                   # rows stay in release order
                self.by[(cik, kind)] = (g.release.to_numpy(dtype="datetime64[ns]"), g.lag.to_numpy(dtype=float))

    def lag(self, cik, full_year: bool, tau) -> float:
        """The company's median lag over its last `n_last` releases of the kind public before `tau` (released on an earlier day);
        without any, the pooled median; NaN when no release of the kind is public yet."""
        kind = "fy" if full_year else "q"
        t = np.datetime64(pd.Timestamp(tau).normalize(), "ns")
        rel, lag = self.by.get((cik, kind), (np.array([], dtype="datetime64[ns]"), np.array([], dtype=float)))
        k = int(np.searchsorted(rel, t, side="left"))
        if k:
            return float(np.median(lag[max(0, k - self.n_last):k]))
        rel, lag = self.by[("*", kind)]
        k = int(np.searchsorted(rel, t, side="left"))
        return float(np.median(lag[:k])) if k else float("nan")


def serving_point(is_t0: bool, days_to_release: float) -> str | None:
    """Rule R2: t0 on the issue date, then the next evaluation point's model; None without an expected release."""
    if is_t0:
        return "t0"
    if days_to_release is None or not np.isfinite(days_to_release):
        return None
    return "90" if days_to_release >= 90 else "30" if days_to_release >= 30 else "7"


def serve_points(D: pd.DataFrame, cal: pd.DataFrame, rel: Releases) -> pd.DataFrame:
    """D with `expected_release`, `days_to_expected_release` and the serving `point` of every snapshot."""
    lag = np.array([rel.lag(c, fy, t) for c, fy, t in zip(D.cik, D.target_is_fy.astype(bool), D.tau)], dtype=float)
    end = pd.to_datetime(cal.loc[D.i, "period_end"]).to_numpy(dtype="datetime64[ns]")
    exp = pd.Series(end, index=D.index) + pd.to_timedelta(lag, unit="D")
    days = (exp - pd.to_datetime(D.tau)).dt.days.astype(float)
    pts = [serving_point(bool(t0), d) for t0, d in zip(D.is_t0, days)]
    return D.assign(expected_release=exp, days_to_expected_release=days, point=pts)


def horizon_gate(D: pd.DataFrame, max_days: int) -> pd.DataFrame:
    """M4-11.6, the consensus-only model: snapshots at t0 or more than `max_days` before the expected release get a gate reason (the
    model did not beat the base rate there; docs/evidence/m4/analyst_serving/staleness.json). An earlier gate reason is kept."""
    D = D.copy()
    if "gate" not in D:
        D["gate"] = None
    far = (D.point == "t0") | (D.days_to_expected_release > max_days)
    D.loc[far & D.gate.isna(), "gate"] = (f"shown only within {max_days} days of the expected release (further out the analyst-only "
                                          "model did not beat the base rate)")
    return D


# ---- table ----------------------------------------------------------------------------------------------------------------------
def _date(x) -> str | None:
    return None if x is None or pd.isna(x) else pd.Timestamp(x).date().isoformat()


TABLE_COLUMNS = ["first_issue_id", "cik", "kind", "model", "model_version", "released_on", "label_run_id", "status", "reason",
                 "p_fulfilled", "horizon", "as_of", "expected_release", "previous_as_of", "previous_horizon", "previous_p_fulfilled",
                 "changes", "history"]


def table(D: pd.DataFrame, X: pd.DataFrame, M: pd.DataFrame, Q: pd.DataFrame, model: str, model_version: str,
          released: pd.Series | None = None) -> pd.DataFrame:
    """One row per live claim (first issue): the probability at its latest scored snapshot, its horizon and expected release, the
    snapshot before, what became public in between (`dynamic.events`), and the weekly history since t0 (the M4-11.5 fields)."""
    rows = []
    for i, g in D.sort_values("tau").groupby("i"):
        r = X.loc[i]
        base = {"first_issue_id": r.proposition_id, "cik": r.cik,
                "kind": "full_year" if bool(r.target_is_fy) else "single_quarter", "model": model, "model_version": model_version,
                "released_on": _date(released.get(i)) if released is not None else None, "label_run_id": r.label_run_id}
        gp = g[g.point.notna()] if "point" in g else g
        if "gate" in g and len(gp) and isinstance(gp.gate.iloc[-1], str):   # M4-11.6: the latest snapshot's consensus is too old
            rows.append({**base, "status": "not_available", "reason": gp.gate.iloc[-1]})
            continue
        g = g[g.p.notna()]
        if g.empty:
            rows.append({**base, "status": "not_available", "reason": "no expected release (no earnings release of the kind yet)"})
            continue
        last = g.iloc[-1]
        prev = g.iloc[-2] if len(g) >= 2 else None
        start = prev.tau if prev is not None else dynamic._day(r.t0_date) - pd.Timedelta(days=1)
        rows.append({**base, "status": "available", "reason": None, "p_fulfilled": float(last.p), "horizon": str(last.point),
                     "as_of": _date(last.tau), "expected_release": _date(last.expected_release),
                     "previous_as_of": _date(prev.tau) if prev is not None else None,
                     "previous_horizon": str(prev.point) if prev is not None else None,
                     "previous_p_fulfilled": float(prev.p) if prev is not None else None,
                     "changes": json.dumps(dynamic.events(X, M, Q, i, start, last.tau)),
                     "history": json.dumps([{"as_of": _date(t), "horizon": str(pt), "p_fulfilled": round(float(p), 6)}
                                            for t, pt, p in zip(g.tau, g.point, g.p)])})
    # fixed columns: when no claim is available (e.g. every consensus too old) the table still has every column (test run 9)
    T = pd.DataFrame(rows, columns=TABLE_COLUMNS)
    return T.astype({"p_fulfilled": float, "previous_p_fulfilled": float})


# ---- run ------------------------------------------------------------------------------------------------------------------------
def consensus_probabilities(bundle_dir: Path, D: pd.DataFrame) -> np.ndarray:
    """The consensus-only model's P(fulfilled) of the snapshots D, in a child process that never imports torch (LightGBM and torch in
    one process can crash on macOS), as src/eval/dynamic_scorers.py does for the held-out benchmark."""
    import subprocess
    import sys
    import tempfile
    nums = freeze.FrozenConsensus(["_"]).nums
    cols = list(dict.fromkeys(["target_is_fy", *dynamic.CATS, *nums[0], *nums[1]]))
    with tempfile.TemporaryDirectory(prefix="claimledger-consensus-") as tmp:
        fin, fout = Path(tmp) / "snapshots.parquet", Path(tmp) / "p.npy"
        D[cols].reset_index(drop=True).to_parquet(fin, index=False)
        r = subprocess.run([sys.executable, "-m", "src.predict.serve", "_consensus_predict", str(bundle_dir), str(fin), str(fout)],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"consensus child failed ({r.returncode}): {r.stderr.strip()[-600:]}")
        return np.load(fout)


def dynamic_main(a: argparse.Namespace) -> int:
    t_start = time.time()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    bundle_dir = Path(a.bundle)
    meta = json.loads((bundle_dir / "bundle.json").read_text())
    is_cons = meta["model"] == "consensus"                     # M4-11.6: ADR-0041's consensus-only model (LightGBM)
    needs_cons, needs_px = is_cons or "_cons" in meta["model"], "_px" in meta["model"]
    if needs_cons and not a.ibes_dir:
        raise SystemExit(f"STOP: {meta['model']} needs consensus features: pass --ibes-dir")
    if needs_px and not a.price_dir:
        raise SystemExit(f"STOP: {meta['model']} needs price features: pass --price-dir (Compustat or CRSP daily, price.py layout)")
    name = SERVED_NAMES.get(meta["model"], meta["model"])
    model_version = f"m4-11-{name.lower()}:{bundle_dir.name}"
    log_before = predictor.heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))
    P = Path(a.processed_dir)

    dev, dcounts, _, _ = dataset.development_claims(a.labels, recs_paths, "not_fulfilled")
    live, lcounts, lrecs, lrows = dataset.live_claims(a.labels, recs_paths)
    counts: dict = {"development": dcounts, "live": lcounts}
    dev, live = dynamic.revenue_only(dev, counts, "development_claims"), dynamic.revenue_only(live, counts, "live_claims")
    if a.sample:                                                     # smoke tests only: the first N live claims
        keep = sorted(live.proposition_id.unique())[: a.sample]
        live = live[live.proposition_id.isin(keep)]
    Xl = features.build(live.reset_index(drop=True), lrecs, str(P), None, history=dev)
    dataset.assert_point_in_time(Xl, predictor.known_cols(Xl), live=True)

    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(P / "dim_company.parquet")
    Q = dynamic.quarters(pd.read_parquet(P / "fin_periods.parquet"))
    as_of = dynamic._day(a.as_of)
    rel = dynamic.release_dates(filings)
    cal = dynamic.calendar(Xl, dim, rel, live=True)
    D = dynamic.build(Xl, lrows, cal, Q, dict(zip(dim.cik, dim.sic2)), list(meta["qn"]), as_of=as_of)
    G = xguide.block(D, Xl, cal, lrows, Q, dim, n_verify=a.verify)
    D = pd.concat([D, G.drop(columns="xguide_known")], axis=1)
    ibes_info, price_info = None, None
    if needs_cons:
        summ, links = consensus.load_ibes_serving(a.ibes_dir)
        C = consensus.consensus_block(D, Xl, cal, summ, links)
        if (C.c_known.notna() & (C.c_known > D.tau)).any():
            raise AssertionError("a consensus dated after its snapshot")
        D = pd.concat([D, C.drop(columns="c_known")], axis=1)
        last = summ.statpers.max()
        ibes_info = {"latest_statistics": last.date().isoformat(), "max_age_days": a.consensus_max_age_days,
                     "files_sha256": {q.name: predictor.sha256(q) for q in sorted(Path(a.ibes_dir).glob("ibes_*.parquet"))}}
        stale = D.c_age_days.isna() | (D.c_age_days > a.consensus_max_age_days)
        D["gate"] = np.where(D.c_age_days.isna(), "no analyst consensus for this claim's period",
                             f"analyst consensus older than {a.consensus_max_age_days} days (latest I/B/E/S statistics {last.date()})")
        D.loc[~stale, "gate"] = None
    if needs_px:
        R = price.load_returns(a.price_dir)
        D = pd.concat([D, price.price_block(D, Xl, R).drop(columns="px_known")], axis=1)
        price_info = {"last_trading_day": R.date.max().date().isoformat(), "dir": a.price_dir}
    D = serve_points(D, cal, Releases(release_history(rel, dim)))
    if a.max_days_to_release is not None:
        D = horizon_gate(D, a.max_days_to_release)

    ok = D.point.notna().to_numpy()
    if "gate" in D:
        ok = ok & D.gate.isna().to_numpy()             # not `&=`: under pandas copy-on-write to_numpy() can return a read-only view
    if getattr(a, "snapshots_only", False):          # M4-10.3: only each claim's latest scored snapshot is predicted and written
        latest = D[ok].sort_values("tau").groupby("i").tail(1).index
        ok = D.index.isin(latest)
    D["p"] = np.nan
    if is_cons:
        years = [int(meta["year"])]
        if ok.any():
            D.loc[ok, "p"] = consensus_probabilities(bundle_dir, D[ok])
    else:
        import torch
        torch.set_num_threads(a.threads)
        frozen = freeze.Frozen.load(bundle_dir)
        years = list(frozen.years)
        year = np.maximum(D.year.astype(int).to_numpy(), min(years))
        if ok.any():
            D.loc[ok, "p"] = frozen.predict(D[ok].assign(year=year[ok]))
    if getattr(a, "snapshots_out", None):
        if is_cons:
            raise SystemExit("STOP: --snapshots-out is for a B2p bundle (src/explain/drivers.py), not the consensus model")
        last = D[ok].sort_values("tau").groupby("i").tail(1)
        snap = last[["tau", "point", "target_is_fy", "p", *frozen.columns]].assign(
            proposition_id=Xl.loc[last.i, "proposition_id"].to_numpy(), year=np.maximum(last.year.astype(int).to_numpy(), min(years)))
        snap.reset_index(drop=True).to_parquet(a.snapshots_out, index=False)
        if getattr(a, "snapshots_only", False):
            print(f"snapshots only: {len(snap)} latest snapshots -> {a.snapshots_out}")
            return 0
    L = table(D, Xl, dynamic.mention_table(lrows), Q, name, model_version, released=cal.release)
    if len(L):
        L = L.merge(dataset.mentions(lrows, Xl), on="first_issue_id", how="left")
    L.to_parquet(out / "predictions_dynamic.parquet")

    inputs = {"labels": predictor.sha256(a.labels), **{f: predictor.sha256(P / f) for f in
              ("filings.parquet", "fin_periods.parquet", "dim_company.parquet", "filing_context.parquet", "sentences.parquet")},
              "records": {p: predictor.sha256(p) for p in recs_paths},
              "bundle.json": predictor.sha256(bundle_dir / "bundle.json"),
              **({"context.parquet": meta["context_sha256"]} if "context_sha256" in meta else {"model_files": meta.get("files_sha256")})}
    served = D[ok]
    run = {"run_id": out.name, "stage": "serving: M4-11.5 dynamic probability of live claims", "model": name,
           "sample": a.sample, "threads": a.threads,
           "model_version": model_version, "bundle": bundle_dir.name, "as_of": as_of.date().isoformat(),
           "consensus": ibes_info, "prices": price_info, "max_days_to_release": a.max_days_to_release,
           "rule": {"serving": "R2 (between.py, 2026-11-18)", "expected_release": f"median lag of the last {N_LAST} releases of the kind",
                    "step_days": dynamic.STEP_DAYS},
           "label_run_ids": sorted(set(Xl.label_run_id.dropna())), "processed_dir": str(P), "input_sha256": inputs,
           **predictor.git_state(),
           "counts": {**counts, "live_claims": int(len(Xl)), "live_snapshots": int(len(D)), "scored_snapshots": int(ok.sum()),
                      "snapshots_without_expected_release": int((~ok).sum()),
                      "served_points": served.point.value_counts().to_dict(),
                      "claims_issued_before_2025": int((Xl.year.astype(int) < min(years)).sum()),
                      "snapshots_gated": int(D.gate.notna().sum()) if "gate" in D else 0,
                      "live_claims_released": int(cal.release.notna().sum()),
                      "claims_available": int((L.status == "available").sum()) if len(L) else 0,
                      "rows": int(len(L))},
           "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()},
           "seconds": round(time.time() - t_start, 1)}
    if run["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(run, indent=2, default=str))
    print(f"done in {run['seconds']} s -> {out}: {run['counts']['claims_available']} live claims served, {len(L)} rows")
    return 0


# M5-04.9: A0 was frozen on macOS arm64; the weekly run refits its development folds on Linux x86-64, where LightGBM's value
# quantiles differ in the last digits (CI's Linux refit of 2026-11-24: at most 4e-13 relative). Value quantiles must agree within
# VALUE_RTOL; every other column, p_fulfilled included, must be equal.
VALUE_COLS = ("value_q10", "value_q50", "value_q90")
VALUE_RTOL = 1e-9


def development_differences(a: pd.DataFrame, f: pd.DataFrame) -> tuple[list[str], dict]:
    """Columns of the rescored development rows `a` that differ from the frozen run's `f` (same index), and the largest relative
    gap of each value quantile."""
    differ, gaps = [], {}
    for c in (c for c in predictor.PRED_COLUMNS if c not in ("claim_id", "label_run_id")):
        if c in VALUE_COLS:
            x, y = a[c].to_numpy(float), f[c].to_numpy(float)
            both = ~np.isnan(x) & ~np.isnan(y)
            rel = np.abs(x[both] - y[both]) / np.maximum(np.abs(y[both]), 1e-12)
            gaps[c] = float(rel.max()) if rel.size else 0.0
            if (np.isnan(x) != np.isnan(y)).any() or gaps[c] > VALUE_RTOL:
                differ.append(c)
        elif not a[c].equals(f[c]):
            differ.append(c)
    return differ, gaps


def t0_main(a: argparse.Namespace) -> int:
    t_start = time.time()
    out, mdir = Path(a.out), Path(a.model_run)
    out.mkdir(parents=True, exist_ok=True)
    frun = json.loads((mdir / "run.json").read_text())
    cand, seed, withdrawn, model_version = frun["candidate"]["id"], int(frun["seed"]), frun["withdrawn"]["handling"], frun["model_version"]
    if cand not in predictor.FULL_RUN:
        raise SystemExit(f"STOP: {cand} has no saved final model")
    spec = predictor.CANDIDATES[cand]
    nums = features.VARIANTS[spec["features"]]
    if spec["features"] != "base":
        raise SystemExit(f"STOP: serve.py t0 builds the base features only, not {spec['features']}")
    log_before = predictor.heldout_log_lines()
    recs_paths = sorted(p for g in a.records for p in glob.glob(g))
    dev, dcounts, drecs, drows = dataset.development_claims(a.labels, recs_paths, withdrawn)
    live, lcounts, lrecs, lrows = dataset.live_claims(a.labels, recs_paths)
    Xd = features.build(dev, drecs, a.processed_dir, None)
    Xl = features.build(live, lrecs, a.processed_dir, None, history=dev)
    dataset.assert_point_in_time(Xd, predictor.known_cols(Xd))
    dataset.assert_point_in_time(Xl, predictor.known_cols(Xl), live=True)

    R = predictor.rolling(Xd, nums, spec["model"], spec["calibration"], seed)          # the frozen run's development folds
    m = models.QuantileModel.load(mdir / "model")                                        # the frozen final model, not refitted
    cal = models.calibration_from_json(json.loads((mdir / "model" / "calibration.json").read_text()))
    L = predictor.predict_block(m, cal, Xl, spec["calibration"])
    preds = pd.concat([predictor.claim_predictions(Xd, R, "fold_" + R.fold.astype(str), model_version),
                       predictor.claim_predictions(Xl, L, pd.Series("final", index=L.index), model_version)], ignore_index=True)
    scored_dev = drows[drows.verdict.isin(data.SCORED + ((data.WITHDRAWN,) if withdrawn != "drop" else ()))]
    live_ok = lrows[lrows.quantity.isin(data.NUMERIC_QUANTITIES) & lrows.op.notna() & lrows.guided_low.notna() & lrows.guided_high.notna()]
    T = predictor.expand(preds, pd.concat([dataset.mentions(scored_dev, Xd.loc[R.index]), dataset.mentions(live_ok, Xl)], ignore_index=True))
    predictor.check_table(T)
    T.to_parquet(out / "predictions.parquet", index=False)

    F = pd.read_parquet(mdir / "predictions.parquet")                # development rows must equal the frozen run's
    a_dev, f_dev = T[T.split == "development"].set_index("claim_id"), F[F.split == "development"].set_index("claim_id")
    common = a_dev.index.intersection(f_dev.index)
    differ, value_gaps = development_differences(a_dev.loc[common], f_dev.loc[common])
    if differ:
        raise AssertionError(f"development rows differ from the frozen run's in {differ} (value gaps {value_gaps})")
    run = {"run_id": out.name, "stage": "serving: the frozen t0 predictor (group A) on a label run", "candidate": cand,
           "model_version": model_version, "model_run": mdir.name,
           "model_files_sha256": {f.name: predictor.sha256(f) for f in sorted((mdir / "model").iterdir()) if f.is_file()},
           "label_run_ids": sorted(set(T.label_run_id)), "input_sha256": {"labels": predictor.sha256(a.labels),
           "records": {p: predictor.sha256(p) for p in recs_paths}}, **predictor.git_state(),
           "counts": {"development": dcounts, "live": lcounts, "development_claims": int(len(R)), "live_claims": int(len(L)),
                      "rows": int(len(T)), "rows_by_split": T.split.value_counts().to_dict(),
                      "development_rows_compared_with_the_frozen_run": int(len(common)),
                      "development_value_max_relative_gap": value_gaps, "value_rtol": VALUE_RTOL,
                      "development_rows_only_here": int(len(a_dev.index.difference(f_dev.index))),
                      "development_rows_only_in_the_frozen_run": int(len(f_dev.index.difference(a_dev.index)))},
           "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()},
           "seconds": round(time.time() - t_start, 1)}
    if run["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(run, indent=2, default=str))
    print(f"done in {run['seconds']} s -> {out}: {run['counts']['rows_by_split']}; development rows equal to the frozen run's: {len(common)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.serve")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("dynamic", help="the frozen B2p's probability of every live revenue claim, as of a date (M4-11.5)")
    d.add_argument("--labels", required=True)
    d.add_argument("--processed-dir", required=True)
    d.add_argument("--records", nargs="+", required=True)
    d.add_argument("--bundle", required=True, help="a frozen B2p bundle directory (freeze.py fit --out)")
    d.add_argument("--as-of", required=True, help="the serving date, YYYY-MM-DD: only information public by its end is used")
    d.add_argument("--verify", type=int, default=20, help="snapshots whose guidance block is recomputed from truncated data")
    d.add_argument("--threads", type=int, default=4, help="torch threads")
    d.add_argument("--sample", type=int, default=0, help="smoke tests: only the first N live claims (0 = all)")
    d.add_argument("--ibes-dir", default=None, help="M4-11.6: I/B/E/S pulls (ibes_sal_summary*.parquet, ibes_links.parquet), for B2 and the consensus-only model")
    d.add_argument("--price-dir", default=None, help="M4-11.6: daily prices in price.py's layout (Compustat: src/predict/compustat.py), for B2")
    d.add_argument("--consensus-max-age-days", type=int, default=45,
                   help="M4-11.6 freshness gate: a claim whose latest snapshot's consensus is older is not available")
    d.add_argument("--max-days-to-release", type=int, default=None,
                   help="M4-11.6, the consensus-only model: a claim whose latest snapshot is t0 or further from its expected release "
                        "is not available")
    d.add_argument("--out", required=True, help="a local directory under ingest_outputs/")
    d.add_argument("--snapshots-out", default=None,
                   help="M4-10.3: also write each live claim's latest scored snapshot (the model's features, year, point, kind, p) "
                        "to this parquet, for src/explain/drivers.py; a B2p bundle only")
    d.add_argument("--snapshots-only", action="store_true",
                   help="with --snapshots-out: predict only each claim's latest scored snapshot and write no serving table")
    c = sub.add_parser("_consensus_predict", help=argparse.SUPPRESS)        # the child process of consensus_probabilities
    c.add_argument("bundle")
    c.add_argument("snapshots")
    c.add_argument("out")
    s = sub.add_parser("t0", help="the frozen group A model (A0) on a label run, for the API serving bundle")
    s.add_argument("--labels", required=True)
    s.add_argument("--processed-dir", required=True)
    s.add_argument("--records", nargs="+", required=True)
    s.add_argument("--model-run", required=True, help="the frozen run directory (run.json, model/, predictions.parquet)")
    s.add_argument("--out", required=True, help="a local directory under ingest_outputs/")
    a = ap.parse_args(argv)
    if a.cmd == "_consensus_predict":
        np.save(a.out, freeze.FrozenConsensus.load(a.bundle).predict(pd.read_parquet(a.snapshots)))
        return 0
    return dynamic_main(a) if a.cmd == "dynamic" else t0_main(a)


if __name__ == "__main__":
    raise SystemExit(main())
