"""M4-04.10: a lab for exploring strategies on the development rows of the trading test
(`docs/experiments/ms4-trading-exploration.md`; addendum `docs/experiments/ms4-trading-addendum.md`, section 4).
Nothing it computes is evidence. Not investment advice; a guidance miss is not an accusation of bad faith.

A strategy is one Python file (`docs/evidence/ms4/trading/exploration/strategies/<name>.py`) with NAME, FAMILY, KIND (`slope` or
`alpha`), SEEN, DESCRIPTION and `run(lab)`, which returns {"primary": <one result of `lab.slope`, `lab.long_short` or
`lab.alpha_of`>, "secondary": {<label>: <result>}}. The same file runs in two modes:

  search   the claims issued to SEARCH_END, with what was public by then: no return, factor row, release day, outcome or link
           after it. Read from a cache that is physically cut there.
  confirm  every development claim, to CONFIRM_END. The two measures count only what the search could not see: a slope the rows
           whose outcome was realised after SEARCH_END, an alpha the sessions after SEARCH_END. One run per strategy, in one batch
           after the search is closed: its result goes to a sealed ledger and no number is printed.

What is known when. T0_COLUMNS are public at the claim's t0. OUTCOME_COLUMNS are public only after the resolving release: `day0`,
`day1`, `day2`, `hold_sessions`, `release_basis`, `car`, `car_mkt` from the close of `day2`; `y` (1 fulfilled, 0 not) from
`y_known`, the later of `day2` and `resolved_at`. A signal at t0 may use outcomes only of rows realised before that t0
(`walk_forward`, `pit_history`).

Two mechanical checks stand next to the review of each file. `search` runs the file again on labs cut one and two years earlier
and requires that the signal of every row issued before the earlier cut is the same (a fit or a statistic that used later rows
changes it). `confirm` requires the same of the search rows' signals between the search run and the confirmation run.

Licensed data (ADR-0003): the caches of `build` hold CRSP returns and stay under `ingest_outputs/` (gitignored). The trial log and
the ledger hold statistics only. No held-out row is read: `build` and `Lab` stop on a row that is not a development claim, and no
mode holds a day from 2025-01-01 on (`all`, for `check` only, excepted).

    uv run --project src/eval --frozen python -m src.eval.trading_lab build [--search-only]
    uv run --project src/eval --frozen python -m src.eval.trading_lab check      # the full cache against the committed V6 numbers
    uv run --project src/eval --frozen python -m src.eval.trading_lab search docs/evidence/ms4/trading/exploration/strategies/x.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab confirm    # the committed submissions.json, once
    uv run --project src/eval --frozen python -m src.eval.trading_lab report --open-ledger
"""
from __future__ import annotations

import argparse
import ast
import base64
import contextlib
import datetime as dt
import hashlib
import importlib.util
import json
import os
import random
import re
import shutil
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from . import sessions
from . import trading_events as te
from . import trading_tests as tt

Stop = te.Stop
SEARCH_END = pd.Timestamp("2022-12-31")
HELDOUT_START = te.HELDOUT_START
CONFIRM_END = HELDOUT_START - pd.Timedelta(days=1)         # no mode but `all` holds a day of the held-out period
PIT_CUTS = (pd.Timestamp("2021-12-31"), pd.Timestamp("2020-12-31"))   # the earlier cuts of the look-ahead check
MODES = ("search", "confirm", "all")                       # `all` is for `check` only: no strategy runs in it
OPEN_ENV = "TRADING_LAB_OPEN"                              # set by `confirm` and `check`
AGENT_ENV = "TRADING_LAB_AGENT"                            # who runs a search, for the trial log
REPO = Path(__file__).resolve().parents[2]
LOCAL = REPO / "ingest_outputs/trading_local/lab_v2"
EXPLORE = REPO / "docs/evidence/ms4/trading/exploration"
SOURCES = ["src/eval/trading_lab.py", "src/eval/trading_tests.py", "src/eval/trading_events.py", "src/eval/sessions.py"]
FAMILIES = ["revenue", "gross_margin", "capex", "nongaap", "directional", "non_numeric"]
MODEL_COLUMNS = {"p_b0": "m_b0", "p_pool_platt": "m_pool", "p_fam_platt": "m_fam", "p_uni_tpfn35_raw": "m_uni_raw"}
T0_COLUMNS = ["claim_id", "family", "cik", "company_group", "inclusion_prob", "quantity", "target_label", "guided_low", "guided_high",
              "guidance_accession", "t0_at", "t0_date", "entry_day", "event_entry_day", "target_fy", "target_fq", "target_is_fy",
              "period_end", "p", "p_a", *MODEL_COLUMNS.values(), "log_revenue_q"]
RELEASE_COLUMNS = ["day0", "day1", "day2", "hold_sessions", "release_basis", "car", "car_mkt"]
VERDICT_COLUMNS = ["y", "resolved_at", "y_known"]
OUTCOME_COLUMNS = [*RELEASE_COLUMNS, *VERDICT_COLUMNS]
EVENT_OUTCOME_COLUMNS = ["first_day0", "first_day2", "car_first", "resolved_claims", "last_day2", "car_mean"]
RETURN_COLUMNS = ["car", "car_mkt", "car_first", "car_mean"]      # what a primary slope may explain, with the columns of `cars`
DAY_COLUMNS = ["t0_date", "entry_day", "event_entry_day", "period_end", "day0", "day1", "day2", "resolved_at", "y_known"]
LEGS = tt.LEGS
KINDS = ("slope", "alpha")
OUTSIDE_FAMILY = ("placebo", "reference")                  # strategy families that never enter the corrected family of tests
CAP = 12                                                   # at most this many strategies in the corrected family
MIN_POSITIONS = 10                                         # a session enters an alpha when each leg in use holds this many
ALLOWED_IMPORTS = {"numpy", "pandas", "scipy", "sklearn", "lightgbm", "math", "itertools", "functools", "collections", "warnings",
                   "typing", "dataclasses", "datetime", "re", "statistics", "bisect", "operator", "__future__"}
FORBIDDEN_SUBMODULES = {"io", "datasets", "externals", "compat", "testing"}
FORBIDDEN_NAMES = {"open", "eval", "exec", "compile", "globals", "locals", "getattr", "setattr", "delattr", "hasattr", "vars", "dir",
                   "type", "input", "breakpoint", "SEARCH_END", "Lab"}
FORBIDDEN_ATTRS = {"system", "environ", "load", "loadtxt", "genfromtxt", "fromfile", "memmap", "tofile", "save", "savetxt", "savez",
                   "savez_compressed", "os", "sys", "Path", "to_parquet", "to_csv", "to_pickle", "to_json", "to_excel", "to_hdf",
                   "to_feather", "to_orc", "to_stata", "to_sql", "to_html", "to_xml", "to_markdown", "to_clipboard"}
FORBIDDEN_TEXT = ("ingest_outputs", ".parquet", ".csv", "trading_local", ".jsonl")
BRIEF = ("kind", "estimate", "se", "t", "p_value", "dof", "n", "clusters", "days", "held", "y", "x", "not_run")


def _f(x) -> float | None:
    return None if x is None or not np.isfinite(x) else float(f"{float(x):.10g}")


def sha256_text(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def plain(x):
    """The value as json can write it: numpy scalars as Python ones, a non-finite float as None, a day as text, keys as text."""
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set, np.ndarray, pd.Series, pd.Index)):
        return [plain(v) for v in list(x)]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x) if np.isfinite(x) else None
    if x is None or x is pd.NaT or x is pd.NA or isinstance(x, str):
        return None if not isinstance(x, str) else x
    if isinstance(x, (pd.Timestamp, dt.date, dt.datetime, np.datetime64)):
        return None if pd.isna(x) else pd.Timestamp(x).isoformat()
    raise Stop(f"a result holds a {type(x).__name__}, which json cannot write")


