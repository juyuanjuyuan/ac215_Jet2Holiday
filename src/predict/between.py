"""M4-11 (2026-11-18), development only: two checks of B2 and B2p before the freeze. Their rules were fixed in
`docs/worklog/longtimenos/1118.md` before any result.

A. Snapshots between the evaluation points. B2 is fitted and evaluated at t0, 90, 30 and 7 days before the release, but the app
   updates the probability weekly. On the development snapshots 180, 60, 14 and 1 days before the release, two serving rules:
     R1 last point reached   180 -> the t0 model, 60 -> 90, 14 -> 30, 1 -> 7
     R2 next point           180 -> 90,           60 -> 30, 14 -> 7,  1 -> 7
   Choice: the lower mean Brier over 180, 60 and 14 days for B2 (a tie keeps R1); the same rule serves B2p.
B. Calibration at t0. Per kind (full-year, single-quarter), fitted on the fold's calibration-year claims (resolved during Y-1,
   outside the context) from their t0 predictions by the fold's model; fewer than 30 calibration claims of a kind -> the pooled fit.
   Candidates: none, Platt (logistic regression on logit p), isotonic (clipped to [0.025, 0.975]). Choice per model: the lowest
   pooled t0 ECE among the candidates whose pooled t0 Brier is not above none's; else none.
Descriptive: the error of the expected release (period end plus the company's median lag over its last four releases of the same
kind known at t0) against the actual release.

Point models as `points.fit_predict` (context: the fold's training claims). Predictions are written to `--out` and stay local
(built from licensed data); `metrics.json` and `run.json` hold aggregates only.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import dataset, dynamic, points, predictor, price

BETWEEN = ("180", "60", "14", "1")
RULES = {"R1": {"180": "t0", "60": "90", "14": "30", "1": "7"}, "R2": {"180": "90", "60": "30", "14": "7", "1": "7"}}
CHOICE_POINTS = ("180", "60", "14")
CALIBRATORS = ("none", "platt", "isotonic")
ISO_RANGE = (0.025, 0.975)
MIN_CALIB = 30
MODELS = ("tpfnt_dyn_xg_px_cons", "tpfnt_dyn_xg")      # B2, B2p
KEY = ["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled"]


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def calibrate(p_cal: np.ndarray, y_cal: np.ndarray, p: np.ndarray, method: str) -> np.ndarray:
    """Probabilities `p` mapped by a calibrator fitted on (`p_cal`, `y_cal`)."""
    if method == "none":
        return np.asarray(p, dtype=float)
    if method == "platt":
        from sklearn.linear_model import LogisticRegression
        lr = LogisticRegression(C=1e6, max_iter=1000).fit(_logit(p_cal)[:, None], y_cal.astype(int))
        return lr.predict_proba(_logit(np.asarray(p))[:, None])[:, 1]
    if method == "isotonic":
        from sklearn.isotonic import IsotonicRegression
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(p_cal, y_cal.astype(float))
        return np.clip(iso.predict(np.asarray(p)), *ISO_RANGE)
    raise ValueError(method)


def calibrate_by_kind(pc: np.ndarray, yc: np.ndarray, fyc: np.ndarray, pt: np.ndarray, fyt: np.ndarray, method: str) -> np.ndarray:
    """Per kind; a kind with fewer than MIN_CALIB calibration claims uses the fit on all calibration claims."""
    out = np.full(len(pt), np.nan)
    for kind in (True, False):
        m_c, m_t = fyc == kind, fyt == kind
        if not m_t.any():
            continue
        src = m_c if m_c.sum() >= MIN_CALIB else np.ones(len(pc), dtype=bool)
        out[m_t] = calibrate(pc[src], yc[src], pt[m_t], method)
    return out


def run_fold(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], year: int, models=MODELS, seed: int = points.SEED, factory=None,
             log=print) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(between rows, t0 rows) of the claims issued in `year`, with every model's predictions under both rules and calibrators."""
    f = dataset.folds(X, years=(year,))[year]
    train, calib, test = (X.index[f[k]] for k in ("train", "calib", "test"))
    known = X[f["train"] | f["calib"]]
    rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
    B = D[D.point.isin(BETWEEN) & D.i.isin(test)]
    C0, T0 = D[(D.point == "t0") & D.i.isin(calib)], D[(D.point == "t0") & D.i.isin(test)]
    outB, outT = B[KEY].copy(), T0[KEY].copy()
    for o in (outB, outT):
        o["b0"], o["base_kind"], o["fold"] = float(known.fulfilled.mean()), o.target_is_fy.astype(bool).map(rate).astype(float), year
    sp = points.specs(qn)
    for name in models:
        t = time.time()
        pred = {}
        for P in points.POINTS:
            tr = D[(D.point == P) & D.i.isin(train)]
            routed = {b for b in BETWEEN if P in (RULES["R1"][b], RULES["R2"][b])}
            rows = B[B.point.isin(routed)]
            ca = C0 if P == "t0" else C0.iloc[0:0]
            te = pd.concat([rows, T0]) if P == "t0" else rows
            if not len(te) and not len(ca):
                continue
            pc, pt = points.fit_predict(sp[name], tr, ca, te, seed, factory)
            pred[P] = pd.Series(pt[:len(rows)], index=rows.index)
            if P == "t0":
                raw = pt[len(rows):]
                yc, fyc = C0.fulfilled.astype(int).to_numpy(), C0.target_is_fy.astype(bool).to_numpy()
                fyt = T0.target_is_fy.astype(bool).to_numpy()
                for c in CALIBRATORS:
                    outT[f"p_{name}_{c}"] = calibrate_by_kind(pc, yc, fyc, raw, fyt, c)
                outT[f"n_calib_{name}"] = len(C0)
        for rule, route in RULES.items():
            outB[f"p_{name}_{rule}"] = [pred[route[b]].at[ix] for ix, b in zip(B.index, B.point)]
        log(f"fold {year} {name}: {len(B)} between rows, {len(T0)} t0 rows, {len(C0)} calibration claims, {time.time() - t:.0f} s")
    return outB, outT


