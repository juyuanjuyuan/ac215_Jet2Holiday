"""M4-04.5, M4-04.6: Test 1 and Test 2 of the trading test (protocol `docs/experiments/ms4-heldout-protocol.md`, section 10; ADR-0031)
on the event table of `trading_events.py`. Not investment advice; a guidance miss is not an accusation of bad faith.

  Test 1  the abnormal return over day 0 to day +2 of a claim's resolving release, regressed on the probability the claim had at its
          t0, with controls known at t0 and errors clustered by company.
  Test 2  a calendar-time portfolio: a claim is held from the close of the first session after its guidance filing to the close of
          day +2 of its resolving release, long when its probability is in the top tercile and short when it is in the bottom one.

Variants, all reported: V1 the primary specification; V2 Test 1 with market-adjusted returns; V3 Test 2 net of 25 bps per side; V4 Test
2 alpha on FF5 plus momentum; V5 each family of M4-15 on its own, on the probability of M4-15's kept model; V6 those families in
one test, in two forms: V6a one sort over all the claims, V6b within family (a family indicator in Test 1, each family's own
terciles in Test 2). V5 and V6 were appended on 2026-11-29 in `docs/experiments/ms4-trading-addendum.md`: the protocol document's
hash is pinned by the held-out run records.

Rows. `split` decides what a row is for. `development` rows are for writing and testing this code and are never evidence. `heldout`
rows (claims issued from 2025-01-01) are the evidence rows and run once: `--split heldout` is refused with uncommitted changes under
`src/` and when its output already exists. V1 to V4 ran on them on 2026-11-29 (`results_heldout.json`). `--families-only` runs V5 and
V6 alone and writes `results_<split>_families.json`: on held-out rows (M4-04.9 (c), the bundle's probabilities of PR #261) it is the
one run of V5 and V6, and the registered rows are not computed again. No label row of a held-out claim is read: its probability comes from the event table, its
controls from its own predicate, from the processed run as of t0 and from the development claims (`features.track`'s history).

What section 10 leaves open, fixed here on development rows before the held-out run (none changes a registered rule; the addendum,
section 2, lists them next to the protocol's words):
  expected return  the factor model with its intercept: AR = (r - rf) - (a + b'F), a and b by least squares on the returns of days
                   [-250, -30]; market-adjusted: AR = r - (Mkt-RF + RF). The CAR is the sum of the three daily abnormal returns.
  controls         the frozen candidate's own features (`src/predict/features.py`): the quantity (`yoy_pct` against `level`),
                   `range_width`, `log_revenue_q`, `track_mean_surprise`. A missing control is 0 with an indicator column; a
                   column that adds nothing to those before it (it does not vary, or repeats another) is left out and named.
  clustered errors by company, with the factor G/(G-1) x (N-1)/(N-K); the interval uses Student's t with G-1 degrees of freedom.
  portfolio        one position per claim; a leg weights the positions open that day equally; an empty leg earns the risk-free
                   rate; the days run from the first entry to the last exit. Trades are at the close; a leg's turnover that day is
                   the sum of the absolute weight changes (entries, exits and the re-weighting of the positions that stay; drift
                   inside the day is ignored), and a cost of c per side is c times that sum.
  alpha            least squares of the daily long-short return on the factors; Newey-West errors (Bartlett weights, 5 lags, no
                   small-sample factor), normal interval.
  delisting        a position earns CRSP's `dlyret` through its last day (the delisting day's return includes the delisting
                   return, `dlydelflg` Y) and leaves its leg after it.

Licensed data (ADR-0003). CRSP returns are read from local copies. `--out` receives statistics only (coefficients, intervals,
counts); the per-claim abnormal returns and the daily portfolio returns go to `--local-out`, which must be outside git.

    uv run --project src/eval --frozen python -m src.eval.trading_tests --split development \\
        --events docs/evidence/ms4/trading/events.parquet --frozen-run ingest_outputs/predict_m401/m401_A0_frozen_20261123_r1 \\
        --crsp-dir ingest_outputs/raw_cache/raw/crsp --factors-dir ingest_outputs/raw_cache/raw/kenfrench/factors-daily \\
        --out docs/evidence/ms4/trading/tests --local-out ingest_outputs/trading_local/<run>
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats                      # a dependency of scikit-learn, pinned in src/eval/uv.lock

from src.predict import dataset, features

from . import sessions
from . import trading_events as te
from .heldout import sha256

Stop = te.Stop
HELDOUT_START = te.HELDOUT_START
WINDOW = te.WINDOW_LAST + 1                                   # day 0 to day +2
EST_MIN = te.EST_MIN
REGISTERED_QUANTITIES = ("level", "yoy_pct")                  # the frozen candidate's claims (protocol section 3)
REGISTERED_CONTROLS = ["is_growth", "range_width", "log_revenue_q", "track_mean_surprise"]   # section 10's Z
FAMILY_CONTROLS = ["log_revenue_q"]                           # V5: the one control that exists for every family
FAMILY_INDICATOR = "family_"                                  # V6b: an indicator column per family after the first
FF3 = ["mktrf", "smb", "hml"]
FACTOR_SETS = {"ff3_mom": [*FF3, "mom"], "ff5_mom": ["mktrf5", "smb5", "hml5", "rmw", "cma", "mom"]}
FACTOR_COLUMNS = {"ff3": {"Mkt-RF": "mktrf", "SMB": "smb", "HML": "hml", "RF": "rf"},
                  "ff5": {"Mkt-RF": "mktrf5", "SMB": "smb5", "HML": "hml5", "RMW": "rmw", "CMA": "cma", "RF": "rf5"},
                  "mom": {"Mom": "mom"}}
NW_LAGS = 5
ANNUAL = 252                                                  # sessions per year, for the annualised figures
Z95 = 1.959963984540054
LEGS = ("long", "short")
DELISTED = "series_ends_in_or_before_window"                  # `t2_cov` of a delisting inside the holding period
MIN_DAYS = 30                                                 # fewer portfolio days: no alpha is estimated


def _r(x) -> float | None:
    """A float for the JSON output, rounded so that a rerun writes the same bytes."""
    return None if x is None or not np.isfinite(x) else float(f"{float(x):.10g}")


# ---- prices and factors -------------------------------------------------------------------------------------------------------------
def read_returns(crsp_dir: str | Path, ciks) -> tuple[dict, dict]:
    """(cik10 -> permno -> (daily return indexed by day, the days flagged as delisting day), files read per dated folder). The rows
    are those `te.return_days` counts: a later dated folder replaces an earlier one's rows, and a day without a return is not a row."""
    out, folders = {}, {}
    for cik in sorted({str(c).zfill(10) for c in ciks}):
        files = sorted(glob.glob(str(Path(crsp_dir) / cik / "*" / "daily.csv")))
        parts = []
        for i, f in enumerate(files):
            x = pd.read_csv(f, usecols=["permno", "dlycaldt", "dlyret", "dlydelflg"], dtype={"permno": str, "dlydelflg": str})
            parts.append(pd.DataFrame({"permno": x.permno, "day": pd.to_datetime(x.dlycaldt), "ret": x.dlyret.astype(float),
                                       "delist": x.dlydelflg == "Y", "v": i}))
            folders[Path(f).parent.name] = folders.get(Path(f).parent.name, 0) + 1
        if not parts:
            continue
        x = pd.concat(parts).sort_values("v", kind="mergesort").drop_duplicates(["permno", "day"], keep="last")
        x = x[x.ret.notna()].sort_values(["permno", "day"])
        out[cik] = {p: (g.set_index("day").ret, set(g.day[g.delist])) for p, g in x.groupby("permno")}
    return out, dict(sorted(folders.items()))


