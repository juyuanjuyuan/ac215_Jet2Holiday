"""Shared harness for the analyst-benchmark experiments (research, development only).

Models are named feature sets fitted with `dynamic.KindModel` (LightGBM set B, seeds 1-3; full-year: fitted on full-year claims,
monotone, beta calibration; single-quarter: fitted on all claims, Platt) on the rolling folds of `dataset.folds`. Extra feature blocks
come as parquet files keyed by `sid`; a column `<x>_known` (optional) is the latest date the block used and must be <= tau.
Selection folds 2019-2022; confirmation folds 2023-2024 (metrics written separately, read once at the end)."""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("<REPO>")
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from src.predict import consensus, dataset, dynamic  # noqa: E402

CACHE = Path(__file__).resolve().parents[1] / "cache"
SEL_YEARS, CONF_YEARS = (2019, 2020, 2021, 2022), (2023, 2024)
KEEP = ["sid", "i", "tau", "point", "proposition_id", "cik", "year", "target_is_fy", "quantity", "fulfilled", "g_n_update",
        "days_to_period_end", "c_rel", "c_disp", "c_numest", "c_age_days", "log_revenue_q"]
BASE_Q = dynamic.q_nums("base")
T0B = [c for c in BASE_Q if c not in dynamic.TIME + dynamic.GUIDE + dynamic.OWN + dynamic.PEER]   # t0 features


def logger(path: Path, name: str) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    lg = logging.getLogger(name)
    if not lg.handlers:
        lg.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        for h in (logging.FileHandler(path), logging.StreamHandler()):
            h.setFormatter(fmt); lg.addHandler(h)
    return lg


