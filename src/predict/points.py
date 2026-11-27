"""ADR-0041: TabPFN v2 fitted per evaluation point, against the analysts' consensus, on development data.

For an evaluation point P (t0, 90, 30, 7 days before the release) and a fold year Y (`dataset.folds`: train = claims resolved before
1 January Y-1, calibration = resolved during Y-1, test = issued in Y), one row per claim: its snapshot P days before its own release
(t0: the issue date), with the features of `dynamic.build`, `consensus.consensus_block` and `price.price_block`, each known by the
snapshot. Full-year claims are predicted by a model whose context is the full-year training claims (full-year features),
single-quarter claims by one whose context is all training claims (single-quarter features), as `dynamic.KindModel` splits them.
Raw TabPFN probabilities (Platt calibration did not help on the selection folds).

Models (hill-climb of 2026-11-17, `docs/experiments/analyst-benchmark.md`):
  tpf_cons      time + consensus features                                   B1: the consensus turned into a probability
  tpfnt_dyn_px  FY_NUMS | Q features without NT_DROP, plus the price block   P1: no analyst data
  tpfnt_both    FY_NUMS | Q features without NT_DROP, plus the consensus     P2: our features and the consensus
  tpfnt_dyn     FY_NUMS | Q features without NT_DROP                        optional: P1 without prices
M4-11.4 candidates (`M411`): FY_NUMS | Q features without NT_DROP plus every subset of the blocks guidance `xg` (`xguide.py`, SEC
filings only), prices `px` (CRSP) and consensus `cons` (I/B/E/S), in that column order; `tpfnt_dyn_px` and `tpfnt_both` are two of them.
B0, ADR-0041's consensus-only model (LightGBM snapshot model, `consensus.fit_models`), is refitted on the same folds.

TabPFN: the public v2 weights (`Prior-Labs/TabPFN-v2-clf`, Prior Labs License 1.1: attribution is required if the weights are ever
shipped), CPU, random_state 0. No account, browser login or token is used. Install with `uv sync --project src/predict --group
research`. I/B/E/S and CRSP are licensed: predictions are written to `--out` on the member's machine and stay local; only aggregates
(`metrics.json`, `run.json`) may be committed.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import consensus, dataset, dynamic, features, predictor, price, xguide
from .models import _text

POINTS = ("t0", "90", "30", "7")
NT_DROP = ["track_n", "n_quarters_history"]     # counts that grow with calendar time: later test years fall outside the context
MODELS = ("tpf_cons", "tpfnt_dyn_px", "tpfnt_both")
BLOCKS = ("xg", "px", "cons")                   # guidance (SEC filings), prices (CRSP, licensed), consensus (I/B/E/S, licensed)
LICENSED = ("px", "cons")
M411 = {"tpfnt_dyn": (), "tpfnt_dyn_xg": ("xg",), "tpfnt_dyn_px": ("px",), "tpfnt_both": ("cons",),
        "tpfnt_dyn_xg_px": ("xg", "px"), "tpfnt_dyn_xg_cons": ("xg", "cons"), "tpfnt_dyn_px_cons": ("px", "cons"),
        "tpfnt_dyn_xg_px_cons": ("xg", "px", "cons")}
ALL_MODELS = tuple(dict.fromkeys(MODELS + tuple(M411)))
NO_ANALYST = tuple(m for m, b in M411.items() if "cons" not in b)
PUBLIC = tuple(m for m, b in M411.items() if not set(b) & set(LICENSED))
REFS = ("consensus", "tpf_cons")                # B0, B1
HEADLINE = {"P1": "tpfnt_dyn_px", "P2": "tpfnt_both"}
GROUPS = ("all", "full_year", "single_quarter", "not_revised")
CONTEXTS = ("split", "pooled")                  # pooled: the re-test of 2026-11-20 (docs/worklog/longtimenos/1120.md)
KIND = "target_is_fy"                           # the claim-kind indicator of the pooled context (1 for full-year claims)
SEED = 0
STABLE = True                                   # TabPFNKind settles context-constant columns (2026-11-18); False reproduces earlier runs
TABPFN_ENV ={"TABPFN_MODEL_VERSION": "v2", "TABPFN_NO_BROWSER": "1", "TABPFN_ALLOW_CPU_LARGE_DATASET": "1",
              "HF_HUB_DISABLE_IMPLICIT_TOKEN": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}


def specs(qn: list[str]) -> dict[str, tuple[list[str], list[str]]]:
    """(full-year features, single-quarter features) of each model. Stops if a no-analyst model holds a consensus feature."""
    fy, q = list(dynamic.FY_NUMS), [c for c in qn if c not in NT_DROP]
    T, C, P = list(dynamic.TIME), list(consensus.CONS), list(price.PX)
    cols = {"xg": list(xguide.XG), "px": P, "cons": C}
    out = {"tpf_cons": (T + C, T + C)}
    for m, b in M411.items():
        extra = [c for k in BLOCKS if k in b for c in cols[k]]
        out[m] = (fy + extra, q + extra)
    for m in NO_ANALYST:
        if set(C) & set(out[m][0] + out[m][1]):
            raise AssertionError(f"{m} must not use analyst data")
    return out


def tabpfn_classifier(cat_idx: list[int], seed: int):
    """TabPFN v2 with its public weights on CPU (no account, browser or token)."""
    for k, v in TABPFN_ENV.items():
        os.environ.setdefault(k, v)
    from tabpfn import TabPFNClassifier
    from tabpfn.constants import ModelVersion
    return TabPFNClassifier.create_default_for_version(ModelVersion.V2, device="cpu", categorical_features_indices=cat_idx,
                                                       random_state=seed, n_estimators="auto", n_preprocessing_jobs=1)


class TabPFNKind:
    """Numeric features as float (NaN kept), then the categoricals ordinal-coded with the training levels (unseen level -> NaN) and
    declared categorical. `factory(cat_idx, seed)` returns the classifier (tests pass a stub).

    `stable` (default `STABLE`, since 2026-11-18): TabPFN's default inference fits its constant-feature mask and feature-group
    scaling over the context and every row of the predict call, so a column without variation in the context could make a row's
    probability depend on the other rows predicted with it. Such columns are settled from the context alone: a column that is all
    missing or one value throughout is dropped, one that is a single value or missing becomes its missing indicator (0/1), and a
    categorical with one level is dropped. `stable=False` reproduces the runs before that date."""

    def __init__(self, nums: list[str], cats: list[str] = dynamic.CATS, seed: int = SEED, factory=None, stable: bool | None = None):
        self.nums0, self.cats0, self.seed, self.factory = list(nums), list(cats), seed, factory or tabpfn_classifier
        self.stable = STABLE if stable is None else stable
        self.nums, self.cats, self.indicators, self.dropped = list(nums), list(cats), [], []

    def _design(self, d: pd.DataFrame) -> np.ndarray:
        X = d[self.nums].astype(float)
        if self.indicators:
            X = X.assign(**{c: X[c].isna().astype(float) for c in self.indicators})
        cols = [X.to_numpy()]
        cols += [_text(d[c]).map(self.levels[c]).astype(float).to_numpy()[:, None] for c in self.cats]
        return np.column_stack(cols)

    def _settle(self, train: pd.DataFrame) -> None:
        self.nums, self.cats, self.indicators, self.dropped = list(self.nums0), list(self.cats0), [], []
        if not self.stable:
            return
        for c in self.nums0:
            v = train[c].astype(float)
            k = v.nunique(dropna=True)
            if k == 0 or (k == 1 and not v.isna().any()):
                self.dropped.append(c)
            elif k == 1:
                self.indicators.append(c)
        self.dropped += [c for c in self.cats0 if _text(train[c]).nunique() <= 1]
        self.nums = [c for c in self.nums0 if c not in self.dropped]
        self.cats = [c for c in self.cats0 if c not in self.dropped]

    def fit(self, train: pd.DataFrame) -> "TabPFNKind":
        self._settle(train)
        self.levels = {c: {v: k for k, v in enumerate(sorted(_text(train[c]).unique()))} for c in self.cats}
        self.clf = self.factory(list(range(len(self.nums), len(self.nums) + len(self.cats))), self.seed)
        self.clf.fit(self._design(train), train.fulfilled.astype(int).to_numpy())
        if list(self.clf.classes_) != [0, 1]:
            raise AssertionError(f"classes {list(self.clf.classes_)}")
        self.n_train = len(train)
        return self

    def predict(self, d: pd.DataFrame) -> np.ndarray:
        return self.clf.predict_proba(self._design(d))[:, 1] if len(d) else np.array([])


def tables(D: pd.DataFrame, X: pd.DataFrame, point: str, year: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(train, calibration, test) rows at `point` for fold `year`: one snapshot per claim. Stops if a label was not public before
    the test year."""
    f = dataset.folds(X, years=(year,))[year]
    S = D[D.point == point]
    if S.i.duplicated().any():
        raise AssertionError(f"more than one snapshot per claim at point {point}")
    tr, ca, te = (S[S.i.isin(X.index[f[k]])] for k in ("train", "calib", "test"))
    if not ((X.loc[tr.i, "resolved_at"] < pd.Timestamp(year - 1, 1, 1)).all()
            and (X.loc[ca.i, "resolved_at"] < pd.Timestamp(year, 1, 1)).all() and (X.loc[te.i, "year"] == year).all()):
        raise AssertionError(f"fold {year}: a label was not public before the test year")
    return tr, ca, te