def read_factors(factors_dir: str | Path) -> tuple[pd.DataFrame, str]:
    """(the daily factors as decimals, the dated folder read): the newest snapshot under `factors_dir`. Columns: the FF3 file's
    `mktrf`, `smb`, `hml`, `rf`; the FF5 file's `mktrf5`, `smb5`, `hml5`, `rmw`, `cma`, `rf5`; `mom`."""
    folders = sorted(p for p in Path(factors_dir).iterdir() if p.is_dir())
    if not folders:
        raise Stop(f"no factor snapshot under {factors_dir}")
    parts = []
    for key, name in te.FACTOR_FILES.items():
        with zipfile.ZipFile(folders[-1] / name) as z:
            lines = [[c.strip() for c in line.split(",")] for line in z.read(z.namelist()[0]).decode("latin-1").splitlines()]
        head = next((r for r in lines if len(r) > 1 and r[0] == "" and set(r[1:]) == set(FACTOR_COLUMNS[key])), None)
        if head is None:
            raise Stop(f"{name}: no header row with the columns {sorted(FACTOR_COLUMNS[key])}")
        rows = [r for r in lines if len(r) == len(head) and len(r[0]) == 8 and r[0].isdigit()]
        x = pd.DataFrame([r[1:] for r in rows], columns=[FACTOR_COLUMNS[key][c] for c in head[1:]], dtype=float,
                         index=pd.to_datetime([r[0] for r in rows], format="%Y%m%d"))
        parts.append(x.where(x > -99) / 100.0)                # -99.99 and -999 mark missing values
    return pd.concat(parts, axis=1).sort_index(), folders[-1].name