# ---- the lab ------------------------------------------------------------------------------------------------------------------------
class Lab:
    """The development claims, returns and factors a strategy may use, cut to what its mode allows."""

    FAMILIES, T0_COLUMNS, OUTCOME_COLUMNS, EVENT_OUTCOME_COLUMNS, RETURN_COLUMNS = (
        FAMILIES, T0_COLUMNS, OUTCOME_COLUMNS, EVENT_OUTCOME_COLUMNS, RETURN_COLUMNS)

    def __init__(self, claims: pd.DataFrame, prices: dict, F: pd.DataFrame, links: pd.DataFrame, mode: str,
                 cal: sessions.Sessions | None = None, cut=None):
        if mode not in MODES:
            raise Stop(f"unknown mode {mode!r}")
        if mode != "search" and os.environ.get(OPEN_ENV) != "1":
            raise Stop(f"mode {mode!r} is opened by the `confirm` and `check` commands only")
        if cut is not None and (mode != "search" or pd.Timestamp(cut) > SEARCH_END):
            raise Stop("an earlier cut is for search mode only and cannot be after SEARCH_END")
        c = claims.copy()
        for col in DAY_COLUMNS:
            c[col] = pd.to_datetime(c[col])
        if c.t0_date.isna().any() or (c.t0_date >= HELDOUT_START).any():
            raise Stop("the lab holds development claims only: a claim has no t0 or is issued from 2025-01-01")
        self.cal = cal or sessions.Sessions()
        self._days = self.cal.days
        last = min(F.index.max(), max(s.index.max() for by in prices.values() for s, _ in by.values() if len(s)))
        limit = {"search": pd.Timestamp(cut) if cut is not None else SEARCH_END, "confirm": CONFIRM_END, "all": last}[mode]
        self._mode, self.end = mode, self._days[self._days <= min(limit, last)][-1]      # the lab's last day: a session
        if mode == "search":
            c = c[c.t0_date <= limit].copy()
        later = c.day2.isna() | (c.day2 > self.end)
        for col in OUTCOME_COLUMNS:
            c[col] = c[col].astype(object).where(~later, None) if c[col].dtype == object else c[col].where(~later)
        unknown = c.y_known.isna() | (c.y_known > self.end)
        for col in VERDICT_COLUMNS:
            c[col] = c[col].where(~unknown)
        self._claims = c[[*T0_COLUMNS, *OUTCOME_COLUMNS]].reset_index(drop=True)
        self._prices = {cik: {p: (s[s.index <= self.end], {d for d in flagged if d <= self.end}) for p, (s, flagged) in by.items()}
                        for cik, by in prices.items()}
        self._F = F[F.index <= self.end]
        lk = links[~(links.start > self.end)].copy()
        lk["end"] = lk.end.where(~(lk.end > self.end))         # when a link will end is not known before it ends
        self._links, self._permno, self._car = lk, {}, {}
        self._issued, self._signals, self._car_names = [], [], set()

    # -- loading ----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def frames(mode: str = "search", local: str | Path = LOCAL) -> tuple:
        """(claims, prices, factors, links) of the cache a mode reads: `search` the cache cut at SEARCH_END, the others the full one."""
        d = Path(local) / ("search" if mode == "search" else "full")
        if not (d / "cache.json").exists():
            raise Stop(f"no cache under {d}: run `python -m src.eval.trading_lab build`")
        r = pd.read_parquet(d / "returns.parquet")
        prices = {}
        for (cik, permno), g in r.groupby(["cik", "permno"], sort=True):
            prices.setdefault(cik, {})[permno] = (pd.Series(g.ret.to_numpy(float), index=pd.DatetimeIndex(g.day)), set(g.day[g.delist]))
        return pd.read_parquet(d / "claims.parquet"), prices, pd.read_parquet(d / "factors.parquet"), pd.read_parquet(d / "links.parquet")

    @classmethod
    def load(cls, mode: str = "search", local: str | Path = LOCAL) -> "Lab":
        return cls(*cls.frames(mode, local), mode)

    # -- data ---------------------------------------------------------------------------------------------------------------------
    @property
    def claims(self) -> pd.DataFrame:
        """One row per development claim (a fresh copy on every access: a strategy cannot change the lab's own frame)."""
        return self._claims.copy()

    @property
    def F(self) -> pd.DataFrame:
        return self._F.copy()

    def shift(self, days, k: int) -> pd.Series:
        """For each day (the time of day is ignored), the session `k` sessions after the first session on or after it (`k` < 0:
        before). NaT stays NaT."""
        d = pd.to_datetime(pd.Series(days)).dt.normalize()
        ns = self._days.to_numpy("datetime64[ns]")
        i = np.searchsorted(ns, d.to_numpy("datetime64[ns]"), side="left") + k
        ok = d.notna().to_numpy() & (i >= 0) & (i < len(ns))
        out = np.full(len(d), np.datetime64("NaT", "ns"))
        out[ok] = ns[i[ok]]
        return pd.Series(out, index=d.index)

    def _on_or_before(self, days) -> pd.Series:
        """For each day, the last session on or before it."""
        d = pd.to_datetime(pd.Series(days)).dt.normalize()
        ns = self._days.to_numpy("datetime64[ns]")
        i = np.searchsorted(ns, d.to_numpy("datetime64[ns]"), side="right") - 1
        ok = d.notna().to_numpy() & (i >= 0)
        out = np.full(len(d), np.datetime64("NaT", "ns"))
        out[ok] = ns[i[ok]]
        return pd.Series(out, index=d.index)

    def permno(self, cik: str, day) -> str | None:
        key = (str(cik).zfill(10), pd.Timestamp(day).normalize())
        if key not in self._permno:
            self._permno[key] = te.permno_at(self._links, *key)
        return self._permno[key]

    def returns(self, cik: str, day) -> pd.Series | None:
        """The daily returns of the company's primary security on `day` (through the lab's last day), or None."""
        s = self._returns(cik, day)
        return None if s is None else s.copy()

    def _returns(self, cik: str, day) -> pd.Series | None:
        s = self._prices.get(str(cik).zfill(10), {}).get(self.permno(cik, day))
        return None if s is None else s[0]

    def car(self, cik: str, first, last, model: str = "ff3") -> float:
        """The sum of daily abnormal returns over the sessions from `first` to `last` (days; a time of day is ignored). `ff3`:
        Test 1's model, (r - rf) - (a + b'F) with a and b on sessions -250 to -30 before the first session of the window
        (market-adjusted with fewer than 120 returns there); `market`: r - (Mkt-RF + RF); `raw`: r - rf. NaN when a session of the
        window has no return or lies after the lab's last day, or the company has no security."""
        if model not in ("ff3", "market", "raw"):
            raise Stop(f"unknown model {model!r}")
        if pd.isna(first) or pd.isna(last):
            return np.nan
        key = (str(cik).zfill(10), pd.Timestamp(first).normalize(), pd.Timestamp(last).normalize(), model)
        if key not in self._car:
            self._car[key] = self._car_of(*key)
        return self._car[key]

    def _car_of(self, cik: str, first: pd.Timestamp, last: pd.Timestamp, model: str) -> float:
        win = self.cal.between(first, last)
        if len(win) == 0 or win[-1] > self.end or last > self.end + pd.Timedelta(days=4):
            return np.nan
        s = self._returns(cik, win[0])
        if s is None:
            return np.nan
        r, f = s.reindex(win).to_numpy(float), self._F.reindex(win)
        if np.isnan(r).any() or f[[*tt.FF3, "rf"]].isna().to_numpy().any():
            return np.nan
        if model == "raw":
            return float((r - f.rf.to_numpy()).sum())
        i = self.cal.position(win[0])
        if model == "ff3" and i + te.EST_FIRST >= 0:
            est = s[(s.index >= self._days[i + te.EST_FIRST]) & (s.index <= self._days[i + te.EST_LAST])]
            fe = self._F.reindex(est.index)
            if len(est) >= te.EST_MIN and not fe[[*tt.FF3, "rf"]].isna().to_numpy().any():
                X = np.column_stack([np.ones(len(est)), fe[tt.FF3].to_numpy()])
                coef = np.linalg.lstsq(X, est.to_numpy(float) - fe.rf.to_numpy(), rcond=None)[0]
                return float(((r - f.rf.to_numpy()) - np.column_stack([np.ones(len(win)), f[tt.FF3].to_numpy()]) @ coef).sum())
        return float((r - f.mktrf.to_numpy() - f.rf.to_numpy()).sum())

    def cars(self, df: pd.DataFrame, first: str, last: str, model: str = "ff3", name: str | None = None) -> pd.Series:
        """`car` for each row of `df` (columns `cik` and the two day columns named). With `name`, the lab notes that the column of
        that name is an abnormal return: a primary slope may explain only `car`, `car_mkt`, `car_first`, `car_mean` or such a column."""
        self._need(df, ["cik", first, last])
        if name:
            self._car_names.add(name)
        return pd.Series([self.car(c, a, b, model) for c, a, b in zip(df.cik, df[first], df[last])], index=df.index, dtype=float)

    @staticmethod
    def _need(df: pd.DataFrame, cols) -> None:
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise Stop(f"the frame has no column {missing} (for lab.events() use id=\"event_id\", realized or last=\"first_day2\")")

    # -- the claims of one company-day of issue -----------------------------------------------------------------------------------
    def events(self) -> pd.DataFrame:
        """One row per company and t0 date: what was issued that day, among the claims the lab holds (a claim is a row only if it
        was later resolved: the counts are counts of those). Known at t0, once the last filing of the day is in: `entry_day` (the
        latest of its claims), `n_claims`, `n_families`, `p_mean`, `p_min`, `p_max`, per family `p_<family>` (the mean probability,
        NaN when the family is absent) and `n_<family>`, `log_revenue_q`, `company_group`. Outcomes, last in the frame
        (EVENT_OUTCOME_COLUMNS): `first_day0`, `first_day2`, `car_first` (the earliest resolving release among its claims that the
        lab holds, and its abnormal return), `resolved_claims` (how many of its claims have a release in the lab), `last_day2` and
        `car_mean` (the mean over its distinct releases; both empty unless every claim of the day is resolved in the lab)."""
        c = self._claims
        g = c.groupby(["cik", "t0_date"], sort=True)
        ev = g.agg(entry_day=("entry_day", "max"), n_claims=("claim_id", "size"), n_families=("family", "nunique"), p_mean=("p", "mean"),
                   p_min=("p", "min"), p_max=("p", "max"), log_revenue_q=("log_revenue_q", "first"), company_group=("company_group", "first"))
        for f in FAMILIES:
            k = c[c.family == f].groupby(["cik", "t0_date"]).p.agg(["mean", "size"])
            ev[f"p_{f}"], ev[f"n_{f}"] = k["mean"], k["size"]
            ev[f"n_{f}"] = ev[f"n_{f}"].fillna(0).astype(int)
        rel = c[c.day2.notna()].drop_duplicates(["cik", "t0_date", "day0"])
        first = rel.sort_values("day0").drop_duplicates(["cik", "t0_date"]).set_index(["cik", "t0_date"])
        ev["first_day0"], ev["first_day2"], ev["car_first"] = first.day0, first.day2, first.car
        ev["resolved_claims"] = g.day2.count()
        done = ev.resolved_claims == ev.n_claims
        ev["last_day2"] = g.day2.max().where(done)
        ev["car_mean"] = rel.groupby(["cik", "t0_date"]).car.mean().reindex(ev.index).where(done)
        ev = ev.reset_index()
        ev.insert(0, "event_id", ev.cik + "@" + ev.t0_date.dt.strftime("%Y-%m-%d"))
        return ev

    # -- point-in-time helpers ----------------------------------------------------------------------------------------------------
    def _pit(self, df: pd.DataFrame, col: str, by, t0: str, known: str, lookback_days, min_history: int, fn) -> np.ndarray:
        """out[i] = fn(the values of `col` on the rows of one t0 day, the values of `col` on the rows of the same group whose
        `known` day is strictly before that t0 day). Rows without a value or a `known` day are in no history."""
        self._need(df, [col, t0, known, *([by] if isinstance(by, str) else by or [])])
        t = pd.to_datetime(df[t0]).to_numpy("datetime64[ns]")
        k, x = pd.to_datetime(df[known]).to_numpy("datetime64[ns]"), df[col].to_numpy(float)
        out = np.full(len(df), np.nan)
        groups = [np.arange(len(df))] if by is None else [np.asarray(i) for i in df.groupby(by, sort=True).indices.values()]
        for idx in groups:
            tg, kg, xg = t[idx], k[idx], x[idx]
            ok = ~np.isnan(xg) & ~np.isnat(kg)
            order = np.argsort(kg[ok], kind="mergesort")
            ks, xs = kg[ok][order], xg[ok][order]
            for d in np.unique(tg[~np.isnat(tg)]):
                hi = np.searchsorted(ks, d, side="left")
                lo = 0 if lookback_days is None else np.searchsorted(ks, d - np.timedelta64(int(lookback_days), "D"), side="left")
                if hi - lo >= max(min_history, 1):
                    rows = idx[tg == d]
                    out[rows] = fn(x[rows], xs[lo:hi])
        return out

    def _no_outcome(self, col: str, what: str) -> None:
        if col in OUTCOME_COLUMNS or col in EVENT_OUTCOME_COLUMNS or col in self._car_names:
            raise Stop(f"{what} orders its history by t0, which is wrong for the outcome {col!r}: use pit_history with realized=")

    def pit_standardize(self, df: pd.DataFrame, col: str, *, by=None, t0: str = "t0_date", kind: str = "z", min_history: int = 50,
                        lookback_days: int | None = None) -> pd.Series:
        """`col` (known at t0, not an outcome) against its own history: the rows of the same `by` group with a strictly earlier
        `t0` (within `lookback_days`). `z`: (x - mean) / sd; `demean`: x - mean; `rank`: the share of the history at or below x.
        NaN with a history shorter than `min_history`, and for a row without a value."""
        self._no_outcome(col, "pit_standardize")
        fns = {"z": lambda x, h: (x - h.mean()) / h.std(ddof=1) if len(h) > 1 and h.std(ddof=1) > 0 else np.full(len(x), np.nan),
               "demean": lambda x, h: x - h.mean(),
               "rank": lambda x, h: np.where(np.isnan(x), np.nan, np.searchsorted(np.sort(h), x, side="right") / len(h))}
        if kind not in fns:
            raise Stop(f"unknown kind {kind!r}")
        return pd.Series(self._pit(df, col, by, t0, t0, lookback_days, min_history, fns[kind]), index=df.index)

    def pit_legs(self, df: pd.DataFrame, score: str, *, low: float | None = 1 / 3, high: float | None = 2 / 3, by=None,
                 t0: str = "t0_date", min_history: int = 100, lookback_days: int | None = None) -> pd.Series:
        """`long` when the score (known at t0, not an outcome) is above the `high` quantile of the scores with a strictly earlier
        `t0` (same `by` group, within `lookback_days`), `short` when at or below the `low` quantile, else None. `low=None` or
        `high=None` gives one leg alone. None with a short history or no score."""
        self._no_outcome(score, "pit_legs")

        def fn(x, h):
            side = np.zeros(len(x))
            if high is not None:
                side = np.where(x > np.quantile(h, high), 1.0, side)
            if low is not None:
                side = np.where(x <= np.quantile(h, low), -1.0, side)
            return side
        side = self._pit(df, score, by, t0, t0, lookback_days, min_history, fn)
        side = np.where(df[score].isna().to_numpy(), np.nan, side)
        return pd.Series(np.where(side == 1, "long", np.where(side == -1, "short", None)), index=df.index, dtype=object)

    def pit_history(self, df: pd.DataFrame, col: str, realized: str, *, by=None, t0: str = "t0_date", stat: str = "mean",
                    min_history: int = 1, lookback_days: int | None = None) -> pd.Series:
        """A statistic (`mean`, `sum`, `count`, `std`) of `col` over the rows of the same `by` group whose `realized` day is
        strictly before the row's `t0` (within `lookback_days` of it): the history of an outcome as it was public at t0, never the
        row itself. `realized` is the day the value became public: `day2` for `car`, `y_known` for `y`. NaN with fewer than
        `min_history` such rows (0 for `count`)."""
        fns = {"mean": lambda x, h: np.full(len(x), h.mean()), "sum": lambda x, h: np.full(len(x), h.sum()),
               "count": lambda x, h: np.full(len(x), float(len(h))),
               "std": lambda x, h: np.full(len(x), h.std(ddof=1) if len(h) > 1 else np.nan)}
        if stat not in fns:
            raise Stop(f"unknown stat {stat!r}")
        out = self._pit(df, col, by, t0, realized, lookback_days, min_history, fns[stat])
        return pd.Series(np.where(np.isnan(out), 0.0, out) if stat == "count" else out, index=df.index)

    def walk_forward(self, df: pd.DataFrame, fit_predict, *, realized: str, t0: str = "t0_date", freq: str = "Y",
                     min_train: int = 200) -> pd.Series:
        """Out-of-sample predictions, block by block (`freq`: calendar years `Y`, quarters `Q` or months `M` of `t0`). For a block,
        `fit_predict(train, test)` gets as `train` the rows whose `realized` day is strictly before the block's first day and as
        `test` the block's rows with every outcome column emptied, and returns one number per test row (an array in the order of
        `test`, or a Series on `test`'s index). `realized` is the day the training target became public (`day2` for `car`,
        `y_known` for `y`, the last day of your own window). A block with fewer than `min_train` training rows stays NaN."""
        self._need(df, [t0, realized])
        if not df.index.is_unique:
            raise Stop("walk_forward needs a frame with a unique index (reset_index(drop=True) after a merge or concat)")
        t, r = pd.to_datetime(df[t0]), pd.to_datetime(df[realized])
        blocks = t.dt.to_period(freq)
        hidden = [c for c in df.columns if c in OUTCOME_COLUMNS or c in EVENT_OUTCOME_COLUMNS or c in self._car_names or c == realized]
        out = pd.Series(np.nan, index=df.index, dtype=float)
        for b in sorted(blocks.dropna().unique()):
            train, test = df[(r < b.start_time).to_numpy()], df[(blocks == b).to_numpy()].copy()
            if len(train) < min_train or test.empty:
                continue
            for col in hidden:
                test[col] = None if test[col].dtype == object else np.nan
            pred = fit_predict(train, test)
            if isinstance(pred, pd.Series):
                if not pred.index.sort_values().equals(test.index.sort_values()):
                    raise Stop("fit_predict returned a Series that is not on the index of its test rows")
                pred = pred.reindex(test.index)
            pred = np.asarray(pred, dtype=float)
            if pred.shape != (len(test),):
                raise Stop(f"fit_predict returned {pred.shape} for {len(test)} test rows")
            out.loc[test.index] = pred
        return out

    # -- what a measure counts, and what it records for the look-ahead check ------------------------------------------------------
    def _id(self, df: pd.DataFrame, id: str | None) -> str:
        col = id or next((c for c in ("claim_id", "event_id") if c in df.columns), None)
        if col is None or col not in df.columns:
            raise Stop("pass id=<a column that names each row> (the frame has neither claim_id nor event_id)")
        if df[col].isna().any() or df[col].duplicated().any():
            raise Stop(f"the id column {col!r} has missing or repeated values: one row per id (a merge may have multiplied rows)")
        return col

    def _record(self, measure: str, name: str, ids, t0, values) -> None:
        self._signals.append({"measure": measure, "name": name, "ids": list(ids), "t0": list(pd.to_datetime(pd.Series(t0))),
                              "values": list(values)})

    def _issue(self, result: dict) -> dict:
        self._issued.append(result)
        return result

    # -- measure 1: a slope -------------------------------------------------------------------------------------------------------
    def slope(self, df: pd.DataFrame, y: str, x: str, *, realized: str, controls: list[str] | tuple = (), id: str | None = None,
              t0: str = "t0_date", cluster: str = "cik", standardize: bool = True) -> dict:
        """Least squares of `y` on `x` and the controls, errors clustered by `cluster` (Test 1's estimator). `realized` names the
        day each row's `y` became public (`day2` for `car`; the last day of your own window). Rows counted: those with `y`, `x`,
        a cluster and a realised day; in confirmation mode only those realised after the search's last day. With `standardize`,
        the estimate is the change in `y` for one standard deviation of `x` (over the rows used). A missing control is 0 with an
        indicator column; controls are scaled to unit standard deviation (the estimate does not depend on their units)."""
        self._need(df, [y, x, realized, t0, cluster, *controls])
        idc = self._id(df, id)
        self._record("slope", x, df[idc], df[t0], df[x].to_numpy(float))
        when = pd.to_datetime(df[realized])
        have = df[y].notna() & when.notna()
        if (when[df[y].notna()] > self.end + pd.Timedelta(days=4)).any() or (df[y].notna() & when.isna()).any():
            raise Stop(f"a row has an outcome {y!r} but its realised day {realized!r} is missing or after the lab's last day")
        period = (when > SEARCH_END) if self._mode == "confirm" else pd.Series(True, index=df.index)
        d = df[(have & period & df[x].notna() & df[cluster].notna()).to_numpy()]
        out = {"kind": "slope", "y": y, "x": x, "realized": realized, "controls": list(controls), "rows": int(len(df)),
               "rows_without_y": int((~have).sum()), "rows_without_x": int((have & period & df[x].isna()).sum()),
               "rows_outside_the_period": int((have & ~period).sum()), "n": int(len(d)), "clusters": int(d[cluster].nunique())}
        sd = float(d[x].std(ddof=1)) if len(d) > 1 else 0.0
        if out["clusters"] < 10 or len(d) < 30 + 2 * len(controls) or not sd > 0:
            return self._issue({**out, "not_run": "fewer than 10 clusters, too few rows, or a signal that does not vary"})
        z = d.assign(x_=(d[x].to_numpy(float) - d[x].mean()) / (sd if standardize else 1.0))
        for c in controls:
            s = float(z[c].std(ddof=1))
            z[c] = (z[c] - z[c].mean()) / s if s > 0 else z[c] * 0.0
        try:
            X, cols, dropped = tt.design(z, "x_", list(controls))
        except Stop as e:
            return self._issue({**out, "not_run": str(e)})
        yv = d[y].to_numpy(float)
        beta, se, g = tt.ols_cluster(yv, X, d[cluster].to_numpy())
        q, u = float(stats.t.ppf(0.975, g - 1)), yv - X @ beta
        return self._issue({
            **out, "estimate": _f(beta[1]), "se": _f(se[1]), "t": _f(beta[1] / se[1]), "dof": g - 1,
            "p_value": _f(2 * stats.t.sf(abs(beta[1] / se[1]), g - 1)), "ci95": [_f(beta[1] - q * se[1]), _f(beta[1] + q * se[1])],
            "unit": f"{y} per {'standard deviation' if standardize else 'unit'} of {x}", "x_sd": _f(sd), "y_mean": _f(yv.mean()),
            "y_sd": _f(yv.std(ddof=1)), "r2": _f(1 - (u @ u) / ((yv - yv.mean()) @ (yv - yv.mean()))), "controls_left_out": dropped})

    # -- measure 2: a calendar-time alpha -----------------------------------------------------------------------------------------
    def positions(self, df: pd.DataFrame, leg, *, entry: str = "entry_day", last: str = "day2", id: str | None = None,
                  t0: str = "t0_date", merge_adjacent: bool = True) -> tuple[pd.DataFrame, dict]:
        """(positions, counts) for the rows of `df` whose `leg` (a column name, or a Series on `df`'s own index) is `long` or
        `short`; None or NaN is no position, any other label stops. A position is entered at the close of `entry` (the first
        session on or after it; never before the row's `t0` day) and earns the returns of the following session through `last`
        (the last session on or before it). A row without a `last` day, or with one after the lab's last day, is held to the
        lab's last day (`open_at_end`). A company whose returns end inside the holding period is held to its last return
        (`ended_with_the_returns`: Test 2's delisting rule). `not_held` counts by reason: `no_entry_day`, `no_holding_day` (the
        last day is not after the entry day), `no_price_rows`, `series_ends_before_holding_period`, `missing_return_in_window`.
        In confirmation mode a position that ended by the search's last day is `before_the_period`. With `merge_adjacent`, two
        rows of one company in the same leg where one ends on the other's entry day become one position (`merged`), so that a
        position that is rolled over pays no cost."""
        if isinstance(leg, str):
            self._need(df, [leg])
            side = df[leg]
        else:
            side = pd.Series(leg)
            if not side.index.equals(df.index):
                raise Stop("the leg Series is not on the frame's own index (build the legs on the same frame, after any filtering)")
        self._need(df, ["cik", entry, last, t0])
        idc = self._id(df, id)
        side = side.astype(object).where(side.notna(), None)
        odd = sorted({str(v) for v in side.dropna().unique()} - set(LEGS))
        if odd:
            raise Stop(f"a leg is 'long', 'short' or None; found {odd[:5]}")
        d = df.assign(leg_=side, entry_=self.shift(df[entry], 0), first_=self.shift(df[entry], 1), last_=self._on_or_before(df[last]),
                      t0_=pd.to_datetime(df[t0]).dt.normalize(), id_=df[idc])
        self._record("positions", "leg", d.id_, d.t0_, [None if v is None else f"{v}@{e.date() if pd.notna(e) else None}"
                                                       for v, e in zip(d.leg_, d.entry_)])
        d = d[d.leg_.isin(LEGS)]
        if (d.entry_ < d.t0_).any():
            raise Stop(f"a position is entered before its {t0!r} day: the entry column must not be earlier than the signal's day")
        counts = {"rows": int(len(df)), "no_leg": int(len(df) - len(d)), "held": {k: 0 for k in LEGS}, "open_at_end": 0,
                  "ended_with_the_returns": 0, "merged": 0, "not_held": {}}
        rows = []
        for r in d.itertuples(index=False):
            cik, open_end = str(r.cik).zfill(10), pd.isna(r.last_) or r.last_ > self.end
            stop = self.end if open_end else r.last_
            s = None if pd.isna(r.entry_) else self._returns(cik, r.entry_)
            reason, ended = None, False
            if pd.isna(r.entry_) or pd.isna(r.first_):
                reason = "no_entry_day"
            elif r.first_ > stop:
                reason = "no_holding_day"
            elif s is None:
                reason = "no_price_rows"
            else:
                held, sess = s[(s.index >= r.first_) & (s.index <= stop)], self.cal.between(r.first_, stop)
                if len(held) == 0:
                    reason = "series_ends_before_holding_period"
                elif len(held) != len(sess):
                    if held.index[-1] == s.index[-1] and len(held) == len(self.cal.between(r.first_, held.index[-1])):
                        stop, ended = held.index[-1], True
                    else:
                        reason = "missing_return_in_window"
            if reason is None and self._mode == "confirm" and stop <= SEARCH_END:
                reason = "before_the_period"
            if reason:
                counts["not_held"][reason] = counts["not_held"].get(reason, 0) + 1
                continue
            counts["open_at_end"] += int(open_end and not ended)
            counts["ended_with_the_returns"] += int(ended)
            rows.append({"claim_id": r.id_, "cik": cik, "permno": self.permno(cik, r.entry_), "leg": r.leg_, "entry_day": r.entry_,
                         "first": r.first_, "last": stop})
        pos = pd.DataFrame(rows, columns=["claim_id", "cik", "permno", "leg", "entry_day", "first", "last"])
        if merge_adjacent and len(pos):
            pos = pos.sort_values(["cik", "permno", "leg", "entry_day", "last"], kind="mergesort").reset_index(drop=True)
            keep = []
            for r in pos.itertuples(index=False):
                p = keep[-1] if keep else None
                if p and (p["cik"], p["permno"], p["leg"]) == (r.cik, r.permno, r.leg) and p["last"] == r.entry_day:
                    p["last"] = r.last
                    counts["merged"] += 1
                else:
                    keep.append(r._asdict())
            pos = pd.DataFrame(keep, columns=pos.columns)
        for k in LEGS:
            counts["held"][k] = int((pos.leg == k).sum())
        counts["not_held"] = dict(sorted(counts["not_held"].items()))
        return pos, counts

    def daily(self, pos: pd.DataFrame) -> pd.DataFrame:
        """The daily calendar-time returns of the two legs (`tt.portfolio`), by session: `long`, `short` (the equal-weighted mean
        of the positions open that day; the risk-free rate for an empty leg), `n_long`, `n_short`, `to_long`, `to_short` (turnover
        at that day's close) and `rf`. In confirmation mode: the sessions after the search's last day only."""
        d = tt.portfolio(pos, self._prices, self._F, self.cal)
        return d[d.index > SEARCH_END] if self._mode == "confirm" else d

    def alpha_of(self, daily: pd.DataFrame, cost_bps: float = 0.0, factors: str = "ff3_mom", min_positions: int = MIN_POSITIONS) -> dict:
        """The alpha a year of long minus short net of `cost_bps` a side (`tt.test2`: Newey-West, 5 lags). 1.0 is 100% a year.
        A session counts only when every leg the portfolio uses holds at least `min_positions` positions that day."""
        if not {"long", "short", "n_long", "n_short", "to_long", "to_short"} <= set(daily.columns):
            raise Stop("alpha_of needs the frame lab.daily returns")
        if self._mode == "confirm" and len(daily) and daily.index.min() <= SEARCH_END:
            raise Stop("a confirmation alpha cannot count a session of the search period")
        used = [k for k in LEGS if (daily[f"n_{k}"] > 0).any()]
        thick = np.all([daily[f"n_{k}"] >= min_positions for k in used], axis=0) if used else np.zeros(len(daily), bool)
        d = daily[thick]
        out = {"kind": "alpha", "cost_bps": cost_bps, "factors": factors, "days": int(len(d)), "days_dropped_thin": int(len(daily) - len(d)),
               "legs_in_use": used}
        if len(d) < tt.MIN_DAYS:
            return self._issue({**out, "not_run": f"fewer than {tt.MIN_DAYS} sessions with {min_positions} positions in each leg in use"})
        r = tt.test2(d, self._F, cost_bps, factors)
        out["mean_annual"] = r["mean_annual"]
        if "not_run" in r:
            return self._issue({**out, "not_run": r["not_run"]})
        a = r["alpha_daily"]
        return self._issue({**out, "estimate": _f(a["coef"] * tt.ANNUAL), "se": _f(a["se"] * tt.ANNUAL), "t": a["t"],
                            "p_value": a["p_value"], "ci95": r["alpha_annual"]["ci95"], "unit": "alpha a year (1.0 is 100%)",
                            "first_day": d.index[0].date().isoformat(), "last_day": d.index[-1].date().isoformat(),
                            "loadings": {k: v["coef"] for k, v in r["loadings"].items()}})

    def long_short(self, df: pd.DataFrame, leg, *, entry: str = "entry_day", last: str = "day2", id: str | None = None,
                   t0: str = "t0_date", factors: str = "ff3_mom", merge_adjacent: bool = True, min_positions: int = MIN_POSITIONS) -> dict:
        """`positions`, `daily` and `alpha_of` in one call: the gross alpha, with `net_10bps` (estimate, se, t, p_value), `held`
        (positions per leg), `positions` (all counts), the mean positions and the mean daily turnover per leg."""
        pos, counts = self.positions(df, leg, entry=entry, last=last, id=id, t0=t0, merge_adjacent=merge_adjacent)
        if pos.empty:
            return self._issue({"kind": "alpha", "held": counts["held"], "positions": counts, "not_run": "no row is held in a leg"})
        daily = self.daily(pos)
        gross, net = self.alpha_of(daily, 0.0, factors, min_positions), self.alpha_of(daily, 10.0, factors, min_positions)
        return self._issue({**gross, "net_10bps": {k: net.get(k) for k in ("estimate", "se", "t", "p_value")}, "held": counts["held"],
                            "positions": counts, "mean_positions": {k: _f(daily[f"n_{k}"].mean()) for k in LEGS},
                            "mean_daily_turnover": {k: _f(daily[f"to_{k}"].mean()) for k in LEGS}})