def pooled_features(nums: tuple[list[str], list[str]]) -> list[str]:
    """The pooled context's features: the union of the single-quarter and full-year lists, then the claim-kind indicator."""
    return list(dict.fromkeys(nums[1] + nums[0])) + [KIND]


def fit_predict(nums: tuple[list[str], list[str]], tr: pd.DataFrame, ca: pd.DataFrame, te: pd.DataFrame, seed: int = SEED,
                factory=None, context: str = "split") -> tuple[np.ndarray, np.ndarray]:
    """(calibration, test) predictions: full-year claims from a model fitted on the full-year training claims, single-quarter
    claims from one fitted on all training claims. Calibration claims are predicted too (input of a stack fitted on them).
    `context="pooled"`: one model fitted on all training claims, with `pooled_features`, predicts both kinds."""
    if context not in CONTEXTS:
        raise ValueError(f"context must be one of {CONTEXTS}, not {context!r}")
    if context == "pooled":
        p = TabPFNKind(pooled_features(nums), seed=seed, factory=factory).fit(tr).predict(pd.concat([ca, te]))
        return p[:len(ca)], p[len(ca):]
    fy_ca, fy_te = ca.target_is_fy.astype(bool).to_numpy(), te.target_is_fy.astype(bool).to_numpy()
    pc, pt = np.full(len(ca), np.nan), np.full(len(te), np.nan)
    for kind, cols in (("fy", nums[0]), ("q", nums[1])):
        trk = tr[tr.target_is_fy.astype(bool)] if kind == "fy" else tr
        m = TabPFNKind(cols, seed=seed, factory=factory).fit(trk)
        mc, mt = (fy_ca, fy_te) if kind == "fy" else (~fy_ca, ~fy_te)
        p = m.predict(pd.concat([ca[mc], te[mt]]))
        pc[mc], pt[mt] = p[:mc.sum()], p[mc.sum():]
    return pc, pt