# ---- Test 1 -------------------------------------------------------------------------------------------------------------------------
def car(s: pd.Series, day0, day2, est_first, est_last, F: pd.DataFrame, cal: sessions.Sessions, model: str) -> tuple[float, str, int]:
    """(CAR over day 0 to day +2, the model used, the returns in the beta window). `model` `ff3`: the three-factor model with betas on
    the window `est_first` to `est_last`, or market-adjusted when it holds fewer than EST_MIN returns; `market_adjusted`: always."""
    win = cal.between(day0, day2)
    r = s.reindex(win).to_numpy(float)
    f = F.reindex(win)
    if len(win) != WINDOW or np.isnan(r).any() or f[[*FF3, "rf"]].isna().to_numpy().any():
        raise Stop(f"no return or factor on a day of the window {pd.Timestamp(day0).date()} to {pd.Timestamp(day2).date()}")
    est = s[(s.index >= pd.Timestamp(est_first)) & (s.index <= pd.Timestamp(est_last))]
    if model == "ff3" and len(est) >= EST_MIN:
        fe = F.reindex(est.index)
        if fe[[*FF3, "rf"]].isna().to_numpy().any():
            raise Stop("a day of the beta window has no factor row")
        X = np.column_stack([np.ones(len(est)), fe[FF3].to_numpy()])
        coef = np.linalg.lstsq(X, est.to_numpy(float) - fe.rf.to_numpy(), rcond=None)[0]
        ar = (r - f.rf.to_numpy()) - np.column_stack([np.ones(WINDOW), f[FF3].to_numpy()]) @ coef
        return float(ar.sum()), "ff3", len(est)
    return float((r - f.mktrf.to_numpy() - f.rf.to_numpy()).sum()), "market_adjusted", len(est)


def abnormal_returns(ev: pd.DataFrame, prices: dict, F: pd.DataFrame, cal: sessions.Sessions, model: str) -> pd.DataFrame:
    """`car` and `car_model` for the rows of `ev` whose `t1_cov` is covered (index as `ev`). Stops when the beta window does not hold
    the number of returns the event table counted."""
    out, cache = {"car": [], "car_model": []}, {}
    d = ev[ev.t1_cov == "covered"]
    for r in d.itertuples(index=False):
        key = (r.cik, r.permno, r.day0)
        if key not in cache:
            s = prices.get(str(r.cik).zfill(10), {}).get(r.permno)
            if s is None:
                raise Stop(f"no price rows for {r.cik} / {r.permno}, an event the table says is covered")
            cache[key] = car(s[0], r.day0, r.day2, r.est_first, r.est_last, F, cal, model)
            if cache[key][2] != r.n_est:
                raise Stop(f"{r.claim_id}: {cache[key][2]} returns in the beta window, the event table has {r.n_est}")
        out["car"].append(cache[key][0]); out["car_model"].append(cache[key][1])
    return pd.DataFrame(out, index=d.index)


def controls(rows: pd.DataFrame, fin: pd.DataFrame, history: pd.DataFrame | None) -> pd.DataFrame:
    """The controls of Test 1, each known at the claim's t0, as the frozen candidate computes them (`src/predict/features.py`):
    `is_growth` (the quantity is `yoy_pct`), `range_width` (`features.claim`), `log_revenue_q` (`features.company`: the last
    first-reported quarterly revenue public at t0) and, with a `history`, `track_mean_surprise` (`features.track`: the company's
    development claims resolved strictly before t0, so a held-out claim's track record holds no held-out outcome)."""
    from src.process import xbrl
    t0 = pd.to_datetime(rows.t0_date)
    lo, hi = rows.guided_low.astype(float), rows.guided_high.astype(float)
    out = pd.DataFrame({"is_growth": (rows.quantity == "yoy_pct").astype(float),
                        "range_width": np.where(rows.quantity == "level", 100.0 * (hi - lo) / ((lo + hi) / 2.0), hi - lo)}, index=rows.index)
    by_cik, cache, size = {c: g for c, g in fin.groupby("cik")}, {}, []
    for c, t in zip(rows.cik, t0):
        if (c, t) not in cache:
            g = xbrl.as_of(by_cik[c], c, t.date(), ("Q",)) if c in by_cik else pd.DataFrame()
            g = g[g.revenue_first_reported > 0] if len(g) else g
            cache[(c, t)] = float(np.log(g.revenue_first_reported.iloc[-1])) if len(g) else np.nan
        size.append(cache[(c, t)])
    out["log_revenue_q"] = size
    if history is not None:
        out["track_mean_surprise"] = features.track(pd.DataFrame({"cik": rows.cik, "t0_date": t0}, index=rows.index),
                                                    history).track_mean_surprise
    return out


def design(d: pd.DataFrame, pcol: str, names: list[str]) -> tuple[np.ndarray, list[str], list[str]]:
    """(X, its column names, the columns left out): a constant, the probability and the controls. A missing control is 0 with an
    indicator column `<name>_missing`. Columns enter in that order, and one that adds nothing to those before it (a control that does
    not vary in the sample, or repeats another) is left out and named."""
    p = d[pcol].to_numpy(float)
    if np.isnan(p).any():
        raise Stop(f"a claim has no probability {pcol}")
    candidates = [("const", np.ones(len(d))), ("p", p)]
    for c in names:
        v = d[c].to_numpy(float)
        miss = np.isnan(v)
        candidates.append((c, np.where(miss, 0.0, v)))
        if miss.any() and not miss.all():
            candidates.append((f"{c}_missing", miss.astype(float)))
    X, cols, dropped = np.empty((len(d), 0)), [], []
    for name, x in candidates:
        trial = np.column_stack([X, x])
        if np.linalg.matrix_rank(trial) > X.shape[1]:
            X, cols = trial, [*cols, name]
        elif name in ("const", "p"):
            raise Stop(f"the probability {pcol} does not vary in the sample")
        else:
            dropped.append(name)
    return X, cols, dropped


