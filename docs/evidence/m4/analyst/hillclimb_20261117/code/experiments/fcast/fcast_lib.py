"""T1-2 (alias fcast): statistical revenue-forecast engines turned into P(actual clears the claim's threshold). Research, development
data only (every snapshot tau < 2025-01-01). No analyst data, no labels: inputs are cache/quarters.parquet (first-reported quarterly
revenue with the date it became public), claims (threshold only), calendar (target fiscal period) and dim (sic2).

Engines (both forecast the target period's first-reported revenue from quarters public by tau):
  srw  firm time series: seasonal random walk with drift. Quarter q from origin t (the latest quarter public by tau):
       rev[q - 4m] * exp(m * g), m = the number of years to step (1 when the same quarter last year is public), g = mean clipped log
       YoY growth of the last W public quarters (t-W+1..t).
  xs   cross-sectional characteristic model (So 2013 style): one pooled LightGBM regression of log YoY growth of quarter t+h (h = 1..8)
       on lagged characteristics at origin t (YoY lags 1-4, mean / std of the last 8, QoQ, seasonal QoQ change, size, SIC2 and market
       mean growth of the same calendar quarter as of the information date, h, target fiscal quarter). Expanding window by calendar
       quarter: the model for a snapshot dated tau is fitted only on rows whose every input AND target were public before the first day
       of tau's calendar quarter.
Full-year targets: actual quarters of the target year public by tau + forecasts of the remaining quarters.

Predictive sigma (log scale), per engine, from the same method's historical errors in the same forecast state:
  state  single quarter: h = target - origin (1..8); full year: k = target-year quarters public (3, 2, 1) or k = 0 with the origin's lag
         L = 0..4 quarters before the target year's first quarter.
  error  log(actual / forecast) of every past target of the same company (and, pooled, of every company) in that state, with the
         forecast rebuilt from the real-time information set of that past origin (quarters <= origin public by the day the origin
         quarter was filed; xs: with the model of that day's calendar quarter, so every xs error is out of sample). An error is usable at tau only when every quarter it used (inputs, target) was public by tau
         (company errors: <= tau; pooled errors: before the first day of tau's calendar quarter).
  sigma = 1.2533 * (sum of the company's clipped absolute errors + N0 * pooled mean) / (n_company + N0)   (credibility
         shrinkage; the mean-absolute scale ranked future errors better than the RMS on errors public before 2019, diag in CHANGES.md).
Features per engine e: fc_e_rel (forecast vs threshold: percent for level claims, growth points for growth claims with the prior-year
period as base), fc_e_z = (log threshold revenue - log forecast) / sigma, fc_e_p = 1 - Phi(z) ('ge'; Phi(z) for 'le'), fc_e_sig (sigma in
percent). fcast_known = the latest public date of anything a row used (company quarters, peers' quarters, model rows, pooled errors)."""
from __future__ import annotations

import logging
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

NEVER = np.iinfo(np.int64).max // 4          # "never public" (int days)
CLIP_LY = 1.0                                # clip of log YoY growth used as an input / drift
CLIP_E = 1.0                                 # clip of an absolute log error (sigma)
MAE_TO_SIGMA = 1.2533                        # sqrt(pi / 2): normal-consistent scale from the mean absolute error
N0 = 6.0                                     # shrinkage strength of the pooled sigma, in errors
HMAX = 8                                     # xs horizons 1..8
CQ_MIN = 2011 * 4                            # first expanding-window model: calendar quarter 2011Q1 (cutoff 2011-01-01)
FY_STATES = ["fy3", "fy2", "fy1"] + [f"fy0L{L}" for L in range(5)]
Q_STATES = [f"q{h}" for h in range(1, HMAX + 1)]
XS_FEATS = ["h", "tq", "y1", "y2", "y3", "y4", "ymean8", "vol8", "srw_g", "qoq", "sqoq", "size", "ind_mean", "ind_n", "mkt_mean", "n_hist"]
LGB_XS = dict(objective="huber", alpha=0.1, num_leaves=15, learning_rate=0.05, n_estimators=300, min_child_samples=100,
              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, n_jobs=1, verbose=-1, random_state=1,
              deterministic=True, force_row_wise=True)


