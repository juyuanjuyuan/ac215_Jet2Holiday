"""T1-5 (alias tabpfn): a tabular foundation model per evaluation point (research, development only; selection folds 2019-2022).

Fixed-horizon tables: for an evaluation point P (t0, 90, 30, 7 days before the release) and a fold year Y (`dataset.folds`: train =
claims resolved before 1 Jan Y-1, calibration = resolved during Y-1, test = issued in Y), ONE snapshot per claim: the row of
cache/snapshots.parquet with point == P. Every feature of that row was built by `dynamic.build` / `consensus.consensus_block` with
its known date <= tau (re-checked here). Licensed consensus columns c_* are used in memory only and never written out.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("<REPO>")
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from src.predict import consensus, dataset, dynamic  # noqa: E402
from src.predict.models import _text  # noqa: E402

RUNS = Path(__file__).resolve().parents[2]
CACHE = RUNS / "cache"
OUT = RUNS / "outputs" / "tabpfn"
LOGS = RUNS / "logs" / "tabpfn"
SEL_YEARS = (2019, 2020, 2021, 2022)
POINTS = ("t0", "90", "30", "7")
CATS = list(dynamic.CATS)                      # quantity, op, doc_type, conditionality
FY_NUMS = list(dynamic.FY_NUMS)
Q_NUMS = list(dynamic.q_nums("base"))
CONS = list(consensus.CONS)
TIME = list(dynamic.TIME)
KNOWN = ["g_known", "o_known", "pq_known", "c_known"]
# a priori leaf size for a one-row-per-claim table (set B's 200 counts snapshots, ~30 per claim in the pooled table)
LGBM_MCS20 = {**dynamic.LGBM, "min_child_samples": 20}
# counts that grow with calendar time by construction (earlier resolved claims; XBRL quarters available): under the rolling-origin
# split the test year lies outside the training range. Dropped only in the *_nt variants (FY_NUMS holds neither).
NT_DROP = ["track_n", "n_quarters_history"]


def logger(name: str, fname: str) -> logging.Logger:
    LOGS.mkdir(parents=True, exist_ok=True)
    lg = logging.getLogger(name)
    if not lg.handlers:
        lg.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        for h in (logging.FileHandler(LOGS / fname), logging.StreamHandler(sys.stdout)):
            h.setFormatter(fmt)
            lg.addHandler(h)
    return lg


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    """(evaluation-point snapshots, claims). Stops if any block's known date follows its snapshot."""
    X = pd.read_parquet(CACHE / "claims.parquet")
    D = pd.read_parquet(CACHE / "snapshots.parquet")
    D = D[D.point.isin(POINTS)].copy()
    D["log_revenue_q"] = D.i.map(X.log_revenue_q)
    for k in KNOWN:
        bad = D[k].notna() & (pd.to_datetime(D[k]) > D.tau)
        if bad.any():
            raise AssertionError(f"{k}: {int(bad.sum())} snapshots use information dated after the snapshot")
    if D.duplicated(["i", "point"]).any():
        raise AssertionError("more than one snapshot per claim and point")
    return D, X


def tables(D: pd.DataFrame, X: pd.DataFrame, point: str, year: int) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """(train, calibration, test) fixed-horizon tables at `point` for fold `year`."""
    f = dataset.folds(X, years=(year,))[year]
    S = D[D.point == point]
    tr, ca, te = (S[S.i.isin(X.index[f[k]])] for k in ("train", "calib", "test"))
    # every label in train / calib was public before the test year started (dataset.folds asserts the issue dates)
    assert (X.loc[tr.i, "resolved_at"] < pd.Timestamp(year - 1, 1, 1)).all()
    assert (X.loc[ca.i, "resolved_at"] < pd.Timestamp(year, 1, 1)).all()
    assert (X.loc[te.i, "year"] == year).all()
    return tr, ca, te