def ols_cluster(y: np.ndarray, X: np.ndarray, groups) -> tuple[np.ndarray, np.ndarray, int]:
    """(coefficients, standard errors clustered by `groups`, the number of clusters). Sandwich estimator with the factor
    G/(G-1) x (N-1)/(N-K)."""
    n, k = X.shape
    inv = np.linalg.inv(X.T @ X)
    beta = inv @ X.T @ y
    codes, uniq = pd.factorize(np.asarray(groups))
    g = len(uniq)
    score = np.zeros((g, k))
    np.add.at(score, codes, X * (y - X @ beta)[:, None])
    v = g / (g - 1) * (n - 1) / (n - k) * inv @ (score.T @ score) @ inv
    return beta, np.sqrt(np.diag(v)), g


def _coef(b: float, se: float, q: float, p_value: float) -> dict:
    return {"coef": _r(b), "se": _r(se), "t": _r(b / se), "ci95": [_r(b - q * se), _r(b + q * se)], "p_value": _r(p_value)}


def test1(d: pd.DataFrame, pcol: str, names: list[str]) -> dict:
    """CAR = a + b p + c'Z + e over the claims of `d` (columns `car`, `car_model`, `cik`, `day0`, the probability and the controls):
    b with its company-clustered standard error and 95% interval, two-sided. CAR and b are in return units (0.01 is 1%)."""
    companies = int(d.cik.nunique())
    base = {"claims": int(len(d)), "events": int(d.groupby(["cik", "day0"]).ngroups), "companies": companies}
    if companies < 3 or len(d) <= len(names) * 2 + 2 or np.ptp(d[pcol].to_numpy(float)) == 0:
        return {**base, "not_run": "fewer than 3 companies, too few claims for the controls, or a probability that does not vary"}
    X, cols, dropped = design(d, pcol, names)
    y = d.car.to_numpy(float)
    beta, se, g = ols_cluster(y, X, d.cik.to_numpy())
    q = float(stats.t.ppf(0.975, g - 1))
    pv = 2 * stats.t.sf(np.abs(beta / se), g - 1)
    u = y - X @ beta
    return {**base, "car_mean": _r(y.mean()), "car_sd": _r(y.std(ddof=1)), "car_model": te._vc(d.car_model),
            "p_mean": _r(d[pcol].mean()), "p_sd": _r(d[pcol].std(ddof=1)), "b": _coef(beta[1], se[1], q, pv[1]),
            "coefficients": {c: _coef(beta[i], se[i], q, pv[i]) for i, c in enumerate(cols)}, "controls_left_out": dropped,
            "r2": _r(1 - (u @ u) / ((y - y.mean()) @ (y - y.mean()))), "degrees_of_freedom": g - 1}


# ---- Test 2 -------------------------------------------------------------------------------------------------------------------------
def leg_of(p: pd.Series, bp: dict) -> pd.Series:
    """`long` above the high breakpoint, `short` at or below the low one (`te.breakpoints`), else None."""
    return pd.Series(np.where(p > bp["high"], "long", np.where(p <= bp["low"], "short", None)), index=p.index, dtype=object)


def legs(d: pd.DataFrame, pcol: str, bp: dict) -> pd.Series:
    """The leg of each claim. `bp` is one pair of breakpoints for all the claims, or {family: breakpoints}: then a claim is sorted
    by the breakpoints of its own family (V6b)."""
    if "low" in bp:
        return leg_of(d[pcol], bp)
    out = pd.Series(None, index=d.index, dtype=object)
    for f, g in d.groupby("family"):
        out.loc[g.index] = leg_of(g[pcol], bp[f])
    return out


def positions(ev: pd.DataFrame, pcol: str, bp: dict, prices: dict, links: pd.DataFrame, cal: sessions.Sessions) -> tuple[pd.DataFrame, dict]:
    """(one position per claim held in a leg, counts). A claim with an event is held from the session after `entry_day` to `day2`.
    A company that delists inside the holding period is held to its last return. Claims not held are counted by reason."""
    d = ev[ev[pcol].notna()]
    leg = legs(d, pcol, bp)
    counts = {"claims": int(len(d)), "no_event": int((d.status != "ok").sum()),
              "middle_tercile": int((leg.isna() & (d.status == "ok")).sum()), "held": {k: 0 for k in LEGS}, "not_held": {},
              "delisted_in_holding_period": 0, "delisted_without_delisting_return": 0}
    rows = []
    for r, side in zip(d.itertuples(index=False), leg):
        if r.status != "ok" or side is None:
            continue
        cik = str(r.cik).zfill(10)
        reason = r.t2_cov
        first, last, delisted = cal.shift(r.entry_day, 1) if reason in ("covered", DELISTED) else None, r.day2, False
        permno = te.permno_at(links, cik, r.entry_day) if first is not None else None
        if reason == DELISTED:
            s, flagged = prices[cik][permno]
            held = s[(s.index >= first) & (s.index <= r.day2)]
            if len(held) == 0:
                reason = "series_ends_before_holding_period"
            elif len(held) != len(cal.between(first, held.index[-1])):
                reason = "missing_return_in_window"
            else:
                reason, last, delisted = "covered", held.index[-1], True
                counts["delisted_in_holding_period"] += 1
                counts["delisted_without_delisting_return"] += int(last not in flagged)
        if reason != "covered":
            counts["not_held"][reason] = counts["not_held"].get(reason, 0) + 1
            continue
        counts["held"][side] += 1
        rows.append({"claim_id": r.claim_id, "cik": cik, "permno": permno, "leg": side, "entry_day": r.entry_day, "first": first,
                     "last": last, "delisted": delisted})
    counts["not_held"] = dict(sorted(counts["not_held"].items()))
    return pd.DataFrame(rows, columns=["claim_id", "cik", "permno", "leg", "entry_day", "first", "last", "delisted"]), counts