def days(x) -> np.ndarray:
    return pd.to_datetime(pd.Series(x)).values.astype("datetime64[D]").astype(np.int64)


def day_to_ts(d) -> pd.Timestamp:
    return pd.Timestamp(np.datetime64(int(d), "D"))


def cq_of_day(d: np.ndarray) -> np.ndarray:
    """Calendar-quarter index (year * 4 + quarter - 1) of int days."""
    t = np.asarray(d).astype("datetime64[D]")
    y = t.astype("datetime64[Y]").astype(int) + 1970
    m = t.astype("datetime64[M]").astype(int) % 12
    return y * 4 + m // 3


def cq_start_day(cq: int) -> int:
    y, q = divmod(int(cq), 4)
    return int(np.datetime64(f"{y:04d}-{3 * q + 1:02d}-01", "D").astype(np.int64))


def calq_of_period_end(pe_days: np.ndarray) -> np.ndarray:
    """The calendar quarter whose end is nearest a fiscal period end (Jan 31 -> Q4 of the year before, Feb 28 -> Q1)."""
    return cq_of_day(np.asarray(pe_days) + 46) - 1


def logger(path: Path, name: str) -> logging.Logger:
    path.parent.mkdir(parents=True, exist_ok=True)
    lg = logging.getLogger(name)
    if not lg.handlers:
        lg.setLevel(logging.INFO)
        fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
        for h in (logging.FileHandler(path), logging.StreamHandler()):
            h.setFormatter(fmt)
            lg.addHandler(h)
    return lg


# ---- company panel --------------------------------------------------------------------------------------------------------------
class Company:
    """Dense fiscal-quarter arrays of one company: position p = fy * 4 + fq - lo."""

    def __init__(self, g: pd.DataFrame, sic2: str):
        idx = (g.fy * 4 + g.fq).to_numpy()
        self.lo = int(idx.min())
        n = int(idx.max()) - self.lo + 1
        self.rev = np.full(n, np.nan)
        self.kn = np.full(n, NEVER, dtype=np.int64)
        self.pe = np.full(n, NEVER, dtype=np.int64)
        self.rev[idx - self.lo] = g.rev.to_numpy(float)
        self.kn[idx - self.lo] = days(g.known)
        self.pe[idx - self.lo] = days(g.period_end)
        self.has = ~np.isnan(self.rev)
        self.sic2 = sic2
        self.n = n

    def pos(self, fy: int, fq: int) -> int:
        return int(fy) * 4 + int(fq) - self.lo

    def avail(self, tau_day: int | None = None, upto: int | None = None) -> np.ndarray:
        """Quarters in the information set: public by tau (snapshot) or at positions <= upto (historical origin)."""
        a = self.has.copy()
        if tau_day is not None:
            a &= self.kn <= tau_day
        if upto is not None:
            a[max(upto + 1, 0):] = False
        return a

    def ly(self, av: np.ndarray, p: int) -> float:
        if p - 4 < 0 or p >= self.n or not (av[p] and av[p - 4]):
            return np.nan
        return float(np.clip(math.log(self.rev[p] / self.rev[p - 4]), -CLIP_LY, CLIP_LY))


def panel(Q: pd.DataFrame, sic2: dict) -> dict:
    return {c: Company(g, str(sic2.get(c))) for c, g in Q.groupby("cik")}


# ---- engine 1: seasonal random walk with drift --------------------------------------------------------------------------------
def srw_drift(co: Company, av: np.ndarray, t: int, W: int) -> tuple[float, int]:
    """(g, latest public date used): mean clipped log YoY growth of the available quarters t-W+1..t."""
    vals, k = [], -1
    for p in range(t - W + 1, t + 1):
        v = co.ly(av, p)
        if v == v:
            vals.append(v)
            k = max(k, int(co.kn[p]), int(co.kn[p - 4]))
    return (float(np.mean(vals)), k) if vals else (np.nan, -1)


