"""M4-11 for M4-01.6, M4-02 and M4-05: the frozen dynamic probability, B2 (`tpfnt_dyn_xg_px_cons`) or B2p (`tpfnt_dyn_xg`) of the
M4-01 protocol, fitted once from development claims and applied to snapshots of any claim.

Context (the claims TabPFN conditions on): the rule of the development folds (`dataset.folds`) applied to the issue year Y of the
claim being predicted, with development labels only. A claim issued in Y is predicted from the claims resolved before 1 January
Y-1; Y-1 is the calibration year, which B2 does not use (no calibration). Issue year 2025: the development claims resolved before
2024-01-01. Issue year 2026 or later: every development claim (all resolved before 2025-01-01, the held-out start). For each context
year and evaluation point, full-year claims use the full-year context claims and the full-year features; single-quarter claims use
all context claims and the single-quarter features (`points.fit_predict`). On a development year this gives the predictions of
`points.run`; `check` verifies that against the M4-11.4 runs.

Bundle (`fit --out`): `bundle.json` (model, feature lists, context years, points, seed, counts, versions, code commit, input hashes)
and `context.parquet` (the context snapshots: the model's features, the categoricals, the claim kind and the label). Loading refits
TabPFN on the saved context; TabPFN learns in context, so nothing else is stored. B2's context holds features computed from I/B/E/S
and CRSP, so it stays on the member's machine (`ingest_outputs/`), like every row built from licensed data; B2p's holds features
from SEC filings only.

Predicting needs each snapshot's evaluation point (t0, 90, 30 or 7 days before the release). Which point a served date maps to is
the serving rule of M4-11.5, not this file. Development data only here: the held-out run calls `Frozen.load(...).predict` from the
M4-02 entry point.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import consensus, dataset, dynamic, points, predictor, price

SERVED = {"B2": "tpfnt_dyn_xg_px_cons", "B2p": "tpfnt_dyn_xg"}
SEED = 20261104               # TabPFN random_state of B2 and B2p in the M4-01 protocol (group B specification)
YEARS = (2025, 2026)          # issue years with their own context; later issue years use the last one
KEEP = ["proposition_id", "i", "cik", "year", "tau", "point", "target_is_fy", "fulfilled"]


class Frozen:
    """B2 or B2p with its contexts. `factory(cat_idx, seed)` returns the classifier (tests pass a stub)."""

    def __init__(self, model: str, qn: list[str], years=YEARS, pts=points.POINTS, seed: int = SEED, factory=None,
                 stable: bool | None = None):
        model = SERVED.get(model, model)
        self.stable = points.STABLE if stable is None else stable
        if model not in points.M411:
            raise ValueError(f"{model} is not an M4-11.4 candidate")
        self.model, self.qn, self.years, self.points = model, list(qn), tuple(sorted(int(y) for y in years)), tuple(pts)
        self.seed, self.factory = seed, factory
        self.nums = points.specs(self.qn)[model]

    @property
    def columns(self) -> list[str]:
        return list(dict.fromkeys(self.nums[0] + self.nums[1] + list(dynamic.CATS)))

    def fit(self, D: pd.DataFrame, X: pd.DataFrame) -> "Frozen":
        """Contexts from development claims only: X the claims (index = D.i), D their snapshots with the model's features."""
        if not (pd.to_datetime(X.t0_date) < pd.Timestamp(dataset.data.DEV_END)).all():
            raise AssertionError("a claim issued from the held-out start reached the context")
        parts = []
        for y in self.years:
            ids = X.index[dataset.folds(X, years=(y,))[y]["train"]]
            for pt in self.points:
                S = D[(D.point == pt) & D.i.isin(ids)]                 # D's order, as `points.tables` keeps it
                if S.i.duplicated().any():
                    raise AssertionError(f"more than one snapshot per claim at point {pt}")
                if not (X.loc[S.i, "resolved_at"] < pd.Timestamp(y - 1, 1, 1)).all():
                    raise AssertionError(f"context {y}: a label was not public before the calibration year")
                parts.append(S[KEEP + self.columns].assign(context_year=y))
        self.context = pd.concat(parts, ignore_index=True)
        return self._fit_models()

    def _fit_models(self) -> "Frozen":
        self.models = {}
        for (y, pt), c in self.context.groupby(["context_year", "point"], sort=True):
            for kind, cols in (("fy", self.nums[0]), ("q", self.nums[1])):
                ck = c[c.target_is_fy.astype(bool)] if kind == "fy" else c
                self.models[(int(y), str(pt), kind)] = points.TabPFNKind(cols, seed=self.seed, factory=self.factory,
                                                                         stable=self.stable).fit(ck)
        return self

    def context_year(self, issue_year) -> np.ndarray:
        y = np.minimum(np.asarray(issue_year, dtype=int), self.years[-1])
        bad = sorted(set(y[~np.isin(y, self.years)].tolist()))
        if bad:
            raise ValueError(f"no context for issue years {bad}; the bundle has {list(self.years)}")
        return y

    def predict(self, S: pd.DataFrame) -> np.ndarray:
        """P(fulfilled) of snapshots S: columns `year` (the claim's issue year), `point`, `target_is_fy` and the model's features."""
        y, fy, pt = self.context_year(S.year.to_numpy()), S.target_is_fy.astype(bool).to_numpy(), S.point.astype(str).to_numpy()
        out = np.full(len(S), np.nan)
        for key in sorted(set(zip(y.tolist(), pt.tolist(), fy.tolist()))):
            m = (y == key[0]) & (pt == key[1]) & (fy == key[2])
            model = self.models.get((key[0], key[1], "fy" if key[2] else "q"))
            if model is None:
                raise ValueError(f"no context for point {key[1]!r}")
            out[m] = model.predict(S[m])
        return out

    def counts(self) -> dict[str, int]:
        return {f"{y}/{pt}/{k}": int(m.n_train) for (y, pt, k), m in sorted(self.models.items())}

    def save(self, out: str | Path, info: dict | None = None) -> dict:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        self.context.to_parquet(out / "context.parquet", index=False)
        meta = {"model": self.model, "qn": self.qn, "years": list(self.years), "points": list(self.points), "seed": self.seed,
                "stable": self.stable,
                "features": {"fy": self.nums[0], "q": self.nums[1]}, "cats": list(dynamic.CATS), "context_rows": self.counts(),
                "context_sha256": predictor.sha256(out / "context.parquet"), **(info or {})}
        (out / "bundle.json").write_text(json.dumps(meta, indent=2, default=str))
        return meta

    @classmethod
    def load(cls, path: str | Path, factory=None) -> "Frozen":
        p = Path(path)
        meta = json.loads((p / "bundle.json").read_text())
        if predictor.sha256(p / "context.parquet") != meta["context_sha256"]:
            raise AssertionError("context.parquet changed after the bundle was saved")
        f = cls(meta["model"], meta["qn"], meta["years"], meta["points"], meta["seed"], factory, stable=meta.get("stable", False))
        if [f.nums[0], f.nums[1]] != [meta["features"]["fy"], meta["features"]["q"]] or list(dynamic.CATS) != meta["cats"]:
            raise AssertionError("the bundle's feature lists differ from this code's")
        f.context = pd.read_parquet(p / "context.parquet")
        return f._fit_models()