# ---- a strategy file ----------------------------------------------------------------------------------------------------------------
def guard(path: str | Path) -> list[str]:
    """What keeps a file from being a strategy: it may import only numerical libraries and read data only through the lab. It
    catches accidents, not intent: the boundary is the cut cache of search mode and the look-ahead check. Empty: nothing found."""
    text = Path(path).read_text()
    found = [f"the text {t!r}" for t in FORBIDDEN_TEXT if t in text]
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found += [f"import {a.name}" for a in node.names
                      if a.name.split(".")[0] not in ALLOWED_IMPORTS or set(a.name.split(".")[1:]) & FORBIDDEN_SUBMODULES]
        elif isinstance(node, ast.ImportFrom):
            parts = (node.module or "").split(".")
            if parts[0] not in ALLOWED_IMPORTS or set(parts[1:]) & FORBIDDEN_SUBMODULES:
                found.append(f"from {node.module} import")
            found += [f"from {node.module} import {a.name}" for a in node.names
                      if a.name in FORBIDDEN_ATTRS or a.name in FORBIDDEN_SUBMODULES or a.name.startswith(("read_", "_"))]
        elif isinstance(node, ast.Name) and (node.id in FORBIDDEN_NAMES or node.id.startswith("__")):
            found.append(f"the name {node.id}")
        elif isinstance(node, ast.Attribute) and (node.attr in FORBIDDEN_ATTRS or node.attr in FORBIDDEN_SUBMODULES
                                                  or node.attr.startswith(("_", "read_"))):
            found.append(f"the attribute .{node.attr}")
    return sorted(set(found))