def srw_quarter(co: Company, av: np.ndarray, t: int, q: int, g: float) -> tuple[float, int]:
    """Forecast of quarter position q from origin t: rev[q - 4m] * exp(m g), m >= 1 the fewest years back to a public quarter."""
    if g != g:
        return np.nan, -1
    m = max(1, -(-(q - t) // 4))
    b = q - 4 * m
    if b < 0 or b >= co.n or not av[b]:
        return np.nan, -1
    return float(co.rev[b] * math.exp(m * g)), int(co.kn[b])


# ---- target aggregation (both engines) ------------------------------------------------------------------------------------------
def target_forecast(co: Company, av: np.ndarray, t: int, qs: list[int], qfc) -> tuple[float, int]:
    """Sum over the target quarters: the actual when public (in av), else qfc(q) -> (forecast, latest date used)."""
    tot, k = 0.0, -1
    for q in qs:
        if 0 <= q < co.n and av[q]:
            tot += co.rev[q]
            k = max(k, int(co.kn[q]))
        else:
            f, kk = qfc(q)
            if f != f:
                return np.nan, -1
            tot += f
            k = max(k, kk)
    return tot, k


def state_of(co: Company, av: np.ndarray, t: int, qs: list[int], is_fy: bool) -> str | None:
    """Forecast state of a target from origin t (see module docstring)."""
    if not is_fy:
        h = qs[0] - t
        return f"q{min(h, HMAX)}" if h >= 1 else None
    k = sum(1 for q in qs if 0 <= q < co.n and av[q])
    if k >= 4:
        return None
    if k >= 1:
        return f"fy{k}"
    L = int(np.clip(qs[0] - 1 - t, 0, 4))
    return f"fy0L{L}"


def analog_origins(qs: list[int], state: str) -> int:
    """Origin position of a historical analog of `state` for the target quarters qs."""
    if state.startswith("q"):
        return qs[0] - int(state[1:])
    if state.startswith("fy0L"):
        return qs[0] - 1 - int(state[4:])
    return qs[int(state[2:]) - 1]                    # fyk: the k-th quarter of the target year is the origin


# ---- engine 2 features ----------------------------------------------------------------------------------------------------------
class Peers:
    """SIC2 and market mean of clipped log YoY growth by calendar quarter, as of a date, excluding the company itself."""

    def __init__(self, P: dict):
        rows = []
        for c, co in P.items():
            for p in range(4, co.n):
                if co.has[p] and co.has[p - 4]:
                    rows.append((c, co.sic2, int(calq_of_period_end(np.array([co.pe[p]]))[0]),
                                 float(np.clip(math.log(co.rev[p] / co.rev[p - 4]), -CLIP_LY, CLIP_LY)), max(int(co.kn[p]), int(co.kn[p - 4]))))
        R = pd.DataFrame(rows, columns=["cik", "sic2", "calq", "ly", "known"]).sort_values("known", kind="mergesort")
        self.grp = {}
        for key, g in list(R.groupby(["calq", "sic2"])) + [((k, None), g) for k, g in R.groupby("calq")]:
            self.grp[key] = (g.known.to_numpy(np.int64), np.concatenate([[0.0], np.cumsum(g.ly.to_numpy())]), g)
        self.own = {(c, q): list(zip(g.known, g.ly)) for (c, q), g in R.groupby(["cik", "calq"])}

    def mean(self, cik: str, sic2: str | None, calq: int, d: int) -> tuple[float, int, int]:
        """(mean, n peers, latest public date used) of the group's rows public by day d, the company's own rows removed."""
        e = self.grp.get((calq, sic2))
        if e is None:
            return np.nan, 0, -1
        kn, cs, _ = e
        n = int(np.searchsorted(kn, d, side="right"))
        s, cnt = cs[n], n
        for k, v in self.own.get((cik, calq), []):
            if k <= d:
                s -= v
                cnt -= 1
        if cnt <= 0:
            return np.nan, 0, -1
        return s / cnt, cnt, int(kn[n - 1])


def xs_features(co: Company, cik: str, av: np.ndarray, t: int, peers: Peers, d: int) -> tuple[dict, int]:
    """Characteristics at origin t from the information set av, peers as of day d. (features without h/tq, latest date used)."""
    ly = [co.ly(av, t - j) for j in range(8)]
    l8 = [v for v in ly if v == v]
    used = [p for p in range(max(t - 11, 0), t + 1) if av[p]]
    k = max((int(co.kn[p]) for p in used), default=-1)
    def lr(a, b):
        return math.log(co.rev[a] / co.rev[b]) if (0 <= b and a < co.n and av[a] and av[b]) else np.nan
    qoq = lr(t, t - 1)
    sq = qoq - lr(t - 4, t - 5) if qoq == qoq else np.nan
    last4 = [co.rev[p] for p in range(t - 3, t + 1) if 0 <= p < co.n and av[p]]
    size = math.log(sum(last4) * 4 / len(last4)) if last4 else np.nan
    calq = int(calq_of_period_end(np.array([co.pe[t]]))[0])
    im, inn, k1 = peers.mean(cik, co.sic2, calq, d)
    mm, _, k2 = peers.mean(cik, None, calq, d)
    srw4 = [v for v in ly[:4] if v == v]
    f = {"y1": ly[0], "y2": ly[1], "y3": ly[2], "y4": ly[3], "ymean8": float(np.mean(l8)) if l8 else np.nan,
         "vol8": float(np.std(l8, ddof=1)) if len(l8) >= 3 else np.nan, "srw_g": float(np.mean(srw4)) if srw4 else np.nan,
         "qoq": qoq, "sqoq": sq, "size": size, "ind_mean": im, "ind_n": float(inn), "mkt_mean": mm,
         "n_hist": float(int(av[: t + 1].sum()))}
    return f, max(k, k1, k2)


def xs_quarter(co: Company, av: np.ndarray, t: int, q: int, yhat: np.ndarray, kbase: int) -> tuple[float, int]:
    """Forecast of quarter q from origin t with xs log-growth predictions yhat[h-1], h = 1..8 (chained through the base when q-4 is
    not public)."""
    h = q - t
    hh = int(np.clip(h, 1, HMAX))
    b = q - 4
    if h <= 4 or (0 <= b < co.n and av[b]):
        if b < 0 or b >= co.n or not av[b]:
            return np.nan, -1
        return float(co.rev[b] * math.exp(yhat[hh - 1])), max(kbase, int(co.kn[b]))
    fb, kb = xs_quarter(co, av, t, b, yhat, kbase)
    return (float(fb * math.exp(yhat[hh - 1])), kb) if fb == fb else (np.nan, -1)


# ---- engine 2 training ----------------------------------------------------------------------------------------------------------
def xs_origin_table(P: dict, peers: Peers) -> pd.DataFrame:
    """One row per (company, origin quarter t): characteristics from the real-time information set at the origin date (the day quarter
    t became public): quarters <= t public by then, peers as of then. A row's inclusion in a model then depends only on its own origin
    and target dates. Columns: cik, t (position), origin_day, features."""
    rows = []
    for c, co in P.items():
        for t in range(co.n):
            if not co.has[t]:
                continue
            od = int(co.kn[t])
            av = co.avail(tau_day=od, upto=t)          # real time: quarters <= t public by the origin quarter's own filing date
            f, k = xs_features(co, c, av, t, peers, od)
            assert k <= od
            rows.append({"cik": c, "t": t, "origin_day": od, **f})
    return pd.DataFrame(rows)


def xs_training_rows(P: dict, O: pd.DataFrame) -> pd.DataFrame:
    """Origin rows x horizons 1..8 with the target log YoY growth (clipped to +-1) and the row's date = max(origin, target public)."""
    out = []
    for h in range(1, HMAX + 1):
        y, tk = np.full(len(O), np.nan), np.full(len(O), NEVER, dtype=np.int64)
        for j, (c, t) in enumerate(zip(O.cik.to_numpy(), O.t.to_numpy())):
            co = P[c]
            q = t + h
            if q - 4 >= 0 and q < co.n and co.has[q] and co.has[q - 4]:      # (no negative index: it would wrap to the end)
                y[j] = math.log(co.rev[q] / co.rev[q - 4])
                tk[j] = max(int(co.kn[q]), int(co.kn[q - 4]))
        R = O.assign(h=h, y=y, target_day=tk)
        out.append(R[np.isfinite(R.y)])
    R = pd.concat(out, ignore_index=True)
    R["tq"] = [((P[c].lo + t + h - 1) % 4) + 1 for c, t, h in zip(R.cik, R.t, R.h)]
    R["row_day"] = np.maximum(R.origin_day.to_numpy(), R.target_day.to_numpy())
    return R


def fit_xs_models(R: pd.DataFrame, cqs: list[int], log: logging.Logger) -> dict:
    """{cq: (booster, n rows, latest row date)}: LightGBM fitted on rows with row_day < first day of cq."""
    import lightgbm as lgb
    models = {}
    t0 = time.time()
    for cq in cqs:
        cut = cq_start_day(cq)
        tr = R[R.row_day < cut]
        if len(tr) < 500:
            continue
        m = lgb.LGBMRegressor(**LGB_XS).fit(tr[XS_FEATS], np.clip(tr.y.to_numpy(), -CLIP_LY, CLIP_LY))
        models[cq] = (m.booster_, len(tr), int(tr.row_day.max()))
        if cq % 4 == 0:
            log.info(f"xs model {cq // 4}Q{cq % 4 + 1}: {len(tr)} rows, latest row {day_to_ts(tr.row_day.max()).date()} "
                     f"({time.time() - t0:.0f} s so far)")
    return models


def predict_all_h(booster, F: pd.DataFrame, tq0: np.ndarray, lo_t: np.ndarray) -> np.ndarray:
    """Predictions for h = 1..8 of feature rows F (no h/tq columns): array (len(F), 8). tq from the origin's position."""
    out = np.full((len(F), HMAX), np.nan)
    for h in range(1, HMAX + 1):
        Z = F.assign(h=h, tq=((lo_t + h - 1) % 4) + 1)[XS_FEATS]
        out[:, h - 1] = booster.predict(Z)
    return out


# ---- historical errors (analogs) -------------------------------------------------------------------------------------------------
def target_quarters(co: Company, fy: int, fq: int, is_fy: bool) -> list[int]:
    return [co.pos(fy, q) for q in (1, 2, 3, 4)] if is_fy else [co.pos(fy, fq)]


def analog_errors(P: dict, W: int, xs_pred: dict | None) -> pd.DataFrame:
    """Every historical analog error of both engines: (engine, state, cik, e_known, e). xs_pred: {(cik, t): (yhat[8], origin_day)}
    of the real-time (expanding-window) model of each origin; None skips xs."""
    rows = []
    for c, co in P.items():
        lo = co.lo
        fys = sorted({(lo + p - 1) // 4 for p in range(co.n)})
        targets = [([p], False) for p in range(co.n) if co.has[p]]
        for fy in fys:
            qs = [fy * 4 + q - lo for q in (1, 2, 3, 4)]
            if all(0 <= q < co.n and co.has[q] for q in qs):
                targets.append((qs, True))
        for qs, is_fy in targets:
            actual = float(sum(co.rev[q] for q in qs))
            k_act = max(int(co.kn[q]) for q in qs)
            for st in (FY_STATES if is_fy else Q_STATES):
                t = analog_origins(qs, st)
                if t < 0 or t >= co.n or not co.has[t]:
                    continue
                od = int(co.kn[t])
                av = co.avail(tau_day=od, upto=t)      # real time at the origin (see xs_origin_table)
                if state_of(co, av, t, qs, is_fy) != st:
                    continue
                g, kg = srw_drift(co, av, t, W)
                f, kf = target_forecast(co, av, t, qs, lambda q: srw_quarter(co, av, t, q, g))
                if f == f and f > 0:
                    rows.append(("srw", st, c, max(k_act, od, kg, kf), math.log(actual / f)))
                if xs_pred is not None and (c, t) in xs_pred:
                    yhat, od2 = xs_pred[(c, t)]
                    assert od2 == od
                    f2, kf2 = target_forecast(co, av, t, qs, lambda q: xs_quarter(co, av, t, q, yhat, od))
                    if f2 == f2 and f2 > 0:
                        rows.append(("xs", st, c, max(k_act, od, kf2), math.log(actual / f2)))
    return pd.DataFrame(rows, columns=["engine", "state", "cik", "e_known", "e"])


class Sigma:
    """Shrunk sigma per (engine, state): company errors public by tau, pooled errors public before the first day of tau's quarter."""

    def __init__(self, A: pd.DataFrame):
        A = A.assign(e2=np.minimum(np.abs(A.e.to_numpy()), CLIP_E)).sort_values("e_known", kind="mergesort")   # |e| (MAE scale)
        self.pool = {k: (g.e_known.to_numpy(np.int64), np.concatenate([[0.0], np.cumsum(g.e2.to_numpy())]))
                     for k, g in A.groupby(["engine", "state"])}
        self.comp = {k: (g.e_known.to_numpy(np.int64), np.concatenate([[0.0], np.cumsum(g.e2.to_numpy())]))
                     for k, g in A.groupby(["engine", "state", "cik"])}

    def get(self, engine: str, state: str, cik: str, tau_day: int, cut_day: int) -> tuple[float, int, int]:
        """(sigma, n company errors, latest public date used)."""
        p = self.pool.get((engine, state))
        if p is None:
            return np.nan, 0, -1
        n_p = int(np.searchsorted(p[0], cut_day, side="left"))
        if n_p < 20:
            return np.nan, 0, -1
        prior = p[1][n_p] / n_p
        k = int(p[0][n_p - 1])
        c = self.comp.get((engine, state, cik))
        n_c, s_c = 0, 0.0
        if c is not None:
            n_c = int(np.searchsorted(c[0], tau_day, side="right"))
            s_c = c[1][n_c]
            if n_c:
                k = max(k, int(c[0][n_c - 1]))
        return MAE_TO_SIGMA * (s_c + N0 * prior) / (n_c + N0), n_c, k


# ---- claim features ---------------------------------------------------------------------------------------------------------------
def threshold_level(r) -> float:
    return r.guided_low - r.tolerance if r.side == "ge" else r.guided_high + r.tolerance


def claim_feats(F: float, sig: float, thr: float, quantity: str, side: str, base: float) -> tuple[float, float, float]:
    """(rel, z, p) of a forecast F of the target revenue with log sigma `sig` against the claim's threshold."""
    if not (F == F and F > 0):
        return np.nan, np.nan, np.nan
    if quantity == "level":
        thr_rev, rel = thr, 100.0 * (F / thr - 1.0) if thr > 0 else np.nan
    else:
        if not (base == base and base > 0):
            return np.nan, np.nan, np.nan
        thr_rev, rel = base * (1.0 + thr / 100.0), 100.0 * (F / base - 1.0) - thr
    if not (thr_rev > 0) or not (sig == sig and sig > 0):
        return rel, np.nan, np.nan
    z = (math.log(thr_rev) - math.log(F)) / sig
    p = float(norm.sf(z)) if side == "ge" else float(norm.cdf(z))
    return rel, z, p