class FrozenConsensus:
    """ADR-0041's consensus-only model, B0 of `points.run` (`consensus.fit_models` with the `consensus` features: time and the
    consensus block; LightGBM, seeds 1-3, full-year beta and single-quarter Platt calibration), frozen for M4-02's analyst benchmark.
    One fold: issue year 2025's (trained on the development claims resolved before 2024-01-01, calibrated on those resolved in 2024),
    applied to every held-out claim, because a later fold would have no calibration year inside the development data. The model files
    are fitted on I/B/E/S features, so the bundle stays on the member's machine, like B2's."""

    MODEL = "consensus"
    YEAR = 2025

    def __init__(self, qn: list[str], year: int = YEAR, seeds=dynamic.SEEDS):
        self.qn, self.year, self.seeds = list(qn), int(year), tuple(int(s) for s in seeds)
        self.nums = consensus.model_features(self.MODEL, self.qn)

    def fit(self, D: pd.DataFrame, X: pd.DataFrame) -> "FrozenConsensus":
        """Fitted from development claims only (X the claims, index = D.i; D their snapshots with the consensus block)."""
        if not (pd.to_datetime(X.t0_date) < pd.Timestamp(dataset.data.DEV_END)).all():
            raise AssertionError("a claim issued from the held-out start reached the consensus-only model")
        f = dataset.folds(X, years=(self.year,))[self.year]
        if not f["train"].any() or not f["calib"].any():
            raise ValueError(f"fold {self.year} has no training or no calibration claims")
        if not (X.loc[f["train"] | f["calib"], "resolved_at"] < pd.Timestamp(self.year, 1, 1)).all():
            raise AssertionError(f"fold {self.year}: a label was not public before the issue year")
        self.models = consensus.fit_models(D, X, f["train"], f["calib"], *self.nums, seeds=self.seeds)
        return self

    def predict(self, S: pd.DataFrame) -> np.ndarray:
        """P(fulfilled) of snapshots S (columns `target_is_fy`, the time and consensus features, the categoricals)."""
        return dynamic.predict_pair(self.models, S)

    def counts(self) -> dict:
        return {k: {"train_claims": m.n_train, "calib_claims": m.n_calib} for k, m in sorted(self.models.items())}

    def save(self, out: str | Path, info: dict | None = None) -> dict:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        kinds = {k: m.save(out / k) for k, m in sorted(self.models.items())}
        files = sorted(f"{k}/{f}" for k, m in kinds.items() for f in m["boosters"])
        meta = {**(info or {}), "model": self.MODEL, "qn": self.qn, "year": self.year, "seeds": list(self.seeds),
                "features": {"fy": self.nums[0], "q": self.nums[1]}, "kinds": kinds,
                "files_sha256": {f: predictor.sha256(out / f) for f in files}, "fit_claims": self.counts()}
        (out / "bundle.json").write_text(json.dumps(meta, indent=2, default=str))
        return meta

    @classmethod
    def load(cls, path: str | Path) -> "FrozenConsensus":
        p = Path(path)
        meta = json.loads((p / "bundle.json").read_text())
        if meta.get("model") != cls.MODEL:
            raise AssertionError(f"{p} is not a consensus-only bundle")
        for f, h in meta["files_sha256"].items():
            if predictor.sha256(p / f) != h:
                raise AssertionError(f"{f} changed after the bundle was saved")
        c = cls(meta["qn"], meta["year"], meta["seeds"])
        if [c.nums[0], c.nums[1]] != [meta["features"]["fy"], meta["features"]["q"]]:
            raise AssertionError("the bundle's feature lists differ from this code's")
        c.models = {k: dynamic.KindModel.load(p / k, m) for k, m in meta["kinds"].items()}
        return c