def run(D: pd.DataFrame, X: pd.DataFrame, qn: list[str], years=dataset.FOLD_YEARS, points=POINTS, models=MODELS, seed: int = SEED,
        factory=None, b0: bool = True, log=print, context: str = "split") -> pd.DataFrame:
    """Out-of-fold P(fulfilled) at the evaluation points of every claim issued in a fold year: B0 (`p_consensus`) and the TabPFN
    models (contexts as `fit_predict`), with the fold's base rate by kind."""
    sp, parts = specs(qn), []
    for y, f in dataset.folds(X, years=tuple(years)).items():
        t = time.time()
        te_all = D[D.i.isin(X.index[f["test"]]) & D.point.isin(points)]
        if te_all.empty:
            continue
        T = te_all[["i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "fulfilled", "g_n_update", "c_rel"]].copy()
        if b0:
            m = consensus.fit_models(D, X, f["train"], f["calib"], *consensus.model_features("consensus", qn))
            T["p_consensus"] = dynamic.predict_pair(m, te_all)
        for pt in points:
            tr, ca, te = tables(D, X, pt, y)
            for name in models:
                T.loc[te.index, f"p_{name}"] = fit_predict(sp[name], tr, ca, te, seed, factory, context)[1]
        known = X[f["train"] | f["calib"]]
        rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
        T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float)
        T["fold"] = y
        if T.filter(like="p_").isna().any().any():
            raise AssertionError(f"fold {y}: missing predictions")
        parts.append(T)
        log(f"fold {y}: {len(T)} evaluation snapshots, {len(models)} TabPFN models, {time.time() - t:.0f} s")
    return pd.concat(parts, ignore_index=True)


def decomposition(p: np.ndarray, y: np.ndarray, bins: int = 10) -> dict:
    """Murphy decomposition with equal-width bins: Brier = REL - RES + UNC (+ the within-bin term)."""
    k = np.clip((p * bins).astype(int), 0, bins - 1)
    yb, n = y.mean(), len(y)
    rel = sum(((p[k == b].mean() - y[k == b].mean()) ** 2) * (k == b).sum() for b in range(bins) if (k == b).any()) / n
    res = sum(((y[k == b].mean() - yb) ** 2) * (k == b).sum() for b in range(bins) if (k == b).any()) / n
    return {"brier": float(np.mean((p - y) ** 2)), "rel": float(rel), "res": float(res), "unc": float(yb * (1 - yb))}


def metrics(T: pd.DataFrame, n_boot: int = 1000, seed: int = predictor.models.SEED) -> dict:
    """Claims with a consensus at each point: Brier of every model and the base rate, and the difference of each against B0 and B1
    (company-clustered 95% intervals); the headline (30 days: P1 and P2 against B0 and B1); the 30-day decomposition and Brier by
    fold year."""
    models = [c[2:] for c in T.columns if c.startswith("p_") and c != "p_base"]
    refs = [r for r in REFS if r in models]
    out: dict = {"models": models, "refs": refs}
    for g in GROUPS:
        G = consensus._group(T, g)
        out[g] = {}
        for pt in POINTS:
            s = G[(G.point == pt) & G.c_rel.notna()]
            if len(s) < 30:
                continue
            y, cik = s.fulfilled.astype(int).to_numpy(), s.cik.to_numpy()
            br = {m: (s[f"p_{m}"].to_numpy() - y) ** 2 for m in models + ["base"]}
            r = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()), "brier": {m: float(v.mean()) for m, v in br.items()}}
            for ref in refs:
                r[f"d_vs_{ref}"] = {m: dynamic.cluster_ci(br[m] - br[ref], cik, n_boot, seed) for m in models + ["base"] if m != ref}
            out[g][pt] = r
    h = out["all"].get("30")
    if h and refs:
        out["headline"] = {"point": "30", "claims": "all with a consensus", "n_claims": h["n_claims"],
                           **{f"{k} {m} - {ref}": h[f"d_vs_{ref}"][m] for k, m in HEADLINE.items() if m in models for ref in refs}}
        out["headline"]["beats"] = {k: v[2] < 0 for k, v in out["headline"].items() if isinstance(v, list)}
    s30 = T[(T.point == "30") & T.c_rel.notna()]
    if len(s30):
        out["decomposition_30"] = {m: decomposition(s30[f"p_{m}"].to_numpy(), s30.fulfilled.astype(int).to_numpy()) for m in models}
        out["by_year_30"] = {int(y): {m: float(((g[f"p_{m}"] - g.fulfilled) ** 2).mean()) for m in models} for y, g in s30.groupby("fold")}
    return out