def portfolio(pos: pd.DataFrame, prices: dict, F: pd.DataFrame, cal: sessions.Sessions) -> pd.DataFrame:
    """Daily calendar-time returns from the first entry to the last exit, indexed by session: per leg its return (`long`, `short`:
    the equal-weighted mean of the positions open that day, the risk-free rate when it has none), the positions open (`n_`) and the
    turnover at that day's close (`to_`: the sum of the absolute weight changes between the positions of this day and of the next)."""
    a, b = cal.position(pos.entry_day.min()), cal.position(pos["last"].max())
    days = cal.days[a:b + 1]
    rf = F.rf.reindex(days).to_numpy(float)
    if np.isnan(rf).any():
        raise Stop("a portfolio day has no risk-free rate")
    out = pd.DataFrame({"rf": rf}, index=days)
    for leg in LEGS:
        total, n, stay = np.zeros(len(days)), np.zeros(len(days)), np.zeros(len(days))
        for r in pos[pos.leg == leg].itertuples(index=False):
            i, j = cal.position(r.first) - a, cal.position(r.last) - a
            vals = prices[r.cik][r.permno][0].reindex(days[i:j + 1]).to_numpy(float)
            if np.isnan(vals).any():
                raise Stop(f"{r.claim_id}: a day of the holding period has no return")
            total[i:j + 1] += vals; n[i:j + 1] += 1; stay[i:j] += 1
        nxt = np.append(n[1:], 0.0)
        w, w_next = np.divide(1.0, n, out=np.zeros_like(n), where=n > 0), np.divide(1.0, nxt, out=np.zeros_like(nxt), where=nxt > 0)
        out[leg] = np.where(n > 0, total * w, rf)
        out[f"n_{leg}"] = n.astype(int)
        out[f"to_{leg}"] = stay * np.abs(w_next - w) + (n - stay) * w + (nxt - stay) * w_next
    return out


def newey_west(y: np.ndarray, X: np.ndarray, lags: int = NW_LAGS) -> tuple[np.ndarray, np.ndarray]:
    """(least-squares coefficients, Newey-West standard errors): Bartlett weights, `lags` lags, no small-sample factor."""
    inv = np.linalg.inv(X.T @ X)
    beta = inv @ X.T @ y
    s = X * (y - X @ beta)[:, None]
    meat = s.T @ s
    for lag in range(1, lags + 1):
        g = s[lag:].T @ s[:-lag]
        meat += (1 - lag / (lags + 1)) * (g + g.T)
    return beta, np.sqrt(np.diag(inv @ meat @ inv))


def test2(daily: pd.DataFrame, F: pd.DataFrame, cost_bps: float, factor_set: str) -> dict:
    """The long-short return net of `cost_bps` per side and its alpha on the factors of `factor_set`. Returns are daily and in return
    units; `alpha_annual` and `mean_annual` multiply by ANNUAL sessions."""
    ls = (daily.long - daily.short - cost_bps / 1e4 * (daily.to_long + daily.to_short)).to_numpy(float)
    out = {"cost_bps_per_side": cost_bps, "factors": FACTOR_SETS[factor_set], "days": int(len(ls)), "mean_daily": _r(ls.mean()),
           "mean_annual": _r(ls.mean() * ANNUAL), "sd_daily": _r(ls.std(ddof=1)) if len(ls) > 1 else None}
    f = F.reindex(daily.index)[FACTOR_SETS[factor_set]]
    X = np.column_stack([np.ones(len(ls)), f.to_numpy(float)])
    if len(ls) < MIN_DAYS or np.isnan(X).any() or np.linalg.matrix_rank(X) < X.shape[1]:
        return {**out, "not_run": f"fewer than {MIN_DAYS} portfolio days, a day without a factor row, or factors that do not vary"}
    beta, se = newey_west(ls, X)
    pv = 2 * stats.norm.sf(np.abs(beta / se))
    return {**out, "alpha_daily": _coef(beta[0], se[0], Z95, pv[0]),
            "alpha_annual": {"coef": _r(beta[0] * ANNUAL), "ci95": [_r((beta[0] - Z95 * se[0]) * ANNUAL), _r((beta[0] + Z95 * se[0]) * ANNUAL)]},
            "loadings": {c: _coef(beta[i + 1], se[i + 1], Z95, pv[i + 1]) for i, c in enumerate(FACTOR_SETS[factor_set])}}