def lab_version(local: str | Path = LOCAL) -> str:
    """One hash for the lab's code and its search cache: a trial and its confirmation must come from the same lab."""
    h = hashlib.sha256()
    for f in [*(REPO / s for s in SOURCES), Path(local) / "search" / "cache.json"]:
        h.update(f.read_bytes() if f.exists() else b"missing")
    return h.hexdigest()[:16]


def _module(path: Path):
    bad = guard(path)
    if bad:
        raise Stop(f"{path.name} is not a strategy file: {bad}")
    spec = importlib.util.spec_from_file_location(f"strategy_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("NAME", "FAMILY", "KIND", "SEEN", "DESCRIPTION", "run"):
        if not hasattr(mod, name):
            raise Stop(f"{path.name} has no {name}")
    if mod.KIND not in KINDS or mod.NAME != path.stem or not re.fullmatch(r"[a-z0-9_]+", mod.NAME):
        raise Stop(f"{path.name}: KIND must be one of {KINDS}; NAME must be the file's name, in lower case, digits and underscores")
    if not isinstance(mod.SEEN, str) or not isinstance(mod.FAMILY, str) or len(" ".join(mod.DESCRIPTION.split())) < 80:
        raise Stop(f"{path.name}: SEEN and FAMILY are text, and DESCRIPTION is the full specification in words")
    return mod


def run_strategy(path: str | Path, lab: Lab) -> dict:
    """Run one strategy file on a lab of its own and return its record: name, family, kind, seen, the file's sha256, the primary
    and the secondary results. Stops when the file is not a strategy (`guard`), when its primary is not a result of one of the
    lab's two measures of its KIND, or when a primary slope explains something that is not an abnormal return."""
    path = Path(path)
    mod = _module(path)
    np.random.seed(0)
    random.seed(0)
    started = time.time()
    res = mod.run(lab)
    primary = (res or {}).get("primary") if isinstance(res, dict) else None
    if not any(primary is r for r in lab._issued) or primary.get("kind") != mod.KIND:
        raise Stop(f"{path.name}: the primary must be the result of lab.slope, lab.long_short or lab.alpha_of, of kind {mod.KIND}")
    if mod.KIND == "slope" and primary["y"] not in RETURN_COLUMNS and primary["y"] not in lab._car_names:
        raise Stop(f"{path.name}: a primary slope explains an abnormal return ({RETURN_COLUMNS} or a column of lab.cars(..., name=)), not {primary['y']!r}")
    secondary = res.get("secondary") or {}
    if not isinstance(secondary, dict):
        raise Stop(f"{path.name}: secondary must be a dict of results")
    rec = plain({"name": mod.NAME, "family": mod.FAMILY, "kind": mod.KIND, "seen": " ".join(mod.SEEN.split()),
                 "parent": getattr(mod, "PARENT", None), "sha256": sha256_text(path),
                 "description": " ".join(mod.DESCRIPTION.split()), "primary": primary, "secondary": secondary,
                 "seconds": round(time.time() - started, 1)})
    json.dumps(rec, allow_nan=False)
    return rec


def _none(v) -> bool:
    return v is None or (isinstance(v, float) and np.isnan(v))


def _same(a, b) -> bool:
    if _none(a) or _none(b):
        return _none(a) and _none(b)
    if isinstance(a, str) or isinstance(b, str):
        return a == b
    return bool(np.isclose(a, b, rtol=1e-9, atol=1e-12))


def compare_signals(full: list[dict], cut: list[dict], limit: pd.Timestamp) -> dict:
    """The signals two runs handed to the measures, call by call, on the rows whose t0 is on or before `limit`: how many were
    compared (rows with a signal in at least one run), how many differ, how many rows are in one run only."""
    out = {"calls": [len(full), len(cut)], "compared": 0, "differ": 0, "one_run_only": 0}
    for a, b in zip(full, cut):
        if (a["measure"], a["name"]) != (b["measure"], b["name"]):
            out["differ"] += 1
            continue
        va = {i: v for i, t, v in zip(a["ids"], a["t0"], a["values"]) if pd.notna(t) and t <= limit}
        vb = {i: v for i, t, v in zip(b["ids"], b["t0"], b["values"]) if pd.notna(t) and t <= limit}
        common = {i for i in va.keys() & vb.keys() if not (_none(va[i]) and _none(vb[i]))}     # a row without a signal in both says nothing
        out["compared"] += len(common)
        out["one_run_only"] += len(va.keys() ^ vb.keys())
        out["differ"] += sum(not _same(va[i], vb[i]) for i in common)
    return out


def lookahead(path: str | Path, frames: tuple, full: Lab | None = None) -> dict:
    """The mechanical look-ahead check. The file is run on the search lab and on labs cut at PIT_CUTS; the signal each run handed to
    `slope` and `positions` (the x of every row; the leg and entry day of every row) must be the same for every row issued on or
    before the earlier cut. `ok` is False when a signal differs or the runs make different measure calls, None when no row could
    be compared (histories too short at the earlier cuts: the review has to cover it), else True."""
    if full is None:
        full = Lab(*frames, "search")
        run_strategy(path, full)
    out = {"cuts": {}}
    for cut in PIT_CUTS:
        lab = Lab(*frames, "search", cut=cut)
        try:
            run_strategy(path, lab)
            res = compare_signals(full._signals, lab._signals, cut)
        except Exception as e:                                # noqa: BLE001  a file may fail on a short lab: that is not a look-ahead
            res = {"error": type(e).__name__, "compared": 0, "differ": 0, "one_run_only": 0, "calls": [len(full._signals), 0]}
        out["cuts"][cut.date().isoformat()] = res
    r = list(out["cuts"].values())
    bad = any(x["differ"] or ("error" not in x and x["calls"][0] != x["calls"][1]) for x in r)
    out["ok"] = False if bad else True if any(x["compared"] for x in r) else None
    return out


# ---- trial log, submissions, ledger, report -----------------------------------------------------------------------------------------
def _brief(r: dict) -> dict:
    return {k: r.get(k) for k in BRIEF if k in r}


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")


def _lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def seal(record: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(record, sort_keys=True, allow_nan=False).encode())).decode()


