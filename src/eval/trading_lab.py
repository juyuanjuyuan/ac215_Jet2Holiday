"""M4-04.10: a lab for exploring strategies on the development rows of the trading test
(`docs/experiments/ms4-trading-exploration.md`; addendum `docs/experiments/ms4-trading-addendum.md`, section 4).
Nothing it computes is evidence. Not investment advice; a guidance miss is not an accusation of bad faith.

A strategy is one Python file (`docs/evidence/ms4/trading/exploration/strategies/<name>.py`) with NAME, FAMILY, KIND (`slope` or
`alpha`), DESCRIPTION and `run(lab)`, which returns {"primary": <one result of `lab.slope` or `lab.long_short`/`lab.alpha_of`>,
"secondary": {<label>: <result>}}. The same file runs in two modes:

  search   the claims issued to SEARCH_END. The lab holds no return, factor row, release day or outcome after SEARCH_END.
  confirm  every development claim; the two measures count only claims issued after SEARCH_END. One run per strategy: its result
           goes to a sealed ledger and no number is printed. The ledger is opened once, by `report --open-ledger`.

What is known when. T0_COLUMNS are public at the claim's t0. OUTCOME_COLUMNS are public only after the resolving release: `day0`,
`day1`, `day2`, `hold_sessions`, `release_basis`, `car`, `car_mkt` from the close of `day2`; `y` (1 fulfilled, 0 not) from the later
of `day2` and `resolved_at`. A signal at t0 may use outcomes only of rows realised before that t0 (`walk_forward`, `pit_*`).

Licensed data (ADR-0003): the cache of `build` holds CRSP returns and stays under `ingest_outputs/` (gitignored). The trial log and
the ledger hold statistics only. No held-out row is read: `build` and `Lab` stop on a row that is not a development claim.

    uv run --project src/eval --frozen python -m src.eval.trading_lab build      # the local cache, once
    uv run --project src/eval --frozen python -m src.eval.trading_lab check      # the cache against the committed V6 numbers
    uv run --project src/eval --frozen python -m src.eval.trading_lab search  docs/evidence/ms4/trading/exploration/strategies/x.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab confirm docs/evidence/ms4/trading/exploration/strategies/x.py
    uv run --project src/eval --frozen python -m src.eval.trading_lab report --open-ledger
"""
from __future__ import annotations

import argparse
import ast
import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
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
MODES = ("search", "confirm", "all")                       # `all` is for `check` only: no strategy runs in it
OPEN_ENV = "TRADING_LAB_OPEN"                              # set by `confirm` and `check`; a strategy never sees later rows otherwise
REPO = Path(__file__).resolve().parents[2]
LOCAL = REPO / "ingest_outputs/trading_local/lab_v1"
EXPLORE = REPO / "docs/evidence/ms4/trading/exploration"
FAMILIES = ["revenue", "gross_margin", "capex", "nongaap", "directional", "non_numeric"]
MODEL_COLUMNS = {"p_b0": "m_b0", "p_pool_platt": "m_pool", "p_fam_platt": "m_fam", "p_fam_lgbm_platt": "m_fam_lgbm",
                 "p_uni_tpfn35_raw": "m_uni_raw"}          # other rolling-fold probabilities of the M4-15 run, known at t0
T0_COLUMNS = ["claim_id", "family", "cik", "company_group", "inclusion_prob", "quantity", "target_label", "guided_low", "guided_high",
              "guidance_accession", "t0_at", "t0_date", "entry_day", "target_fy", "target_fq", "target_is_fy", "period_end", "p", "p_a",
              *MODEL_COLUMNS.values(), "log_revenue_q"]
RELEASE_COLUMNS = ["day0", "day1", "day2", "hold_sessions", "release_basis", "car", "car_mkt"]
VERDICT_COLUMNS = ["y", "resolved_at"]
OUTCOME_COLUMNS = [*RELEASE_COLUMNS, *VERDICT_COLUMNS]
DAY_COLUMNS = ["t0_date", "entry_day", "period_end", "day0", "day1", "day2", "resolved_at"]
LEGS = tt.LEGS
KINDS = ("slope", "alpha")
ALLOWED_IMPORTS = {"numpy", "pandas", "scipy", "sklearn", "lightgbm", "math", "itertools", "functools", "collections", "warnings",
                   "typing", "dataclasses", "__future__"}
FORBIDDEN_NAMES = {"open", "eval", "exec", "compile", "__import__", "globals", "locals", "getattr", "setattr", "vars", "input",
                   "breakpoint", "SEARCH_END", "Lab"}
FORBIDDEN_ATTRS = {"mode", "read_parquet", "read_csv", "read_json", "read_pickle", "read_table", "read_feather", "to_parquet",
                   "to_csv", "to_pickle", "system", "environ", "load", "loadtxt", "fromfile", "save", "savetxt"}
FORBIDDEN_TEXT = ("ingest_outputs", ".parquet", ".csv", "trading_local", "ledger", "heldout")


def _f(x) -> float | None:
    return None if x is None or not np.isfinite(x) else float(f"{float(x):.10g}")