def portfolio_summary(pos: pd.DataFrame, daily: pd.DataFrame, cal: sessions.Sessions) -> dict:
    both, lo, sh = (daily.n_long > 0) & (daily.n_short > 0), daily.n_long > 0, daily.n_short > 0
    hold = [cal.position(r.last) - cal.position(r.first) + 1 for r in pos.itertuples(index=False)]
    return {"first_day": daily.index[0].date().isoformat(), "last_day": daily.index[-1].date().isoformat(), "days": int(len(daily)),
            "days_both_legs": int(both.sum()), "days_long_only": int((lo & ~sh).sum()), "days_short_only": int((sh & ~lo).sum()),
            "days_no_position": int((~lo & ~sh).sum()), "companies": {k: int(pos[pos.leg == k].cik.nunique()) for k in LEGS},
            "mean_positions": {k: _r(daily[f"n_{k}"].mean()) for k in LEGS},
            "mean_daily_turnover": {k: _r(daily[f"to_{k}"].mean()) for k in LEGS},
            "mean_holding_sessions": _r(np.mean(hold)), "median_holding_sessions": _r(np.median(hold))}


# ---- one set of rows ----------------------------------------------------------------------------------------------------------------
def run_rows(ev: pd.DataFrame, pcol: str, names: list[str], ctrl: pd.DataFrame, bp: dict, prices: dict, F: pd.DataFrame,
             links: pd.DataFrame, cal: sessions.Sessions, *, every_variant: bool) -> tuple[dict, pd.DataFrame, pd.DataFrame | None]:
    """(results, the per-claim abnormal returns, the daily portfolio returns) for the rows of `ev` that have the probability `pcol`.
    `every_variant`: V1 to V4 (the registered rows); otherwise the primary specification only (a family under V5, a form of V6).
    `bp`: one pair of breakpoints, or one pair per family (`legs`)."""
    d = ev[ev[pcol].notna()]
    pair = lambda b: {k: b[k] for k in ("low", "high", "n")}   # noqa: E731
    res = {"probability": pcol, "controls": names, "tercile_breakpoints": pair(bp) if "low" in bp else {f: pair(b) for f, b in bp.items()},
           "counts": {"claims": int(len(d)), "status": te._vc(d.status), "t1_cov": te._vc(d.t1_cov[d.status == "ok"]),
                      "t2_cov": te._vc(d.t2_cov[d.status == "ok"])}}
    cars = d[["claim_id", "split", "family", "cik", "day0", pcol]].join(ctrl[names])
    t1 = {}
    for name, model in [("V1", "ff3")] + ([("V2", "market_adjusted")] if every_variant else []):
        ar = abnormal_returns(d, prices, F, cal, model)
        t1[name] = test1(cars.join(ar, how="inner"), pcol, names)
        cars = cars.join(ar.rename(columns={"car": f"car_{name}", "car_model": f"car_model_{name}"}))
    pos, counts = positions(d, pcol, bp, prices, links, cal)
    t2 = {"positions": counts}
    daily = None
    if len(pos):
        daily = portfolio(pos, prices, F, cal)
        t2["portfolio"] = portfolio_summary(pos, daily, cal)
        t2["V1"] = {"gross": test2(daily, F, 0.0, "ff3_mom"), "net_10bps": test2(daily, F, 10.0, "ff3_mom")}
        if every_variant:
            t2["V3"] = {"net_25bps": test2(daily, F, 25.0, "ff3_mom")}
            t2["V4"] = {"gross": test2(daily, F, 0.0, "ff5_mom"), "net_10bps": test2(daily, F, 10.0, "ff5_mom")}
    else:
        t2["not_run"] = "no claim is held in a leg"
    return {**res, "test1": t1, "test2": t2}, cars, daily


def rows_of(ev: pd.DataFrame, which: str) -> pd.DataFrame:
    """The rows of one split, checked against the split date: an evidence row is a claim issued from 2025-01-01 (section 10)."""
    if which not in ("development", "heldout"):
        raise Stop(f"unknown split {which!r}")
    d = ev[ev.split == which]
    if ((pd.to_datetime(d.t0_date) >= HELDOUT_START) != (which == "heldout")).any():
        raise Stop(f"split {which!r}: a row is on the wrong side of {HELDOUT_START.date()}")
    return d