def unseal(text: str) -> dict:
    return json.loads(zlib.decompress(base64.b64decode(text)))


@contextlib.contextmanager
def silence():
    """Nothing a strategy prints (Python or a library's own output) reaches the screen."""
    sys.stdout.flush()
    sys.stderr.flush()
    saved, null = (os.dup(1), os.dup(2)), os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, 1)
        os.dup2(null, 2)
        with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
            yield
    finally:
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        for fd in (*saved, null):
            os.close(fd)


def search_one(path: str | Path, frames: tuple, explore: Path, local: Path) -> dict:
    """One search run of one file, on a lab of its own, with the look-ahead check; a line of the trial log whatever happens (a
    refused or failing file is a line with `error`), and a copy of the file under `tried/` by its hash."""
    path = Path(path)
    row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "name": path.stem, "sha256": sha256_text(path),
           "lab": lab_version(local), "by": os.environ.get(AGENT_ENV, "")}
    tried = explore / "tried"
    tried.mkdir(parents=True, exist_ok=True)
    if not (tried / f"{row['sha256'][:12]}_{path.name}").exists():
        shutil.copyfile(path, tried / f"{row['sha256'][:12]}_{path.name}")
    try:
        lab = Lab(*frames, "search")
        rec = run_strategy(path, lab)
        rec["lookahead"] = lookahead(path, frames, lab)
    except Exception as e:                                    # noqa: BLE001  every attempt is a line of the trial log
        _append(explore / "trials.jsonl", {**row, "error": f"{type(e).__name__}: {str(e)[:300]}"})
        raise
    _append(explore / "trials.jsonl", {
        **row, "family": rec["family"], "kind": rec["kind"], "seen": rec["seen"], "parent": rec["parent"],
        "primary": _brief(rec["primary"]), "lookahead": rec["lookahead"],
        "secondary": {k: _brief(v) for k, v in rec["secondary"].items() if isinstance(v, dict)}})
    return rec