def check_consensus(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], years, runs: list[str], log=print) -> dict:
    """For each development year: the consensus-only model of that year's fold predicts the year's evaluation snapshots, compared with
    `p_consensus` of the `points.run` predictions in `runs` (B0 there)."""
    R = pd.concat([pd.read_parquet(Path(r) / "points_predictions.parquet") for r in runs], ignore_index=True)
    if "p_consensus" not in R:
        raise ValueError("p_consensus is not in the runs")
    out = {}
    for y in years:
        t = time.time()
        te = D[D.i.isin(X.index[X.year == y]) & D.point.isin(points.POINTS)]
        p = FrozenConsensus(qn, year=y).fit(D, X).predict(te)
        ref = R[R.fold == y].set_index(["i", "point"]).p_consensus.rename("run")
        mine = pd.Series(p, index=pd.MultiIndex.from_arrays([te.i.to_numpy(), te.point.to_numpy()], names=["i", "point"]), name="frozen")
        J = pd.concat([ref, mine], axis=1)
        d = (J.run - J.frozen).abs()
        out[int(y)] = {"rows": int(len(J)), "unmatched": int(J.isna().any(axis=1).sum()), "max_abs_diff": float(d.max()),
                       "rows_with_diff_over_1e-9": int((d > 1e-9).sum())}
        log(f"check {y}: {out[int(y)]} ({time.time() - t:.0f} s)")
    return out