def run(ev: pd.DataFrame, which: str, fin: pd.DataFrame, history: pd.DataFrame, bp: dict, prices: dict, F: pd.DataFrame,
        links: pd.DataFrame, cal: sessions.Sessions, families_only: bool = False) -> tuple[dict, dict]:
    """(results, local frames) for one split of the event table: the registered rows (`p`, V1 to V4) and, where rows have
    `p_families`, each family on its own (V5) and, with more than one family, all of them in one test (V6: `one_sort` with the
    breakpoints of all the development `p_families` together; `within_family` with an indicator per family in Test 1 and each
    family's own breakpoints in Test 2). Tercile breakpoints always come from development rows: `bp` for `p` (the event table's
    manifest), and the development `p_families`. `families_only`: V5 and V6 alone (M4-04.9 (c)): the registered rows are neither
    computed nor reported, so the held-out rows of V1 to V4, which ran once, do not run again."""
    d = rows_of(ev, which)
    res, local = {"split": which, "evidence": which == "heldout", "families_only": families_only}, {}
    if not families_only:
        reg = d[d.p.notna()]
        if not reg.quantity.isin(REGISTERED_QUANTITIES).all() or not (reg.family == te.REGISTERED_FAMILY).all():
            raise Stop("a row with the registered probability is not a revenue level or growth claim")
        res["registered"], local["car_registered"], local["daily_registered"] = run_rows(
            reg, "p", REGISTERED_CONTROLS, controls(reg, fin, history), bp, prices, F, links, cal, every_variant=True)
    fam = d[d.p_families.notna()]
    if families_only and fam.empty:
        raise Stop(f"no {which} row has a family probability")
    res["families"], res["pooled"] = {}, {}
    dev = ev[(ev.split == "development") & ev.p_families.notna()]
    present = [f for f in te.families.FAMILIES if (fam.family == f).any()]
    ctrl = controls(fam, fin, None)
    by_family = {f: te.breakpoints(dev.p_families[dev.family == f]) for f in present}
    for f in present:
        g = fam[fam.family == f]
        res["families"][f], local[f"car_{f}"], local[f"daily_{f}"] = run_rows(
            g, "p_families", FAMILY_CONTROLS, ctrl.loc[g.index], by_family[f], prices, F, links, cal, every_variant=False)
    if len(present) > 1:                                      # V6: the families in one test
        res["pooled"]["one_sort"], local["car_pooled_one_sort"], local["daily_pooled_one_sort"] = run_rows(
            fam, "p_families", FAMILY_CONTROLS, ctrl, te.breakpoints(dev.p_families), prices, F, links, cal, every_variant=False)
        indicators = [f"{FAMILY_INDICATOR}{f}" for f in present[1:]]
        for f in present[1:]:
            ctrl[f"{FAMILY_INDICATOR}{f}"] = (fam.family == f).astype(float)
        res["pooled"]["within_family"], local["car_pooled_within_family"], local["daily_pooled_within_family"] = run_rows(
            fam, "p_families", FAMILY_CONTROLS + indicators, ctrl, by_family, prices, F, links, cal, every_variant=False)
        for form in res["pooled"].values():
            form["families"] = present
    return res, local


# ---- CLI ----------------------------------------------------------------------------------------------------------------------------
def read_events(path: str | Path, manifest: str | Path) -> tuple[pd.DataFrame, dict]:
    """The event table with its days as timestamps, checked against its manifest's sha256."""
    m = json.loads(Path(manifest).read_text())
    if sha256(path) != m["events"]["sha256"]:
        raise Stop(f"{path} is not the table {manifest} describes")
    ev = pd.read_parquet(path)
    for c in te.DAY_COLUMNS:
        ev[c] = pd.to_datetime(ev[c])
    return ev, m


def history_of(frozen_run: str | Path, repo: Path) -> tuple[pd.DataFrame, dict]:
    """The development claims of the frozen candidate's run (labels, extraction records and withdrawn handling of its `run.json`,
    each file checked against the sha256 recorded there): the history of the track-record control."""
    run = json.loads((Path(frozen_run) / "run.json").read_text())
    inp = run["inputs"]
    files = {inp["labels"]: inp["labels_sha256"], **inp["records_sha256"]}
    for f, want in files.items():
        if sha256(repo / f) != want:
            raise Stop(f"{f} is not the file the frozen run {frozen_run} read")
    handling = (run.get("withdrawn") or {}).get("handling", "drop")
    dev = dataset.development_claims(str(repo / inp["labels"]), [str(repo / f) for f in inp["records_sha256"]], handling)[0]
    return dev, {"frozen_run": te._rel(frozen_run, repo), "labels": {"path": inp["labels"], "sha256": inp["labels_sha256"]},
                 "label_run_id": inp["label_run_id"], "processed_run": inp["processed_run"], "records": len(inp["records_sha256"]),
                 "withdrawn_handling": handling, "development_claims": int(len(dev))}