def sha256_text(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- the lab ------------------------------------------------------------------------------------------------------------------------
class Lab:
    """The development claims, returns and factors a strategy may use, cut to what its mode allows."""

    FAMILIES = FAMILIES

    def __init__(self, claims: pd.DataFrame, prices: dict, F: pd.DataFrame, links: pd.DataFrame, mode: str,
                 cal: sessions.Sessions | None = None):
        if mode not in MODES:
            raise Stop(f"unknown mode {mode!r}")
        if mode != "search" and os.environ.get(OPEN_ENV) != "1":
            raise Stop(f"mode {mode!r} is opened by the `confirm` and `check` commands only")
        c = claims.copy()
        for col in DAY_COLUMNS:
            c[col] = pd.to_datetime(c[col])
        if c.t0_date.isna().any() or (c.t0_date >= HELDOUT_START).any():
            raise Stop("the lab holds development claims only: a claim has no t0 or is issued from 2025-01-01")
        last = min(F.index.max(), max(s.index.max() for by in prices.values() for s, _ in by.values() if len(s)))
        self.cal = cal or sessions.Sessions()
        self._days = self.cal.days
        cut = min(SEARCH_END, last) if mode == "search" else last
        self.mode, self.end = mode, self._days[self._days <= cut][-1]      # the lab's last day: a session
        if mode == "search":
            c = c[c.t0_date <= SEARCH_END].copy()
            later = c.day2.isna() | (c.day2 > self.end)
            for col in OUTCOME_COLUMNS:
                c[col] = c[col].astype(object).where(~later, None) if c[col].dtype == object else c[col].where(~later)
            unknown = c.resolved_at.isna() | (c.resolved_at > self.end)
            for col in VERDICT_COLUMNS:
                c[col] = c[col].where(~unknown)
        self.claims = c[[*T0_COLUMNS, *OUTCOME_COLUMNS]].reset_index(drop=True)
        self._prices = {cik: {p: (s[s.index <= self.end], {d for d in flagged if d <= self.end}) for p, (s, flagged) in by.items()}
                        for cik, by in prices.items()}
        self.F = F[F.index <= self.end]
        self._links, self._permno, self._car = links, {}, {}

    # -- loading ----------------------------------------------------------------------------------------------------------------
    @classmethod
    def load(cls, mode: str = "search", local: str | Path = LOCAL) -> "Lab":
        local = Path(local)
        if not (local / "cache.json").exists():
            raise Stop(f"no cache under {local}: run `python -m src.eval.trading_lab build`")
        r = pd.read_parquet(local / "returns.parquet")
        prices = {}
        for (cik, permno), g in r.groupby(["cik", "permno"], sort=True):
            prices.setdefault(cik, {})[permno] = (pd.Series(g.ret.to_numpy(float), index=pd.DatetimeIndex(g.day)), set(g.day[g.delist]))
        return cls(pd.read_parquet(local / "claims.parquet"), prices, pd.read_parquet(local / "factors.parquet"),
                   pd.read_parquet(local / "links.parquet"), mode)

    # -- time ---------------------------------------------------------------------------------------------------------------------
    def evaluated(self, t0) -> pd.Series:
        """Which rows the two measures count: in search mode the rows up to SEARCH_END, in confirmation mode the rows after it."""
        t = pd.to_datetime(pd.Series(t0))
        return pd.Series(True, index=t.index) if self.mode == "all" else (t <= SEARCH_END) if self.mode == "search" else (t > SEARCH_END)

    def shift(self, days, k: int) -> pd.Series:
        """For each day, the session `k` sessions after the first session on or after it (`k` < 0: before). NaT stays NaT."""
        d = pd.to_datetime(pd.Series(days))
        i = np.searchsorted(self._days.to_numpy("datetime64[ns]"), d.to_numpy("datetime64[ns]"), side="left") + k
        ok = d.notna().to_numpy() & (i >= 0) & (i < len(self._days))
        out = np.full(len(d), np.datetime64("NaT", "ns"))
        out[ok] = self._days.to_numpy("datetime64[ns]")[i[ok]]
        return pd.Series(out, index=d.index)

    # -- returns ------------------------------------------------------------------------------------------------------------------
    def permno(self, cik: str, day) -> str | None:
        key = (str(cik).zfill(10), pd.Timestamp(day))
        if key not in self._permno:
            self._permno[key] = te.permno_at(self._links, *key)
        return self._permno[key]

    def returns(self, cik: str, day) -> pd.Series | None:
        """The daily returns of the company's primary security on `day` (through the lab's last day), or None."""
        p = self.permno(cik, day)
        s = self._prices.get(str(cik).zfill(10), {}).get(p)
        return None if s is None else s[0]

    def car(self, cik: str, first, last, model: str = "ff3") -> float:
        """The sum of daily abnormal returns over the sessions `first` to `last`. `ff3`: Test 1's model, (r - rf) - (a + b'F) with a
        and b on sessions -250 to -30 before `first` (market-adjusted with fewer than 120 returns there); `market`: r - (Mkt-RF + RF);
        `raw`: r - rf. NaN when a day of the window has no return, lies after the lab's last day, or the company has no security."""
        if model not in ("ff3", "market", "raw"):
            raise Stop(f"unknown model {model!r}")
        if pd.isna(first) or pd.isna(last):
            return np.nan
        first, last = pd.Timestamp(first), pd.Timestamp(last)
        key = (str(cik).zfill(10), first, last, model)
        if key not in self._car:
            self._car[key] = self._car_of(*key)
        return self._car[key]

    def _car_of(self, cik: str, first: pd.Timestamp, last: pd.Timestamp, model: str) -> float:
        s = self.returns(cik, first)
        win = self.cal.between(first, last)
        if s is None or last > self.end or len(win) == 0:
            return np.nan
        r, f = s.reindex(win).to_numpy(float), self.F.reindex(win)
        if np.isnan(r).any() or f[[*tt.FF3, "rf"]].isna().to_numpy().any():
            return np.nan
        if model == "raw":
            return float((r - f.rf.to_numpy()).sum())
        i = self.cal.position(win[0])
        if model == "ff3" and i + te.EST_FIRST >= 0:
            est = s[(s.index >= self._days[i + te.EST_FIRST]) & (s.index <= self._days[i + te.EST_LAST])]
            fe = self.F.reindex(est.index)
            if len(est) >= te.EST_MIN and not fe[[*tt.FF3, "rf"]].isna().to_numpy().any():
                X = np.column_stack([np.ones(len(est)), fe[tt.FF3].to_numpy()])
                coef = np.linalg.lstsq(X, est.to_numpy(float) - fe.rf.to_numpy(), rcond=None)[0]
                return float(((r - f.rf.to_numpy()) - np.column_stack([np.ones(len(win)), f[tt.FF3].to_numpy()]) @ coef).sum())
        return float((r - f.mktrf.to_numpy() - f.rf.to_numpy()).sum())

    def cars(self, df: pd.DataFrame, first: str, last: str, model: str = "ff3") -> pd.Series:
        """`car` for each row of `df` (columns `cik` and the two day columns named)."""
        return pd.Series([self.car(c, a, b, model) for c, a, b in zip(df.cik, df[first], df[last])], index=df.index, dtype=float)

    # -- the claims of one company-day of issue -----------------------------------------------------------------------------------
    def events(self) -> pd.DataFrame:
        """One row per company and t0 date: what was issued that day. Known at t0: `entry_day` (the latest of its claims),
        `n_claims`, `n_families`, `p_mean`, `p_min`, `p_max`, per family `p_<family>` (the mean probability, NaN when the family is
        absent) and `n_<family>`, `log_revenue_q`, `company_group`. Outcomes: `first_day0`, `first_day2`, `car_first` (the earliest
        resolving release among its claims that the lab holds, and its abnormal return), `last_day2` and `car_mean` (the mean over its
        distinct releases; both empty unless every claim of the day is resolved in the lab)."""
        c = self.claims
        g = c.groupby(["cik", "t0_date"], sort=True)
        ev = g.agg(entry_day=("entry_day", "max"), n_claims=("claim_id", "size"), n_families=("family", "nunique"), p_mean=("p", "mean"),
                   p_min=("p", "min"), p_max=("p", "max"), log_revenue_q=("log_revenue_q", "first"),
                   company_group=("company_group", "first"), first_day0=("day0", "min"), n_resolved=("day2", "count"))
        for f in FAMILIES:
            k = c[c.family == f].groupby(["cik", "t0_date"]).p.agg(["mean", "size"])
            ev[f"p_{f}"], ev[f"n_{f}"] = k["mean"], k["size"]
            ev[f"n_{f}"] = ev[f"n_{f}"].fillna(0).astype(int)
        rel = c[c.day2.notna()].drop_duplicates(["cik", "t0_date", "day0"])
        first = rel.sort_values("day0").drop_duplicates(["cik", "t0_date"]).set_index(["cik", "t0_date"])
        ev["first_day2"], ev["car_first"] = first.day2, first.car
        done = ev.n_resolved == ev.n_claims
        ev["last_day2"] = g.day2.max().where(done)
        ev["car_mean"] = rel.groupby(["cik", "t0_date"]).car.mean().reindex(ev.index).where(done)
        ev = ev.reset_index()
        ev.insert(0, "event_id", ev.cik + "@" + ev.t0_date.dt.strftime("%Y-%m-%d"))
        return ev

    # -- point-in-time helpers ----------------------------------------------------------------------------------------------------
    def _pit(self, df: pd.DataFrame, col: str, by, t0: str, lookback_days, min_history: int, fn) -> np.ndarray:
        """out[i] = fn(x of the rows of one day, the values of `col` on the rows of the same group with a strictly earlier t0)."""
        t, x = pd.to_datetime(df[t0]).to_numpy("datetime64[ns]"), df[col].to_numpy(float)
        out = np.full(len(df), np.nan)
        groups = [np.arange(len(df))] if by is None else [np.asarray(i) for i in df.groupby(by, sort=True).indices.values()]
        for idx in groups:
            tg, xg = t[idx], x[idx]
            ok = ~np.isnan(xg) & ~np.isnat(tg)
            order = np.argsort(tg[ok], kind="mergesort")
            ts, xs = tg[ok][order], xg[ok][order]
            for d in np.unique(tg[~np.isnat(tg)]):
                hi = np.searchsorted(ts, d, side="left")
                lo = 0 if lookback_days is None else np.searchsorted(ts, d - np.timedelta64(int(lookback_days), "D"), side="left")
                if hi - lo >= min_history:
                    rows = idx[tg == d]
                    out[rows] = fn(x[rows], xs[lo:hi])
        return out

    def pit_standardize(self, df: pd.DataFrame, col: str, *, by=None, t0: str = "t0_date", kind: str = "z", min_history: int = 50,
                        lookback_days: int | None = None) -> pd.Series:
        """`col` against its own history: the rows of the same `by` group with a strictly earlier `t0` (within `lookback_days`).
        `z`: (x - mean) / sd; `demean`: x - mean; `rank`: the share of the history at or below x. NaN with a short history."""
        fns = {"z": lambda x, h: (x - h.mean()) / h.std(ddof=1) if h.std(ddof=1) > 0 else np.full(len(x), np.nan),
               "demean": lambda x, h: x - h.mean(), "rank": lambda x, h: np.searchsorted(np.sort(h), x, side="right") / len(h)}
        if kind not in fns:
            raise Stop(f"unknown kind {kind!r}")
        return pd.Series(self._pit(df, col, by, t0, lookback_days, min_history, fns[kind]), index=df.index)

    def pit_legs(self, df: pd.DataFrame, score: str, *, low: float = 1 / 3, high: float = 2 / 3, by=None, t0: str = "t0_date",
                 min_history: int = 100, lookback_days: int | None = None) -> pd.Series:
        """`long` when the score is above the `high` quantile of the scores with a strictly earlier `t0` (same `by` group, within
        `lookback_days`), `short` when at or below the `low` quantile, else None. None with a short history or no score."""
        def fn(x, h):
            a, b = np.quantile(h, [low, high])
            return np.where(x > b, 1.0, np.where(x <= a, -1.0, 0.0))
        side = self._pit(df, score, by, t0, lookback_days, min_history, fn)
        side = np.where(df[score].isna().to_numpy(), np.nan, side)
        return pd.Series(np.where(side == 1, "long", np.where(side == -1, "short", None)), index=df.index, dtype=object)

    def walk_forward(self, df: pd.DataFrame, fit_predict, *, t0: str = "t0_date", realized: str = "day2", freq: str = "Y",
                     min_train: int = 200) -> pd.Series:
        """Out-of-sample predictions, block by block (`freq`: calendar years `Y`, quarters `Q` or months `M` of `t0`). For a block,
        `fit_predict(train, test)` gets as `train` the rows whose `realized` day is strictly before the block's first day and as
        `test` the block's rows, and returns one number per test row. A block with fewer than `min_train` training rows stays NaN."""
        t, r = pd.to_datetime(df[t0]), pd.to_datetime(df[realized])
        blocks = t.dt.to_period(freq)
        out = pd.Series(np.nan, index=df.index, dtype=float)
        for b in sorted(blocks.dropna().unique()):
            train, test = df[(r < b.start_time).to_numpy()], df[(blocks == b).to_numpy()]
            if len(train) < min_train or test.empty:
                continue
            pred = np.asarray(fit_predict(train, test), dtype=float)
            if pred.shape != (len(test),):
                raise Stop(f"fit_predict returned {pred.shape} for {len(test)} test rows")
            out.loc[test.index] = pred
        return out

    # -- measure 1: a slope -------------------------------------------------------------------------------------------------------
    def slope(self, df: pd.DataFrame, y: str, x: str, *, controls: list[str] | tuple = (), t0: str = "t0_date", cluster: str = "cik",
              standardize: bool = True) -> dict:
        """Least squares of `y` on `x` and the controls over the evaluated rows of `df` that have both, errors clustered by
        `cluster` (Test 1's estimator). With `standardize`, the estimate is the change in `y` for one standard deviation of `x`
        (the standard deviation of the rows used). A missing control is 0 with an indicator column."""
        d = df[self.evaluated(df[t0]).to_numpy()]
        d = d[d[y].notna() & d[x].notna()]
        out = {"kind": "slope", "y": y, "x": x, "controls": list(controls), "n": int(len(d)), "clusters": int(d[cluster].nunique())}
        sd = float(d[x].std(ddof=1)) if len(d) > 1 else 0.0
        if out["clusters"] < 10 or len(d) < 30 + 2 * len(controls) or not sd > 0:
            return {**out, "not_run": "fewer than 10 clusters, too few rows, or a signal that does not vary"}
        z = d.assign(_x=d[x].to_numpy(float) / (sd if standardize else 1.0))
        X, cols, dropped = tt.design(z, "_x", list(controls))
        yv = d[y].to_numpy(float)
        beta, se, g = tt.ols_cluster(yv, X, d[cluster].to_numpy())
        q, u = float(stats.t.ppf(0.975, g - 1)), yv - X @ beta
        return {**out, "estimate": _f(beta[1]), "se": _f(se[1]), "t": _f(beta[1] / se[1]),
                "p_value": _f(2 * stats.t.sf(abs(beta[1] / se[1]), g - 1)), "ci95": [_f(beta[1] - q * se[1]), _f(beta[1] + q * se[1])],
                "unit": f"{y} per {'standard deviation' if standardize else 'unit'} of {x}", "x_sd": _f(sd), "y_mean": _f(yv.mean()),
                "y_sd": _f(yv.std(ddof=1)), "r2": _f(1 - (u @ u) / ((yv - yv.mean()) @ (yv - yv.mean()))),
                "controls_left_out": dropped}

    # -- measure 2: a calendar-time alpha -----------------------------------------------------------------------------------------
    def positions(self, df: pd.DataFrame, leg, *, entry: str = "entry_day", last: str = "day2", id: str = "claim_id",
                  t0: str = "t0_date") -> tuple[pd.DataFrame, dict]:
        """(positions, counts) for the evaluated rows of `df` whose `leg` (a column name or a Series on `df`'s index) is `long` or
        `short`. A position is entered at the close of `entry` (the first session on or after it) and earns the returns of the
        following session through `last`. A row without a `last` day, or with one after the lab's last day, is held to the lab's
        last day. A company whose returns end inside the holding period is held to its last return (Test 2's delisting rule)."""
        side = df[leg] if isinstance(leg, str) else pd.Series(leg, index=df.index)
        d = df.assign(leg_=side, entry_=self.shift(df[entry], 0), first_=self.shift(df[entry], 1), last_=pd.to_datetime(df[last]))
        d = d[self.evaluated(d[t0]).to_numpy()]
        counts = {"rows": int(len(d)), "no_leg": int((~d.leg_.isin(LEGS)).sum()), "held": {k: 0 for k in LEGS}, "open_at_end": 0,
                  "ended_with_the_returns": 0, "not_held": {}}
        rows = []
        for r in d[d.leg_.isin(LEGS)].itertuples(index=False):
            cik, open_end = str(r.cik).zfill(10), pd.isna(r.last_) or r.last_ > self.end
            stop = self.end if open_end else r.last_
            s = None if pd.isna(r.entry_) else self.returns(cik, r.entry_)
            reason = None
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
                        stop = held.index[-1]
                        counts["ended_with_the_returns"] += 1
                    else:
                        reason = "missing_return_in_window"
            if reason:
                counts["not_held"][reason] = counts["not_held"].get(reason, 0) + 1
                continue
            counts["held"][r.leg_] += 1
            counts["open_at_end"] += int(open_end)
            rows.append({"claim_id": getattr(r, id), "cik": cik, "permno": self.permno(cik, r.entry_), "leg": r.leg_,
                         "entry_day": r.entry_, "first": r.first_, "last": stop})
        counts["not_held"] = dict(sorted(counts["not_held"].items()))
        return pd.DataFrame(rows, columns=["claim_id", "cik", "permno", "leg", "entry_day", "first", "last"]), counts

    def daily(self, pos: pd.DataFrame) -> pd.DataFrame:
        """The daily calendar-time returns of the two legs (`tt.portfolio`): `long`, `short`, `n_`, `to_` and `rf` per session."""
        return tt.portfolio(pos, self._prices, self.F, self.cal)

    def alpha_of(self, daily: pd.DataFrame, cost_bps: float = 0.0, factors: str = "ff3_mom") -> dict:
        """The alpha a year of long minus short net of `cost_bps` a side (`tt.test2`: Newey-West, 5 lags). 1.0 is 100% a year."""
        r = tt.test2(daily, self.F, cost_bps, factors)
        out = {"kind": "alpha", "cost_bps": cost_bps, "factors": factors, "days": r["days"], "mean_annual": r["mean_annual"]}
        if "not_run" in r:
            return {**out, "not_run": r["not_run"]}
        a = r["alpha_daily"]
        return {**out, "estimate": _f(a["coef"] * tt.ANNUAL), "se": _f(a["se"] * tt.ANNUAL), "t": a["t"], "p_value": a["p_value"],
                "ci95": r["alpha_annual"]["ci95"], "unit": "alpha a year (1.0 is 100%)",
                "loadings": {k: v["coef"] for k, v in r["loadings"].items()}}

    def long_short(self, df: pd.DataFrame, leg, *, entry: str = "entry_day", last: str = "day2", id: str = "claim_id",
                   t0: str = "t0_date", factors: str = "ff3_mom") -> dict:
        """`positions`, `daily` and `alpha_of` in one call: the gross alpha, with `net_10bps` (estimate, t), the positions held and
        the mean daily turnover next to it."""
        pos, counts = self.positions(df, leg, entry=entry, last=last, id=id, t0=t0)
        if pos.empty:
            return {"kind": "alpha", "positions": counts, "not_run": "no row is held in a leg"}
        daily = self.daily(pos)
        gross, net = self.alpha_of(daily, 0.0, factors), self.alpha_of(daily, 10.0, factors)
        return {**gross, "net_10bps": {k: net.get(k) for k in ("estimate", "se", "t", "p_value")}, "positions": counts,
                "mean_positions": {k: _f(daily[f"n_{k}"].mean()) for k in LEGS},
                "mean_daily_turnover": {k: _f(daily[f"to_{k}"].mean()) for k in LEGS}}


# ---- a strategy file ----------------------------------------------------------------------------------------------------------------
def guard(path: str | Path) -> list[str]:
    """What keeps a file from being a strategy: it may import only numerical libraries, read data only through the lab, and not
    behave differently by mode. An empty list: nothing found."""
    text = Path(path).read_text()
    found = [f"the text {t!r}" for t in FORBIDDEN_TEXT if t in text]
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found += [f"import {a.name}" for a in node.names if a.name.split(".")[0] not in ALLOWED_IMPORTS]
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] not in ALLOWED_IMPORTS:
            found.append(f"from {node.module} import")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            found.append(f"the name {node.id}")
        elif isinstance(node, ast.Attribute) and (node.attr in FORBIDDEN_ATTRS or node.attr.startswith("_")):
            found.append(f"the attribute .{node.attr}")
    return sorted(set(found))