def check(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], model: str, years, runs: list[str], factory=None, log=print,
          seed: int | None = None) -> dict:
    """For each development year: the frozen model with that year's context predicts the year's snapshots, compared with the
    `points.run` predictions in `runs` (directories holding `points_predictions.parquet`), with the runs' seed (their run.json)."""
    model = SERVED.get(model, model)
    if seed is None:
        seeds = {json.loads((Path(r) / "run.json").read_text())["config"]["seed"] for r in runs if (Path(r) / "run.json").exists()}
        if len(seeds) != 1:
            raise ValueError(f"the runs' seeds are {sorted(seeds)}: pass one seed")
        seed = seeds.pop()
    col = f"p_{model}"
    R = pd.concat([pd.read_parquet(Path(r) / "points_predictions.parquet") for r in runs], ignore_index=True)
    if col not in R:
        raise ValueError(f"{col} is not in the runs")
    R = R[R[col].notna()]
    out = {}
    for y in years:
        t = time.time()
        te = D[D.i.isin(X.index[X.year == y]) & D.point.isin(points.POINTS)]
        p = Frozen(model, qn, years=(y,), seed=seed, factory=factory).fit(D, X).predict(te)
        ref = R[R.fold == y].set_index(["i", "point"])[col].rename("run")
        mine = pd.Series(p, index=pd.MultiIndex.from_arrays([te.i.to_numpy(), te.point.to_numpy()], names=["i", "point"]), name="frozen")
        J = pd.concat([ref, mine], axis=1)
        d = (J.run - J.frozen).abs()
        out[int(y)] = {"seed": seed, "rows": int(len(J)), "unmatched": int(J.isna().any(axis=1).sum()), "max_abs_diff": float(d.max()),
                       "rows_with_diff_over_1e-9": int((d > 1e-9).sum())}
        log(f"check {y}: {out[int(y)]} ({time.time() - t:.0f} s)")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.freeze")
    ap.add_argument("command", choices=("fit", "check"))
    ap.add_argument("--model", required=True, help="B2, B2p, an M4-11.4 candidate name, or consensus (ADR-0041's consensus-only model, "
                                                   "FrozenConsensus)")
    ap.add_argument("--labels", required=True)
    ap.add_argument("--processed-dir", required=True)
    ap.add_argument("--records", nargs="+", required=True)
    ap.add_argument("--ibes-dir", default="ingest_outputs/ibes_local", help="local I/B/E/S (licensed; never committed)")
    ap.add_argument("--crsp-dir", default=price.CRSP_DIR, help="local CRSP daily files (licensed; never committed)")
    ap.add_argument("--years", nargs="+", type=int, default=None,
                    help="fit: context years (default 2025 2026; consensus: its one fold year, default 2025); check: development years")
    ap.add_argument("--runs", nargs="*", default=[], help="check: points runs holding points_predictions.parquet")
    ap.add_argument("--threads", type=int, default=4, help="torch threads")
    ap.add_argument("--seed", type=int, default=None, help="fit: TabPFN random_state (default SEED, the protocol's); check: the runs' seed")
    ap.add_argument("--keep-constant-columns", action="store_true", help="TabPFN as before 2026-11-18 (TabPFNKind stable=False)")
    ap.add_argument("--out", required=True, help="a local directory under ingest_outputs/ (contexts built from licensed data stay local)")
    ap.add_argument("--withdrawn", choices=("drop", "not_fulfilled"), default="drop",
                    help="drop (the bundles before 2026-11-21): withdrawn claims left out; not_fulfilled (protocol section 2, ADR-0035): "
                         "in the contexts as not fulfilled while still open")
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before, git0 = predictor.heldout_log_lines(), predictor.git_state()
    for k, v in points.TABPFN_ENV.items():                        # before TabPFN is imported, so run.json records what it ran with
        os.environ.setdefault(k, v)
    points.STABLE = not a.keep_constant_columns
    model = SERVED.get(a.model, a.model)
    blocks = ("cons",) if model == FrozenConsensus.MODEL else points.M411[model]
    if model != FrozenConsensus.MODEL:          # torch only for TabPFN: with LightGBM in one process its OpenMP runtime crashes on macOS
        import torch
        torch.set_num_threads(a.threads)
    tb = points.development_tables(a.labels, a.processed_dir, a.records, a.ibes_dir if "cons" in blocks else None,
                                   a.crsp_dir if "px" in blocks else None, xg="xg" in blocks, withdrawn=a.withdrawn)
    D, X, qn = tb["D"], tb["X"], tb["qn"]
    import importlib.metadata as md
    info = {"stage": f"M4-11 frozen dynamic probability ({a.command}, development only)", "model": model, "stable": points.STABLE,
            "tabpfn": {"version": md.version("tabpfn"), "torch": md.version("torch"), "weights": "v2", "threads": a.threads,
                       "env": {k: os.environ.get(k) for k in points.TABPFN_ENV}},
            "inputs": {"labels": a.labels, "processed_dir": a.processed_dir, "records": a.records, "ibes_dir": a.ibes_dir,
                       "crsp_dir": a.crsp_dir},
            "inputs_sha256": {"labels": predictor.sha256(a.labels), "records": {p: predictor.sha256(p) for p in tb["records"]},
                              **{f: predictor.sha256(tb["P"] / f) for f in ("filings.parquet", "fin_periods.parquet", "dim_company.parquet")},
                              "ibes_summary": predictor.sha256(Path(a.ibes_dir) / consensus.DEV_FILE) if "cons" in blocks else None,
                              "crsp_links": ({str(p): predictor.sha256(p) for p in sorted(Path(a.crsp_dir).glob("_links/*/crsp_links*.csv"))}
                                             if "px" in blocks else None)},
            "crsp_last_date": str(tb["R"].date.max().date()) if tb["R"] is not None else None,
            "ibes_statpers_max": str(tb["summ"].statpers.max().date()) if tb["summ"] is not None else None,
            "withdrawn": a.withdrawn,
            "counts": {"claims": int(len(X)), "snapshots": int(len(D)), "withdrawn_claims": int(X.withdrawn.sum()),
                       "withdrawn_without_release": tb["n_withdrawn_without_release"]}, **git0}
    if model == FrozenConsensus.MODEL:
        info["lightgbm"] = md.version("lightgbm")
    if a.command == "fit" and model == FrozenConsensus.MODEL:
        if a.years and len(a.years) != 1:
            ap.error("the consensus-only model has one fold year")
        f = FrozenConsensus(qn, year=a.years[0] if a.years else FrozenConsensus.YEAR).fit(D, X)
        info["fit_claims"] = f.counts()
        result = {"bundle": str(out)}
        save_info = info
    elif a.command == "fit":
        f = Frozen(model, qn, years=a.years or YEARS, seed=SEED if a.seed is None else a.seed).fit(D, X)
        info["context_rows"] = f.counts()
        result = {"bundle": str(out)}
        save_info = info
    else:
        if not a.years or not a.runs:
            ap.error("check needs --years and --runs")
        log = lambda m: print(m, flush=True)                                     # noqa: E731
        res = (check_consensus(D, X, qn, a.years, a.runs, log=log) if model == FrozenConsensus.MODEL
               else check(D, X, qn, model, a.years, a.runs, log=log, seed=a.seed))
        result = {"check": res, "runs": {r: predictor.sha256(Path(r) / "points_predictions.parquet") for r in a.runs}}
        (out / "check.json").write_text(json.dumps(result, indent=2))
    info.update({"git_at_end": predictor.git_state(), "seconds": round(time.time() - t_start, 1),
                 "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()}})
    if info["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    if a.command == "fit":
        f.save(out, save_info)
    (out / "run.json").write_text(json.dumps({**info, **result}, indent=2, default=str))
    print(f"done in {info['seconds']} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