def uncommitted(repo: Path, paths: list) -> list[str]:
    """What keeps a held-out run from being a run of committed files: the `git status` lines of `paths` (changed or untracked), and
    every path that is not inside the repository."""
    found = []
    for path in paths:
        q = Path(path).resolve()
        if not q.is_relative_to(repo):
            found.append(f"outside the repository: {path}")
        else:
            found += [line for line in te._git(repo, "status", "--porcelain", "--", str(q)).splitlines() if line.strip()]
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--split", required=True, choices=["development", "heldout"])
    ap.add_argument("--events", required=True)
    ap.add_argument("--manifest", help="the event table's manifest (default: manifest.json next to --events)")
    ap.add_argument("--frozen-run", required=True, help="the frozen candidate's training run directory (run.json)")
    ap.add_argument("--processed", help="the processed run directory (default: the frozen run's)")
    ap.add_argument("--crsp-dir", required=True)
    ap.add_argument("--factors-dir", required=True)
    ap.add_argument("--links", nargs="*", default=["src/ingest/config/crsp_links.csv", "src/ingest/config/crsp_links_d25.csv"])
    ap.add_argument("--access-log", default="ingest_outputs/heldout_access.jsonl")
    ap.add_argument("--out", required=True, help="statistics only: results_<split>.json")
    ap.add_argument("--local-out", required=True, help="per-claim and daily returns (licensed data inside): must be outside git")
    ap.add_argument("--families-only", action="store_true", help="V5 and V6 only, to results_<split>_families.json (M4-04.9 (c)): "
                                                                 "on held-out rows they run once and V1 to V4 do not run again")
    a = ap.parse_args(argv)
    repo = Path(__file__).resolve().parents[2]
    out, local = Path(a.out), Path(a.local_out)
    target = out / f"results_{a.split}{'_families' if a.families_only else ''}.json"
    manifest = Path(a.manifest) if a.manifest else Path(a.events).with_name("manifest.json")
    try:
        commit, dirty = te._git(repo, "rev-parse", "HEAD"), uncommitted(repo, [repo / "src"])
        if not commit:
            raise Stop(f"{repo} has no git commit: a run records the code it ran")
        if a.split == "heldout":
            changed = dirty + uncommitted(repo, [a.events, manifest])
            if changed:
                raise Stop(f"the held-out run needs committed code and the committed event table; found {changed}")
            if target.exists():
                raise Stop(f"{target} exists: the held-out rows run once")
        if local.resolve().is_relative_to(repo) and not te._git(repo, "check-ignore", str(local.resolve())):
            raise Stop(f"--local-out {local} is inside the repository and not ignored by git (it receives licensed returns)")
        lines = lambda: sum(1 for _ in open(repo / a.access_log)) if (repo / a.access_log).exists() else 0   # noqa: E731
        before = lines()
        ev, m = read_events(a.events, manifest)
        bp = te.breakpoints(ev.p[ev.split == "development"])
        if any(bp[k] != m["tercile_breakpoints"][k] for k in ("low", "high", "n")):
            raise Stop(f"the tercile breakpoints of {manifest} are not those of the table's development probabilities")
        links = [te._file(f, repo) for f in a.links]
        if {x["sha256"] for x in links} != {x["sha256"] for x in m["inputs"]["links"]}:
            raise Stop("the link files are not the ones the event table was built with")
        history, hist = history_of(a.frozen_run, repo)
        processed = Path(a.processed) if a.processed else repo / json.loads((Path(a.frozen_run) / "run.json").read_text())["inputs"]["processed_dir"]
        if (processed.name != hist["processed_run"] or processed.name != m["inputs"]["processed_run"]
                or sha256(processed / "fin_periods.parquet") != m["inputs"]["processed"]["fin_periods.parquet"]):
            raise Stop(f"{processed} is not the processed run of the frozen run and of the event table")
        fin = pd.read_parquet(processed / "fin_periods.parquet")
        prices, folders = read_returns(a.crsp_dir, rows_of(ev, a.split).cik.unique())
        unknown = sorted(set(folders) - set(m["market_data"]["price_files_by_folder"]))
        if unknown:
            raise Stop(f"the price folders {unknown} are not among those the event table was built with")
        F, folder = read_factors(a.factors_dir)
        if folder != m["market_data"]["factor_folder"]:
            raise Stop(f"the factor snapshot {folder} is not the one the event table was built with")
        res, frames = run(ev, a.split, fin, history, bp, prices, F, te.read_links(a.links), sessions.Sessions(), a.families_only)
        after = lines()
        if after != before:
            raise Stop(f"the held-out access log grew from {before} to {after} lines")
    except Stop as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 1
    res = {"task": "M4-04.9 (c): V5 and V6" if a.families_only else "M4-04.5, M4-04.6",
           "protocol": "docs/experiments/ms4-heldout-protocol.md, section 10; V5 and V6: docs/experiments/ms4-trading-addendum.md", **res,
           "units": "returns as fractions (0.01 is 1%); b is the change in CAR from p = 0 to p = 1",
           "inputs": {"events": {"path": te._rel(a.events, repo), "sha256": m["events"]["sha256"]}, "manifest": te._file(manifest, repo),
                      "history": hist, "fin_periods": te._file(processed / "fin_periods.parquet", repo), "factors_folder": folder,
                      "links": links, "price_files_by_folder": folders,
                      "price_files": "local copies of raw/crsp/ (licensed, ADR-0003): the newest row of each day over these folders"},
           "code": {"commit": commit, "uncommitted_under_src": dirty},
           "heldout_access_log_lines": {"before": before, "after": after}}
    out.mkdir(parents=True, exist_ok=True); local.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():                       # the local frames first: the results file is what marks a run as done
        if frame is not None:
            frame.to_parquet(local / f"{a.split}{'_families' if a.families_only else ''}_{name}.parquet")
    target.write_text(json.dumps(res, indent=1, sort_keys=True) + "\n")
    print(f"wrote {target}; local frames in {local}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