def _in_family(row: dict) -> bool:
    return row["family"] not in OUTSIDE_FAMILY and not row.get("seen")


def confirm(explore: Path, local: Path) -> list[str]:
    """The one batch of confirmation runs: every strategy of the committed `submissions.json`, in its order. Stops before any run
    when the ledger was opened, when the list is longer than CAP in the corrected family, or when a file is not the file that was
    searched with this lab. Per strategy: a fresh search run must give the logged primary; then the confirmation run, with nothing
    shown; its record is sealed in the ledger, with whether the signals of the search rows changed. A run that fails is a ledger
    row too (a strategy is confirmed once, whatever happens). Returns the names recorded; no number."""
    ledger, trials = local / "ledger.jsonl", _lines(explore / "trials.jsonl")
    if (explore / "ledger_opened.json").exists():
        raise Stop("the ledger was opened: no confirmation run after that")
    if not (explore / "submissions.json").exists():
        raise Stop("no submissions.json: the list of strategies to confirm is written and committed before the batch")
    subs = json.loads((explore / "submissions.json").read_text())
    if explore.resolve().is_relative_to(REPO) and te._git(REPO, "status", "--porcelain", "--", str(explore / "submissions.json")).strip():
        raise Stop("submissions.json is not committed")
    if sum(_in_family(s) for s in subs) > CAP:
        raise Stop(f"more than {CAP} strategies in the corrected family")
    version, files = lab_version(local), {}
    for s in subs:
        path = explore / "strategies" / f"{s['name']}.py"
        logged = [t for t in trials if t["name"] == s["name"] and t["sha256"] == s["sha256"] and t.get("lab") == version and "primary" in t]
        if not path.exists() or sha256_text(path) != s["sha256"] or not logged:
            raise Stop(f"{s['name']}: the file is not the one in the list, or it has no search run with this lab in the trial log")
        if logged[-1]["lookahead"]["ok"] is False:
            raise Stop(f"{s['name']}: its look-ahead check failed")
        if (logged[-1]["family"], logged[-1]["kind"], logged[-1].get("seen", "")) != (s["family"], s["kind"], s.get("seen", "")):
            raise Stop(f"{s['name']}: family, kind or seen in the list is not what the file says")
        files[s["name"]] = (path, logged[-1])
    os.environ[OPEN_ENV] = "1"
    search_frames, full_frames, done = Lab.frames("search", local), Lab.frames("confirm", local), []
    for s in subs:
        if any(row["name"] == s["name"] for row in _lines(ledger)):
            continue
        path, logged = files[s["name"]]
        row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "name": s["name"], "family": s["family"], "kind": s["kind"],
               "seen": s.get("seen", ""), "sha256": s["sha256"], "lab": version, "search_primary": logged["primary"]}
        try:
            with silence():
                a = Lab(*search_frames, "search")
                again = run_strategy(path, a)
                if _brief(again["primary"]) != logged["primary"]:
                    raise Stop("the search run does not reproduce")
                b = Lab(*full_frames, "confirm")
                rec = run_strategy(path, b)
                row["signals_of_search_rows"] = compare_signals(a._signals, b._signals, SEARCH_END)
            row["sealed"] = seal(rec)
        except Exception as e:                                # noqa: BLE001  a failed run is recorded and not repeated
            row["sealed"] = seal({"primary": {"kind": s["kind"], "not_run": f"the confirmation run failed: {type(e).__name__}"}, "secondary": {}})
            row["failed"] = type(e).__name__
        _append(ledger, row)
        done.append(s["name"])
    return done


