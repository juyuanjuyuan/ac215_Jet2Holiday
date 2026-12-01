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

Mechanical checks stand next to the review of each file. `search` runs the file again on labs cut at PIT_CUTS (two days inside a
year, a quarter and a month, so that a statistic over a calendar block is seen to change) and requires that every row dated on or
before the cut gets the same signal, that the same rows are handed to the measures, and that the same measure call is the
primary. `confirm` requires the same between the search run and the confirmation run, and between the confirmation run and two
labs cut inside the confirmation period. A measure also stops when an outcome column no longer holds the lab's own values, when
`realized` is not the day that outcome became public, and when a result was changed after the lab returned it.

Licensed data (ADR-0003): the caches of `build` hold CRSP returns and stay under `ingest_outputs/` (gitignored). The trial log and
the ledger hold statistics only. No held-out row is read: `build` and `Lab` stop on a row that is not a development claim, and no
mode holds a day from 2025-01-01 on (`all`, for `check` only, excepted).

    uv run --project src/eval --frozen python -m src.eval.trading_lab build [--search-only]
    uv run --project src/eval --frozen python -m src.eval.trading_lab check      # the full cache against the committed V6 numbers
    uv run --project src/eval --frozen python -m src.eval.trading_lab search docs/evidence/ms4/trading/exploration/strategies/x.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab trials     # the search runs so far (the trial log only)
    uv run --project src/eval --frozen python -m src.eval.trading_lab confirm    # the committed submissions.json, once
    uv run --project src/eval --frozen python -m src.eval.trading_lab report --open-ledger