def development_tables(labels: str, processed_dir: str, records: list[str], ibes_dir: str | None, crsp_dir: str | None = price.CRSP_DIR,
                       xg: bool = False, xguide_verify: int = 200, withdrawn: str = "drop", consensus_lag_days: int = 0) -> dict:
    """Development revenue claims (`X`) and their snapshots (`D`, `dynamic.build`) with the consensus block (unless `ibes_dir` is
    None), the price block (unless `crsp_dir` is None) and the guidance block (`xg`). Stops if a consensus or guidance value is dated
    after its snapshot. `withdrawn`: `drop` (the runs before 2026-11-21) or `not_fulfilled` (protocol section 2): withdrawn claims kept
    as not fulfilled, with snapshots only before their withdrawal; one without a release date is left out (`n_withdrawn_without_release`)."""
    if withdrawn not in ("drop", "not_fulfilled"):
        raise ValueError(f"group B takes withdrawn drop or not_fulfilled, not {withdrawn!r}")
    recs_paths = sorted(p for g in records for p in glob.glob(g))
    P = Path(processed_dir)
    dev, _, drecs, drows = dataset.development_claims(labels, recs_paths, withdrawn)
    dev = dev[dev.metric_family == dynamic.METRIC_FAMILY]
    Xd = features.build(dev.reset_index(drop=True), drecs, str(P), None)
    dataset.assert_point_in_time(Xd, predictor.known_cols(Xd))
    filings = pd.read_parquet(P / "filings.parquet", columns=["cik", "source_type", "fiscal_year", "fiscal_quarter", "period_basis", "t0_date"])
    dim = pd.read_parquet(P / "dim_company.parquet")
    Q = dynamic.quarters(pd.read_parquet(P / "fin_periods.parquet"))
    qn = dynamic.q_nums("base")
    cal = dynamic.calendar(Xd, dim, dynamic.release_dates(filings))
    Xd, cal, n_no_release = dynamic.drop_without_release(Xd, cal)
    D = dynamic.build(Xd, drows, cal, Q, dict(zip(dim.cik, dim.sic2)), qn)
    parts, R, summ = [D], None, None
    if ibes_dir is not None:
        summ, links = consensus.load_ibes(ibes_dir)
        C = consensus.consensus_block(D, Xd, cal, summ, links, lag_days=consensus_lag_days)
        if (C.c_known.notna() & (C.c_known > D.tau)).any():
            raise AssertionError("a consensus dated after its snapshot")
        parts.append(C.drop(columns="c_known"))
    if crsp_dir is not None:
        R = price.load_returns(crsp_dir)
        parts.append(price.price_block(D, Xd, R).drop(columns="px_known"))
    D = pd.concat(parts, axis=1)
    if xg:
        G = xguide.block(D, Xd, cal, drows, Q, dim, n_verify=xguide_verify)
        D = pd.concat([D, G.drop(columns="xguide_known")], axis=1)
    return {"X": Xd, "D": D, "qn": qn, "summ": summ, "R": R, "records": recs_paths, "P": P, "withdrawn": withdrawn,
            "n_withdrawn_without_release": n_no_release}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="src.predict.points")
    ap.add_argument("--labels", required=True)
    ap.add_argument("--processed-dir", required=True)
    ap.add_argument("--records", nargs="+", required=True)
    ap.add_argument("--ibes-dir", default="ingest_outputs/ibes_local", help="local I/B/E/S (licensed; never committed)")
    ap.add_argument("--crsp-dir", default=price.CRSP_DIR, help="local CRSP daily files (licensed; never committed)")
    ap.add_argument("--years", nargs="+", type=int, default=list(dataset.FOLD_YEARS))
    ap.add_argument("--models", nargs="+", choices=ALL_MODELS, default=list(MODELS))
    ap.add_argument("--threads", type=int, default=4, help="torch threads")
    ap.add_argument("--seed", type=int, default=SEED, help="TabPFN random_state")
    ap.add_argument("--xguide-verify", type=int, default=200, help="snapshots recomputed from data truncated at tau")
    ap.add_argument("--keep-constant-columns", action="store_true", help="TabPFN as before 2026-11-18 (TabPFNKind stable=False)")
    ap.add_argument("--context", choices=CONTEXTS, default="split",
                    help="split: a full-year and a single-quarter context (the specified B2); pooled: one context, kind indicator")
    ap.add_argument("--out", required=True, help="a local directory under ingest_outputs/ (rows built from licensed data stay local)")
    ap.add_argument("--bootstrap", type=int, default=1000)
    ap.add_argument("--consensus-lag-days", type=int, default=0,
                    help="M4-11.6 staleness test: use only consensus statistics dated at least this many days before each snapshot")
    ap.add_argument("--withdrawn", choices=("drop", "not_fulfilled"), default="drop",
                    help="drop (the runs before 2026-11-21): withdrawn claims left out; not_fulfilled (protocol section 2, ADR-0035): "
                         "kept as not fulfilled and scored at a point only while still open")
    a = ap.parse_args(argv)
    t_start, out = time.time(), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log_before, git0 = predictor.heldout_log_lines(), predictor.git_state()
    global STABLE
    STABLE = not a.keep_constant_columns
    import torch
    torch.set_num_threads(a.threads)
    use_xg = any("xg" in M411.get(m, ()) for m in a.models)
    tb = development_tables(a.labels, a.processed_dir, a.records, a.ibes_dir, a.crsp_dir, xg=use_xg, xguide_verify=a.xguide_verify,
                            withdrawn=a.withdrawn, consensus_lag_days=a.consensus_lag_days)
    D, Xd, qn, summ, R, recs_paths, P = (tb[k] for k in ("D", "X", "qn", "summ", "R", "records", "P"))
    print(f"snapshots {len(D)}, with a consensus {D.c_rel.notna().mean():.3f}, with prices {D.px_car_t0.notna().mean():.3f} "
          f"({time.time() - t_start:.0f} s)", flush=True)

    T = run(D, Xd, qn, years=a.years, models=a.models, seed=a.seed, log=lambda m: print(m, flush=True), context=a.context)
    T.to_parquet(out / "points_predictions.parquet")           # rows built from licensed data: local only, never committed
    M = metrics(T, a.bootstrap)
    (out / "metrics.json").write_text(json.dumps(M, indent=2))
    print(json.dumps(M.get("headline"), indent=1), flush=True)
    import importlib.metadata as md
    run_info = {"stage": "ADR-0041 per-point TabPFN against the consensus (research, development only)",
                "config": {"context": a.context, "consensus_lag_days": a.consensus_lag_days, "price_dir": a.crsp_dir,
                           "models": {m: ({"pooled": pooled_features(specs(qn)[m])} if a.context == "pooled"
                                          else dict(zip(("fy", "q"), specs(qn)[m]))) for m in a.models}, "b0": dict(zip(("fy", "q"),
                           consensus.model_features("consensus", qn))), "points": list(POINTS), "years": a.years, "seed": a.seed, "stable": STABLE,
                           "xguide_verify": a.xguide_verify if use_xg else None,
                           "lgbm_seeds": list(dynamic.SEEDS), "bootstrap": a.bootstrap, "withdrawn": a.withdrawn,
                           "tabpfn": {"version": md.version("tabpfn"), "torch": md.version("torch"), "weights": "v2",
                                      "threads": a.threads, "env": {k: os.environ.get(k) for k in TABPFN_ENV}}},
                "inputs": {"labels": a.labels, "processed_dir": a.processed_dir, "records": a.records, "ibes_dir": a.ibes_dir,
                           "crsp_dir": a.crsp_dir},
                "inputs_sha256": {"labels": predictor.sha256(a.labels), "ibes_summary": predictor.sha256(Path(a.ibes_dir) / consensus.DEV_FILE),
                                  **{f: predictor.sha256(P / f) for f in ("filings.parquet", "fin_periods.parquet", "dim_company.parquet")},
                                  "crsp_links": {str(p): predictor.sha256(p) for p in sorted(Path(a.crsp_dir).glob("_links/*/crsp_links*.csv"))},
                                  "records": {p: predictor.sha256(p) for p in recs_paths}},
                "crsp_last_date": str(R.date.max().date()), "ibes_statpers_max": str(summ.statpers.max().date()), **git0,
                "git_at_end": predictor.git_state(),
                "counts": {"claims": int(Xd.shape[0]), "snapshots": int(len(D)), "rows": int(len(T)),
                           "withdrawn_claims": int(Xd.withdrawn.sum()), "withdrawn_without_release": tb["n_withdrawn_without_release"],
                           "withdrawn_rows_by_point": {pt: int(((T.point == pt) & T.i.map(Xd.withdrawn)).sum()) for pt in POINTS}},
                "heldout_access_log_lines": {"before": log_before, "after": predictor.heldout_log_lines()},
                "seconds": round(time.time() - t_start, 1)}
    if run_info["heldout_access_log_lines"]["after"] != log_before:
        raise AssertionError("the held-out access log changed during the run")
    (out / "run.json").write_text(json.dumps(run_info, indent=2, default=str))
    print(f"done in {run_info['seconds']} s -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