def adjust(p: list[float]) -> tuple[list[float], list[float]]:
    """(Holm-adjusted, Benjamini-Hochberg-adjusted) p-values, in the order given."""
    m, order = len(p), np.argsort(p)
    holm, bh = np.empty(m), np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        holm[i] = running
    running = 1.0
    for rank, i in reversed(list(enumerate(order))):
        running = min(running, m * p[i] / (rank + 1))
        bh[i] = running
    return holm.tolist(), bh.tolist()


def reading(s: dict, c: dict, changed: bool) -> dict:
    """One strategy's confirmation against its search: the one-sided p-value in the direction of the search estimate (1 when the
    confirmation did not run), and whether the confirmation contradicts the search (the opposite sign with a two-sided p below
    0.05, or estimates further apart than 1.96 standard errors of their difference)."""
    es, ec = s.get("estimate"), c.get("estimate")
    if es is None or ec is None or c.get("p_value") is None or not es:
        return {"p_one_sided": 1.0, "same_sign": None, "contradicted": False, "signal_changed": changed}
    same = bool(np.sign(es) == np.sign(ec))
    p1 = c["p_value"] / 2 if same else 1 - c["p_value"] / 2
    apart = s.get("se") is not None and c.get("se") is not None and abs(ec - es) > 1.96 * float(np.hypot(s["se"], c["se"]))
    return {"p_one_sided": float(p1), "same_sign": same, "contradicted": bool((not same and c["p_value"] < 0.05) or apart),
            "signal_changed": changed}


def report(explore: Path, local: Path) -> tuple[str, list[dict]]:
    """(Markdown, rows). The corrected family is every ledger strategy that names no seen result and is no placebo or reference;
    its p-values are one-sided in the direction of the search estimate, a confirmation that did not run counts with p = 1, and
    Holm's correction over the family decides `replicated` (below 0.05, and the signals of the search rows unchanged). The others
    are listed without a correction and without a verdict. Then the search runs and the statistics examined, per family."""
    trials, rows = _lines(explore / "trials.jsonl"), []
    for row in _lines(local / "ledger.jsonl"):
        rec = unseal(row["sealed"])
        c, s = _brief(rec["primary"]), row["search_primary"]
        changed = bool(row.get("signals_of_search_rows", {}).get("differ"))
        rows.append({"name": row["name"], "family": row["family"], "kind": row["kind"], "seen": row.get("seen", ""),
                     "sha256": row["sha256"], "search": s, "confirm": c, "confirm_ci95": rec["primary"].get("ci95"),
                     "signals_of_search_rows": row.get("signals_of_search_rows"), "failed": row.get("failed"),
                     "in_family": _in_family(row), **reading(s, c, changed), "confirm_full": rec})
    fam = [r for r in rows if r["in_family"]]
    holm, bh = adjust([r["p_one_sided"] for r in fam]) if fam else ([], [])
    for r, h, b in zip(fam, holm, bh):
        r.update(holm=_f(h), bh=_f(b))
    for r in rows:
        r["verdict"] = ("no verdict (seen result)" if r["seen"] else "no verdict (outside the family)") if not r["in_family"] else \
            "signal changes with later data" if r["signal_changed"] else "replicated" if r["holm"] < 0.05 else \
            "contradicted" if r["contradicted"] else "inconclusive"
    num = lambda v, k=3: "" if v is None else f"{v:+.{k}f}"          # noqa: E731
    pv = lambda v: "" if v is None else f"{v:.4f}"                    # noqa: E731

    def table(sel: list[dict], corrected: bool) -> list[str]:
        head = "| Strategy | Family | Kind | Search estimate | Search t | Confirm estimate | Confirm 95% interval | Confirm t | n or days | p, one-sided |"
        md = [head + (" Holm p | BH p | Reading |" if corrected else " Reading |"),
              "|---|---|---|---:|---:|---:|---|---:|---:|---:|" + ("---:|---:|---|" if corrected else "---|")]
        for r in sorted(sel, key=lambda r: r["p_one_sided"]):
            s, c, ci = r["search"], r["confirm"], r["confirm_ci95"]
            size = c.get("n") or c.get("days") or ""
            why = f" ({c['not_run']})" if "not_run" in c else ""
            md.append(f"| `{r['name']}` | {r['family']} | {r['kind']} | {num(s.get('estimate'), 4)} | {num(s.get('t'), 2)} | "
                      f"{num(c.get('estimate'), 4)} | {'' if not ci else f'{ci[0]:+.4f} to {ci[1]:+.4f}'} | {num(c.get('t'), 2)} | {size} | {pv(r['p_one_sided'])} | "
                      + (f"{pv(r.get('holm'))} | {pv(r.get('bh'))} | " if corrected else "") + f"{r['verdict']}{why} |")
        return md
    md = ["### The corrected family", "", *table(fam, True), "",
          f"Strategies in the family: {len(fam)}; replicated: {sum(r['verdict'] == 'replicated' for r in fam)}; contradicted: "
          f"{sum(r['verdict'] == 'contradicted' for r in fam)}; inconclusive: {sum(r['verdict'] == 'inconclusive' for r in fam)}.", "",
          "### Outside the family (a seen result, a placebo or the reference line): no correction and no verdict", "",
          *table([r for r in rows if not r["in_family"]], False), ""]
    if trials:
        t = pd.DataFrame(trials)
        for col in ("family", "secondary", "error"):
            if col not in t:
                t[col] = None
        t["family"] = t.family.fillna("(failed before its family was read)")
        t["stats"] = [1 + len(x) if isinstance(x, dict) else 0 for x in t.secondary]
        t["failed"] = t.error.notna()
        g = t.groupby("family").agg(runs=("name", "size"), failed=("failed", "sum"), files=("sha256", "nunique"),
                                    names=("name", "nunique"), stats=("stats", "sum"))
        md += ["### What the search tried", "", "| Family | Search runs | of which failed | Distinct files | Strategy names | Statistics examined |",
               "|---|---:|---:|---:|---:|---:|", *[f"| {k} | {v.runs} | {v.failed} | {v.files} | {v.names} | {v.stats} |" for k, v in g.iterrows()],
               f"| all | {len(t)} | {int(t.failed.sum())} | {t.sha256.nunique()} | {t.name.nunique()} | {int(t.stats.sum())} |", ""]
    return "\n".join(md) + "\n", rows


# ---- the local caches ---------------------------------------------------------------------------------------------------------------
def _write(d: Path, claims: pd.DataFrame, prices: dict, F: pd.DataFrame, links: pd.DataFrame, meta: dict) -> None:
    d.mkdir(parents=True, exist_ok=True)
    claims.reset_index(drop=True).to_parquet(d / "claims.parquet")
    rows = [pd.DataFrame({"cik": cik, "permno": p, "day": s.index, "ret": s.to_numpy(float), "delist": s.index.isin(list(flagged))})
            for cik, by in prices.items() for p, (s, flagged) in by.items() if len(s)]
    pd.concat(rows, ignore_index=True).to_parquet(d / "returns.parquet")
    F.to_parquet(d / "factors.parquet")
    links.to_parquet(d / "links.parquet")
    (d / "cache.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")