# ---- TabPFN -------------------------------------------------------------------------------------------------------------------
class TPF:
    """TabPFN v2 classifier (CPU) on numeric features + ordinal-coded categoricals (declared categorical to TabPFN)."""

    def __init__(self, nums: list[str], cats: list[str] = CATS, flag_fy: bool = False, seed: int = 0, n_estimators="auto"):
        self.nums, self.cats, self.flag_fy, self.seed, self.n_estimators = list(nums), list(cats), flag_fy, seed, n_estimators

    def _design(self, d: pd.DataFrame) -> np.ndarray:
        cols = [d[self.nums].astype(float).to_numpy()]
        if self.flag_fy:
            cols.append(d.target_is_fy.astype(float).to_numpy()[:, None])
        for c in self.cats:
            cols.append(_text(d[c]).map(self.levels[c]).astype(float).to_numpy()[:, None])   # unseen level -> NaN
        return np.column_stack(cols)

    def fit(self, tr: pd.DataFrame) -> "TPF":
        from tabpfn import TabPFNClassifier
        from tabpfn.constants import ModelVersion
        self.levels = {c: {v: k for k, v in enumerate(sorted(_text(tr[c]).unique()))} for c in self.cats}
        n_num = len(self.nums) + int(self.flag_fy)
        cat_idx = list(range(n_num, n_num + len(self.cats)))
        self.clf = TabPFNClassifier.create_default_for_version(
            ModelVersion.V2, device="cpu", categorical_features_indices=cat_idx, random_state=self.seed,
            n_estimators=self.n_estimators, n_preprocessing_jobs=1)
        y = tr.fulfilled.astype(int).to_numpy()
        t = time.time()
        self.clf.fit(self._design(tr), y)
        self.fit_s, self.n_train, self.n_feat = time.time() - t, len(tr), n_num + len(self.cats)
        if list(self.clf.classes_) != [0, 1]:
            raise AssertionError(f"classes {self.clf.classes_}")
        return self

    def predict(self, d: pd.DataFrame) -> np.ndarray:
        t = time.time()
        p = self.clf.predict_proba(self._design(d))[:, 1] if len(d) else np.array([])
        self.pred_s = time.time() - t
        return p


def platt(p_cal: np.ndarray, y_cal: np.ndarray, p_te: np.ndarray) -> tuple[np.ndarray, dict]:
    c = dynamic.fit_calibration(p_cal, y_cal, np.ones(len(y_cal)), "platt")
    return dynamic.apply_calibration(p_te, c), c


# ---- LightGBM on the same fixed table (dynamic.KindModel: set B, seeds 1-3, FY monotone + beta, Q Platt) -----------------------
class lgbm_params:
    """Temporarily replace dynamic.LGBM (KindModel reads the module global at fit time)."""

    def __init__(self, params: dict):
        self.params = params

    def __enter__(self):
        self.old, dynamic.LGBM = dynamic.LGBM, self.params

    def __exit__(self, *a):
        dynamic.LGBM = self.old


def lgbm_pair(tr: pd.DataFrame, ca: pd.DataFrame, te: pd.DataFrame, fyn: list[str], qn: list[str], params: dict | None = None):
    with lgbm_params(params or dynamic.LGBM):
        t = time.time()
        m = {"fy": dynamic.KindModel("fy", fyn).fit(tr, ca), "q": dynamic.KindModel("q", qn).fit(tr, ca)}
        fit_s = time.time() - t
    return dynamic.predict_pair(m, te), fit_s


def env_info() -> dict:
    import importlib.metadata as md
    import torch
    keys = ["TABPFN_MODEL_CACHE_DIR", "TABPFN_MODEL_VERSION", "TABPFN_NO_BROWSER", "TABPFN_ALLOW_CPU_LARGE_DATASET",
            "HF_HUB_DISABLE_IMPLICIT_TOKEN", "OMP_NUM_THREADS"]
    return {"python": sys.version.split()[0], "tabpfn": md.version("tabpfn"), "torch": torch.__version__,
            "lightgbm": md.version("lightgbm"), "sklearn": md.version("scikit-learn"), "pandas": pd.__version__,
            "numpy": np.__version__, "torch_threads": torch.get_num_threads(), "env": {k: os.environ.get(k) for k in keys}}