def load(cache_dir: Path = CACHE, extras: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """(snapshots, claims, extra feature columns). Stops if an extra block's known date follows its snapshot."""
    X = pd.read_parquet(Path(cache_dir) / "claims.parquet")
    D = pd.read_parquet(Path(cache_dir) / "snapshots.parquet")
    D["log_revenue_q"] = D.i.map(X.log_revenue_q)
    cols: list[str] = []
    for p in extras or []:
        E = pd.read_parquet(p)
        if "sid" not in E or E.sid.duplicated().any():
            raise AssertionError(f"{p}: needs one row per sid")
        E = E.set_index("sid").reindex(D.sid)
        for k in [c for c in E.columns if c.endswith("_known")]:
            kn = pd.to_datetime(E[k]).to_numpy()
            bad = pd.notna(kn) & (kn > D.tau.to_numpy())
            if bad.any():
                raise AssertionError(f"{p}:{k}: {int(bad.sum())} snapshots use information dated after the snapshot")
        new = [c for c in E.columns if not c.endswith("_known") and c not in D.columns]
        D[new] = E[new].to_numpy()
        cols += new
    return D, X, cols


def specs(models: list[str], extra: list[str]) -> dict[str, tuple[list[str], list[str]]]:
    """Feature sets: consensus, dynamic, both, and with the extra block: dyn+x, both+x, cons+x."""
    T, C = dynamic.TIME, consensus.CONS
    base = {"consensus": (T + C, T + C), "dynamic": (dynamic.FY_NUMS, BASE_Q), "both": (dynamic.FY_NUMS + C, BASE_Q + C),
            "dyn+x": (dynamic.FY_NUMS + extra, BASE_Q + extra), "both+x": (dynamic.FY_NUMS + extra + C, BASE_Q + extra + C),
            "cons+x": (T + C + extra, T + C + extra),
            # the extra block in the single-quarter model only (the full-year model is hurt by any extra columns: placebo, T1-3)
            "dynq+x": (dynamic.FY_NUMS, BASE_Q + extra), "bothq+x": (dynamic.FY_NUMS + C, BASE_Q + extra + C),
            # control: the full-year model also gets the t0 features (the single-quarter model already has them)
            "dynfyt0": (dynamic.FY_NUMS + T0B, BASE_Q), "dynfyt0+x": (dynamic.FY_NUMS + T0B + extra, BASE_Q + extra)}
    return {m: base[m] for m in models}


def run(D: pd.DataFrame, X: pd.DataFrame, sp: dict, years=SEL_YEARS + CONF_YEARS, seeds=dynamic.SEEDS, log=None) -> pd.DataFrame:
    """Out-of-fold P(fulfilled) of every model for the evaluation snapshots of the claims issued in each fold year."""
    parts = []
    folds = dataset.folds(X, years=tuple(years))
    for y, f in folds.items():
        t = time.time()
        te = D[D.i.isin(X.index[f["test"]]) & D.point.notna()]
        tr, ca = D[D.i.isin(X.index[f["train"]])], D[D.i.isin(X.index[f["calib"]])]
        T = te[[c for c in KEEP if c in te.columns]].copy()
        for name, (fyn, qn) in sp.items():
            m = {"fy": dynamic.KindModel("fy", fyn).fit(tr, ca, seeds), "q": dynamic.KindModel("q", qn).fit(tr, ca, seeds)}
            T[f"p_{name}"] = dynamic.predict_pair(m, te)
        known = X[f["train"] | f["calib"]]
        rate = known.groupby(known.target_is_fy.astype(bool)).fulfilled.mean()
        T["p_base"] = T.target_is_fy.astype(bool).map(rate).astype(float)
        T["fold"] = y
        parts.append(T)
        if log:
            log.info(f"fold {y}: {len(te)} eval snapshots, {len(sp)} models, {time.time() - t:.0f} s")
    return pd.concat(parts, ignore_index=True)


# ---- evaluation ---------------------------------------------------------------------------------------------------------------
def group(T: pd.DataFrame, name: str) -> pd.DataFrame:
    fy, cur = T.target_is_fy.astype(bool), T.g_n_update == 0
    return {"all": T, "full_year": T[fy], "single_quarter": T[~fy], "not_revised": T[cur]}[name]


def decomposition(p: np.ndarray, y: np.ndarray, bins: int = 10) -> dict:
    """Murphy decomposition with equal-width bins: Brier = REL - RES + UNC (+ the within-bin term)."""
    k = np.clip((p * bins).astype(int), 0, bins - 1)
    yb, n = y.mean(), len(y)
    rel = sum(((p[k == b].mean() - y[k == b].mean()) ** 2) * (k == b).sum() for b in range(bins) if (k == b).any()) / n
    res = sum(((y[k == b].mean() - yb) ** 2) * (k == b).sum() for b in range(bins) if (k == b).any()) / n
    return {"brier": float(np.mean((p - y) ** 2)), "rel": float(rel), "res": float(res), "unc": float(yb * (1 - yb))}


def _logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def encompassing(s: pd.DataFrame, a: str, b: str, n_boot: int = 200, seed: int = 1) -> dict:
    """Logit of the outcome on logit(p_a) and logit(p_b), unpenalised; company-cluster bootstrap 95% intervals. A weight near 0
    means that forecast adds nothing beyond the other."""
    from sklearn.linear_model import LogisticRegression
    Z, y = np.column_stack([_logit(s[f"p_{a}"].to_numpy()), _logit(s[f"p_{b}"].to_numpy())]), s.fulfilled.astype(int).to_numpy()
    fit = lambda idx: LogisticRegression(penalty=None, max_iter=2000).fit(Z[idx], y[idx]).coef_[0]
    est = fit(np.arange(len(y)))
    cik = s.cik.to_numpy(); u = np.unique(cik); rng = np.random.default_rng(seed)
    pos = {c: np.flatnonzero(cik == c) for c in u}
    boots = []
    for _ in range(n_boot):
        idx = np.concatenate([pos[c] for c in rng.choice(u, len(u))])
        if len(np.unique(y[idx])) == 2:
            boots.append(fit(idx))
    lo, hi = np.percentile(np.array(boots), [2.5, 97.5], axis=0)
    return {f"w_{a}": [float(est[0]), float(lo[0]), float(hi[0])], f"w_{b}": [float(est[1]), float(lo[1]), float(hi[1])]}


def compare(s: pd.DataFrame, models: list[str], ref: str, n_boot: int, seed: int) -> dict:
    from sklearn.metrics import roc_auc_score
    y = s.fulfilled.astype(int).to_numpy()
    br = {m: (s[f"p_{m}"].to_numpy() - y) ** 2 for m in models + ["base"]}
    two = len(np.unique(y)) == 2
    out = {"n_claims": int(s.i.nunique()), "fulfilled_rate": float(y.mean()), "brier": {m: float(br[m].mean()) for m in br},
           "auc": {m: (float(roc_auc_score(y, s[f"p_{m}"])) if two else None) for m in models}}
    out["d_vs_" + ref] = {m: dynamic.cluster_ci(br[m] - br[ref], s.cik.to_numpy(), n_boot, seed) for m in models if m != ref}
    return out


def evaluate(T: pd.DataFrame, models: list[str], years, n_boot: int = 1000, seed: int = 20261104,
             points=("t0", "180", "90", "30", "7"), groups=("all", "full_year", "single_quarter", "not_revised")) -> dict:
    T = T[T.fold.isin(years)]
    out: dict = {"years": list(years), "models": models}
    for g in groups:
        G = group(T, g)
        out[g] = {}
        for pt in points:
            s = G[(G.point == pt) & G.c_rel.notna()]
            if len(s) >= 30:
                out[g][pt] = compare(s, models, "consensus" if "consensus" in models else models[0], n_boot, seed)
    s30 = T[(T.point == "30") & T.c_rel.notna()]
    out["decomposition_30"] = {m: decomposition(s30[f"p_{m}"].to_numpy(), s30.fulfilled.astype(int).to_numpy()) for m in models + ["base"]}
    out["by_year_30"] = {int(y): {m: float(((g[f"p_{m}"] - g.fulfilled) ** 2).mean()) for m in models}
                         for y, g in s30.groupby("fold")}
    return out


def table(M: dict, models: list[str], points=("t0", "180", "90", "30", "7")) -> str:
    """A compact text table: Brier per model, difference vs consensus [CI]."""
    lines = []
    for g in ("all", "full_year", "single_quarter", "not_revised"):
        for pt in points:
            m = M.get(g, {}).get(pt)
            if not m:
                continue
            d = m.get("d_vs_consensus", {})
            parts = [f"{k} {m['brier'][k]:.4f}" for k in models] + [f"base {m['brier']['base']:.4f}"]
            diffs = [f"{k}-cons {v[0]:+.4f}[{v[1]:+.4f},{v[2]:+.4f}]" for k, v in d.items()]
            lines.append(f"{g:15s} {pt:>3s} n={m['n_claims']:4d} | " + " ".join(parts) + " | " + " ".join(diffs))
    return "\n".join(lines)


def save(obj: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, default=float))