def run_strategy(path: str | Path, lab: Lab) -> dict:
    """Run one strategy file on the lab and return its record: name, family, kind, the file's sha256, the primary and the
    secondary results. Stops when the file is not a strategy (`guard`) or its primary result is not of its KIND."""
    path = Path(path)
    bad = guard(path)
    if bad:
        raise Stop(f"{path.name} is not a strategy file: {bad}")
    spec = importlib.util.spec_from_file_location(f"strategy_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for name in ("NAME", "FAMILY", "KIND", "DESCRIPTION", "run"):
        if not hasattr(mod, name):
            raise Stop(f"{path.name} has no {name}")
    if mod.KIND not in KINDS or mod.NAME != path.stem:
        raise Stop(f"{path.name}: KIND must be one of {KINDS} and NAME must be the file's name")
    started = time.time()
    res = mod.run(lab)
    primary = (res or {}).get("primary")
    if not isinstance(primary, dict) or primary.get("kind") != mod.KIND:
        raise Stop(f"{path.name}: run() must return a primary result of kind {mod.KIND}")
    return {"name": mod.NAME, "family": mod.FAMILY, "kind": mod.KIND, "sha256": sha256_text(path), "mode": lab.mode,
            "description": " ".join(mod.DESCRIPTION.split()), "primary": primary, "secondary": res.get("secondary", {}),
            "seconds": round(time.time() - started, 1)}


# ---- trial log, ledger, report ------------------------------------------------------------------------------------------------------
def _brief(r: dict) -> dict:
    return {k: r.get(k) for k in ("kind", "estimate", "se", "t", "p_value", "n", "clusters", "days", "not_run") if k in r}


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")


def _lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.exists() else []


def seal(record: dict) -> str:
    return base64.b64encode(zlib.compress(json.dumps(record, sort_keys=True).encode())).decode()


def unseal(text: str) -> dict:
    return json.loads(zlib.decompress(base64.b64decode(text)))


def search(paths: list[str], lab: Lab, trials: Path) -> list[dict]:
    """Run the strategy files in search mode; every run is a line of the trial log (name, family, hash, primary, secondary)."""
    out = []
    for p in paths:
        rec = run_strategy(p, lab)
        _append(trials, {"at": dt.datetime.now().isoformat(timespec="seconds"), "name": rec["name"], "family": rec["family"],
                         "kind": rec["kind"], "sha256": rec["sha256"], "primary": _brief(rec["primary"]),
                         "secondary": {k: _brief(v) for k, v in rec["secondary"].items() if isinstance(v, dict)}})
        out.append(rec)
    return out


def confirm(paths: list[str], lab: Lab, trials: Path, ledger: Path) -> list[str]:
    """Run each strategy once in confirmation mode and seal its record in the ledger. A strategy is refused when its name is
    already in the ledger, or when this exact file has no search run in the trial log. Returns the names recorded; no number."""
    done = []
    for p in paths:
        name, digest = Path(p).stem, sha256_text(p)
        if any(row["name"] == name for row in _lines(ledger)):
            raise Stop(f"{name} is already in the ledger: a strategy is confirmed once")
        searched = [t for t in _lines(trials) if t["name"] == name and t["sha256"] == digest]
        if not searched:
            raise Stop(f"{name}: this file has no search run in the trial log (the confirmed file is the searched file)")
        rec = run_strategy(p, lab)
        _append(ledger, {"at": dt.datetime.now().isoformat(timespec="seconds"), "name": name, "family": rec["family"],
                         "kind": rec["kind"], "sha256": digest, "search_primary": searched[-1]["primary"], "sealed": seal(rec)})
        done.append(name)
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


def report(trials: Path, ledger: Path) -> tuple[str, list[dict]]:
    """(Markdown, rows): every strategy of the ledger with its search and confirmation primary statistics, the adjusted p-values
    and whether it replicates (same sign in both, Holm-adjusted p below 0.05); then the number of search runs per family."""
    rows = []
    for row in _lines(ledger):
        rec, s = unseal(row["sealed"]), row["search_primary"]
        c = rec["primary"]
        rows.append({"name": row["name"], "family": row["family"], "kind": row["kind"], "sha256": row["sha256"],
                     "search": s, "confirm": _brief(c), "confirm_full": rec})
    ran = [r for r in rows if r["confirm"].get("p_value") is not None]
    holm, bh = adjust([r["confirm"]["p_value"] for r in ran]) if ran else ([], [])
    for r, h, b in zip(ran, holm, bh):
        same = r["search"].get("estimate") is not None and np.sign(r["search"]["estimate"]) == np.sign(r["confirm"]["estimate"])
        r.update(holm=_f(h), bh=_f(b), same_sign=bool(same), replicates=bool(same and h < 0.05))
    for r in rows:
        r.setdefault("replicates", False)
    t = _lines(trials)
    fam = pd.DataFrame(t).groupby("family").agg(runs=("name", "size"), files=("sha256", "nunique"), strategies=("name", "nunique")) if t else None
    num = lambda v, k=3: "" if v is None else f"{v:+.{k}f}"          # noqa: E731
    md = ["| Strategy | Family | Kind | Search estimate | Search t | Confirm estimate | Confirm t | n or days | p | Holm p | BH p | Same sign | Replicates |",
          "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for r in sorted(rows, key=lambda r: (r["confirm"].get("p_value") is None, r["confirm"].get("p_value") or 0)):
        s, c = r["search"], r["confirm"]
        size = c.get("n") or c.get("days") or ""
        md.append(f"| `{r['name']}` | {r['family']} | {r['kind']} | {num(s.get('estimate'), 4)} | {num(s.get('t'), 2)} | "
                  f"{num(c.get('estimate'), 4)} | {num(c.get('t'), 2)} | {size} | {'' if c.get('p_value') is None else format(c['p_value'], '.4f')} | "
                  f"{'' if r.get('holm') is None else format(r['holm'], '.4f')} | {'' if r.get('bh') is None else format(r['bh'], '.4f')} | "
                  f"{'not run: ' + c['not_run'] if 'not_run' in c else 'yes' if r.get('same_sign') else 'no'} | {'yes' if r['replicates'] else 'no'} |")
    md += ["", f"Strategies in the ledger: {len(rows)}; with a confirmation statistic: {len(ran)}; replicated: {sum(r['replicates'] for r in rows)}.",
           "", "| Family | Search runs | Distinct files | Strategy names |", "|---|---:|---:|---:|"]
    if fam is not None:
        md += [f"| {k} | {v.runs} | {v.files} | {v.strategies} |" for k, v in fam.iterrows()]
        md += [f"| all | {len(t)} | {pd.DataFrame(t).sha256.nunique()} | {pd.DataFrame(t).name.nunique()} |"]
    return "\n".join(md) + "\n", rows


# ---- the local cache ----------------------------------------------------------------------------------------------------------------
def build(events: Path, frozen_run: Path, crsp_dir: Path, factors_dir: Path, link_paths: list[str], predictions: Path,
          local: Path) -> dict:
    """Write the cache of the development claims with `p_families` and a resolving release: `claims.parquet` (the event table's
    columns, the size control, the three-day abnormal returns of Test 1, and from the M4-15 run's predictions the verdict `y`, its
    `resolved_at` and four other rolling-fold probabilities), `returns.parquet`, `factors.parquet`, `links.parquet`, `cache.json`."""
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
    for src, col in MODEL_COLUMNS.items():
        d[col] = P[src].to_numpy(float)
    d = d.rename(columns={"p": "p_a"}).rename(columns={"p_families": "p"})
    local.mkdir(parents=True, exist_ok=True)
    d[[*T0_COLUMNS, *OUTCOME_COLUMNS]].reset_index(drop=True).to_parquet(local / "claims.parquet")
    rows = [pd.DataFrame({"cik": cik, "permno": p, "day": s.index, "ret": s.to_numpy(float), "delist": s.index.isin(list(flagged))})
            for cik, by in prices.items() for p, (s, flagged) in by.items()]
    pd.concat(rows, ignore_index=True).to_parquet(local / "returns.parquet")
    F.to_parquet(local / "factors.parquet")
    te.read_links(link_paths).to_parquet(local / "links.parquet")
    meta = {"task": "M4-04.10", "events_sha256": m["events"]["sha256"], "claims": int(len(d)), "without_release_left_out": no_release,
            "companies": int(d.cik.nunique()), "factor_folder": folder, "price_files_by_folder": folders,
            "predictions": te._rel(predictions, REPO), "code_commit": te._git(REPO, "rev-parse", "HEAD"),
            "search_end": SEARCH_END.date().isoformat(), "search_claims": int((pd.to_datetime(d.t0_date) <= SEARCH_END).sum()),
            "confirmation_claims": int((pd.to_datetime(d.t0_date) > SEARCH_END).sum())}
    (local / "cache.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n")
    return meta


def check(local: Path, results: Path, manifest: Path) -> dict:
    """The cache against the committed numbers: `Lab.car` over day 0 to day +2 equals Test 1's abnormal return for every claim; the
    lab's slope and alpha reproduce V6b (within family) of `results_development.json`; search mode holds nothing after SEARCH_END."""
    lab = Lab.load("all", local)
    c = lab.claims
    diff = float((lab.cars(c, "day0", "day2") - c.car).abs().max())
    v6 = json.loads(results.read_text())["pooled"]["within_family"]
    z = c.copy()
    names = ["log_revenue_q"]
    for f in FAMILIES[1:]:
        z[f"family_{f}"] = (z.family == f).astype(float)
        names.append(f"family_{f}")
    b = lab.slope(z, "car", "p", controls=names, standardize=False)
    bp = json.loads(manifest.read_text())
    fam_bp = v6["tercile_breakpoints"]
    leg = pd.Series(None, index=c.index, dtype=object)
    for f, g in c.groupby("family"):
        leg.loc[g.index] = tt.leg_of(g.p, fam_bp[f])
    a = lab.long_short(c, leg)
    want_b, want_a = v6["test1"]["V1"]["b"], v6["test2"]["V1"]["gross"]["alpha_annual"]["coef"]
    s = Lab.load("search", local)
    latest = max(x.index.max() for by in s._prices.values() for x, _ in by.values() if len(x))
    out = {"claims": int(len(c)), "car_max_abs_difference": diff,
           "v6b_test1": {"lab": [b["estimate"], b["se"], b["n"]], "committed": [want_b["coef"], want_b["se"], v6["test1"]["V1"]["claims"]]},
           "v6b_test2": {"lab": [a["estimate"], a["positions"]["held"]], "committed": [want_a, v6["test2"]["positions"]["held"]]},
           "search_mode": {"claims": int(len(s.claims)), "last_t0": s.claims.t0_date.max().date().isoformat(),
                           "last_day2": s.claims.day2.max().date().isoformat(), "last_return": latest.date().isoformat(),
                           "last_factor": s.F.index.max().date().isoformat(), "claims_without_outcome": int(s.claims.day2.isna().sum())},
           "manifest_breakpoints_families": bp.get("tercile_breakpoints_families")}
    ok = (diff < 1e-12 and np.isclose(b["estimate"], want_b["coef"], rtol=1e-8) and np.isclose(b["se"], want_b["se"], rtol=1e-8)
          and np.isclose(a["estimate"], want_a, rtol=1e-8) and a["positions"]["held"] == v6["test2"]["positions"]["held"]
          and max(s.claims.t0_date.max(), s.claims.day2.max(), latest, s.F.index.max()) <= SEARCH_END)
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
    c = sub.add_parser("check")
    c.add_argument("--results", default=str(REPO / "docs/evidence/ms4/trading/tests/results_development.json"))
    c.add_argument("--manifest", default=str(REPO / "docs/evidence/ms4/trading/manifest.json"))
    for name in ("search", "confirm"):
        s = sub.add_parser(name)
        s.add_argument("files", nargs="+")
        s.add_argument("--quiet", action="store_true", help="search: print the primary result only")
    r = sub.add_parser("report")
    r.add_argument("--open-ledger", action="store_true", help="required: the ledger is opened once, after the search is over")
    r.add_argument("--out", default=str(EXPLORE))
    for s in sub.choices.values():
        s.add_argument("--local", default=str(LOCAL))
        s.add_argument("--trials", default=str(EXPLORE / "trials.jsonl"))
    a = ap.parse_args(argv)
    local, trials = Path(a.local), Path(a.trials)
    ledger = local / "ledger.jsonl"                           # sealed and local until the report opens it
    try:
        if a.cmd == "build":
            print(json.dumps(build(Path(a.events), Path(a.frozen_run), Path(a.crsp_dir), Path(a.factors_dir), a.links,
                                   Path(a.family_predictions), local), indent=1))
        elif a.cmd == "check":
            os.environ[OPEN_ENV] = "1"
            res = check(local, Path(a.results), Path(a.manifest))
            print(json.dumps(res, indent=1))
            return 0 if res["ok"] else 1
        elif a.cmd == "search":
            for rec in search(a.files, Lab.load("search", local), trials):
                show = {k: rec[k] for k in ("name", "family", "kind", "sha256", "seconds")}
                show["primary"] = rec["primary"] if not a.quiet else _brief(rec["primary"])
                if not a.quiet:
                    show["secondary"] = rec["secondary"]
                print(json.dumps(show, indent=1))
        elif a.cmd == "confirm":
            os.environ[OPEN_ENV] = "1"
            for name in confirm(a.files, Lab.load("confirm", local), trials, ledger):
                print(f"recorded {name} (sealed; no number is shown before the ledger is opened)")
        elif a.cmd == "report":
            if not a.open_ledger:
                raise Stop("the ledger is opened once, after the search is over: pass --open-ledger to do it")
            md, rows = report(trials, ledger)
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            (out / "ledger_opened.json").write_text(json.dumps(rows, indent=1, sort_keys=True) + "\n")
            (out / "report.md").write_text(md)
            print(md)
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