def build(events: Path, frozen_run: Path, crsp_dir: Path, factors_dir: Path, link_paths: list[str], predictions: Path,
          local: Path, search_only: bool = False) -> dict:
    """Write the caches of the development claims with `p_families` and a resolving release. `full/`: every claim (the event
    table's columns, the size control, the three-day abnormal returns of Test 1, and from the M4-15 run's predictions the verdict
    `y`, its `resolved_at` and three other rolling-fold probabilities), returns, factors and links. `search/`: the same, cut at
    SEARCH_END exactly as search mode cuts it, so that nothing later is on disk for a search run. `search_only` leaves `full/` out."""
    if local.resolve().is_relative_to(REPO) and not te._git(REPO, "check-ignore", str(local.resolve())):
        raise Stop(f"{local} is inside the repository and not ignored by git (it receives licensed returns)")
    ev, m = tt.read_events(events, events.with_name("manifest.json"))
    d = ev[(ev.split == "development") & ev.p_families.notna()].copy()
    if (pd.to_datetime(d.t0_date) >= HELDOUT_START).any():
        raise Stop("a development row is issued from 2025-01-01")
    no_release = int((d.status != "ok").sum())
    d = d[d.status == "ok"].copy()
    processed = REPO / json.loads((frozen_run / "run.json").read_text())["inputs"]["processed_dir"]
    d["log_revenue_q"] = tt.controls(d, pd.read_parquet(processed / "fin_periods.parquet"), None).log_revenue_q
    prices, folders = tt.read_returns(crsp_dir, d.cik.unique())
    F, folder = tt.read_factors(factors_dir)
    cal = sessions.Sessions()
    d["car"] = tt.abnormal_returns(d, prices, F, cal, "ff3").car
    d["car_mkt"] = tt.abnormal_returns(d, prices, F, cal, "market_adjusted").car
    P = pd.read_parquet(predictions, columns=["proposition_id", "family", "fold", "t0_date", "resolved_at", "y", te.FAMILY_P,
                                              *MODEL_COLUMNS]).set_index("proposition_id")
    P = P.loc[d.claim_id]
    if (not np.allclose(P[te.FAMILY_P].to_numpy(float), d.p_families.to_numpy(float), rtol=0, atol=1e-12)
            or (P.family.to_numpy() != d.family.to_numpy()).any() or (P.fold.to_numpy() != pd.to_datetime(d.t0_date).dt.year.to_numpy()).any()):
        raise Stop(f"{predictions} is not the run the event table's p_families came from")
    d["y"], d["resolved_at"] = P.y.to_numpy(float), pd.to_datetime(P.resolved_at).dt.tz_localize(None).dt.normalize().to_numpy()
    d["y_known"] = np.maximum(pd.to_datetime(d.day2).to_numpy("datetime64[ns]"), pd.to_datetime(d.resolved_at).to_numpy("datetime64[ns]"))
    d["event_entry_day"] = d.groupby(["cik", "t0_date"]).entry_day.transform("max")
    for src, col in MODEL_COLUMNS.items():
        d[col] = P[src].to_numpy(float)
    d = d.rename(columns={"p": "p_a"}).rename(columns={"p_families": "p"})[[*T0_COLUMNS, *OUTCOME_COLUMNS]]
    links = te.read_links(link_paths)
    meta = {"task": "M4-04.10", "events_sha256": m["events"]["sha256"], "claims": int(len(d)), "without_release_left_out": no_release,
            "companies": int(d.cik.nunique()), "factor_folder": folder, "price_files_by_folder": folders,
            "predictions": te._rel(predictions, REPO), "search_end": SEARCH_END.date().isoformat(),
            "confirm_end": CONFIRM_END.date().isoformat()}
    cut = Lab(d, prices, F, links, "search", cal)             # the search cache is what search mode holds, written out
    _write(local / "search", cut._claims, cut._prices, cut._F, cut._links,
           {**meta, "cache": "search", "claims": int(len(cut._claims)), "last_day": cut.end.date().isoformat()})
    if not search_only:
        _write(local / "full", d, prices, F, links, {**meta, "cache": "full"})
    return {**meta, "search_claims": int(len(cut._claims)), "full_written": not search_only}


def check(local: Path, results: Path) -> dict:
    """The caches against the committed numbers: `Lab.car` over day 0 to day +2 equals Test 1's abnormal return for every claim; the
    lab's slope and alpha reproduce V6b (within family) of `results_development.json`; the search cache holds nothing after
    SEARCH_END; no mode but `all` holds a day of the held-out period."""
    frames = Lab.frames("all", local)
    lab = Lab(*frames, "all")
    c = lab.claims
    diff = float((lab.cars(c, "day0", "day2") - c.car).abs().max())
    v6 = json.loads(results.read_text())["pooled"]["within_family"]
    names = ["log_revenue_q"]
    for f in FAMILIES[1:]:
        c[f"family_{f}"] = (c.family == f).astype(float)
        names.append(f"family_{f}")
    b = lab.slope(c, "car", "p", realized="day2", controls=names, standardize=False)
    leg = pd.Series(None, index=c.index, dtype=object)
    for f, g in c.groupby("family"):
        leg.loc[g.index] = tt.leg_of(g.p, v6["tercile_breakpoints"][f])
    a = lab.long_short(c, leg, merge_adjacent=False, min_positions=0)
    want_b, want_a = v6["test1"]["V1"]["b"], v6["test2"]["V1"]["gross"]["alpha_annual"]["coef"]
    sc, sp, sF, sl = Lab.frames("search", local)
    latest = max(x.index.max() for by in sp.values() for x, _ in by.values() if len(x))
    days = [pd.to_datetime(sc[col]).max() for col in ("t0_date", "entry_day", "day0", "day1", "day2", "resolved_at", "y_known")]
    conf = Lab(*frames, "confirm")
    out = {"claims": int(len(c)), "car_max_abs_difference": diff,
           "v6b_test1": {"lab": [b["estimate"], b["se"], b["n"]], "committed": [want_b["coef"], want_b["se"], v6["test1"]["V1"]["claims"]]},
           "v6b_test2": {"lab": [a["estimate"], a["held"]], "committed": [want_a, v6["test2"]["positions"]["held"]]},
           "search_cache": {"claims": int(len(sc)), "last_claim_day": max(days).date().isoformat(), "last_return": latest.date().isoformat(),
                            "last_factor": sF.index.max().date().isoformat(), "last_link_start": sl.start.max().date().isoformat(),
                            "links_with_a_known_end_after_the_cut": int((sl.end > SEARCH_END).sum()),
                            "claims_without_outcome": int(sc.day2.isna().sum())},
           "confirm_mode": {"last_day": conf.end.date().isoformat(), "claims_without_outcome": int(conf._claims.day2.isna().sum())}}
    ok = (diff < 1e-12 and np.isclose(b["estimate"], want_b["coef"], rtol=1e-8) and np.isclose(b["se"], want_b["se"], rtol=1e-8)
          and np.isclose(a["estimate"], want_a, rtol=1e-8) and a["held"] == v6["test2"]["positions"]["held"]
          and max(*days, latest, sF.index.max(), sl.start.max()) <= SEARCH_END and not (sl.end > SEARCH_END).any()
          and conf.end < HELDOUT_START)
    return {**out, "ok": bool(ok)}


# ---- CLI ----------------------------------------------------------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--events", default=str(REPO / "docs/evidence/ms4/trading/events.parquet"))
    b.add_argument("--frozen-run", default=str(REPO / "ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1"))
    b.add_argument("--crsp-dir", default=str(REPO / "ingest_outputs/raw_cache/raw/crsp"))
    b.add_argument("--factors-dir", default=str(REPO / "ingest_outputs/raw_cache/raw/kenfrench/factors-daily"))
    b.add_argument("--links", nargs="*", default=[str(REPO / "src/ingest/config/crsp_links.csv"), str(REPO / "src/ingest/config/crsp_links_d25.csv")])
    b.add_argument("--family-predictions", default=str(REPO / "ingest_outputs/predict_local/m415_unified_20261124_b/predictions.parquet"))
    b.add_argument("--search-only", action="store_true", help="write the cut cache only: nothing after SEARCH_END on disk")
    c = sub.add_parser("check")
    c.add_argument("--results", default=str(REPO / "docs/evidence/ms4/trading/tests/results_development.json"))
    s = sub.add_parser("search")
    s.add_argument("files", nargs="+")
    s.add_argument("--quiet", action="store_true", help="print the primary result and the look-ahead check only")
    sub.add_parser("confirm")
    r = sub.add_parser("report")
    r.add_argument("--open-ledger", action="store_true", help="required: the ledger is opened once, after the batch of confirmation runs")
    for p in sub.choices.values():
        p.add_argument("--local", default=str(LOCAL))
        p.add_argument("--explore", default=str(EXPLORE), help="the folder of trials.jsonl, tried/, strategies/ and submissions.json")
    a = ap.parse_args(argv)
    local, explore = Path(a.local), Path(a.explore)
    try:
        if a.cmd == "build":
            print(json.dumps(build(Path(a.events), Path(a.frozen_run), Path(a.crsp_dir), Path(a.factors_dir), a.links,
                                   Path(a.family_predictions), local, a.search_only), indent=1))
        elif a.cmd == "check":
            os.environ[OPEN_ENV] = "1"
            res = check(local, Path(a.results))
            print(json.dumps(res, indent=1))
            return 0 if res["ok"] else 1
        elif a.cmd == "search":
            frames, failed = Lab.frames("search", local), 0
            for f in a.files:
                try:
                    rec = search_one(f, frames, explore, local)
                except Exception as e:                        # noqa: BLE001  the other files of the call still run
                    print(f"FAILED {Path(f).name}: {type(e).__name__}: {e}", file=sys.stderr)
                    failed += 1
                    continue
                show = {k: rec[k] for k in ("name", "family", "kind", "seen", "sha256", "seconds")}
                show["primary"] = _brief(rec["primary"]) if a.quiet else rec["primary"]
                show["lookahead"] = rec["lookahead"]
                if not a.quiet:
                    show["secondary"] = rec["secondary"]
                print(json.dumps(show, indent=1), flush=True)
            return 1 if failed else 0
        elif a.cmd == "confirm":
            for name in confirm(explore, local):
                print(f"recorded {name} (sealed; no number is shown before the ledger is opened)")
        elif a.cmd == "report":
            if not a.open_ledger:
                raise Stop("the ledger is opened once, after the batch of confirmation runs: pass --open-ledger to do it")
            md, rows = report(explore, local)
            explore.mkdir(parents=True, exist_ok=True)
            (explore / "ledger_opened.json").write_text(json.dumps(plain(rows), indent=1, sort_keys=True) + "\n")
            (explore / "report.md").write_text(md)
            print(md)
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