"""
from __future__ import annotations

import argparse
import ast
import base64
import contextlib
import ctypes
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
import warnings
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
# The cuts of the look-ahead check. On purpose not the end of a year, a quarter, a month or a week: a statistic over a calendar
# block of issue (a z-score within the issue year, a rank within a walk_forward block) must be seen to change.
PIT_CUTS = (pd.Timestamp("2021-08-17"), pd.Timestamp("2020-10-13"))
CONFIRM_CUTS = (pd.Timestamp("2024-03-13"), pd.Timestamp("2023-08-16"))   # the same check inside the confirmation period
HALF_DAY = pd.Timestamp("2020-12-31")                      # `lab.early`: a fixed day, so that a half does not move with the lab's end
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
EVENT_OUTCOME_COLUMNS = ["first_day0", "first_day2", "car_first", "car_mkt_first", "resolved_claims", "last_day2", "car_mean"]
RETURN_COLUMNS = ["car", "car_mkt", "car_first", "car_mkt_first", "car_mean"]   # what a primary slope may explain, with `cars` columns
# The day column on which each outcome column became public: the only `realized` a measure or a history accepts for it.
PUBLIC_FROM = {**{c: "day2" for c in RELEASE_COLUMNS}, **{c: "y_known" for c in VERDICT_COLUMNS},
               "first_day0": "first_day2", "first_day2": "first_day2", "car_first": "first_day2", "car_mkt_first": "first_day2",
               "resolved_claims": None,
               "last_day2": "last_day2", "car_mean": "last_day2"}
DAY_COLUMNS = ["t0_date", "entry_day", "event_entry_day", "period_end", "day0", "day1", "day2", "resolved_at", "y_known"]
LEGS = tt.LEGS
KINDS = ("slope", "alpha", "event")                       # event: a description of the release, never a strategy
PRIMARY_OF = {"slope": "slope", "alpha": "alpha", "event": "reaction"}
OUTSIDE_FAMILY = ("placebo", "reference")                  # strategy families that never enter the corrected family of tests
CAP = 12                                                   # at most this many strategies in the corrected family
MIN_POSITIONS = 10                                         # a session enters an alpha when each leg in use holds this many
CAR_MODELS = ("ff3", "ff3b", "market", "raw")
ABNORMAL = ("ff3", "ff3b", "market")                       # the models whose return a primary slope may explain
LONG_WINDOW = 5                                            # sessions: beyond this a named outcome may not use model `ff3`
ALLOWED_IMPORTS = {"numpy", "pandas", "scipy", "sklearn", "lightgbm", "math", "itertools", "functools", "collections", "warnings",
                   "typing", "dataclasses", "datetime", "re", "statistics", "bisect", "operator", "__future__"}
FORBIDDEN_SUBMODULES = {"io", "datasets", "externals", "compat", "testing"}
FORBIDDEN_NAMES = {"open", "eval", "exec", "compile", "globals", "locals", "getattr", "setattr", "delattr", "hasattr", "vars", "dir",
                   "type", "input", "breakpoint", "SEARCH_END", "Lab", "SystemExit", "KeyboardInterrupt", "exit", "quit"}
FORBIDDEN_ATTRS = {"system", "environ", "load", "loadtxt", "genfromtxt", "fromfile", "memmap", "open_memmap", "tofile", "save",
                   "savetxt", "savez", "savez_compressed", "dump", "os", "sys", "Path", "frames", "eval", "to_parquet", "to_csv",
                   "to_pickle", "to_json", "to_excel", "to_hdf", "to_feather", "to_orc", "to_stata", "to_sql", "to_html", "to_xml",
                   "to_markdown", "to_clipboard", "to_string", "to_latex"}
FORBIDDEN_TEXT = ("ingest_outputs", ".parquet", ".csv", "trading_local", ".jsonl")
YEAR_TEXT = re.compile(r"(?<!\d)20[12]\d(?!\d)")            # a year or a date written into the code of a strategy
YEAR_NUMBERS = range(2015, 2027)
TEXT_NAMES = ("NAME", "FAMILY", "KIND", "SEEN", "PARENT", "DESCRIPTION")   # module texts the code checks of `guard` leave alone
BRIEF = ("kind", "estimate", "se", "t", "p_value", "dof", "n", "clusters", "days", "held", "legs_in_use", "y", "x", "x_sd",
         "realized", "cluster", "standardize", "fe", "absolute", "cost_bps", "factors", "min_positions", "not_run")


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

    FAMILIES, T0_COLUMNS, OUTCOME_COLUMNS, EVENT_OUTCOME_COLUMNS, RETURN_COLUMNS = (       # tuples: `list(lab.T0_COLUMNS)` to edit
        tuple(FAMILIES), tuple(T0_COLUMNS), tuple(OUTCOME_COLUMNS), tuple(EVENT_OUTCOME_COLUMNS), tuple(RETURN_COLUMNS))

    def __init__(self, claims: pd.DataFrame, prices: dict, F: pd.DataFrame, links: pd.DataFrame, mode: str,
                 cal: sessions.Sessions | None = None, cut=None):
        if mode not in MODES:
            raise Stop(f"unknown mode {mode!r}")
        if mode != "search" and os.environ.get(OPEN_ENV) != "1":
            raise Stop(f"mode {mode!r} is opened by the `confirm` and `check` commands only")
        cut = None if cut is None else pd.Timestamp(cut)
        if cut is not None and not (cut <= SEARCH_END if mode == "search" else mode == "confirm" and SEARCH_END < cut <= CONFIRM_END):
            raise Stop("an earlier cut lies inside the period of its mode (search or confirm)")
        c = claims.copy()
        for col in DAY_COLUMNS:
            c[col] = pd.to_datetime(c[col])
        if c.t0_date.isna().any() or (c.t0_date >= HELDOUT_START).any():
            raise Stop("the lab holds development claims only: a claim has no t0 or is issued from 2025-01-01")
        self.cal = cal or sessions.Sessions()
        self._days = self.cal.days
        last = min(F.index.max(), max(s.index.max() for by in prices.values() for s, _ in by.values() if len(s)))
        limit = cut if cut is not None else {"search": SEARCH_END, "confirm": CONFIRM_END, "all": last}[mode]
        self._mode, self.end = mode, self._days[self._days <= min(limit, last)][-1]      # the lab's last day: a session
        if mode == "search" or cut is not None:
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
        self._issued, self._signals, self._car_names, self._daily, self._events = [], [], {}, set(), None

    # -- loading ----------------------------------------------------------------------------------------------------------------
    @staticmethod
    def frames(mode: str = "search", local: str | Path = LOCAL) -> tuple:
        """(claims, prices, factors, links) of the cache a mode reads: `search` the cache cut at SEARCH_END, the others the full one."""
        d = Path(local) / ("search" if mode == "search" else "full")
        if mode != "search" and os.environ.get(OPEN_ENV) != "1":
            raise Stop("the full cache is read by the `confirm` and `check` commands only")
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

    def early(self, df: pd.DataFrame, t0: str = "t0_date") -> pd.Series:
        """True for the rows dated on or before a fixed day in the middle of the search period (the same day in every lab), for
        a stability check on two halves: `df[lab.early(df)]` and `df[~lab.early(df)]`."""
        self._need(df, [t0])
        return pd.to_datetime(df[t0]) <= HALF_DAY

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
        (market-adjusted with fewer than 120 returns there); `ff3b`: the same betas without the intercept, (r - rf) - b'F;
        `market`: r - (Mkt-RF + RF); `raw`: r - rf. NaN when a session of the window has no return or lies after the lab's last
        day, or the company has no security. `ff3` charges every session of the window with the stock's mean abnormal return of
        the year before: right for three sessions, and over 20 sessions a return that falls 4.5 pp per standard deviation of
        that year's return whatever the signal. For a window longer than five sessions use `ff3b` or `market`."""
        if model not in CAR_MODELS:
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
        if model in ("ff3", "ff3b") and i + te.EST_FIRST >= 0:
            est = s[(s.index >= self._days[i + te.EST_FIRST]) & (s.index <= self._days[i + te.EST_LAST])]
            fe = self._F.reindex(est.index)
            if len(est) >= te.EST_MIN and not fe[[*tt.FF3, "rf"]].isna().to_numpy().any():
                X = np.column_stack([np.ones(len(est)), fe[tt.FF3].to_numpy()])
                coef = np.linalg.lstsq(X, est.to_numpy(float) - fe.rf.to_numpy(), rcond=None)[0]
                if model == "ff3b":
                    return float(((r - f.rf.to_numpy()) - f[tt.FF3].to_numpy() @ coef[1:]).sum())
                return float(((r - f.rf.to_numpy()) - np.column_stack([np.ones(len(win)), f[tt.FF3].to_numpy()]) @ coef).sum())
        return float((r - f.mktrf.to_numpy() - f.rf.to_numpy()).sum())

    def cars(self, df: pd.DataFrame, first: str, last: str, model: str = "ff3", name: str | None = None) -> pd.Series:
        """`car` for each row of `df` (columns `cik` and the two day columns named). With `name`, the lab notes that the column of
        that name is this return, public from its `last` day: it is then an outcome for the helpers, `realized` must be `last`,
        and the frame must keep `cik` and the two day columns (a measure checks that the column still holds these values). A
        primary slope may explain only `car`, `car_mkt`, `car_first`, `car_mean` or such a column with model `ff3`, `ff3b` or
        `market`. A named window longer than five sessions cannot use `ff3` (see `car`): `ff3b` or `market`."""
        self._need(df, ["cik", first, last])
        if name:
            if name in PUBLIC_FROM or name in T0_COLUMNS or self._car_names.get(name, (first, last, model)) != (first, last, model):
                raise Stop(f"the name {name!r} is a column of the lab or already names another window: choose another name")
            ns = self._days.to_numpy("datetime64[ns]")
            a, b = (pd.to_datetime(df[col]).dt.normalize().to_numpy("datetime64[ns]") for col in (first, last))
            span = (np.searchsorted(ns, b, side="right") - np.searchsorted(ns, a, side="left"))[~(np.isnat(a) | np.isnat(b))]
            if model == "ff3" and len(span) and np.median(span) > LONG_WINDOW:
                raise Stop(f"the outcome {name!r} is a window of {int(np.median(span))} sessions: model \"ff3\" charges each of them with "
                           "the stock's mean abnormal return of the year before; use model=\"ff3b\" (the same betas, no intercept) "
                           "or \"market\"")
            self._car_names[name] = (first, last, model)
        return pd.Series([self.car(c, a, b, model) for c, a, b in zip(df.cik, df[first], df[last])], index=df.index, dtype=float)

    def _public(self, col: str) -> str | None:
        """The day column on which the outcome column `col` became public; None when `col` is not an outcome the lab knows."""
        return self._car_names[col][1] if col in self._car_names else PUBLIC_FROM.get(col)

    def _is_outcome(self, col: str) -> bool:
        return col in PUBLIC_FROM or col in self._car_names

    def _realized(self, col: str, realized: str, what: str) -> None:
        want = self._public(col)
        if want is not None and realized != want:
            raise Stop(f"{what}: the outcome {col!r} became public on {want!r}, so realized must be {want!r}, not {realized!r}")

    def _own_values(self, df: pd.DataFrame, col: str, idc: str) -> None:
        """Stop when an outcome column of the lab no longer holds the lab's own values on the rows of `df` (it was overwritten,
        clipped or emptied on some rows: select rows on what is known at t0 instead)."""
        if col in self._car_names:
            first, last, model = self._car_names[col]
            self._need(df, ["cik", first, last])
            want = np.array([self.car(c, a, b, model) for c, a, b in zip(df.cik, df[first], df[last])], dtype=float)
        elif col in ("car", "car_mkt", "y") and idc == "claim_id":
            want = self._claims.set_index("claim_id")[col].reindex(df[idc]).to_numpy(float)
        elif col in ("car_first", "car_mkt_first", "car_mean") and idc == "event_id":
            want = self.events().set_index("event_id")[col].reindex(df[idc]).to_numpy(float)
        else:
            return
        if not np.allclose(df[col].to_numpy(float), want, rtol=1e-9, atol=1e-12, equal_nan=True):
            raise Stop(f"the column {col!r} no longer holds the lab's values: an outcome is used as the lab gives it "
                       "(build a new column under another name; select rows on what is known at t0)")

    @staticmethod
    def _need(df: pd.DataFrame, cols) -> None:
        missing = [c for c in cols if c not in df.columns]
        if missing:
            raise Stop(f"the frame has no column {missing} (a frame of your own needs t0=<the day of the signal> and id=; for "
                       "lab.events() use realized or last=\"first_day2\")")

    # -- the claims of one company-day of issue -----------------------------------------------------------------------------------
    def events(self) -> pd.DataFrame:
        """One row per company and t0 date: what was issued that day, among the claims the lab holds (a claim is a row only if it
        was later resolved: the counts are counts of those). Known at t0, once the last filing of the day is in: `entry_day` (the
        latest of its claims), `n_claims`, `n_families`, `p_mean`, `p_min`, `p_max`, per family `p_<family>` (the mean probability,
        NaN when the family is absent) and `n_<family>`, `log_revenue_q`, `company_group`. Outcomes, last in the frame
        (EVENT_OUTCOME_COLUMNS): `first_day0`, `first_day2`, `car_first` (the earliest resolving release among its claims that the
        lab holds, and its abnormal return), `resolved_claims` (how many of its claims have a release in the lab), `last_day2` and
        `car_mean` (the mean over its distinct releases; both empty unless every claim of the day is resolved in the lab);
        `car_mkt_first`, the market-adjusted return of the first release."""
        if self._events is not None:
            return self._events.copy()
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
        ev["first_day0"], ev["first_day2"], ev["car_first"], ev["car_mkt_first"] = first.day0, first.day2, first.car, first.car_mkt
        ev["resolved_claims"] = g.day2.count()
        done = ev.resolved_claims == ev.n_claims
        ev["last_day2"] = g.day2.max().where(done)
        ev["car_mean"] = rel.groupby(["cik", "t0_date"]).car.mean().reindex(ev.index).where(done)
        ev = ev.reset_index()
        ev.insert(0, "event_id", ev.cik + "@" + ev.t0_date.dt.strftime("%Y-%m-%d"))
        self._events = ev
        return ev.copy()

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
        if self._is_outcome(col):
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
        row itself. `realized` is the day the value became public: `day2` for `car`, `y_known` for `y`, `first_day2` for
        `car_first`, the `last` column of a `lab.cars(..., name=)` column (another day stops). NaN with fewer than `min_history`
        such rows; `count` is the number of such rows whatever `min_history` is."""
        fns = {"mean": lambda x, h: np.full(len(x), h.mean()), "sum": lambda x, h: np.full(len(x), h.sum()),
               "count": lambda x, h: np.full(len(x), float(len(h))),
               "std": lambda x, h: np.full(len(x), h.std(ddof=1) if len(h) > 1 else np.nan)}
        if stat not in fns:
            raise Stop(f"unknown stat {stat!r}")
        self._realized(col, realized, "pit_history")
        out = self._pit(df, col, by, t0, realized, lookback_days, 1 if stat == "count" else min_history, fns[stat])
        return pd.Series(np.where(np.isnan(out), 0.0, out) if stat == "count" else out, index=df.index)

    def walk_forward(self, df: pd.DataFrame, fit_predict, *, realized: str, t0: str = "t0_date", freq: str = "Y",
                     min_train: int = 200) -> pd.Series:
        """Out-of-sample predictions, block by block (`freq`: calendar years `Y`, quarters `Q` or months `M` of `t0`). For a block,
        `fit_predict(train, test)` gets as `train` the rows whose `realized` day is strictly before the block's first day and as
        `test` the block's rows with every outcome column emptied, and returns one number per test row (an array in the order of
        `test`, or a Series on `test`'s index). `realized` is the day the training target became public (`day2` for `car`,
        `y_known` for `y`, the last day of your own window). In `train`, an outcome column the lab knows is emptied on the rows
        where its own public day is not before the block (with `realized="day2"`, a `y` that became known later is not there).
        A block with fewer than `min_train` training rows stays NaN."""
        self._need(df, [t0, realized])
        known = {c: self._public(c) for c in df.columns if self._is_outcome(c) and self._public(c) != realized}
        self._need(df, sorted({d for d in known.values() if d}))
        if not df.index.is_unique:
            raise Stop("walk_forward needs a frame with a unique index (reset_index(drop=True) after a merge or concat)")
        t, r = pd.to_datetime(df[t0]), pd.to_datetime(df[realized])
        blocks = t.dt.to_period(freq)
        hidden = [c for c in df.columns if self._is_outcome(c) or c == realized]
        empty = lambda s: pd.NaT if s.dtype.kind == "M" else None if s.dtype == object else np.nan     # noqa: E731
        out = pd.Series(np.nan, index=df.index, dtype=float)
        for b in sorted(blocks.dropna().unique()):
            train, test = df[(r < b.start_time).to_numpy()], df[(blocks == b).to_numpy()].copy()
            if len(train) < min_train or test.empty:
                continue
            if known:
                train = train.copy()
                for col, day in known.items():
                    late = pd.Series(True, index=train.index) if day is None else ~(pd.to_datetime(train[day]) < b.start_time)
                    train[col] = train[col].astype(object).where(~late, None) if train[col].dtype == object else train[col].where(~late)
            for col in hidden:
                test[col] = empty(test[col])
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

    def _record(self, measure: str, name: str, ids, t0, values, last=None) -> None:
        """What a measure was handed, for the look-ahead check: per row its id, the day its signal was complete, the signal, and
        for a position the last day it is held (None: to the lab's last day)."""
        self._signals.append({"measure": measure, "name": name, "ids": list(ids), "t0": list(pd.to_datetime(pd.Series(t0))),
                              "values": list(values), "last": None if last is None else list(pd.to_datetime(pd.Series(last)))})

    def _issue(self, result: dict) -> dict:
        """Note a result the lab returns, with its text as issued: a strategy returns results unchanged."""
        self._issued.append((result, json.dumps(plain(result), sort_keys=True)))
        return result

    # -- measure 1: a slope -------------------------------------------------------------------------------------------------------
    def slope(self, df: pd.DataFrame, y: str, x: str, *, realized: str, controls: list[str] | tuple = (), id: str | None = None,
              t0: str = "t0_date", cluster: str = "cik", standardize: bool = True, fe: str | None = None) -> dict:
        """Least squares of `y` on `x` and the controls, errors clustered by `cluster` (Test 1's estimator). `realized` names the
        day each row's `y` became public (`day2` for `car`, `y_known` for `y`, `first_day2` for `car_first`, the `last` column of
        a `lab.cars(..., name=)` column; another day stops). `t0` names the day each row's signal `x` was complete: the look-ahead
        check compares the rows dated on or before its cuts. Rows counted: those with `y`, `x`, a cluster and a realised day; in
        confirmation mode only those realised after the search's last day; never a row whose outcome was realised on or before
        its `t0` (the signal could hold it: `rows_realised_before_the_signal`). With `standardize`, the estimate is the change in `y`
        for one standard deviation of `x` (over the rows used). A missing control is 0 with an indicator column; controls are
        scaled to unit standard deviation (the estimate does not depend on their units). With `fe` (`"M"`, `"Q"` or `"Y"`), the
        outcome, the signal and the controls are taken as deviations from their mean over the rows realised in the same
        calendar month, quarter or year: a slope within the period, which a shock common to bunched outcome days cannot move
        (the unit stays one standard deviation of `x` over all rows used). Pass every row: the measure leaves out what it cannot
        use, and a frame filtered on an outcome fails the look-ahead check."""
        return self._fit("slope", df, y, x, realized, controls, id, t0, cluster, standardize, fe, False)

    def reaction(self, df: pd.DataFrame, y: str, x: str, *, realized: str, controls: list[str] | tuple = (), id: str | None = None,
                 t0: str = "t0_date", cluster: str = "cik", standardize: bool = True, fe: str | None = None,
                 absolute: bool = False) -> dict:
        """A DESCRIPTION of the release, never a strategy: the same least squares as `slope`, but the rows whose outcome was
        realised on or before the day their signal was complete are counted. It asks how the return of a release goes with what
        became known at it (the verdict against the probability: `x` built from `y` and `p`, dated `t0="y_known"`), which no
        position can trade. With `absolute`, the outcome is the size of the return, |y| (does a near-certain claim move the price
        less?). In confirmation mode it counts the rows the search could not see: those whose outcome or signal became known
        after the search's last day. The primary of a file of KIND `event`, which is confirmed outside the corrected family."""
        return self._fit("reaction", df, y, x, realized, controls, id, t0, cluster, standardize, fe, True, absolute)

    def _fit(self, kind: str, df: pd.DataFrame, y: str, x: str, realized: str, controls, id, t0: str, cluster: str,
             standardize: bool, fe, contemporaneous: bool, absolute: bool = False) -> dict:
        if fe not in (None, "M", "Q", "Y"):
            raise Stop(f"unknown fe {fe!r}: None, \"M\", \"Q\" or \"Y\"")
        self._need(df, [y, x, realized, t0, cluster, *controls])
        idc = self._id(df, id)
        self._realized(y, realized, kind)
        self._own_values(df, y, idc)
        if self._is_outcome(x) or any(self._is_outcome(c) for c in controls):
            raise Stop("an outcome column cannot be the signal or a control as it stands: build the signal under another name")
        self._record(kind, x, df[idc], df[t0], df[x].to_numpy(float))
        when = self._on_or_before(df[realized])               # a day that is no session counts as the session before it
        have = df[y].notna() & when.notna()
        if (when[df[y].notna()] > self.end).any() or (df[y].notna() & when.isna()).any():
            raise Stop(f"a row has an outcome {y!r} but its realised day {realized!r} is missing or after the lab's last day")
        day = pd.to_datetime(df[t0]).dt.normalize()
        known = when.where(~(day > when), day) if contemporaneous else when      # the day both the outcome and the signal are known
        period = (known > SEARCH_END) if self._mode == "confirm" else pd.Series(True, index=df.index)
        early = pd.Series(False, index=df.index) if contemporaneous else have & day.notna() & ~(when > day)   # realised by the signal
        keep = (have & period & ~early & df[x].notna() & df[cluster].notna()).to_numpy()
        d = df[keep]
        out = {"kind": kind, "y": y, "x": x, "realized": realized, "cluster": cluster, "standardize": bool(standardize), "fe": fe,
               "controls": list(controls), "rows": int(len(df)),
               "rows_without_y": int((~have).sum()), "rows_without_x": int((have & period & df[x].isna()).sum()),
               "rows_outside_the_period": int((have & ~period).sum()), "rows_realised_before_the_signal": int((have & period & early).sum()),
               "n": int(len(d)), "clusters": int(d[cluster].nunique())}
        if kind == "reaction":
            out["absolute"] = bool(absolute)
        sd = float(d[x].std(ddof=1)) if len(d) > 1 else 0.0
        if out["clusters"] < 10 or len(d) < 30 + 2 * len(controls) or not sd > 0:
            return self._issue({**out, "not_run": "fewer than 10 clusters, too few rows, or a signal that does not vary"})
        z = d.assign(x_=(d[x].to_numpy(float) - d[x].mean()) / (sd if standardize else 1.0))
        for c in controls:
            s = float(z[c].std(ddof=1))
            z[c] = (z[c] - z[c].mean()) / s if s > 0 else z[c] * 0.0
        yv = np.abs(d[y].to_numpy(float)) if absolute else d[y].to_numpy(float)
        y_mean, y_sd = _f(yv.mean()), _f(yv.std(ddof=1))
        if fe:
            codes = pd.factorize(pd.PeriodIndex(when.to_numpy()[keep], freq=fe))[0]
            for c in ("x_", *controls):
                z[c] = z[c] - z[c].groupby(codes).transform("mean")
            yv = yv - pd.Series(yv).groupby(codes).transform("mean").to_numpy()
            out["periods"] = int(codes.max() + 1)
        try:
            X, cols, dropped = tt.design(z, "x_", list(controls))
        except Stop as e:
            return self._issue({**out, "not_run": str(e)})
        beta, se, g = tt.ols_cluster(yv, X, d[cluster].to_numpy())
        q, u = float(stats.t.ppf(0.975, g - 1)), yv - X @ beta
        return self._issue({
            **out, "estimate": _f(beta[1]), "se": _f(se[1]), "t": _f(beta[1] / se[1]), "dof": g - 1,
            "p_value": _f(2 * stats.t.sf(abs(beta[1] / se[1]), g - 1)), "ci95": [_f(beta[1] - q * se[1]), _f(beta[1] + q * se[1])],
            "unit": f"{'|' + y + '|' if absolute else y} per {'standard deviation' if standardize else 'unit'} of {x}", "x_sd": _f(sd), "y_mean": y_mean,
            "y_sd": y_sd, "r2": _f(1 - (u @ u) / ((yv - yv.mean()) @ (yv - yv.mean()))), "controls_left_out": dropped})

    # -- measure 2: a calendar-time alpha -----------------------------------------------------------------------------------------
    def positions(self, df: pd.DataFrame, leg, *, entry: str = "entry_day", last: str = "day2", id: str | None = None,
                  t0: str = "t0_date", merge_adjacent: bool = True) -> tuple[pd.DataFrame, dict]:
        """(positions, counts) for the rows of `df` whose `leg` (a column name, or a Series on `df`'s own index) is `long` or
        `short`; None or NaN is no position, any other label stops. Pass every row: one without a leg is no position, and a
        frame filtered on an outcome fails the look-ahead check, which compares each row's leg, entry day and last day (as far
        as its cut) for the rows entered on or before the cut. A position is entered at the close of `entry` (the first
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
        self._record("positions", "leg", d.id_, d.entry_.where(d.entry_.notna(), d.t0_),
                     [None if v is None else f"{v}@{e.date() if pd.notna(e) else None}" for v, e in zip(d.leg_, d.entry_)], d.last_)
        d = d[d.leg_.isin(LEGS)]
        if (d.entry_ < d.t0_).any():
            raise Stop(f"a position is entered before its {t0!r} day: the entry column must not be earlier than the signal's day")
        counts = {"rows": int(len(df)), "no_leg": int(len(df) - len(d)), "legs": [k for k in LEGS if (d.leg_ == k).any()],
                  "held": {k: 0 for k in LEGS}, "open_at_end": 0, "ended_with_the_returns": 0, "merged": 0, "not_held": {}}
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
        d = d[d.index > SEARCH_END] if self._mode == "confirm" else d
        self._daily.add(self._print(d))
        return d

    @staticmethod
    def _print(daily: pd.DataFrame) -> int:
        return int(pd.util.hash_pandas_object(daily, index=True).sum())

    def alpha_of(self, daily: pd.DataFrame, cost_bps: float = 0.0, factors: str = "ff3_mom", min_positions: int = MIN_POSITIONS,
                 legs: list[str] | None = None) -> dict:
        """The alpha a year of long minus short net of `cost_bps` a side (`tt.test2`: Newey-West, 5 lags). 1.0 is 100% a year.
        `daily` is a frame `lab.daily` returned, unchanged. A session counts only when every leg in use holds at least
        `min_positions` positions that day; the legs in use are `legs`, or those with a position on some session."""
        return self._issue(self._alpha(daily, cost_bps, factors, min_positions, legs))

    def _alpha(self, daily: pd.DataFrame, cost_bps: float, factors: str, min_positions: int, legs) -> dict:
        if not {"long", "short", "n_long", "n_short", "to_long", "to_short"} <= set(daily.columns) or self._print(daily) not in self._daily:
            raise Stop("alpha_of needs a frame lab.daily returned, unchanged")
        used = [k for k in LEGS if (daily[f"n_{k}"] > 0).any()] if legs is None else [k for k in LEGS if k in legs]
        thick = np.all([daily[f"n_{k}"] >= min_positions for k in used], axis=0) if used else np.zeros(len(daily), bool)
        d = daily[thick]
        out = {"kind": "alpha", "cost_bps": float(cost_bps), "factors": factors, "min_positions": int(min_positions), "days": int(len(d)),
               "days_dropped_thin": int(len(daily) - len(d)), "legs_in_use": used}
        if len(d) < tt.MIN_DAYS:
            return {**out, "not_run": f"fewer than {tt.MIN_DAYS} sessions with {min_positions} positions in each leg in use"}
        r = tt.test2(d, self._F, cost_bps, factors)
        out["mean_annual"] = r["mean_annual"]
        if "not_run" in r:
            return {**out, "not_run": r["not_run"]}
        a = r["alpha_daily"]
        return {**out, "estimate": _f(a["coef"] * tt.ANNUAL), "se": _f(a["se"] * tt.ANNUAL), "t": a["t"],
                "p_value": a["p_value"], "ci95": r["alpha_annual"]["ci95"], "unit": "alpha a year (1.0 is 100%)",
                "first_day": d.index[0].date().isoformat(), "last_day": d.index[-1].date().isoformat(),
                "loadings": {k: v["coef"] for k, v in r["loadings"].items()}}

    def long_short(self, df: pd.DataFrame, leg, *, entry: str = "entry_day", last: str = "day2", id: str | None = None,
                   t0: str = "t0_date", factors: str = "ff3_mom", merge_adjacent: bool = True, min_positions: int = MIN_POSITIONS) -> dict:
        """`positions`, `daily` and `alpha_of` in one call: the gross alpha, with `net_10bps` (estimate, se, t, p_value), `held`
        (positions per leg), `positions` (all counts), the mean positions and the mean daily turnover per leg. The legs in use
        are the legs the labels name (a long-short strategy whose short leg is empty in some period has no session there). The
        primary of a strategy of KIND `alpha` is a result of this call with the default `factors` and `min_positions`."""
        pos, counts = self.positions(df, leg, entry=entry, last=last, id=id, t0=t0, merge_adjacent=merge_adjacent)
        base = {"kind": "alpha", "cost_bps": 0.0, "factors": factors, "min_positions": int(min_positions), "merge_adjacent": bool(merge_adjacent),
                "legs_in_use": counts["legs"], "held": counts["held"], "positions": counts}
        if pos.empty:
            return self._issue({**base, "not_run": "no row is held in a leg"})
        daily = self.daily(pos)
        gross = self._alpha(daily, 0.0, factors, min_positions, counts["legs"])
        net = self._alpha(daily, 10.0, factors, min_positions, counts["legs"])
        return self._issue({**base, **gross, "net_10bps": {k: net.get(k) for k in ("estimate", "se", "t", "p_value")},
                            "mean_positions": {k: _f(daily[f"n_{k}"].mean()) for k in LEGS},
                            "mean_daily_turnover": {k: _f(daily[f"to_{k}"].mean()) for k in LEGS}})


# ---- a strategy file ----------------------------------------------------------------------------------------------------------------
def guard(path: str | Path) -> list[str]:
    """What keeps a file from being a strategy: it may import only numerical libraries, read data only through the lab, write
    nothing, change nothing on the lab, and hold no year or date in its code (dates come from earlier rows at run time). Comments,
    docstrings and the module's texts (DESCRIPTION, SEEN, ...) are not code. It catches accidents, not intent: the boundary is
    the cut cache of search mode and the look-ahead check. Empty: nothing found."""
    tree = ast.parse(Path(path).read_text())
    texts = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None) if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) else None
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
            texts.add(id(body[0].value))
    for node in tree.body:
        if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) and t.id in TEXT_NAMES for t in node.targets):
            texts |= {id(n) for n in ast.walk(node.value)}
    found = []
    for node in ast.walk(tree):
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
        elif isinstance(node, ast.Constant) and id(node) not in texts:
            v = node.value
            if isinstance(v, str):
                found += [f"the text {t!r}" for t in FORBIDDEN_TEXT if t in v]
                if YEAR_TEXT.search(v):
                    found.append(f"the year or date {v[:20]!r} in the code (take dates from earlier rows at run time)")
            elif isinstance(v, int) and not isinstance(v, bool) and v in YEAR_NUMBERS:
                found.append(f"the year {v} in the code (take dates from earlier rows at run time)")
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "lab":
                    found.append(f"an assignment to lab.{t.attr}")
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
    and the secondary results, which measure call the primary is and how many calls were made. Stops when the file is not a
    strategy (`guard`); when a returned result is not a result of a lab measure exactly as the lab returned it; when a measure
    was called and its result not returned (every statistic a file computes is counted); when the primary is not of its KIND
    with the standard options (a slope clustered by company; an alpha from `lab.long_short`, gross, on the default factors and
    minimum of positions); or when a primary slope explains something that is not an abnormal return."""
    path = Path(path)
    mod = _module(path)
    np.random.seed(0)
    random.seed(0)
    started = time.time()
    with np.errstate(), warnings.catch_warnings():            # a file's numpy and warnings settings end with its run
        res = mod.run(lab)
    primary = (res or {}).get("primary") if isinstance(res, dict) else None
    secondary = (res.get("secondary") or {}) if isinstance(res, dict) else None
    if not isinstance(primary, dict) or not isinstance(secondary, dict):
        raise Stop(f"{path.name}: run returns {{'primary': <a result>, 'secondary': {{<label>: <a result>}}}}")
    where = [next((k for k, (r, _) in enumerate(lab._issued) if r is v), None) for v in (primary, *secondary.values())]
    if where[0] is None or primary.get("kind") != PRIMARY_OF[mod.KIND]:
        raise Stop(f"{path.name}: the primary must be the result of lab.slope, lab.long_short or (KIND event) lab.reaction, of kind "
                   f"{PRIMARY_OF[mod.KIND]}, as the lab returned it")
    if None in where:
        raise Stop(f"{path.name}: every secondary is the result of lab.slope, lab.reaction, lab.long_short or lab.alpha_of, as the lab returned it")
    if len(set(where)) != len(where) or len(where) != len(lab._issued):
        raise Stop(f"{path.name}: {len(lab._issued)} measure calls and {len(set(where))} results returned: return every result once "
                   "(primary or secondary), so that every statistic a file computes is counted")
    if any(json.dumps(plain(lab._issued[k][0]), sort_keys=True) != lab._issued[k][1] for k in where):
        raise Stop(f"{path.name}: a result was changed after the lab returned it")
    if mod.KIND in ("slope", "event"):
        named = lab._car_names.get(primary["y"])
        if primary["y"] not in RETURN_COLUMNS and not (named and named[2] in ABNORMAL):
            raise Stop(f"{path.name}: a primary slope explains an abnormal return ({RETURN_COLUMNS} or a column of "
                       f"lab.cars(..., name=) with model ff3, ff3b or market), not {primary['y']!r}")
        if primary["cluster"] != "cik":
            raise Stop(f"{path.name}: a primary slope is clustered by company (cluster=\"cik\")")
    elif "positions" not in primary or primary["cost_bps"] != 0 or primary["factors"] != "ff3_mom" or primary["min_positions"] != MIN_POSITIONS:
        raise Stop(f"{path.name}: a primary alpha is the result of lab.long_short with the default factors and min_positions")
    lab._primary_call = where[0]
    rec = plain({"name": mod.NAME, "family": mod.FAMILY, "kind": mod.KIND, "seen": " ".join(mod.SEEN.split()),
                 "parent": getattr(mod, "PARENT", None), "sha256": sha256_text(path),
                 "description": " ".join(mod.DESCRIPTION.split()), "primary": primary, "secondary": secondary,
                 "primary_call": where[0], "measure_calls": len(lab._issued), "seconds": round(time.time() - started, 1)})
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


def _signal_map(sig: dict, limit: pd.Timestamp) -> dict:
    """id -> the signal of each row dated on or before `limit`. A position's signal is its leg, its entry day and the last day
    it is held as far as `limit` (a position still open at `limit` ends there in both runs)."""
    last = sig.get("last") or [None] * len(sig["ids"])
    out = {}
    for i, t, v, e in zip(sig["ids"], sig["t0"], sig["values"], last):
        if pd.notna(t) and t <= limit:
            if sig["measure"] == "positions" and not _none(v):
                v = f"{v}@{(min(e, limit) if pd.notna(e) else limit).date()}"
            out[i] = v
    return out


def compare_signals(full: list[dict], cut: list[dict], limit: pd.Timestamp) -> dict:
    """The signals two runs handed to the measures, call by call, on the rows dated on or before `limit`: how many were compared
    (rows with a signal in at least one run), how many differ, and how many rows with a signal were handed to a measure in one
    run only (the set of rows depends on later data: a filter on an outcome)."""
    out = {"calls": [len(full), len(cut)], "compared": 0, "differ": 0, "one_run_only": 0}
    for a, b in zip(full, cut):
        if (a["measure"], a["name"]) != (b["measure"], b["name"]):
            out["differ"] += 1
            continue
        va, vb = _signal_map(a, limit), _signal_map(b, limit)
        common = {i for i in va.keys() & vb.keys() if not (_none(va[i]) and _none(vb[i]))}     # a row without a signal in both says nothing
        out["compared"] += len(common)
        out["one_run_only"] += sum(not _none(va[i]) for i in va.keys() - vb.keys()) + sum(not _none(vb[i]) for i in vb.keys() - va.keys())
        out["differ"] += sum(not _same(va[i], vb[i]) for i in common)
    return out


def changed(x: dict | None) -> bool:
    """Whether a comparison of two runs found that later data changes what the file does: a signal that differs, a row handed
    to a measure in one run only, another number of measure calls, or another call as the primary."""
    if not x or "error" in x:
        return False
    return bool(x["differ"] or x["one_run_only"] or x["calls"][0] != x["calls"][1] or len(set(x.get("primary_call", [0]))) > 1)


def lookahead(path: str | Path, frames: tuple, full: Lab | None = None, cuts: tuple | None = None, mode: str = "search") -> dict:
    """The mechanical look-ahead check. The file is run on the lab and on labs cut at `cuts` (PIT_CUTS); per cut, what each run handed to
    `slope` (the x of every row) and to `positions` (leg, entry day and last day of every row) must be the same for every row
    dated on or before the cut, the same rows must be handed over, and the same measure call must be the primary. `ok` is False
    when any of this changes (`changed`), None when the later cut compared no row or the file failed on it (the review has to
    cover it), else True. A file may fail on the earlier, shorter lab: that is recorded as `error` and is not a change."""
    if full is None:
        full = Lab(*frames, mode)
        run_strategy(path, full)
    out = {"cuts": {}}
    for cut in PIT_CUTS if cuts is None else cuts:
        lab = Lab(*frames, mode, cut=cut)
        try:
            run_strategy(path, lab)
            res = compare_signals(full._signals, lab._signals, cut)
            res["primary_call"] = [full._primary_call, lab._primary_call]
        except Exception as e:                                # noqa: BLE001  a file may fail on a short lab: that is not a look-ahead
            res = {"error": type(e).__name__, "compared": 0, "differ": 0, "one_run_only": 0, "calls": [len(full._signals), 0]}
        out["cuts"][cut.date().isoformat()] = res
    r = list(out["cuts"].values())
    out["ok"] = False if any(changed(x) for x in r) else True if r[0]["compared"] and "error" not in r[0] else None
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
        with contextlib.suppress(Exception):                  # what a C library still holds in its buffers goes to the sink too
            ctypes.CDLL(None).fflush(None)
        os.dup2(saved[0], 1)
        os.dup2(saved[1], 2)
        for fd in (*saved, null):
            os.close(fd)


def _family_of(path: Path) -> str | None:
    """FAMILY as the file writes it, read without running the file (for the trial line of a run that fails)."""
    with contextlib.suppress(Exception):
        for node in ast.parse(path.read_text()).body:
            if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "FAMILY" for t in node.targets)
                    and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)):
                return node.value.value
    return None