def release_error(X: pd.DataFrame, cal: pd.DataFrame, n_last: int = 4) -> dict:
    """Expected release = period end + the median lag (release - period end) over the company's last `n_last` releases of the same
    kind that were public at the claim's t0 (one per period, from its development claims). Error in days against the actual release."""
    df = cal[["period_end", "release"]].join(X[["cik", "target_is_fy", "t0_date"]])
    df = df.assign(period_end=pd.to_datetime(df.period_end), release=pd.to_datetime(df.release), t0_date=pd.to_datetime(df.t0_date))
    df = df[df.period_end.notna() & df.release.notna()]
    hist = df.drop_duplicates(["cik", "target_is_fy", "period_end"]).sort_values("release")
    err, kinds = [], []
    for (cik, fy), g in df.groupby(["cik", "target_is_fy"]):
        h = hist[(hist.cik == cik) & (hist.target_is_fy == fy)]
        rel, lag = h.release.to_numpy(), (h.release - h.period_end).dt.days.to_numpy()
        for r in g.itertuples():
            ok = rel < np.datetime64(r.t0_date)
            if ok.sum() == 0:
                continue
            est = r.period_end + pd.Timedelta(days=float(np.median(lag[ok][-n_last:])))
            err.append((est - r.release).days)
            kinds.append(bool(fy))
    e, k = np.abs(np.array(err, dtype=float)), np.array(kinds, dtype=bool)

    def summ(m):
        return {"n": int(m.sum()), "median_abs_days": float(np.median(e[m])) if m.any() else None,
                "within_7_days": float((e[m] <= 7).mean()) if m.any() else None,
                "within_14_days": float((e[m] <= 14).mean()) if m.any() else None}
    return {"claims": int(len(df)), "with_history": int(len(e)), "all": summ(np.ones(len(e), dtype=bool)),
            "full_year": summ(k), "single_quarter": summ(~k)}