def search_one(path: str | Path, frames: tuple, explore: Path, local: Path) -> dict:
    """One search run of one file, on a lab of its own, with the look-ahead check; a line of the trial log whatever happens (a
    refused, failing or interrupted file is a line with `error`), and a copy of the file under `tried/` by its hash. Nothing the
    file prints reaches the screen: what a run shows is its record, and every statistic in it is counted."""
    path = Path(path)
    row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "name": path.stem, "sha256": sha256_text(path),
           "lab": lab_version(local), "by": os.environ.get(AGENT_ENV, ""), "family": _family_of(path)}
    tried = explore / "tried"
    tried.mkdir(parents=True, exist_ok=True)
    if not (tried / f"{row['sha256'][:12]}_{path.name}").exists():
        shutil.copyfile(path, tried / f"{row['sha256'][:12]}_{path.name}")
    try:
        with silence():
            lab = Lab(*frames, "search")
            rec = run_strategy(path, lab)
            rec["lookahead"] = lookahead(path, frames, lab)
    except BaseException as e:                                # noqa: BLE001  every attempt is a line of the trial log
        _append(explore / "trials.jsonl", {**row, "error": f"{type(e).__name__}: {str(e)[:300]}"})
        raise
    _append(explore / "trials.jsonl", {
        **row, "family": rec["family"], "kind": rec["kind"], "seen": rec["seen"], "parent": rec["parent"],
        "primary": _brief(rec["primary"]), "primary_call": rec["primary_call"], "measure_calls": rec["measure_calls"],
        "lookahead": rec["lookahead"], "secondary": {k: _brief(v) for k, v in rec["secondary"].items()}})
    return rec


def _in_family(row: dict) -> bool:
    return row["family"] not in OUTSIDE_FAMILY and not row.get("seen") and row.get("kind") != "event"


def _opened(explore: Path, local: Path) -> bool:
    return (explore / "ledger_opened.json").exists() or (local / "ledger_opened.json").exists()


def reproduces(a: dict, b: dict) -> bool:
    """Whether two briefs are one result: the same names and counts, and estimate, standard error and t equal to 1e-6 relative
    (a fit on several threads may differ in the last digits)."""
    for k in (set(a) | set(b)) - {"p_value"}:
        x, y = a.get(k), b.get(k)
        if k in ("estimate", "se", "t", "x_sd") and x is not None and y is not None:
            if not np.isclose(x, y, rtol=1e-6, atol=1e-12):
                return False
        elif x != y:
            return False
    return True


def confirm(explore: Path, local: Path) -> list[str]:
    """The one batch of confirmation runs: every strategy of the committed `submissions.json`, in its order. Before anything of
    the confirmation period is read, it stops (and nothing is written) when the ledger was opened; when the list, with the
    ledger's rows, is longer than CAP in the corrected family; when a file is not the file that was searched with this lab; when
    its look-ahead check did not pass (False, or None without the reviewer's written reason under `unchecked`); or when a fresh
    search run of any file does not give the logged primary. Then, per strategy: the confirmation run, with nothing shown; its
    record is sealed in the ledger with three comparisons: the signals of the search rows against the search run, and the
    look-ahead check repeated at CONFIRM_CUTS inside the period. A run that fails or is interrupted is a ledger row too (a
    strategy is confirmed once, whatever happens). Returns the names recorded; no number."""
    ledger, trials = local / "ledger.jsonl", _lines(explore / "trials.jsonl")
    if _opened(explore, local):
        raise Stop("the ledger was opened: no confirmation run after that")
    if not (explore / "submissions.json").exists():
        raise Stop("no submissions.json: the list of strategies to confirm is written and committed before the batch")
    subs = json.loads((explore / "submissions.json").read_text())
    if explore.resolve().is_relative_to(REPO) and te._git(REPO, "status", "--porcelain", "--", str(explore / "submissions.json")).strip():
        raise Stop("submissions.json is not committed")
    names, recorded = [s["name"] for s in subs], _lines(ledger)
    if len(set(names)) != len(names):
        raise Stop("a strategy is in the list twice")
    if sum(_in_family(s) for s in subs) + sum(_in_family(r) for r in recorded if r["name"] not in names) > CAP:
        raise Stop(f"more than {CAP} strategies in the corrected family")
    version, files = lab_version(local), {}
    for s in subs:
        path = explore / "strategies" / f"{s['name']}.py"
        logged = [t for t in trials if t["name"] == s["name"] and t["sha256"] == s["sha256"] and t.get("lab") == version and "primary" in t]
        if not path.exists() or sha256_text(path) != s["sha256"] or not logged:
            raise Stop(f"{s['name']}: the file is not the one in the list, or it has no search run with this lab in the trial log")
        ok = logged[-1]["lookahead"]["ok"]
        if ok is False or (ok is not True and len(str(s.get("unchecked") or "").split()) < 8):
            raise Stop(f"{s['name']}: its look-ahead check did not pass (a check that compared no row needs the reviewer's reason, "
                       "in a sentence, under `unchecked` in the list)")
        if (logged[-1]["family"], logged[-1]["kind"], logged[-1].get("seen", "")) != (s["family"], s["kind"], s.get("seen", "")):
            raise Stop(f"{s['name']}: family, kind or seen in the list is not what the file says")
        files[s["name"]] = (path, logged[-1])
    todo = [s for s in subs if not any(r["name"] == s["name"] for r in recorded)]
    search_frames, searched = Lab.frames("search", local), {}
    for s in todo:                                            # every search run reproduces, or nothing is confirmed
        path, logged = files[s["name"]]
        with silence():
            a = Lab(*search_frames, "search")
            again = run_strategy(path, a)
        if not reproduces(_brief(again["primary"]), logged["primary"]) or again["primary_call"] != logged.get("primary_call"):
            raise Stop(f"{s['name']}: its search run does not reproduce; nothing was confirmed and nothing was written")
        searched[s["name"]] = (a._signals, a._primary_call)
    os.environ[OPEN_ENV] = "1"
    full_frames, done = Lab.frames("confirm", local), []
    for s in todo:
        path, logged = files[s["name"]]
        signals, call = searched.pop(s["name"])
        row = {"at": dt.datetime.now().isoformat(timespec="seconds"), "name": s["name"], "family": s["family"], "kind": s["kind"],
               "seen": s.get("seen", ""), "sha256": s["sha256"], "lab": version, "search_primary": logged["primary"]}
        try:
            with silence():
                b = Lab(*full_frames, "confirm")
                rec = run_strategy(path, b)
                row["signals_of_search_rows"] = {**compare_signals(b._signals, signals, SEARCH_END), "primary_call": [b._primary_call, call]}
                row["signals_inside_the_period"] = lookahead(path, full_frames, b, CONFIRM_CUTS, "confirm")["cuts"]
            row["sealed"] = seal(rec)
        except BaseException as e:                            # noqa: BLE001  a failed or interrupted run is recorded and not repeated
            row["sealed"] = seal({"primary": {"kind": s["kind"], "not_run": "the confirmation run failed"}, "secondary": {},
                                  "failed": type(e).__name__})
            row["failed"] = True
            _append(ledger, row)
            done.append(s["name"])
            if isinstance(e, KeyboardInterrupt):
                raise
            continue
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
    Holm's correction over the family decides `replicated` (below 0.05, with no change found by the comparisons of the ledger
    row, and at least one signal of a search row compared). The others are listed without a correction and without a verdict.
    Then the search runs and the statistics examined, per family."""
    trials, rows = _lines(explore / "trials.jsonl"), []
    for row in _lines(local / "ledger.jsonl"):
        rec = unseal(row["sealed"])
        c, s = _brief(rec["primary"]), row["search_primary"]
        sig, inside = row.get("signals_of_search_rows") or {}, row.get("signals_inside_the_period") or {}
        moved = changed(sig) or any(changed(v) for v in inside.values())
        rows.append({"name": row["name"], "family": row["family"], "kind": row["kind"], "seen": row.get("seen", ""),
                     "sha256": row["sha256"], "search": s, "confirm": c, "confirm_ci95": rec["primary"].get("ci95"),
                     "signals_of_search_rows": sig, "signals_inside_the_period": inside, "failed": bool(row.get("failed")),
                     "compared": int(sig.get("compared", 0)), "in_family": _in_family(row), **reading(s, c, moved), "confirm_full": rec})
    fam = [r for r in rows if r["in_family"]]
    holm, bh = adjust([r["p_one_sided"] for r in fam]) if fam else ([], [])
    for r, h, b in zip(fam, holm, bh):
        r.update(holm=_f(h), bh=_f(b))
    for r in rows:
        r["verdict"] = ("no verdict (a description of the release, not a strategy)" if r["kind"] == "event" else
                        "no verdict (seen result)" if r["seen"] else "no verdict (outside the family)") if not r["in_family"] else \
            "signal changes with later data" if r["signal_changed"] else \
            "not checked (no signal of a search row to compare)" if not r["compared"] and not r["failed"] else \
            "replicated" if r["holm"] < 0.05 else "contradicted" if r["contradicted"] else "inconclusive"
    num = lambda v, k=3: "" if v is None else f"{v:+.{k}f}"          # noqa: E731
    pv = lambda v: "" if v is None else f"{v:.4f}"                    # noqa: E731

    def table(sel: list[dict], corrected: bool) -> list[str]:
        head = ("| Strategy | Family | Kind | Search estimate | Search t | Confirm estimate | Confirm 95% interval | Confirm t | "
                "n, or days (long/short held) | p, one-sided |")
        md = [head + (" Holm p | BH p | Reading |" if corrected else " Reading |"),
              "|---|---|---|---:|---:|---:|---|---:|---:|---:|" + ("---:|---:|---|" if corrected else "---|")]
        for r in sorted(sel, key=lambda r: r["p_one_sided"]):
            s, c, ci, k = r["search"], r["confirm"], r["confirm_ci95"], 4 if r["kind"] == "alpha" else 6
            held = c.get("held") or {}
            size = c.get("n") or (f"{c['days']} ({held.get('long', 0)}/{held.get('short', 0)})" if c.get("days") is not None else "")
            why = f" ({c['not_run']})" if "not_run" in c else ""
            md.append(f"| `{r['name']}` | {r['family']} | {r['kind']} | {num(s.get('estimate'), k)} | {num(s.get('t'), 2)} | "
                      f"{num(c.get('estimate'), k)} | {'' if not ci else f'{ci[0]:+.{k}f} to {ci[1]:+.{k}f}'} | {num(c.get('t'), 2)} | {size} | {pv(r['p_one_sided'])} | "
                      + (f"{pv(r.get('holm'))} | {pv(r.get('bh'))} | " if corrected else "") + f"{r['verdict']}{why} |")
        return md
    count = lambda v: sum(r["verdict"].startswith(v) for r in fam)   # noqa: E731
    md = ["### The corrected family", "", *table(fam, True), "",
          f"Strategies in the family: {len(fam)}; replicated: {count('replicated')}; contradicted: {count('contradicted')}; "
          f"inconclusive: {count('inconclusive')}; signal changes with later data: {count('signal changes')}; "
          f"not checked: {count('not checked')}; of all these, confirmation runs that failed: {sum(r['failed'] for r in fam)}.", "",
          "### Outside the family (a seen result, a placebo or the reference line): no correction and no verdict", "",
          *table([r for r in rows if not r["in_family"]], False), ""]
    md += trial_table(trials)
    return "\n".join(md) + "\n", rows


def trial_table(trials: list[dict]) -> list[str]:
    """What the search tried, per family: runs, failures, files, names, and the statistics examined (per run the larger of its
    measure calls and one plus its secondary results)."""
    if not trials:
        return []
    t = pd.DataFrame(trials)
    for col in ("family", "secondary", "error", "measure_calls"):
        if col not in t:
            t[col] = None
    t["family"] = t.family.fillna("(failed before its family was read)")
    t["failed"] = t.error.notna()
    t["stats"] = [0 if bad else max(1 + len(x) if isinstance(x, dict) else 1, int(m) if pd.notna(m) else 0)
                  for x, m, bad in zip(t.secondary, t.measure_calls, t.failed)]
    g = t.groupby("family").agg(runs=("name", "size"), failed=("failed", "sum"), files=("sha256", "nunique"),
                                names=("name", "nunique"), stats=("stats", "sum"))
    return ["### What the search tried", "", "| Family | Search runs | of which failed | Distinct files | Strategy names | Statistics examined |",
            "|---|---:|---:|---:|---:|---:|", *[f"| {k} | {v.runs} | {v.failed} | {v.files} | {v.names} | {v.stats} |" for k, v in g.iterrows()],
            f"| all | {len(t)} | {int(t.failed.sum())} | {t.sha256.nunique()} | {t.name.nunique()} | {int(t.stats.sum())} |", ""]


def brief_line(label: str, r: dict, kind: str | None = None) -> str:
    """One line for one result: the estimate, its standard error and t, and how much it rests on."""
    k = 4 if (kind or r.get("kind")) == "alpha" else 6
    if "not_run" in r:
        return f"{label}: not run ({r['not_run']})"
    if r.get("n") is not None:
        size = f"n {r['n']}, {r.get('clusters')} companies"
    else:
        held = r.get("held")
        size = f"{r.get('days')} sessions counted, {r.get('days_dropped_thin')} dropped as thin" + \
            (f", positions held long {held.get('long')} short {held.get('short')}" if held else "")
        load = r.get("loadings") or {}
        size += "".join(f", {k_} {load[k_]:+.2f}" for k_ in ("smb", "hml", "mom") if load.get(k_) is not None)
        net = (r.get("net_10bps") or {}).get("t")
        size += "" if net is None else f", net of 10 bps t {net:+.2f}"
    extra = "".join(f", {k_} {r[k_]}" for k_ in ("y", "fe", "absolute") if r.get(k_)) if r.get("kind") in ("slope", "reaction") else ""
    return f"{label}: {r['estimate']:+.{k}f} (se {r['se']:.{k}f}, t {r['t']:+.2f}; {size}{extra})"


def record_lines(rec: dict, quiet: bool = False) -> list[str]:
    """What a search run shows: the primary, the look-ahead check and, unless `quiet`, one line per secondary."""
    look = rec["lookahead"]
    cuts = "; ".join(f"{k}: " + (f"error {v['error']}" if "error" in v else
                                 f"compared {v['compared']}, differ {v['differ']}, one_run_only {v['one_run_only']}, calls {v['calls']}")
                     for k, v in look["cuts"].items())
    out = [f"{rec['name']} | {rec['family']} | {rec['kind']} | {'SEEN' if rec.get('seen') else 'not seen'} | measure calls {rec.get('measure_calls', '')}",
           brief_line("primary", rec["primary"], rec["kind"]), f"look-ahead ok: {look['ok']} ({cuts})"]
    return out if quiet else out + [brief_line(f"  {k}", v) for k, v in rec["secondary"].items()]


def trial_lines(trials: list[dict]) -> list[str]:
    """The search runs, one line each (the latest run of each file): what the `trials` command prints."""
    last = {}
    for t in trials:
        last[(t["name"], t["sha256"])] = t
    out = ["| Strategy | Family | By | Kind | Estimate | t | n or days | Look-ahead | Seen | Calls |", "|---|---|---|---|---:|---:|---:|---|---|---:|"]
    for t in sorted(last.values(), key=lambda t: (str(t.get("family")), t["name"], t["at"])):
        if "error" in t:
            out.append(f"| `{t['name']}` | {t.get('family') or ''} | {t.get('by', '')} | | | | | failed: {t['error'][:60]} | | |")
            continue
        pr = t["primary"]
        est = "" if pr.get("estimate") is None else f"{pr['estimate']:+.{4 if t['kind'] == 'alpha' else 6}f}"
        out.append(f"| `{t['name']}` | {t['family']} | {t.get('by', '')} | {t['kind']} | {est} | "
                   f"{'' if pr.get('t') is None else format(pr['t'], '+.2f')} | {pr.get('n') or pr.get('days') or ''} | "
                   f"{t['lookahead']['ok']} | {'seen' if t.get('seen') else ''} | {t.get('measure_calls', '')} |")
    return out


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
    s.add_argument("--full", action="store_true", help="print the whole record as json (several hundred lines)")
    sub.add_parser("confirm")
    t = sub.add_parser("trials", help="the search runs so far, one line each, and what the search tried: reads the trial log only")
    t.add_argument("--by", help="only the runs of this author")
    t.add_argument("--name", help="the latest run of this strategy, with its secondary results")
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
            if not os.environ.get(AGENT_ENV) and explore.resolve() == EXPLORE.resolve():
                raise Stop(f"set {AGENT_ENV}=<who runs this search>: every line of the trial log names its author")
            frames, failed = Lab.frames("search", local), 0
            for f in a.files:
                try:
                    rec = search_one(f, frames, explore, local)
                except Exception as e:                        # noqa: BLE001  the other files of the call still run
                    print(f"FAILED {Path(f).name}: {type(e).__name__}: {e}", file=sys.stderr)
                    failed += 1
                    continue
                if a.full:
                    print(json.dumps({k: rec[k] for k in ("name", "family", "kind", "seen", "sha256", "seconds", "primary", "lookahead",
                                                          "secondary")}, indent=1), flush=True)
                else:
                    print("\n".join(record_lines(rec, a.quiet)) + "\n", flush=True)
            return 1 if failed else 0
        elif a.cmd == "confirm":
            for name in confirm(explore, local):
                print(f"recorded {name} (sealed; no number is shown before the ledger is opened)")
        elif a.cmd == "trials":
            trials = [t for t in _lines(explore / "trials.jsonl") if not a.by or t.get("by") == a.by]
            if a.name:
                runs = [t for t in trials if t["name"] == a.name]
                if not runs:
                    raise Stop(f"no run of {a.name} in the trial log")
                print("\n".join([f"error: {runs[-1]['error']}"] if "error" in runs[-1] else record_lines(runs[-1])))
            else:
                print("\n".join([*trial_lines(trials), "", *trial_table(trials)]))
        elif a.cmd == "report":
            if not a.open_ledger:
                raise Stop("the ledger is opened once, after the batch of confirmation runs: pass --open-ledger to do it")
            if not (local / "ledger.jsonl").exists():
                raise Stop("there is no ledger to open: `confirm` has not run (the search runs so far: the `trials` command)")
            md, rows = report(explore, local)
            explore.mkdir(parents=True, exist_ok=True)
            (explore / "ledger_opened.json").write_text(json.dumps(plain(rows), indent=1, sort_keys=True) + "\n")
            (local / "ledger_opened.json").write_text(json.dumps({"opened": dt.datetime.now().isoformat(timespec="seconds")}) + "\n")
            (explore / "report.md").write_text(md)
            print(md)
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