def metrics(B: pd.DataFrame, T: pd.DataFrame, models=MODELS, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    out: dict = {"between": {}, "t0": {}}
    for b in BETWEEN:
        s = B[B.point == b]
        if s.empty:
            continue
        y, cik = s.fulfilled.astype(int).to_numpy(), s.cik.to_numpy()
        br0 = (s.b0.to_numpy() - y) ** 2
        r = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()), "brier_b0": float(br0.mean()),
             "ece_b0": dynamic.ece(s.b0.to_numpy(), y), "models": {}}
        for name in models:
            br = {}
            for rule in RULES:
                p = s[f"p_{name}_{rule}"].to_numpy()
                br[rule] = (p - y) ** 2
                r["models"][f"{name}/{rule}"] = {"brier": float(br[rule].mean()), "d_vs_b0": dynamic.cluster_ci(br[rule] - br0, cik, n_boot, seed),
                                                 "ece": dynamic.ece(p, y)}
            r["models"][f"{name}/R1-R2"] = dynamic.cluster_ci(br["R1"] - br["R2"], cik, n_boot, seed)
        out["between"][b] = r
    out["mean_choice_points"] = {f"{name}/{rule}": float(np.mean([out["between"][b]["models"][f"{name}/{rule}"]["brier"]
                                                                  for b in CHOICE_POINTS if b in out["between"]]))
                                 for name in models for rule in RULES}
    m = out["mean_choice_points"]
    out["rule"] = "R2" if m[f"{models[0]}/R2"] < m[f"{models[0]}/R1"] else "R1"
    y, cik = T.fulfilled.astype(int).to_numpy(), T.cik.to_numpy()
    br0 = (T.b0.to_numpy() - y) ** 2
    out["t0"] = {"n_claims": int(T.i.nunique()), "brier_b0": float(br0.mean()), "ece_b0": dynamic.ece(T.b0.to_numpy(), y), "models": {}}
    for name in models:
        r = {}
        for c in CALIBRATORS:
            p = T[f"p_{name}_{c}"].to_numpy()
            br = (p - y) ** 2
            r[c] = {"brier": float(br.mean()), "d_vs_b0": dynamic.cluster_ci(br - br0, cik, n_boot, seed), "ece": dynamic.ece(p, y),
                    "by_year": {int(yy): {"brier": float(((g[f"p_{name}_{c}"] - g.fulfilled.astype(int)) ** 2).mean()),
                                          "ece": dynamic.ece(g[f"p_{name}_{c}"].to_numpy(), g.fulfilled.astype(int).to_numpy())}
                                for yy, g in T.groupby("fold")}}
            if c != "none":
                r[c]["d_vs_none"] = dynamic.cluster_ci(br - (T[f"p_{name}_none"].to_numpy() - y) ** 2, cik, n_boot, seed)
        ok = [c for c in CALIBRATORS if r[c]["brier"] <= r["none"]["brier"]]
        r["choice"] = min(ok, key=lambda c: r[c]["ece"]) if ok else "none"
        out["t0"]["models"][name] = r
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.between")
    ap.add_argument("command", choices=("run", "report"))
    ap.add_argument("--labels")
    ap.add_argument("--processed-dir")
    ap.add_argument("--records", nargs="+")
    ap.add_argument("--ibes-dir", default="ingest_outputs/ibes_local", help="local I/B/E/S (licensed; never committed)")
    ap.add_argument("--crsp-dir", default=price.CRSP_DIR, help="local CRSP daily files (licensed; never committed)")
    ap.add_argument("--years", nargs="+", type=int, default=list(dataset.FOLD_YEARS))
    ap.add_argument("--threads", type=int, default=2, help="torch threads")
    ap.add_argument("--runs", nargs="*", default=[], help="report: the run directories to pool")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--keep-constant-columns", action="store_true", help="TabPFN as before 2026-11-18 (TabPFNKind stable=False)")
    ap.add_argument("--out", required=True, help="a local directory under ingest_outputs/ (rows built from licensed data stay local)")
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before, git0 = predictor.heldout_log_lines(), predictor.git_state()
    if a.command == "run":
        import os
        for k, v in points.TABPFN_ENV.items():                    # before TabPFN is imported
            os.environ.setdefault(k, v)
        import torch
        torch.set_num_threads(a.threads)
        points.STABLE = not a.keep_constant_columns
        tb = points.development_tables(a.labels, a.processed_dir, a.records, a.ibes_dir, a.crsp_dir, xg=True)
        D, X, qn, P = tb["D"], tb["X"], tb["qn"], tb["P"]
        filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
        cal = dynamic.calendar(X, pd.read_parquet(P / "dim_company.parquet"), dynamic.release_dates(filings))
        parts = [run_fold(D, X, qn, y, log=lambda m: print(m, flush=True)) for y in a.years]
        pd.concat([p[0] for p in parts], ignore_index=True).to_parquet(out / "between_predictions.parquet")   # local only
        pd.concat([p[1] for p in parts], ignore_index=True).to_parquet(out / "t0_predictions.parquet")        # local only
        info = {"stage": "M4-11 checks A and B (development only)", "years": a.years, "models": list(MODELS), "seed": points.SEED,
                "stable": points.STABLE,
                "threads": a.threads, "release_estimate_error": release_error(X, cal),
                "inputs_sha256": {"labels": predictor.sha256(a.labels), "ibes_summary": predictor.sha256(Path(a.ibes_dir) / "ibes_sal_summary.parquet"),
                                  "records": {p: predictor.sha256(p) for p in tb["records"]}}}
    else:
        B = pd.concat([pd.read_parquet(Path(r) / "between_predictions.parquet") for r in a.runs], ignore_index=True)
        T = pd.concat([pd.read_parquet(Path(r) / "t0_predictions.parquet") for r in a.runs], ignore_index=True)
        if B.duplicated(["i", "point"]).any() or T.duplicated(["i"]).any():
            raise AssertionError("a snapshot appears in more than one run")
        M = metrics(B, T, n_boot=a.bootstrap)
        M["release_estimate_error"] = json.loads((Path(a.runs[0]) / "run.json").read_text())["release_estimate_error"]
        (out / "metrics.json").write_text(json.dumps(M, indent=2))
        info = {"stage": "M4-11 checks A and B: pooled report", "runs": {r: json.loads((Path(r) / "run.json").read_text()).get("years") for r in a.runs},
                "bootstrap": a.bootstrap, "rule": M["rule"], "t0_choice": {m: M["t0"]["models"][m]["choice"] for m in MODELS}}
    info.update({**git0, "git_at_end": predictor.git_state(), "seconds": round(time.time() - t_start, 1),
                 "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()}})
    if info["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(info, indent=2, default=str))
    print(f"done in {info['seconds']} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
